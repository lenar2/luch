-- R15.6 native approval + exchange witness, candidate only.
-- Live GoTrue health reported v2.199.0; upstream tag confirms transaction order.
-- Managed binary equivalence and isolated PostgreSQL + independent QA remain required.
-- No access is granted and no historic rows are backfilled.
-- Apply by existing DB/release owner after independent QA. Keep schema private;
-- grant SELECT on session_origin only to existing trusted Authority service.
BEGIN;
CREATE SCHEMA p029_oauth_witness;
REVOKE ALL ON SCHEMA p029_oauth_witness FROM PUBLIC;
CREATE TABLE p029_oauth_witness.event (
    tx xid8 NOT NULL,
    kind text NOT NULL CHECK (kind IN ('session','authorization')),
    row_id uuid NOT NULL,
    subject uuid NOT NULL,
    client_id uuid NOT NULL,
    scope text NOT NULL,
    authorization_id text,
    approved_at timestamptz,
    resource text,
    consent_id uuid,
    consent_granted_at timestamptz,
    PRIMARY KEY (tx,kind,row_id)
);
CREATE INDEX ON p029_oauth_witness.event(tx,subject,client_id);
CREATE TABLE p029_oauth_witness.session_origin (
    session_id uuid PRIMARY KEY REFERENCES auth.sessions(id) ON DELETE CASCADE,
    authorization_id text NOT NULL UNIQUE,
    subject uuid NOT NULL,
    client_id uuid NOT NULL,
    scope text NOT NULL,
    approved_at timestamptz NOT NULL,
    resource text,
    consent_id uuid NOT NULL,
    consent_granted_at timestamptz NOT NULL
);
-- GoTrue v2.199.0 native approval path: SetUser before reuse read,
-- explicit Approve before consent upsert, both inside the issuer transaction.
-- Scope capture to the existing protected Core resource. No grant is issued.
CREATE TABLE p029_oauth_witness.approval_pending (
    tx xid8 NOT NULL,
    auth_row uuid NOT NULL,
    subject uuid NOT NULL,
    client_id uuid NOT NULL,
    reuse_seen boolean NOT NULL DEFAULT false,
    reuse_id uuid,
    reuse_at timestamptz,
    reuse_scopes text,
    approved_at timestamptz,
    write_count integer NOT NULL DEFAULT 0,
    write_id uuid,
    write_at timestamptz,
    write_scopes text,
    PRIMARY KEY (tx,auth_row)
);
CREATE INDEX ON p029_oauth_witness.approval_pending(tx,subject,client_id);
CREATE TABLE p029_oauth_witness.approval_origin (
    auth_row uuid PRIMARY KEY REFERENCES auth.oauth_authorizations(id) ON DELETE CASCADE,
    authorization_id text NOT NULL UNIQUE,
    subject uuid NOT NULL,
    client_id uuid NOT NULL,
    scope text NOT NULL,
    resource text NOT NULL,
    approved_at timestamptz NOT NULL,
    consent_id uuid NOT NULL,
    consent_granted_at timestamptz NOT NULL
);
CREATE INDEX ON p029_oauth_witness.approval_origin(subject,client_id);

CREATE FUNCTION p029_oauth_witness.capture_approval()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $tag$
DECLARE cid uuid; ct timestamptz; cs text;
BEGIN
    IF NEW.resource IS DISTINCT FROM 'https://api.lenarsalimov.ru/luch/core/mcp'
       OR NEW.code_challenge_method::text IS DISTINCT FROM 's256'
       OR NEW.user_id IS NULL THEN
        RETURN NEW;
    END IF;
    IF OLD.user_id IS NULL AND OLD.status::text='pending' AND NEW.status::text='pending' THEN
        -- Native SetUser executes before FindActiveOAuthServerConsent.
        -- Hold this exact existing row stable until the issuer finishes its read.
        -- If none existed, a concurrent insert is NOT attributed to this approval.
        SELECT id,granted_at,scopes INTO cid,ct,cs FROM auth.oauth_consents
          WHERE user_id=NEW.user_id AND client_id=NEW.client_id AND revoked_at IS NULL
          FOR SHARE;
        INSERT INTO p029_oauth_witness.approval_pending
          (tx,auth_row,subject,client_id,reuse_seen,reuse_id,reuse_at,reuse_scopes)
        VALUES(pg_current_xact_id(),NEW.id,NEW.user_id,NEW.client_id,true,cid,ct,cs);
    ELSIF OLD.status::text='pending' AND NEW.status::text='approved'
       AND NEW.approved_at IS NOT NULL AND NEW.authorization_code IS NOT NULL THEN
        INSERT INTO p029_oauth_witness.approval_pending(tx,auth_row,subject,client_id,approved_at)
          VALUES(pg_current_xact_id(),NEW.id,NEW.user_id,NEW.client_id,NEW.approved_at)
        ON CONFLICT(tx,auth_row) DO UPDATE SET approved_at=excluded.approved_at;
    END IF;
    RETURN NEW;
END $tag$;
CREATE FUNCTION p029_oauth_witness.capture_consent_write()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $tag$
BEGIN
    -- Explicit approval is followed by the native consent upsert in this transaction.
    IF NEW.revoked_at IS NULL THEN
        UPDATE p029_oauth_witness.approval_pending
           SET write_count=write_count+1,write_id=NEW.id,
               write_at=NEW.granted_at,write_scopes=NEW.scopes
         WHERE tx=pg_current_xact_id() AND subject=NEW.user_id AND client_id=NEW.client_id
           AND approved_at IS NOT NULL;
    END IF;
    RETURN NEW;
END $tag$;
CREATE FUNCTION p029_oauth_witness.finish_approval()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $tag$
BEGIN
    -- Never infer origin from a later consent lookup. Ambiguous transactions
    -- produce no witness; unrelated native issuer behavior remains unchanged.
    IF (SELECT count(*) FROM p029_oauth_witness.approval_pending
         WHERE tx=NEW.tx AND subject=NEW.subject AND client_id=NEW.client_id)=1 THEN
        INSERT INTO p029_oauth_witness.approval_origin
          (auth_row,authorization_id,subject,client_id,scope,resource,approved_at,consent_id,consent_granted_at)
        SELECT a.id,a.authorization_id,p.subject,p.client_id,a.scope,a.resource,a.approved_at,
           CASE WHEN p.reuse_seen THEN p.reuse_id ELSE p.write_id END,
           CASE WHEN p.reuse_seen THEN p.reuse_at ELSE p.write_at END
          FROM p029_oauth_witness.approval_pending p
          JOIN auth.oauth_authorizations a ON a.id=p.auth_row AND a.user_id=p.subject
             AND a.client_id=p.client_id AND a.approved_at=p.approved_at
          WHERE p.tx=NEW.tx AND p.subject=NEW.subject AND p.client_id=NEW.client_id
            AND a.status::text='approved' AND a.authorization_code IS NOT NULL
            AND a.resource='https://api.lenarsalimov.ru/luch/core/mcp'
            AND a.code_challenge_method::text='s256'
            AND ((p.reuse_seen AND p.write_count=0 AND p.reuse_id IS NOT NULL AND p.reuse_at IS NOT NULL)
              OR (NOT p.reuse_seen AND p.write_count=1 AND p.write_id IS NOT NULL AND p.write_at IS NOT NULL))
            AND string_to_array(a.scope,' ') <@ string_to_array(
              CASE WHEN p.reuse_seen THEN p.reuse_scopes ELSE p.write_scopes END,' ');
    END IF;
    DELETE FROM p029_oauth_witness.approval_pending
      WHERE tx=NEW.tx AND subject=NEW.subject AND client_id=NEW.client_id;
    RETURN NULL;
END $tag$;
CREATE CONSTRAINT TRIGGER p029_finish_approval AFTER INSERT ON p029_oauth_witness.approval_pending
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.finish_approval();
CREATE TRIGGER p029_capture_approval AFTER UPDATE ON auth.oauth_authorizations
 FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.capture_approval();
CREATE TRIGGER p029_capture_consent_write AFTER INSERT OR UPDATE ON auth.oauth_consents
 FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.capture_consent_write();

REVOKE ALL ON ALL TABLES IN SCHEMA p029_oauth_witness FROM PUBLIC;

CREATE FUNCTION p029_oauth_witness.capture_session()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
    IF NEW.oauth_client_id IS NOT NULL AND NEW.user_id IS NOT NULL AND NEW.scopes IS NOT NULL
       AND EXISTS (SELECT 1 FROM p029_oauth_witness.approval_origin a
                   WHERE a.subject=NEW.user_id AND a.client_id=NEW.oauth_client_id AND a.scope=NEW.scopes) THEN
        INSERT INTO p029_oauth_witness.event(tx,kind,row_id,subject,client_id,scope)
        VALUES(pg_current_xact_id(),'session',NEW.id,NEW.user_id,NEW.oauth_client_id,NEW.scopes);
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION p029_oauth_witness.capture_authorization()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
    IF OLD.status::text='approved' AND OLD.authorization_code IS NOT NULL
       AND OLD.user_id IS NOT NULL AND OLD.client_id IS NOT NULL
       AND OLD.approved_at IS NOT NULL AND OLD.scope IS NOT NULL
       AND OLD.authorization_id IS NOT NULL THEN
        INSERT INTO p029_oauth_witness.event(tx,kind,row_id,subject,client_id,scope,
                                             authorization_id,approved_at,resource,consent_id,consent_granted_at)
        SELECT pg_current_xact_id(),'authorization',OLD.id,OLD.user_id,OLD.client_id,OLD.scope,
               OLD.authorization_id,OLD.approved_at,OLD.resource,a.consent_id,a.consent_granted_at
        FROM p029_oauth_witness.approval_origin a
        WHERE a.auth_row=OLD.id AND a.authorization_id=OLD.authorization_id
          AND a.subject=OLD.user_id AND a.client_id=OLD.client_id AND a.scope=OLD.scope
          AND a.approved_at=OLD.approved_at AND a.resource=OLD.resource;
    END IF;
    RETURN OLD;
END $$;

-- Deferred until commit: both events must exist in the SAME transaction.
-- Cleanup, refresh, old sessions, rollback and ambiguous exchanges do not bind.
CREATE FUNCTION p029_oauth_witness.finish_exchange()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n_session bigint; n_authorization bigint;
BEGIN
    SELECT count(*) FILTER(WHERE kind='session'),count(*) FILTER(WHERE kind='authorization')
      INTO n_session,n_authorization
      FROM p029_oauth_witness.event
      WHERE tx=NEW.tx AND subject=NEW.subject AND client_id=NEW.client_id;
    IF n_session=1 AND n_authorization=1 THEN
        INSERT INTO p029_oauth_witness.session_origin(session_id,authorization_id,subject,client_id,scope,approved_at,resource,consent_id,consent_granted_at)
        SELECT s.row_id,a.authorization_id,s.subject,s.client_id,a.scope,a.approved_at,a.resource,a.consent_id,a.consent_granted_at
        FROM p029_oauth_witness.event s
        JOIN p029_oauth_witness.event a
          ON a.tx=s.tx AND a.subject=s.subject AND a.client_id=s.client_id AND a.scope=s.scope
        JOIN auth.sessions live ON live.id=s.row_id AND live.user_id=s.subject
          AND live.oauth_client_id=s.client_id AND live.scopes=s.scope
        WHERE s.tx=NEW.tx AND s.subject=NEW.subject AND s.client_id=NEW.client_id
          AND s.kind='session' AND a.kind='authorization'
        ON CONFLICT DO NOTHING;
    END IF;
    DELETE FROM p029_oauth_witness.event
     WHERE tx=NEW.tx AND subject=NEW.subject AND client_id=NEW.client_id;
    RETURN NULL;
END $$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA p029_oauth_witness FROM PUBLIC;
CREATE CONSTRAINT TRIGGER p029_finish_exchange AFTER INSERT ON p029_oauth_witness.event
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.finish_exchange();
CREATE TRIGGER p029_capture_session AFTER INSERT ON auth.sessions
 FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.capture_session();
CREATE TRIGGER p029_capture_authorization BEFORE DELETE ON auth.oauth_authorizations
 FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.capture_authorization();
COMMIT;
-- Rollback: owner removes all four auth triggers, then drops private schema.
-- No issuer rows rewritten; no backfill by timestamps. Authority MUST compare
-- authorization_id to original consent-time Authority grant and use active_exchange_session +
-- current generation at admission and dispatch. A witness alone is not consent.

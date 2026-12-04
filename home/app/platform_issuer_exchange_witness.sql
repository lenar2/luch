-- R15.6 native issuer exchange witness, candidate only.
-- Verify deployed issuer inserts OAuth session and deletes approved authorization
-- in the SAME top-level transaction before installation. No access is granted.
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
    resource text
);
REVOKE ALL ON ALL TABLES IN SCHEMA p029_oauth_witness FROM PUBLIC;

CREATE FUNCTION p029_oauth_witness.capture_session()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
    IF NEW.oauth_client_id IS NOT NULL AND NEW.user_id IS NOT NULL AND NEW.scopes IS NOT NULL THEN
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
                                             authorization_id,approved_at,resource)
        VALUES(pg_current_xact_id(),'authorization',OLD.id,OLD.user_id,OLD.client_id,OLD.scope,
               OLD.authorization_id,OLD.approved_at,OLD.resource);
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
        INSERT INTO p029_oauth_witness.session_origin(session_id,authorization_id,subject,client_id,scope,approved_at,resource)
        SELECT s.row_id,a.authorization_id,s.subject,s.client_id,a.scope,a.approved_at,a.resource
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
CREATE TRIGGER p029_capture_authorization AFTER DELETE ON auth.oauth_authorizations
 FOR EACH ROW EXECUTE FUNCTION p029_oauth_witness.capture_authorization();
COMMIT;
-- Rollback: owner removes the two auth triggers, then drops private schema.
-- No issuer rows rewritten; no backfill by timestamps. Authority MUST compare
-- authorization_id to original consent-time grant and use active_session +
-- current generation at admission and dispatch. A witness alone is not consent.

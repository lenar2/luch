-- Disposable database ONLY. Run with psql -v ON_ERROR_STOP=1 -f this file.
-- The auth schema must not exist; this is not a production migration.
CREATE SCHEMA auth;
CREATE TABLE auth.oauth_authorizations (
 id uuid PRIMARY KEY, authorization_id text UNIQUE NOT NULL, user_id uuid, client_id uuid NOT NULL,
 scope text NOT NULL, resource text, code_challenge_method text, status text NOT NULL,
 authorization_code text, approved_at timestamptz);
CREATE TABLE auth.oauth_consents (
 id uuid PRIMARY KEY, user_id uuid NOT NULL, client_id uuid NOT NULL,
 scopes text NOT NULL, granted_at timestamptz NOT NULL, revoked_at timestamptz,
 UNIQUE(user_id,client_id));
CREATE TABLE auth.sessions (
 id uuid PRIMARY KEY, user_id uuid NOT NULL, oauth_client_id uuid, scopes text, not_after timestamptz);
CREATE TABLE auth.oauth_clients (id uuid PRIMARY KEY, deleted_at timestamptz);
INSERT INTO auth.oauth_clients VALUES ('20000000-0000-0000-0000-000000000001',NULL);
\ir ../app/platform_issuer_exchange_witness.sql
-- Explicit native order: associate user first, then approve + upsert in one tx.
INSERT INTO auth.oauth_authorizations VALUES
 ('10000000-0000-0000-0000-000000000001','explicit',NULL,'20000000-0000-0000-0000-000000000001',
 'openid email','https://api.lenarsalimov.ru/luch/core/mcp','s256','pending',NULL,NULL);
UPDATE auth.oauth_authorizations SET user_id='30000000-0000-0000-0000-000000000001' WHERE authorization_id='explicit';
BEGIN;
UPDATE auth.oauth_authorizations SET status='approved',authorization_code='fixture-code-1',approved_at='2026-12-05 00:01Z' WHERE authorization_id='explicit';
INSERT INTO auth.oauth_consents VALUES ('40000000-0000-0000-0000-000000000001','30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','openid email','2026-12-05 00:02Z',NULL);
COMMIT;
DO $$BEGIN
 IF NOT EXISTS(SELECT 1 FROM p029_oauth_witness.approval_origin WHERE authorization_id='explicit' AND consent_granted_at='2026-12-05 00:02Z') THEN RAISE EXCEPTION 'explicit approval missing'; END IF;
END$$;
-- Native reuse: SetUser then approve in one transaction, no consent rewrite.
INSERT INTO auth.oauth_authorizations VALUES
 ('10000000-0000-0000-0000-000000000002','reuse',NULL,'20000000-0000-0000-0000-000000000001',
 'openid','https://api.lenarsalimov.ru/luch/core/mcp','s256','pending',NULL,NULL);
BEGIN;
UPDATE auth.oauth_authorizations SET user_id='30000000-0000-0000-0000-000000000001' WHERE authorization_id='reuse';
UPDATE auth.oauth_authorizations SET status='approved',authorization_code='fixture-code-2',approved_at='2026-12-05 00:03Z' WHERE authorization_id='reuse';
COMMIT;
DO $$BEGIN
 IF NOT EXISTS(SELECT 1 FROM p029_oauth_witness.approval_origin WHERE authorization_id='reuse' AND consent_granted_at='2026-12-05 00:02Z') THEN RAISE EXCEPTION 'reuse approval missing'; END IF;
END$$;
-- A later regrant must NOT rewrite the original authorization provenance.
UPDATE auth.oauth_consents SET revoked_at='2026-12-05 00:04Z';
UPDATE auth.oauth_consents SET granted_at='2026-12-05 00:05Z',revoked_at=NULL;
BEGIN;
INSERT INTO auth.sessions VALUES ('50000000-0000-0000-0000-000000000001','30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','openid email');
DELETE FROM auth.oauth_authorizations WHERE authorization_id='explicit';
COMMIT;
DO $$BEGIN
 IF NOT EXISTS(SELECT 1 FROM p029_oauth_witness.session_origin WHERE authorization_id='explicit' AND consent_granted_at='2026-12-05 00:02Z') THEN RAISE EXCEPTION 'original approval not carried'; END IF;
 IF EXISTS(SELECT 1 FROM p029_oauth_witness.session_origin o JOIN auth.oauth_consents c ON c.id=o.consent_id AND c.granted_at=o.consent_granted_at WHERE o.authorization_id='explicit' AND c.revoked_at IS NULL) THEN RAISE EXCEPTION 'stale approval rebound'; END IF;
 IF EXISTS(SELECT 1 FROM p029_oauth_witness.approval_origin WHERE authorization_id='explicit') THEN RAISE EXCEPTION 'deleted authorization retained'; END IF;
END$$;
-- Fresh explicit approval after regrant yields new native version.
INSERT INTO auth.oauth_authorizations VALUES
 ('10000000-0000-0000-0000-000000000003','fresh','30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001',
 'openid email','https://api.lenarsalimov.ru/luch/core/mcp','s256','pending',NULL,NULL);
BEGIN;
UPDATE auth.oauth_authorizations SET status='approved',authorization_code='fixture-code-3',approved_at='2026-12-05 00:06Z' WHERE authorization_id='fresh';
UPDATE auth.oauth_consents SET granted_at='2026-12-05 00:07Z';
COMMIT;
BEGIN;
INSERT INTO auth.sessions VALUES ('50000000-0000-0000-0000-000000000003','30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','openid email');
DELETE FROM auth.oauth_authorizations WHERE authorization_id='fresh';
COMMIT;
DO $$BEGIN
 IF NOT EXISTS(SELECT 1 FROM p029_oauth_witness.session_origin o JOIN auth.oauth_consents c ON c.id=o.consent_id AND c.granted_at=o.consent_granted_at WHERE o.authorization_id='fresh' AND c.revoked_at IS NULL) THEN RAISE EXCEPTION 'fresh binding missing'; END IF;
 IF EXISTS(SELECT 1 FROM p029_oauth_witness.event) OR EXISTS(SELECT 1 FROM p029_oauth_witness.approval_pending) THEN RAISE EXCEPTION 'transaction staging leak'; END IF;
END$$;
\echo NATIVE_APPROVAL_EXCHANGE_FIXTURE_PASS

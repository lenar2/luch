"""Private pilot distribution within Home. Installation is not Core consent."""
import hashlib
import json
import os
import re
import secrets
import time

import studio_private_result

ROUTES = tuple("/api/studio/private/" + x for x in ("recipient-code", "invite", "preview", "install", "handoff", "remove"))
TTL = 3600


def enabled():
    return os.environ.get("LUCH_STUDIO_PRIVATE_PILOT") == "1"


def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_recipient_codes (
      digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      expires INTEGER NOT NULL, consumed INTEGER)""")
    c.execute("""CREATE TABLE IF NOT EXISTS studio_private_invites (
      digest TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES studio_apps(id) ON DELETE CASCADE,
      recipient_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      draft_revision TEXT NOT NULL, client_id TEXT NOT NULL, expires INTEGER NOT NULL, consumed INTEGER)""")
    c.execute("""CREATE TABLE IF NOT EXISTS studio_private_installs (
      id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES studio_apps(id) ON DELETE CASCADE,
      recipient_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      draft_revision TEXT NOT NULL, client_id TEXT NOT NULL, name TEXT NOT NULL,
      requested_scope TEXT NOT NULL, installed INTEGER NOT NULL, removed INTEGER,
      invite_digest TEXT NOT NULL UNIQUE)""")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS studio_private_active ON studio_private_installs(app_id,recipient_id) WHERE removed IS NULL")
    c.execute("CREATE INDEX IF NOT EXISTS studio_private_recipient ON studio_private_installs(recipient_id,installed)")
    c.execute("""CREATE TABLE IF NOT EXISTS studio_private_replacements (
      invite_digest TEXT PRIMARY KEY REFERENCES studio_private_invites(digest) ON DELETE CASCADE,
      prior_id TEXT NOT NULL REFERENCES studio_private_installs(id) ON DELETE CASCADE)""")
    c.execute("""CREATE TABLE IF NOT EXISTS studio_private_install_identity (
      install_id TEXT PRIMARY KEY REFERENCES studio_private_installs(id) ON DELETE CASCADE,
      public_config_sha256 TEXT NOT NULL)""")
    studio_private_result.initialize(c)


def _token():
    return secrets.token_urlsafe(32)


def _valid(value, length):
    return type(value) is str and bool(re.fullmatch(r"[a-zA-Z0-9_-]{"+str(length)+"}", value))


def _digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _err(code, error):
    return code, {"ok":False, "error":error}


def _item(row):
    return {k:row[k] for k in ("id","app_id","name","requested_scope","installed","removed","draft_revision")} | {
                "execution_status":"not_connected","core_grant_created":False}


def list_installs(c, uid):
    rows = c.execute("""SELECT i.*, EXISTS(SELECT 1 FROM studio_private_replacements r
          JOIN studio_private_installs next ON next.invite_digest=r.invite_digest
          WHERE r.prior_id=i.id AND next.recipient_id=i.recipient_id) AS superseded
          FROM studio_private_installs i WHERE recipient_id=?
          ORDER BY (removed IS NULL) DESC, installed DESC,id LIMIT 50""", (uid,))
    items = []
    for row in rows:
        item = {**_item(row),"last_test_result":studio_private_result.latest(c,uid,row["id"])
                if row["removed"] is None or row["superseded"] else None}
        # Do not expose a link until the shared issuer consent asset is actually deployed.
        # The prior client snapshot remains the revoke target even after removal or a draft edit.
        if (os.environ.get("LUCH_STUDIO_ISSUER_PERMISSIONS") == "1"
                and type(row["client_id"]) is str
                and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",row["client_id"])):
            item["issuer_permission_url"] = (
                "https://api.lenarsalimov.ru/browser-bridge-v1/oauth/consent?manage_client="+row["client_id"])
        items.append(item)
    return {"ok":True,"installs":items}


def _active(c, appid, uid):
    return c.execute("""SELECT * FROM studio_private_installs
        WHERE app_id=? AND recipient_id=? AND removed IS NULL""", (appid,uid)).fetchone()


def post(c, uid, path, data, *, draft_revision, oauth_view, oauth_export, sdk_config, now=None):
    now = int(time.time()) if now is None else now
    op = path.rsplit("/", 1)[-1]
    expected = {"recipient-code":set(), "invite":{"id","draft_revision","recipient_code"},
                "preview":{"invite"}, "install":{"invite","confirmed"}, "handoff":{"id"}, "remove":{"id"}}
    if op not in expected or (set(data) != expected[op]
            and not (op=="install" and set(data)==expected[op]|{"replace_install_id"})):
        return _err(400,"invalid_fields")
    if "replace_install_id" in data and not _valid(data["replace_install_id"],32):
        return _err(400,"invalid_fields")
    with c:
        c.execute("BEGIN IMMEDIATE")
        if op == "recipient-code":
            # One current share code per signed-in recipient.
            c.execute("DELETE FROM studio_recipient_codes WHERE user_id=? OR expires<=?", (uid,now))
            c.execute("DELETE FROM studio_private_invites WHERE expires<=? AND consumed IS NULL", (now,))
            raw = _token()
            c.execute("INSERT INTO studio_recipient_codes VALUES (?,?,?,NULL)", (_digest(raw),uid,now+TTL))
            return 201, {"ok":True,"recipient_code":raw,"expires":now+TTL}
        if op == "invite":
            appid, revision, code = data["id"], data["draft_revision"], data["recipient_code"]
            if not _valid(appid,32) or not _valid(revision,64) or not _valid(code,43):
                return _err(400,"invalid_invite_request")
            app = c.execute("SELECT * FROM studio_apps WHERE id=? AND user_id=?", (appid,uid)).fetchone()
            if app is None:
                return _err(404,"not_found")
            if draft_revision(app) != revision:
                return _err(409,"draft_changed")
            registration = oauth_view(c,uid,appid)
            if not registration or registration["status"]!="registered" or not registration["configuration_current"] or not registration["client_id"]:
                return _err(409,"oauth_registration_required")
            digest = _digest(code)
            audience = c.execute("""SELECT user_id FROM studio_recipient_codes WHERE digest=? AND
                        expires>? AND consumed IS NULL AND user_id<>?""", (digest,now,uid)).fetchone()
            if audience is None:
                return _err(404,"recipient_code_unavailable")
            prior = _active(c,appid,audience["user_id"])
            if prior is not None:
                if prior["draft_revision"]==revision:
                    return _err(409,"already_installed")
                if prior["client_id"]!=registration["client_id"] or prior["requested_scope"]!=app["requested_scope"]:
                    return _err(409,"replacement_permission_changed")
            c.execute("UPDATE studio_recipient_codes SET consumed=? WHERE digest=?", (now,digest))
            raw = _token()
            c.execute("INSERT INTO studio_private_invites VALUES (?,?,?,?,?,?,NULL)",
                      (_digest(raw),appid,audience["user_id"],revision,registration["client_id"],now+TTL))
            if prior is not None:
                c.execute("INSERT INTO studio_private_replacements VALUES (?,?)",(_digest(raw),prior["id"]))
            return 201,{"ok":True,"invite":raw,"expires":now+TTL,"core_grant_created":False}
        if op == "handoff":
            return _handoff(c,uid,data["id"],draft_revision,oauth_export,sdk_config)
        if op == "remove":
            if not _valid(data["id"],32):
                return _err(400,"invalid_install")
            row = c.execute("SELECT * FROM studio_private_installs WHERE id=? AND recipient_id=?", (data["id"],uid)).fetchone()
            if row is None:
                return _err(404,"not_found")
            c.execute("UPDATE studio_private_installs SET removed=COALESCE(removed,?) WHERE id=?", (now,row["id"]))
            return 200,{"ok":True,"removed":True,"core_grant_revoked":False}
        raw = data["invite"]
        if not _valid(raw,43) or (op=="install" and data["confirmed"] is not True):
            return _err(400,"explicit_install_required" if op=="install" else "invalid_invite")
        digest = _digest(raw)
        invite = c.execute("SELECT * FROM studio_private_invites WHERE digest=? AND recipient_id=?", (digest,uid)).fetchone()
        if invite is None:
            return _err(404,"invite_unavailable")
        predecessor = c.execute("SELECT prior_id FROM studio_private_replacements WHERE invite_digest=?", (digest,)).fetchone()
        expected_prior = predecessor["prior_id"] if predecessor else None
        if op=="install" and data.get("replace_install_id")!=expected_prior:
            return _err(409,"replacement_confirmation_required")
        if invite["consumed"] is not None:
            prior = c.execute("SELECT * FROM studio_private_installs WHERE invite_digest=? AND recipient_id=?", (digest,uid)).fetchone()
            if prior is not None and prior["removed"] is None:
                if op=="install":
                    return 200,{"ok":True,"install":_item(prior),"replayed":True}
                if op=="preview" and invite["expires"]>now:
                    # Reconcile a lost response for this exact signed-in recipient.
                    # Never create or reactivate an install from this readback.
                    return 200,{"ok":True,"installation_confirmed":True,
                                "version_switched":expected_prior is not None,
                                "core_grant_created":False}
            return _err(404,"invite_unavailable")
        if invite["expires"]<=now:
            return _err(404,"invite_unavailable")
        app = c.execute("SELECT * FROM studio_apps WHERE id=?", (invite["app_id"],)).fetchone()
        registration = oauth_view(c,app["user_id"],app["id"]) if app else None
        if not (app and draft_revision(app)==invite["draft_revision"] and registration
                and registration["status"]=="registered" and registration["configuration_current"]
                and registration["client_id"]==invite["client_id"]):
            return _err(409,"invite_configuration_changed")
        prior = _active(c,app["id"],uid)
        if (prior["id"] if prior else None)!=expected_prior:
            return _err(409,"install_changed")
        if prior is not None and (prior["client_id"]!=invite["client_id"] or prior["requested_scope"]!=app["requested_scope"]):
            return _err(409,"replacement_permission_changed")
        if op=="preview":
            owner = c.execute("SELECT username FROM users WHERE id=?", (app["user_id"],)).fetchone()
            return 200, {"ok":True,"app":{"name":app["name"],"description":app["description"],
                        "requested_scope":app["requested_scope"],"developer":owner["username"]},
                        "expires":invite["expires"],"core_grant_created":False,
                        "configuration_revision":invite["draft_revision"],"replace_install_id":expected_prior}
        # Pin the official public SDK and client metadata in the same transaction
        # as installation. No OAuth secrets, grants or user-supplied export objects.
        owner_id = app["user_id"]
        oauth = oauth_export(c, owner_id, app["id"])
        config = sdk_config(c, owner_id, app["id"])
        if not _matching_config(oauth, config, app["id"], invite["client_id"], app["requested_scope"]):
            return _err(409,"invite_configuration_changed")
        if prior is not None:
            c.execute("UPDATE studio_private_installs SET removed=? WHERE id=?", (now,prior["id"]))
        ident = secrets.token_hex(16)
        c.execute("INSERT INTO studio_private_installs VALUES (?,?,?,?,?,?,?,?,NULL,?)",
                  (ident,app["id"],uid,invite["draft_revision"],invite["client_id"],
                   app["name"],app["requested_scope"],now,digest))
        c.execute("INSERT INTO studio_private_install_identity VALUES (?,?)",
                  (ident, _config_digest(oauth, config)))
        c.execute("UPDATE studio_private_invites SET consumed=? WHERE digest=?", (now,digest))
        row = c.execute("SELECT * FROM studio_private_installs WHERE id=?", (ident,)).fetchone()
        return 201,{"ok":True,"install":_item(row),"replayed":False,"replaced_install_id":expected_prior}

def _matching_config(oauth, config, app_id, client_id, scope):
    return bool(oauth and config and oauth["client_id"] == client_id
                and oauth["app_id"] == config["app_id"] == app_id
                and oauth["redirect_uri"] == config["redirect_uri"]
                and config["requested_scope"] == scope)


def _config_digest(oauth, config):
    canonical = json.dumps([oauth, config], sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _handoff(c, uid, ident, draft_revision, oauth_export, sdk_config):
    """Export public OAuth parameters for this existing install; never a token/grant."""
    if not _valid(ident,32):
        return _err(404,"install_unavailable")
    row = c.execute("""SELECT i.*,a.user_id AS developer_id FROM studio_private_installs i
      JOIN studio_apps a ON a.id=i.app_id WHERE i.id=? AND i.recipient_id=? AND i.removed IS NULL""",
      (ident,uid)).fetchone()
    if row is None:
        return _err(404,"install_unavailable")
    app = c.execute("SELECT * FROM studio_apps WHERE id=?", (row["app_id"],)).fetchone()
    if app is None:
        return _err(409,"installed_configuration_changed")
    oauth = oauth_export(c,row["developer_id"],row["app_id"])
    config = sdk_config(c,row["developer_id"],row["app_id"])
    if not _matching_config(oauth, config, row["app_id"], row["client_id"], row["requested_scope"]):
        return _err(409,"installed_configuration_changed")
    pin = c.execute("SELECT public_config_sha256 FROM studio_private_install_identity WHERE install_id=?",
                    (ident,)).fetchone()
    if pin is None:
        # Legacy rows lack attestation: never infer a pin from somebody's later draft.
        compatible = draft_revision(app) == row["draft_revision"]
    else:
        compatible = pin["public_config_sha256"] == _config_digest(oauth, config)
    if not compatible:
        return _err(409,"installed_configuration_changed")
    return 200,{"ok":True,"schema":"luch.studio.install-handoff.v1","install_id":row["id"],
                "configuration_revision":row["draft_revision"],"sdk_config":config,"oauth_config":oauth,
                "core_grant_created":False}

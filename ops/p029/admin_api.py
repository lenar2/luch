"""LUCH Admin API domain service, independent of transport.

The host must supply its verified principal, authorization callback, canonical
account lookup, plan catalog and read-only usage adapter. No default administrator,
no provider credentials, and no payment or external execution capability.
"""
from __future__ import annotations
import json
import re
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager

ACCOUNT = re.compile(r"[A-Za-z0-9_-]{1,128}")
ROUTE = re.compile(r"/v1/admin/accounts/([A-Za-z0-9_-]{1,128})/(entitlements|credit-grants|usage)")
MAX_SQLITE_INT = (1 << 63) - 1

class APIError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code

def integer(value, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_SQLITE_INT:
        raise APIError(400, "invalid_integer")
    return value

def valid_id(value):
    return isinstance(value, str) and ACCOUNT.fullmatch(value) is not None

class EntitlementStore:
    def __init__(self, path, plans, default_plan, usage):
        self.path = Path(path)
        self.plans = dict(plans)
        if default_plan not in self.plans:
            raise ValueError("unknown default plan")
        for cap in self.plans.values():
            if cap is not None:
                integer(cap)
        self.default_plan = default_plan
        self.usage = usage
        with self.connect() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS entitlement_plan(
                account_id TEXT PRIMARY KEY, plan TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS credit_grants(
                account_id TEXT NOT NULL, operation_id TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount>0),
                PRIMARY KEY(account_id,operation_id));
              CREATE TABLE IF NOT EXISTS admin_receipts(
                account_id TEXT NOT NULL, operation_id TEXT NOT NULL,
                actor_id TEXT NOT NULL, request TEXT NOT NULL,
                receipt TEXT NOT NULL, created INTEGER NOT NULL,
                PRIMARY KEY(account_id,operation_id));
            """)
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=8)
        try:
            with db:
                yield db
        finally:
            db.close()

    def snapshot(self, db, account):
        row = db.execute("SELECT plan FROM entitlement_plan WHERE account_id=?", (account,)).fetchone()
        plan = row[0] if row else self.default_plan
        if plan not in self.plans:
            raise APIError(503, "plan_catalog_unavailable")
        grants = sum(row[0] for row in db.execute(
            "SELECT amount FROM credit_grants WHERE account_id=?", (account,)))
        spent = integer(self.usage(account))
        base = self.plans[plan]
        total = None if base is None else base + grants
        if grants > MAX_SQLITE_INT or (total is not None and total > MAX_SQLITE_INT):
            raise APIError(409, "allowance_overflow")
        return {"account_id":account, "plan":plan, "granted_micro_usd":grants,
                "allowance_micro_usd":total, "spent_micro_usd":spent,
                "remaining_micro_usd":None if total is None else max(0,total-spent)}
    def read(self, account):
        with self.connect() as db:
            return self.snapshot(db,account)

    def change(self, account, actor, operation_id, action, body):
        if not valid_id(operation_id):
            raise APIError(400, "invalid_operation_id")
        if type(body) is not dict:
            raise APIError(400, "invalid_body")
        if action == "grant":
            if set(body) != {"amount_micro_usd"}:
                raise APIError(400, "invalid_body")
            amount = integer(body["amount_micro_usd"], 1)
        elif action == "set_plan":
            if set(body) != {"plan"} or not isinstance(body["plan"],str) or body["plan"] not in self.plans:
                raise APIError(400, "unknown_plan")
        else:
            raise APIError(405,"unknown_operation")
        request = json.dumps([action,body],sort_keys=True,separators=(",",":"))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT actor_id,request,receipt FROM admin_receipts WHERE account_id=? AND operation_id=?", (account,operation_id)).fetchone()
            if old:
                if old[0] != actor or old[1] != request:
                    raise APIError(409,"idempotency_conflict")
                return json.loads(old[2])
            before = self.snapshot(db,account)
            if action == "grant":
                if before["granted_micro_usd"] + amount > MAX_SQLITE_INT:
                    raise APIError(409,"allowance_overflow")
                db.execute("INSERT INTO credit_grants VALUES(?,?,?)",(account,operation_id,amount))
            else:
                db.execute("INSERT INTO entitlement_plan VALUES(?,?) ON CONFLICT(account_id) DO UPDATE SET plan=excluded.plan",(account,body["plan"]))
            after = self.snapshot(db,account)
            now = int(time.time())
            receipt = {"operation_id":operation_id,"action":action,"created":now,
                       "before":before,"after":after}
            db.execute("INSERT INTO admin_receipts VALUES(?,?,?,?,?,?)",
                       (account,operation_id,actor,request,json.dumps(receipt),now))
        return receipt

class AdminAPI:
    def __init__(self, store, authorize, account_exists):
        self.store = store
        self.authorize = authorize
        self.account_exists = account_exists

    def dispatch(self, method, path, principal, body=None, operation_id=None):
        """Principal must be derived by the existing authenticated server, never request JSON."""
        try:
            if not principal:
                raise APIError(401,"authentication_required")
            match = ROUTE.fullmatch(path)
            if not match:
                raise APIError(404,"not_found")
            account, resource = match.groups()
            actions = {("GET","entitlements"):"read",("GET","usage"):"read_usage",
                       ("POST","credit-grants"):"grant",("PATCH","entitlements"):"set_plan"}
            action = actions.get((method,resource))
            if action is None:
                raise APIError(405,"method_not_allowed")
            actor = self.authorize(principal,account,action)
            if not valid_id(actor):
                raise APIError(403,"not_authorized")
            if not self.account_exists(account):
                raise APIError(404,"account_not_found")
            if action in ("read","read_usage"):
                state = self.store.read(account)
                if action == "read_usage":
                    state = {"account_id":account,"spent_micro_usd":state["spent_micro_usd"]}
                return 200,{"ok":True,"state":state}
            receipt = self.store.change(account,actor,operation_id,action,body)
            return 200,{"ok":True,"receipt":receipt}
        except APIError as exc:
            return exc.status,{"ok":False,"error":exc.code}
        except (sqlite3.Error,OSError):
            return 503,{"ok":False,"error":"store_unavailable"}

"""LUCH merchant administration, independent of transport.

Host supplies an authenticated principal, operation-specific admin ACL, canonical
account registry and an adapter to LUCH's own authenticated merchant account.
Provider execute must atomically match the supplied order revision and honor
idempotency keys; status is read-only. No provider credentials or production ACL
are installed by this module. The local access state requires host admission
integration before it can suspend real user access.
"""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time

ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
MAX_INT = (1 << 63) - 1
OPEN = {"submitted", "unknown", "provider_action_required"}
ACTIONS = {"refund", "cancel", "capture"}

class AdminError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code

def ident(v):
    return isinstance(v, str) and ID.fullmatch(v) is not None

def number(v, minimum=0):
    if type(v) is not int or not minimum <= v <= MAX_INT:
        raise AdminError(400, "invalid_amount")
    return v

def canon(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

class MerchantAdmin:
    def __init__(self, path, *, authorize, account_exists, provider, merchant_id):
        if not ident(merchant_id):
            raise ValueError("merchant_id required")
        self.path = Path(path)
        self.authorize = authorize
        self.account_exists = account_exists
        self.provider = provider
        self.merchant_id = merchant_id
        with self.db() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS customer_access(
                  account TEXT PRIMARY KEY, suspended INTEGER NOT NULL CHECK(suspended IN (0,1)),
                  revision INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS customer_access_receipts(
                  account TEXT NOT NULL, operation_id TEXT NOT NULL, actor TEXT NOT NULL,
                  request TEXT NOT NULL, receipt TEXT NOT NULL,
                  PRIMARY KEY(account,operation_id));
                CREATE TABLE IF NOT EXISTS merchant_admin_operations(
                  account TEXT NOT NULL, operation_id TEXT NOT NULL, actor TEXT NOT NULL,
                  order_id TEXT NOT NULL, action TEXT NOT NULL, request TEXT NOT NULL,
                  before_order TEXT NOT NULL, provider_key TEXT NOT NULL UNIQUE,
                  state TEXT NOT NULL, receipt TEXT NOT NULL, created INTEGER NOT NULL,
                  PRIMARY KEY(account,operation_id));
                CREATE UNIQUE INDEX IF NOT EXISTS merchant_admin_pending_order
                  ON merchant_admin_operations(order_id)
                  WHERE state IN ('submitted','unknown','provider_action_required');
            """)
    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=8)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def actor(self, principal, account, action):
        if principal is None:
            raise AdminError(401, "authentication_required")
        if not ident(account):
            raise AdminError(400, "invalid_account")
        actor = self.authorize(principal, account, action)
        if not ident(actor):
            raise AdminError(403, "not_authorized")
        if self.account_exists(account) is not True:
            raise AdminError(404, "account_not_found")
        return actor

    def access_state(self, account):
        """For a host that has already verified the canonical account identity."""
        if not ident(account):
            raise AdminError(400, "invalid_account")
        with self.db() as c:
            return self._access(c, account)

    def require_active(self, account):
        """Host admission hook for an already authenticated canonical account."""
        if self.account_exists(account) is not True:
            raise AdminError(404, "account_not_found")
        state = self.access_state(account)
        if state["suspended"]:
            raise AdminError(403, "account_suspended")
        return state

    @staticmethod
    def _access(c, account):
        row = c.execute("SELECT suspended,revision FROM customer_access WHERE account=?", (account,)).fetchone()
        return {"account_id":account, "suspended":bool(row[0]) if row else False, "revision":row[1] if row else 0}

    def change_access(self, principal, account, suspended, operation_id):
        actor = self.actor(principal, account, "access_write")
        if type(suspended) is not bool or not ident(operation_id):
            raise AdminError(400, "invalid_request")
        request = canon({"suspended":suspended})
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute("SELECT actor,request,receipt FROM customer_access_receipts WHERE account=? AND operation_id=?",(account,operation_id)).fetchone()
            if old:
                if old["actor"] != actor or old["request"] != request:
                    raise AdminError(409,"idempotency_conflict")
                return json.loads(old["receipt"])
            before = self._access(c,account)
            revision = before["revision"] + int(before["suspended"] != suspended)
            c.execute("INSERT INTO customer_access VALUES(?,?,?) ON CONFLICT(account) DO UPDATE SET suspended=excluded.suspended,revision=excluded.revision",(account,int(suspended),revision))
            receipt = {"operation_id":operation_id,"actor_id":actor,"before":before,"after":self._access(c,account),"created":int(time.time()),"effect":"local_access_state_saved"}
            c.execute("INSERT INTO customer_access_receipts VALUES(?,?,?,?,?)",(account,operation_id,actor,request,canon(receipt)))
            return receipt

    def checked_order(self, row, account, order_id=None):
        # Only sanitized, merchant-owned order records returned by the trusted adapter.
        fields = {"merchant_id","account_id","order_id","revision","currency","total_minor","paid_minor","refunded_minor","authorized_minor","state","payment_id","items"}
        if type(row) is not dict or set(row) != fields or row["merchant_id"] != self.merchant_id or row["account_id"] != account or not ident(row["order_id"]) or (order_id is not None and row["order_id"] != order_id):
            raise AdminError(502,"provider_order_scope_mismatch")
        items = row["items"]
        if not isinstance(items,list) or not 1 <= len(items) <= 100:
            raise AdminError(502,"provider_order_invalid")
        for item in items:
            if (type(item) is not dict or set(item) != {"product_id","title","quantity"} or not ident(item["product_id"]) or not isinstance(item["title"],str) or not 1 <= len(item["title"].strip()) <= 160 or type(item["quantity"]) is not int or not 1 <= item["quantity"] <= MAX_INT):
                raise AdminError(502,"provider_order_invalid")
        currency = row["currency"]
        if not isinstance(currency,str) or re.fullmatch(r"[A-Z]{3}",currency) is None:
            raise AdminError(502,"provider_order_invalid")
        try:
            total,paid,refunded,authorized,revision = [number(row[k]) for k in ("total_minor","paid_minor","refunded_minor","authorized_minor","revision")]
        except AdminError:
            raise AdminError(502,"provider_order_invalid") from None
        state = row["state"]
        if (state not in ("open","authorized","paid","cancelled") or not 0 <= refunded <= paid <= total or authorized > total or
            (row["payment_id"] is not None and not ident(row["payment_id"])) or
            (state == "authorized" and (paid != 0 or authorized <= 0 or not row["payment_id"])) or
            (state == "paid" and (paid <= 0 or not row["payment_id"] or authorized != 0)) or
            (state in ("open","cancelled") and (paid != 0 or authorized != 0))):
            raise AdminError(502,"provider_order_invalid")
        return dict(row)

    def order(self, account, order_id):
        if not ident(order_id):
            raise AdminError(400,"invalid_order")
        row = self.provider.get_order(account,order_id)
        if row is None:
            raise AdminError(404,"order_not_found")
        return self.checked_order(row,account,order_id)

    def orders(self, principal, account, *, cursor=None):
        self.actor(principal,account,"orders_read")
        if cursor is not None and not ident(cursor):
            raise AdminError(400,"invalid_cursor")
        result = self.provider.list_orders(account,cursor)
        if type(result) is not dict or set(result) != {"orders","next_cursor"} or not isinstance(result["orders"],list) or len(result["orders"]) > 100 or (result["next_cursor"] is not None and not ident(result["next_cursor"])):
            raise AdminError(502,"provider_list_invalid")
        rows = [self.checked_order(x,account) for x in result["orders"]]
        if len({x["order_id"] for x in rows}) != len(rows):
            raise AdminError(502,"provider_list_invalid")
        return {"orders":rows,"next_cursor":result["next_cursor"]}

    @staticmethod
    def operation(row):
        return {"operation_id":row["operation_id"],"account_id":row["account"],"order_id":row["order_id"],"action":row["action"],"actor_id":row["actor"],"state":row["state"],"receipt":json.loads(row["receipt"])}

    @staticmethod
    def key(merchant,account,operation_id):
        return "luch-admin-" + hashlib.sha256(canon([merchant,account,operation_id]).encode()).hexdigest()

    def mutate(self, principal, account, order_id, action, operation_id, *, amount_minor=None, currency_hint=None):
        if action not in ACTIONS or not ident(operation_id) or not ident(order_id):
            raise AdminError(400,"invalid_request")
        actor = self.actor(principal, account, action)
        if action == "refund":
            number(amount_minor,1)
        elif amount_minor is not None or currency_hint is not None:
            raise AdminError(400,"amount_not_applicable")
        if currency_hint not in (None,"RUB","USD","EUR","cent"):
            raise AdminError(400,"invalid_currency")
        request = canon({"order_id":order_id,"action":action,"amount_minor":amount_minor,"currency_hint":currency_hint})
        def previous(c):
            row = c.execute("SELECT * FROM merchant_admin_operations WHERE account=? AND operation_id=?",(account,operation_id)).fetchone()
            if row and (row["actor"] != actor or row["request"] != request):
                raise AdminError(409,"idempotency_conflict")
            return row
        with self.db() as c:
            old = previous(c)
            if old:
                return self.operation(old)
        before = self.order(account,order_id)
        # The provider must compare the exact order revision atomically at execution.
        # No client-provided payment method or authorization is accepted here.
        if self.actor(principal,account,action) != actor:
            raise AdminError(403,"not_authorized")
        key = self.key(self.merchant_id,account,operation_id)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old = previous(c)
            if old:
                return self.operation(old)
            if (currency_hint in ("RUB","USD","EUR") and before["currency"] != currency_hint) or (currency_hint == "cent" and before["currency"] not in ("USD","EUR")):
                raise AdminError(409,"currency_mismatch")
            if action == "refund" and (before["state"] != "paid" or amount_minor > before["paid_minor"]-before["refunded_minor"]):
                raise AdminError(409,"refund_not_available")
            if action == "cancel" and before["state"] not in ("open","authorized"):
                raise AdminError(409,"cancel_not_available")
            if action == "capture" and (before["state"] != "authorized" or before["authorized_minor"] != before["total_minor"]):
                raise AdminError(409,"provider_authorization_required")
            try:
                c.execute("INSERT INTO merchant_admin_operations VALUES(?,?,?,?,?,?,?,?,?,?,?)",(account,operation_id,actor,order_id,action,request,canon(before),key,"submitted","{}",int(time.time())))
            except sqlite3.IntegrityError:
                raise AdminError(409,"order_operation_pending") from None
        try:
            reply = self.provider.execute(account,order_id,action,amount_minor,before["revision"],key)
        except Exception:
            reply = None
        return self._record(account,operation_id,reply)

    def _verified_reply(self,row,reply):
        required = {"merchant_id","account_id","order_id","action","provider_key","state","receipt_id","amount_minor","currency","revision"}
        if type(reply) is not dict or set(reply) != required:
            return "unknown",{}
        before = json.loads(row["before_order"])
        request = json.loads(row["request"])
        action = row["action"]
        expected = request["amount_minor"] if action == "refund" else before["authorized_minor"] if action == "capture" else 0
        if (reply["merchant_id"] != self.merchant_id or reply["account_id"] != row["account"] or reply["order_id"] != row["order_id"] or reply["action"] != action or reply["provider_key"] != row["provider_key"] or reply["currency"] != before["currency"] or type(reply["amount_minor"]) is not int or reply["amount_minor"] != expected):
            return "unknown",{}
        state = reply["state"]
        if state not in ("confirmed","declined","provider_action_required") or not ident(reply["receipt_id"]) or type(reply["revision"]) is not int or reply["revision"] < before["revision"]:
            return "unknown",{}
        if state == "confirmed":
            if reply["revision"] <= before["revision"]:
                return "unknown",{}
            # Independently read the resulting provider order. A success flag alone
            # cannot establish the refund, capture, or cancellation outcome.
            try:
                after = self.order(row["account"],row["order_id"])
            except Exception:
                return "unknown",{}
            if after["revision"] != reply["revision"] or after["currency"] != before["currency"] or after["total_minor"] != before["total_minor"] or after["items"] != before["items"]:
                return "unknown",{}
            ok = ((action == "refund" and after["state"] == "paid" and after["payment_id"] == before["payment_id"] and after["paid_minor"] == before["paid_minor"] and after["refunded_minor"] == before["refunded_minor"]+expected)
                  or (action == "capture" and after["state"] == "paid" and after["payment_id"] == before["payment_id"] and after["paid_minor"] == expected and after["refunded_minor"] == 0)
                  or (action == "cancel" and after["state"] == "cancelled"))
            if not ok:
                return "unknown",{}
        return state,{k:reply[k] for k in required if k != "provider_key"}

    def _record(self,account,operation_id,reply):
        with self.db() as c:
            row = c.execute("SELECT * FROM merchant_admin_operations WHERE account=? AND operation_id=?",(account,operation_id)).fetchone()
        if not row:
            raise AdminError(404,"operation_not_found")
        if row["state"] not in OPEN:
            return self.operation(row)
        state,receipt = self._verified_reply(row,reply)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            current = c.execute("SELECT * FROM merchant_admin_operations WHERE account=? AND operation_id=?",(account,operation_id)).fetchone()
            if current["state"] not in OPEN or (current["state"] == "provider_action_required" and state == "unknown"):
                return self.operation(current)
            c.execute("UPDATE merchant_admin_operations SET state=?,receipt=? WHERE account=? AND operation_id=?",(state,canon(receipt),account,operation_id))
            return self.operation(c.execute("SELECT * FROM merchant_admin_operations WHERE account=? AND operation_id=?",(account,operation_id)).fetchone())

    def reconcile(self,principal,account,operation_id):
        self.actor(principal,account,"operations_read")
        if not ident(operation_id):
            raise AdminError(400,"invalid_operation")
        with self.db() as c:
            row = c.execute("SELECT * FROM merchant_admin_operations WHERE account=? AND operation_id=?",(account,operation_id)).fetchone()
        if not row:
            raise AdminError(404,"operation_not_found")
        if row["state"] not in OPEN:
            return self.operation(row)
        try:
            reply = self.provider.status(account,row["order_id"],row["provider_key"])
        except Exception:
            reply = None
        return self._record(account,operation_id,reply)

    def dispatch(self,principal,request,operation_id=None):
        """A typed server entrypoint. No authority may be supplied in request."""
        try:
            if type(request) is not dict or set(request)-{"action","account_id","order_id","amount_minor","currency_hint","suspended","operation_id","cursor"}:
                raise AdminError(400,"invalid_request")
            a = request.get("action"); account = request.get("account_id")
            allowed = {"orders_read":{"action","account_id","cursor"},"access_read":{"action","account_id"},"access_write":{"action","account_id","suspended"},"operations_read":{"action","account_id","operation_id"},"refund":{"action","account_id","order_id","amount_minor","currency_hint"},"cancel":{"action","account_id","order_id"},"capture":{"action","account_id","order_id"}}
            if not isinstance(a,str) or a not in allowed or set(request)-allowed[a]:
                raise AdminError(400,"invalid_request")
            if a == "orders_read": result = self.orders(principal,account,cursor=request.get("cursor"))
            elif a == "access_read":
                self.actor(principal,account,a);result = self.access_state(account)
            elif a == "access_write": result = self.change_access(principal,account,request.get("suspended"),operation_id)
            elif a == "operations_read": result = self.reconcile(principal,account,request.get("operation_id"))
            else: result = self.mutate(principal,account,request.get("order_id"),a,operation_id,amount_minor=request.get("amount_minor"),currency_hint=request.get("currency_hint"))
            return 200,{"ok":True,"result":result}
        except AdminError as e:
            return e.status,{"ok":False,"error":e.code}
        except Exception:
            return 503,{"ok":False,"error":"admin_backend_unavailable"}

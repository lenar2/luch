"""Checkout state machine for an existing merchant/provider adapter.

No credentials, browser automation, payment provider integration or new approval
flow are supplied here. The host resolves an existing verified principal and
an already-authorized purchase. The merchant must support idempotent payment
submission and authoritative read-only status lookup. The bank's authorization
flow remains the provider's responsibility.
"""
from __future__ import annotations
import hashlib
import json
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from admin_api import APIError, integer, valid_id

FIELDS = {"merchant_ref","product_ref","variant_ref","quantity","currency",
          "total_minor","cart_revision","delivery_ref"}
STATES = {"paid","declined","provider_action_required","unknown"}

def canonical_terms(value):
    if type(value) is not dict or set(value) != FIELDS:
        raise APIError(400,"invalid_purchase_terms")
    for key in ("merchant_ref","product_ref","variant_ref","cart_revision","delivery_ref"):
        v=value[key]
        if not isinstance(v,str) or not v or len(v)>256:
            raise APIError(400,"invalid_purchase_terms")
    integer(value["quantity"],1)
    integer(value["total_minor"])
    currency=value["currency"]
    if not isinstance(currency,str) or len(currency)!=3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
        raise APIError(400,"invalid_purchase_terms")
    return json.dumps(value,sort_keys=True,separators=(",",":"))

class CheckoutService:
    def __init__(self,path,verified_subject,resolve_authorization,provider):
        self.path=Path(path)
        self.verified_subject=verified_subject
        self.resolve_authorization=resolve_authorization
        self.provider=provider
        with self.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS checkout_ops(
              account TEXT NOT NULL, authorization_id TEXT NOT NULL,
              terms TEXT NOT NULL, provider_key TEXT NOT NULL UNIQUE,
              state TEXT NOT NULL, receipt TEXT NOT NULL,
              PRIMARY KEY(account,authorization_id))""")
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=8)
        try:
            with c:yield c
        finally:c.close()
    def subject(self,principal):
        account=self.verified_subject(principal)
        if not valid_id(account):raise APIError(401,"authentication_required")
        return account
    def authorized(self,principal,authorization_id):
        account=self.subject(principal)
        if not valid_id(authorization_id):raise APIError(400,"invalid_authorization_id")
        # Host supplies the terms of a real, previously granted, current authorization.
        # Neither the user-facing agent nor the request may create this grant here.
        value=self.resolve_authorization(account,authorization_id)
        if value is None:raise APIError(403,"purchase_not_authorized")
        return account,canonical_terms(value)
    def prepare(self,principal,authorization_id):
        account,terms=self.authorized(principal,authorization_id)
        quote=canonical_terms(self.provider.quote(account,json.loads(terms)))
        return {"state":"prepared" if quote==terms else "terms_changed",
                "quoted_terms":json.loads(quote),"payment_submitted":False}
    @staticmethod
    def key(account,authorization_id):
        return "luch-checkout-"+hashlib.sha256(json.dumps([account,authorization_id],
            separators=(",",":")).encode()).hexdigest()
    @staticmethod
    def result(state,receipt):
        return {"state":state,"receipt":json.loads(receipt)}
    @staticmethod
    def provider_receipt(reply):
        if type(reply) is not dict or reply.get("state") not in STATES:
            return "unknown",{"state":"unknown"}
        state=reply["state"]
        if state=="paid" and (not isinstance(reply.get("order_ref"),str) or not 0<len(reply["order_ref"])<=512
                             or not isinstance(reply.get("payment_ref"),str) or not 0<len(reply["payment_ref"])<=512):
            return "unknown",{"state":"unknown"}
        # Provider adapter must normalize and omit payment secrets from its response.
        allowed={"state","order_ref","payment_ref","action_ref"}
        result={k:v for k,v in reply.items() if k in allowed and isinstance(v,str) and len(v)<=512}
        return state,result
    def pay(self,principal,authorization_id):
        account,terms=self.authorized(principal,authorization_id)
        key=self.key(account,authorization_id)
        with self.db() as c:
            row=c.execute("SELECT terms,state,receipt FROM checkout_ops WHERE account=? AND authorization_id=?",
                          (account,authorization_id)).fetchone()
            if row:
                if row[0]!=terms:raise APIError(409,"authorization_terms_changed")
                return self.result(row[1],row[2])
        # Exact merchant, cart, quantity, final amount, currency and delivery must
        # still match the approved terms. Recheck the existing authorization
        # before committing the one payment attempt.
        quote=canonical_terms(self.provider.quote(account,json.loads(terms)))
        if quote!=terms:return {"state":"terms_changed","receipt":{}}
        if self.authorized(principal,authorization_id)!=(account,terms):
            raise APIError(409,"authorization_terms_changed")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT terms,state,receipt FROM checkout_ops WHERE account=? AND authorization_id=?",
                          (account,authorization_id)).fetchone()
            if row:
                if row[0]!=terms:raise APIError(409,"authorization_terms_changed")
                return self.result(row[1],row[2])
            c.execute("INSERT INTO checkout_ops VALUES(?,?,?,?,?,?)",
                      (account,authorization_id,terms,key,"submitted","{}"))
        # A committed submission record precedes provider invocation. In a crash
        # or ambiguous response do not call charge again; use provider status.
        try:
            reply=self.provider.charge(account,json.loads(terms),key)
            state,receipt=self.provider_receipt(reply)
        except Exception:
            state,receipt="unknown",{"state":"unknown"}
        return self._record(account,authorization_id,state,receipt)
    def _record(self,account,authorization_id,state,receipt):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT state,receipt FROM checkout_ops WHERE account=? AND authorization_id=?",
                          (account,authorization_id)).fetchone()
            if not row:raise APIError(404,"operation_not_found")
            if row[0] in ("paid","declined"):
                return self.result(row[0],row[1])
            # Do not let an uncertain status downgrade a bank-action-required response.
            if row[0]=="provider_action_required" and state=="unknown":
                return self.result(row[0],row[1])
            data=json.dumps(receipt,sort_keys=True)
            c.execute("UPDATE checkout_ops SET state=?,receipt=? WHERE account=? AND authorization_id=?",
                      (state,data,account,authorization_id))
        return self.result(state,data)
    def reconcile(self,principal,authorization_id):
        account=self.subject(principal)
        if not valid_id(authorization_id):raise APIError(400,"invalid_authorization_id")
        with self.db() as c:
            row=c.execute("SELECT provider_key,state,receipt FROM checkout_ops WHERE account=? AND authorization_id=?",
                          (account,authorization_id)).fetchone()
        if not row:raise APIError(404,"operation_not_found")
        if row[1] in ("paid","declined"):return self.result(row[1],row[2])
        try:state,receipt=self.provider_receipt(self.provider.status(account,row[0]))
        except Exception:state,receipt="unknown",{"state":"unknown"}
        return self._record(account,authorization_id,state,receipt)

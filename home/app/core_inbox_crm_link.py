"""Prepare an explicit Inbox-to-Kommo link through existing read-only dispatch.

Called by the trusted product owner with its verified principal and Authority.
A preview carries references only. The existing account-owned link action
still owns confirmation, persistence, and revalidation when saving.
"""

import re

from . import core_inbox_bridge as bridge, core_native_read as native_read
from . import kommo_read as kommo, unified_inbox as inbox


def _crm_ref(value, entity=None):
    keys = {"provider", "id", "connection"}
    if entity is not None:
        keys.add("entity")
    if (not isinstance(value, dict) or set(value) != keys
            or value["provider"] != kommo.PROVIDER
            or value.get("entity") != entity):
        raise ValueError("crm_link_invalid_reference")
    record_id = kommo._id(value["id"])
    connection = value["connection"]
    if (record_id is None or not isinstance(connection, str)
            or re.fullmatch(r"[0-9a-f]{64}", connection) is None):
        raise ValueError("crm_link_invalid_reference")
    return {**value, "id": record_id}


def preview(principal, thread, contact, lead, authority):
    """Match an explicitly selected pair, or return bounded deal choices."""
    if authority is None:
        return {"status": "not_configured"}

    try:
        provider, _, expected_thread, parent_cursor, _ = inbox._thread(thread)
        if provider == "avito" and parent_cursor is not None:
            raise ValueError("inbox_invalid_thread")
        if parent_cursor is not None:
            inbox._cursor(parent_cursor, provider, expected_thread)
        expected = {**thread, "parent_cursor": None if parent_cursor is None else dict(parent_cursor)}
        contact = _crm_ref(contact, "contact")
        lead = _crm_ref(lead) if lead is not None else None
        if lead is not None and lead["connection"] != contact["connection"]:
            raise ValueError("crm_link_connection_mismatch")

        scope, _, _, _ = bridge._validate({
            "principal": principal.copy() if isinstance(principal, dict) else principal,
            "operation": inbox.HISTORY,
            "args": {"thread": expected, "limit": 1}, "operation_id": None,
        })
        native = "instagram_messages" if provider == "instagram" else inbox.avito.READ_CHAT

        def resolve_inbox(subject, client, operation):
            if (subject, client, operation) == (scope["subject"], scope["client"], native):
                if authority.authorize(scope, inbox.HISTORY):
                    return authority.resolve(scope, native)
            return None

        _, current_thread, inbox_current, _ = inbox._pin(
            scope["subject"], scope["client"], provider, native, resolve_inbox)
        if current_thread != expected_thread:
            raise ValueError("inbox_stale_thread")

        crm_op = kommo.LIST_CONTACT_LEADS if lead is None else kommo.READ_CONTACT
        crm_binding = native_read._binding(scope, crm_op, authority)
        crm_connection = inbox._connection_ref(
            crm_binding, kommo.PROVIDER, [crm_binding.tenant_host, kommo._id(crm_binding.account_id)])
        if crm_connection != contact["connection"]:
            raise ValueError("kommo_stale_contact_ref")

        def read(operation, args):
            reply = bridge.dispatch({
                "principal": scope, "operation": operation, "args": args,
                "operation_id": None,
            }, authority)
            if reply.get("ok") is not True:
                raise ValueError(reply["error"])
            if not isinstance(reply.get("result"), dict):
                raise ValueError("crm_link_invalid_readback")
            return reply["result"]

        history = read(inbox.HISTORY, {"thread": expected, "limit": 1})
        if history.get("thread") != expected:
            raise ValueError("crm_link_thread_readback_mismatch")
        inbox_current()

        args = {"contact": contact}
        if lead is not None:
            args["lead"] = lead
        relation = read(crm_op, args)
        inbox_current()
        if native_read._binding(scope, crm_op, authority) != crm_binding:
            raise ValueError("kommo_authority_changed")
        if relation.get("provider") != kommo.PROVIDER:
            raise ValueError("crm_link_invalid_readback")
        if lead is not None:
            matched_contact = relation.get("contact")
            if (relation.get("lead_ref") != lead or not isinstance(matched_contact, dict)
                    or matched_contact.get("id") != contact["id"]):
                raise ValueError("crm_link_contact_readback_mismatch")
            return {"status": "ready_for_confirmation", "thread": expected,
                    "contact_ref": contact, "lead_ref": lead}

        if relation.get("contact_ref") != contact:
            raise ValueError("crm_link_contact_readback_mismatch")

        rows = relation.get("leads")
        truncated = relation.get("leads_truncated")
        if (not isinstance(rows, list) or len(rows) > kommo.MAX_CONTACT_LEADS
                or type(truncated) is not bool or any(not isinstance(row, dict) for row in rows)):
            raise ValueError("crm_link_invalid_relationships")
        choices = [_crm_ref(row.get("lead_ref")) for row in rows]
        if (len({item["id"] for item in choices}) != len(choices)
                or any(item["connection"] != contact["connection"] for item in choices)):
            raise ValueError("crm_link_invalid_relationships")

        if choices:
            return {"status": "selection_required", "thread": expected, "contact_ref": contact,
                    "lead_refs": choices, "leads_truncated": truncated}
        return {"status": "relationship_not_visible" if truncated else "relationship_not_found"}

    except (ValueError, inbox.InboxError, kommo.ProviderError) as error:
        code = str(error)
        if code in {"inbox_not_authorized", "avito_not_authorized", "instagram_not_authorized",
                    "kommo_not_authorized", "kommo_binding_expired", "provider_not_authorized",
                    "provider_authority_unconfigured"}:
            return {"status": "not_configured"}
        if code == "kommo_contact_not_linked":
            return {"status": "relationship_not_found"}
        if re.fullmatch(r"(?:crm_link|inbox|avito|instagram|kommo|provider)_[a-z0-9_]{1,80}", code) is None:
            code = "crm_link_unavailable"
        return {"status": "unavailable", "reason": code}

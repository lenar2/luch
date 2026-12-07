"""Connect fixed human Instagram actions to the existing Authority seam.

A server-side adapter for a human-operated UI host, never an MCP registrar,
HTTP endpoint, CLI dispatcher or schedule runner. The host supplies its actual
authenticated principal and click verifier. This module does not create either,
alter grants, configure OAuth, or manufacture a prepared upload receipt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re

from . import instagram_direct_reply as direct
from . import manual_instagram_business_actions as actions
from . import unified_inbox as inbox
from .instagram_professional import BASIC, COMMENTS, PUBLISH, ProviderError, _id


class ManualInstagramAuthorityBridge:
    """The existing UI host constructs this with trusted objects, not tool args.

    Authority already implements authorize(principal, operation), resolve,
    instagram_version and the persistent dispatch_once boundary. The separate
    human UI owner must provide verify_human_action(principal, operation_id,
    operation, intent_sha256). Publication additionally needs its real upload
    receipt lookup(prepared_ref) through the supplied scoped host callback.
    """

    def __init__(self, principal, authority, *, verify_human_action, resolve_prepared=None):
        if (type(principal) is not dict or set(principal) != {"subject", "client", "session", "resource"}
                or not all(isinstance(value, str) and value and value.strip() == value and len(value) <= 512
                           for value in principal.values())):
            raise ProviderError("instagram_manual_host_principal_required")
        if not all(callable(getattr(authority, key, None)) for key in ("authorize", "resolve", "instagram_version", "dispatch_once")):
            raise ProviderError("instagram_existing_authority_required")
        if not callable(verify_human_action):
            raise ProviderError("instagram_manual_action_unconfigured")
        self._principal = dict(principal)
        self._authority = authority
        self._verify = verify_human_action
        self._resolve_prepared = resolve_prepared

    @property
    def _identity(self):
        return self._principal["subject"], self._principal["client"]

    def _authorize(self, operation):
        if self._authority.authorize(dict(self._principal), operation) is not True:
            raise ProviderError("instagram_not_authorized")

    def _version(self):
        version = self._authority.instagram_version(dict(self._principal))
        actions._version(version)
        return version

    def _resolver(self, operation, native_operation):
        def resolve(subject, client, native):
            if (subject, client) != self._identity or native != native_operation:
                raise ProviderError("instagram_not_authorized")
            self._authorize(operation)
            return self._authority.resolve(dict(self._principal), native_operation)
        return resolve

    def _durable(self, operation):
        def dispatch_once(operation_id, intent, invoke):
            self._authorize(operation)
            return self._authority.dispatch_once(dict(self._principal), operation_id, intent, invoke)
        return dispatch_once

    def _verified_click(self, subject, client, operation_id, operation, intent):
        if (subject, client) != self._identity:
            return False
        self._authorize(operation)
        return self._verify(dict(self._principal), operation_id, operation, intent) is True

    def _prepared(self, subject, client, prepared_ref):
        if ((subject, client) != self._identity or not callable(self._resolve_prepared)):
            raise ProviderError("instagram_manual_prepared_store_unconfigured")
        self._authorize(actions.PUBLISH_CONTAINER)
        return self._resolve_prepared(dict(self._principal), prepared_ref)

    # These three preview methods prepare the exact digest for the real UI
    # click recorder. Preview does not create a click or perform a provider POST.

    def preview_reply(self, args):
        operation = inbox.REPLY
        self._authorize(operation)
        self._version()
        if (not isinstance(args, dict) or set(args) - {"thread", "limit", "cursor", "inbound_message_id", "message"}
                or not {"thread", "inbound_message_id", "message"} <= set(args)):
            raise ProviderError("instagram_invalid_arguments")
        limit = args.get("limit", 20)
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ProviderError("instagram_invalid_arguments")
        provider, thread_id, expected_ref, parent, _ = inbox._thread(args["thread"])
        if provider != "instagram":
            raise ProviderError("instagram_invalid_arguments")
        subject, client = self._identity
        _, current_ref, _, _ = inbox._pin(subject, client, provider, direct.OP, self._resolver(operation, direct.OP))
        if current_ref != expected_ref:
            raise ProviderError("instagram_inbox_connection_changed")
        inbox._cursor(parent, provider, current_ref)
        inbox._cursor(args.get("cursor"), provider, current_ref)
        anchor, message = _id(args["inbound_message_id"]), actions._text_message(args["message"])
        return {"operation": operation, "intent_sha256": actions._intent([operation, subject, client, args]),
                "thread_id": thread_id, "inbound_message_id": anchor,
                "message_sha256": sha256(message.encode("utf-8")).hexdigest(), "click_verified": False}

    def preview_private_comment_reply(self, args):
        operation = actions.PRIVATE_REPLY
        self._authorize(operation)
        version = self._version()
        if (not isinstance(args, dict) or not {"media_id", "comment_id", "message"} <= set(args)
                or set(args) - {"media_id", "comment_id", "message", "limit", "after", "parent_after", "parent_limit"}):
            raise ProviderError("instagram_invalid_arguments")
        subject, client = self._identity
        media, comment, message = _id(args["media_id"]), _id(args["comment_id"]), actions._text_message(args["message"])
        binding = actions._binding(subject, client, operation, {BASIC, COMMENTS}, self._resolver(operation, operation))
        intent = actions._intent([operation, subject, client, binding.connection_id, binding.generation,
                                 binding.ig_user_id, version, media, comment, message])
        return {"operation": operation, "intent_sha256": intent, "media_id": media, "comment_id": comment,
                "message_sha256": sha256(message.encode("utf-8")).hexdigest(), "click_verified": False}

    def preview_publication(self, args):
        operation = actions.PUBLISH_CONTAINER
        self._authorize(operation)
        version = self._version()
        if not isinstance(args, dict) or set(args) != {"prepared_ref", "content_sha256"}:
            raise ProviderError("instagram_invalid_arguments")
        subject, client = self._identity
        ref, content = _id(args["prepared_ref"]), args["content_sha256"]
        if not isinstance(content, str) or not re.fullmatch(r"[0-9a-f]{64}", content):
            raise ProviderError("instagram_invalid_content_revision")
        binding = actions._binding(subject, client, operation, {BASIC, PUBLISH}, self._resolver(operation, operation))
        prepared = self._prepared(subject, client, ref)
        if (not isinstance(prepared, actions.PreparedContainer) or prepared.prepared_ref != ref or prepared.content_sha256 != content
                or (prepared.subject, prepared.client, prepared.connection_id, prepared.generation, prepared.ig_user_id)
                != (subject, client, binding.connection_id, binding.generation, binding.ig_user_id)
                or prepared.media_kind not in {"image", "video", "reel", "carousel", "story"}
                or not prepared.provider_receipt_ref or not isinstance(prepared.container_id, str)
                or not re.fullmatch(r"[0-9]{1,64}", prepared.container_id)):
            raise ProviderError("instagram_owned_prepared_container_not_proven")
        intent = actions._intent([operation, subject, client, binding.connection_id, binding.generation,
            binding.ig_user_id, version, ref, prepared.container_id, prepared.media_kind, content])
        return {"operation": operation, "intent_sha256": intent, "prepared_ref": ref, "content_sha256": content,
                "media_kind": prepared.media_kind, "click_verified": False}

    # The actual actions reuse the existing handlers, which re-resolve the
    # binding, verify the click and consult the persistent operation receipt.
    # No automatic route calls any of these methods.

    def reply(self, operation_id, args):
        operation = inbox.REPLY
        self._authorize(operation)
        return actions.reply_selected_inbox_thread(*self._identity, operation_id, args,
            resolve=self._resolver(operation, direct.OP), dispatch_once=self._durable(operation),
            verify_manual_action=self._verified_click, version=self._version())

    def private_comment_reply(self, operation_id, args):
        operation = actions.PRIVATE_REPLY
        self._authorize(operation)
        return actions.reply_privately_to_selected_comment(*self._identity, operation_id, args,
            resolve=self._resolver(operation, operation), dispatch_once=self._durable(operation),
            verify_manual_action=self._verified_click, version=self._version())

    def publish(self, operation_id, args):
        operation = actions.PUBLISH_CONTAINER
        self._authorize(operation)
        return actions.publish_selected_prepared_container(*self._identity, operation_id, args,
            resolve=self._resolver(operation, operation), resolve_prepared=self._prepared,
            dispatch_once=self._durable(operation), verify_manual_action=self._verified_click, version=self._version())

    def review_deferred_reply_now(self, *, thread, expected_latest_message_id, inbound_message_id, not_before):
        """F319 read-only live preflight when a human opens one deferred draft.

        The normal exact-thread reply remains a distinct verified-click action.
        No send, timer, replay, new message target, or permission is created.
        """
        self._authorize(inbox.HISTORY)
        self._authorize(inbox.REPLY)
        if not isinstance(not_before, datetime) or not_before.tzinfo is None:
            raise ProviderError("instagram_invalid_draft_review_time")
        if datetime.now(timezone.utc) < not_before:
            return {"state": "not_yet_due", "send_authorized": False}
        provider, thread_id, _, _, _ = inbox._thread(thread)
        if provider != "instagram":
            raise ProviderError("instagram_invalid_arguments")
        latest_id, anchor_id = _id(expected_latest_message_id), _id(inbound_message_id)
        page = inbox.execute(*self._identity, inbox.HISTORY, {"thread": thread, "limit": 50},
            resolve=self._resolver(inbox.HISTORY, "instagram_messages"), version=self._version())
        now = datetime.now(timezone.utc)
        rows = page["messages"]
        # A partial page, unknown sender direction/time or tie cannot establish
        # complete current latest-message evidence. Never infer freshness.
        if (page["next_cursor"] is not None or not rows or any(type(row.get("created_at")) is not int
                or row.get("direction") not in {"incoming", "outgoing"} for row in rows)):
            return {"state": "current_thread_evidence_incomplete", "send_authorized": False}
        last_time = max(row["created_at"] for row in rows)
        latest = [row for row in rows if row["created_at"] == last_time]
        inbound = [row for row in rows if row["direction"] == "incoming"]
        if not inbound or len(latest) != 1 or latest[0]["id"] != latest_id:
            return {"state": "thread_changed_or_unresolved", "send_authorized": False}
        newest_inbound_time = max(row["created_at"] for row in inbound)
        anchors = [row for row in inbound if row["created_at"] == newest_inbound_time]
        if len(anchors) != 1 or anchors[0]["id"] != anchor_id:
            return {"state": "inbound_anchor_changed_or_unresolved", "send_authorized": False}
        began = datetime.fromtimestamp(newest_inbound_time, timezone.utc)
        closes = began + timedelta(hours=24)
        self._authorize(inbox.REPLY)
        return {"thread_id": thread_id, "latest_message_id": latest_id, "inbound_message_id": anchor_id,
                "observed_at": now.isoformat(), "standard_window_closes_at": closes.isoformat(),
                "state": "readiness_observed_for_human_review" if began <= now < closes else "outside_standard_window",
                "send_authorized": False}

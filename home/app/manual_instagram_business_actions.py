"""Fixed human-operated Instagram business actions for an authenticated host.

This module is not an agent registry or a network listener. Its caller is the
existing human-operated UI/authority owner. The caller must supply the actual
authenticated click verification, current provider binding, and existing durable
single-action dispatch boundary. No approval, token, binding or dispatch stub
may be taken from request arguments. No autonomous, scheduled, or bulk actions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import unified_inbox as inbox
from .instagram_professional import BASIC, COMMENTS, PUBLISH, Binding, ProviderError, MAX_BODY, _OPENER, _get, _id, execute


PRIVATE_REPLY = "instagram_manual_comment_private_reply"
PUBLISH_CONTAINER = "instagram_manual_publish_prepared_container"


class UnknownManualResult(ProviderError):
    """The provider may have accepted the one manual action; do not replay it blindly."""


@dataclass(frozen=True)
class PreparedContainer:
    """Existing host-owned upload receipt, not a caller-supplied container ID."""
    subject: str
    client: str
    connection_id: str
    generation: int
    ig_user_id: str
    prepared_ref: str
    container_id: str
    content_sha256: str
    media_kind: str
    provider_receipt_ref: str


def _intent(parts):
    try:
        return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                         allow_nan=False).encode("utf-8")).hexdigest()
    except (TypeError, ValueError, UnicodeError):
        raise ProviderError("instagram_invalid_manual_intent") from None


def _version(version):
    if not isinstance(version, str) or not re.fullmatch(r"v[0-9]{1,3}\.0", version):
        raise ProviderError("instagram_version_unconfigured")


def _human_click(subject, client, operation_id, operation, intent, verify_manual_action):
    """The fixed UI click itself is authorization; this helper does not create it.

    This trusted host callback is required to verify the authenticated human
    action bound to the exact operation, target and content digest. An agent's
    assertion, input flag, or default lambda is not such evidence.
    """
    _id(operation_id)
    if not callable(verify_manual_action):
        raise ProviderError("instagram_manual_action_unconfigured")
    try:
        verified = verify_manual_action(subject, client, operation_id, operation, intent)
    except Exception:
        raise ProviderError("instagram_manual_action_not_verified") from None
    if verified is not True:
        raise ProviderError("instagram_manual_action_not_verified")


def _binding(subject, client, operation, scopes, resolve):
    binding = resolve(subject, client, operation)
    if (not isinstance(binding, Binding) or binding.subject != subject or binding.client != client
            or type(binding.generation) is not int or binding.generation < 1
            or not binding.connection_id or not isinstance(binding.scopes, frozenset)
            or not scopes <= binding.scopes or not isinstance(binding.token, str)
            or not binding.token or any(ch.isspace() for ch in binding.token)):
        raise ProviderError("instagram_not_authorized")
    _id(binding.ig_user_id)
    return binding


def _text_message(value):
    if not isinstance(value, str) or not value.strip():
        raise ProviderError("instagram_invalid_message")
    try:
        if len(value.encode("utf-8")) > MAX_BODY // 8:
            raise ProviderError("instagram_invalid_message")
    except UnicodeError:
        raise ProviderError("instagram_invalid_message") from None
    return value


def reply_selected_inbox_thread(subject, client, operation_id, args, *, resolve, dispatch_once,
                                verify_manual_action, version):
    """F172 — reuse the existing unified Inbox's exact selected-thread reply.

    The existing Inbox validates channel, owned thread, connection generation,
    inbound anchor and messaging window. No direct replacement implementation.
    """
    _version(version)
    if not isinstance(args, dict) or not callable(dispatch_once):
        raise ProviderError("instagram_manual_action_unconfigured")
    if set(args) - {"thread", "limit", "cursor", "inbound_message_id", "message"} or not {"thread", "inbound_message_id", "message"} <= set(args):
        raise ProviderError("instagram_invalid_arguments")
    _text_message(args["message"])
    _id(args["inbound_message_id"])
    intent = _intent([inbox.REPLY, subject, client, args])
    _human_click(subject, client, operation_id, inbox.REPLY, intent, verify_manual_action)
    return inbox.execute(subject, client, inbox.REPLY, args, resolve=resolve, dispatch_once=dispatch_once,
                         operation_id=operation_id, version=version)


def _post_private_reply(version, owner, comment_id, message, token):
    # Fixed official recipient type: one comment on the selected owned media.
    url = "https://graph.instagram.com/" + version + "/" + _id(owner) + "/messages"
    body = json.dumps({"recipient": {"comment_id": _id(comment_id)}, "message": {"text": message}},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={"Authorization": "Bearer " + token,
                     "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with _OPENER.open(req, timeout=20) as res:
            raw = res.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError()
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result:
            raise ValueError()
        return _id(result.get("message_id"))
    except urllib.error.HTTPError as error:
        error.close()
        raise UnknownManualResult("instagram_private_reply_outcome_unknown") from None
    except Exception:
        raise UnknownManualResult("instagram_private_reply_outcome_unknown") from None


def reply_privately_to_selected_comment(subject, client, operation_id, args, *, resolve, dispatch_once,
                                        verify_manual_action, version, get=_get, post=_post_private_reply,
                                        clock=lambda: datetime.now(timezone.utc)):
    """F180 — the manual single private reply to an explicit owned-post comment.

    No keyword trigger, commenter search, new-recipient input, follow-up, or
    Live comment support. The host supplies the existing durable operation ID.
    """
    _version(version)
    if not callable(dispatch_once) or not isinstance(args, dict) or not {"media_id", "comment_id", "message"} <= set(args):
        raise ProviderError("instagram_invalid_arguments")
    if set(args) - {"media_id", "comment_id", "message", "limit", "after", "parent_after", "parent_limit"}:
        raise ProviderError("instagram_invalid_arguments")
    media, comment, message = _id(args["media_id"]), _id(args["comment_id"]), _text_message(args["message"])
    initial = _binding(subject, client, PRIVATE_REPLY, {BASIC, COMMENTS}, resolve)

    def unchanged():
        if _binding(subject, client, PRIVATE_REPLY, {BASIC, COMMENTS}, resolve) != initial:
            raise ProviderError("instagram_authority_changed")
        return initial

    def pinned(s, c, operation):
        if (s, c) != (subject, client) or operation not in {"instagram_media", "instagram_comments"}:
            raise ProviderError("instagram_not_authorized")
        return unchanged()

    intent = _intent([PRIVATE_REPLY, subject, client, initial.connection_id, initial.generation,
                      initial.ig_user_id, version, media, comment, message])
    _human_click(subject, client, operation_id, PRIVATE_REPLY, intent, verify_manual_action)
    invoked = False

    def invoke():
        nonlocal invoked
        if invoked:
            raise UnknownManualResult("instagram_private_reply_already_invoked")
        invoked = True
        parent_args = {"limit": args.get("parent_limit", args.get("limit", 20))}
        if "parent_after" in args:
            parent_args["after"] = args["parent_after"]
        owned = execute(subject, client, "instagram_media", parent_args, resolve=pinned, version=version, get=get)
        media_rows = [row for row in owned["data"] if row.get("id") == media]
        if len(media_rows) != 1 or media_rows[0].get("media_type") not in {"IMAGE", "VIDEO", "CAROUSEL_ALBUM"}:
            raise ProviderError("instagram_private_reply_owned_post_not_proven")
        query = {k: args[k] for k in ("limit", "after", "parent_after", "parent_limit") if k in args}
        query["id"] = media
        page = execute(subject, client, "instagram_comments", query, resolve=pinned, version=version, get=get)
        hits = [row for row in page["data"] if row.get("id") == comment]
        if len(hits) != 1:
            raise ProviderError("instagram_comment_not_on_owned_media")
        try:
            created = datetime.fromisoformat(hits[0]["timestamp"].replace("Z", "+00:00"))
            now = clock()
            if created.tzinfo is None or now.tzinfo is None:
                raise ValueError()
            age = now - created
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ProviderError("instagram_comment_time_unverified") from None
        if not timedelta(0) <= age < timedelta(days=7):
            raise ProviderError("instagram_private_reply_window_not_proven")
        unchanged()
        try:
            message_id = _id(post(version, initial.ig_user_id, comment, message, initial.token))
        except Exception:
            raise UnknownManualResult("instagram_private_reply_outcome_unknown") from None
        return {"status": "provider_confirmed", "media_id": media, "comment_id": comment, "message_id": message_id}

    receipt = dispatch_once(operation_id, intent, invoke)
    if (not isinstance(receipt, dict) or receipt.get("status") != "provider_confirmed"
            or receipt.get("media_id") != media or receipt.get("comment_id") != comment):
        raise UnknownManualResult("instagram_private_reply_outcome_unknown")
    return {"status": "provider_confirmed", "media_id": media, "comment_id": comment, "message_id": _id(receipt.get("message_id"))}


def _post_publish_container(version, owner, container_id, token):
    url = "https://graph.instagram.com/" + version + "/" + _id(owner) + "/media_publish"
    body = urllib.parse.urlencode({"creation_id": _id(container_id)}).encode("ascii")
    req = urllib.request.Request(url, method="POST", data=body, headers={"Authorization": "Bearer " + token,
                     "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    try:
        with _OPENER.open(req, timeout=20) as res:
            raw = res.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError()
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result:
            raise ValueError()
        return _id(result.get("id"))
    except urllib.error.HTTPError as error:
        error.close()
        raise UnknownManualResult("instagram_publication_outcome_unknown") from None
    except Exception:
        raise UnknownManualResult("instagram_publication_outcome_unknown") from None


def publish_selected_prepared_container(subject, client, operation_id, args, *, resolve, resolve_prepared,
                                         dispatch_once, verify_manual_action, version, get=_get, post=_post_publish_container):
    """F182 — final manual publication of an already uploaded owned container.

    The prepared upload receipt must come from the trusted existing host. No
    caller-selected container IDs, arbitrary asset URLs, upload service, scope
    changes, scheduling or new posting engine are introduced.
    """
    _version(version)
    if not isinstance(args, dict) or set(args) != {"prepared_ref", "content_sha256"} or not callable(dispatch_once) or not callable(resolve_prepared):
        raise ProviderError("instagram_manual_publication_unconfigured")
    prepared_ref = _id(args["prepared_ref"])
    content = args["content_sha256"]
    if not isinstance(content, str) or not re.fullmatch(r"[0-9a-f]{64}", content):
        raise ProviderError("instagram_invalid_content_revision")
    initial = _binding(subject, client, PUBLISH_CONTAINER, {BASIC, PUBLISH}, resolve)

    def unchanged():
        if _binding(subject, client, PUBLISH_CONTAINER, {BASIC, PUBLISH}, resolve) != initial:
            raise ProviderError("instagram_authority_changed")
        return initial

    prepared = resolve_prepared(subject, client, prepared_ref)
    if (not isinstance(prepared, PreparedContainer) or prepared.prepared_ref != prepared_ref
            or (prepared.subject, prepared.client, prepared.connection_id, prepared.generation, prepared.ig_user_id)
                != (subject, client, initial.connection_id, initial.generation, initial.ig_user_id)
            or prepared.content_sha256 != content or prepared.media_kind not in {"image", "video", "reel", "carousel", "story"}
            or not prepared.provider_receipt_ref or not isinstance(prepared.container_id, str)
            or not re.fullmatch(r"[0-9]{1,64}", prepared.container_id)):
        raise ProviderError("instagram_owned_prepared_container_not_proven")
    intent = _intent([PUBLISH_CONTAINER, subject, client, initial.connection_id, initial.generation,
                      initial.ig_user_id, version, prepared_ref, prepared.container_id, prepared.media_kind, content])
    _human_click(subject, client, operation_id, PUBLISH_CONTAINER, intent, verify_manual_action)
    invoked = False

    def invoke():
        nonlocal invoked
        if invoked:
            raise UnknownManualResult("instagram_publication_already_invoked")
        invoked = True
        unchanged()
        # Provider status alone is not ownership; the exact trusted upload
        # receipt above supplies that binding. Never poll or replay publication.
        status = get(version, prepared.container_id, {"fields": "status_code"}, initial.token)
        unchanged()
        if not isinstance(status, dict) or status.get("status_code") != "FINISHED":
            raise ProviderError("instagram_prepared_container_not_ready")
        try:
            media_id = _id(post(version, initial.ig_user_id, prepared.container_id, initial.token))
        except Exception:
            raise UnknownManualResult("instagram_publication_outcome_unknown") from None
        return {"status": "provider_confirmed", "prepared_ref": prepared_ref, "media_id": media_id,
                "content_sha256": content, "media_kind": prepared.media_kind}

    receipt = dispatch_once(operation_id, intent, invoke)
    if (not isinstance(receipt, dict) or receipt.get("status") != "provider_confirmed"
            or receipt.get("prepared_ref") != prepared_ref or receipt.get("content_sha256") != content
            or receipt.get("media_kind") != prepared.media_kind):
        raise UnknownManualResult("instagram_publication_outcome_unknown")
    return {"status": "provider_confirmed", "prepared_ref": prepared_ref, "media_id": _id(receipt.get("media_id")),
            "content_sha256": content, "media_kind": prepared.media_kind}

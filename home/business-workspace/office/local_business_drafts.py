"""Operator-supplied visual drafts and business evidence; no provider actions."""
from hashlib import sha256
from html import escape
from datetime import datetime
from typing import NamedTuple


class Artifact(NamedTuple):
    data: bytes
    sha256: str


def product_visual_draft(data):
    """F388: editable static SVG with supplied product facts only."""
    if set(data) != {"title", "subtitle", "facts"} or not isinstance(data["facts"], list):
        raise ValueError("Expected title, subtitle and facts")
    lines = [data["title"], data["subtitle"], *data["facts"]]
    if len(lines) > 10 or any(not isinstance(s, str) or len(s) > 80 for s in lines):
        raise ValueError("Supply up to eight short facts and two short headings")
    if any(any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in s) for s in lines):
        raise ValueError("Invalid visual text")
    height = 270 + 52 * len(data["facts"])
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{height}" viewBox="0 0 900 {height}">',
             f'<rect width="900" height="{height}" rx="28" fill="#F3F7F5"/>']
    for i, line in enumerate(lines):
        size = 36 if i == 0 else 24
        parts.append(f'<text x="52" y="{75 + 52*i}" font-family="sans-serif" font-size="{size}" fill="#143C43">{escape(line)}</text>')
    parts.append('</svg>')
    payload = ''.join(parts).encode('utf-8')
    return data, Artifact(payload, sha256(payload).hexdigest()), 'svg'


def consent_history_review(data):
    """F269: inspect provided consent/refusal history, never grant permission to send."""
    if set(data) != {"scope_ref", "as_of", "records"} or not isinstance(data['records'], list):
        raise ValueError('Expected scope_ref, as_of, records')
    def time(value):
        t = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if t.utcoffset() is None:
            raise ValueError('Explicit timezone required')
        return t
    now = time(data['as_of'])
    by_ref = {}
    conflicts = []
    for row in data['records']:
        if set(row) != {'receipt_ref', 'scope_ref', 'observed_at', 'kind', 'source_ref'} or row['kind'] not in {'consent', 'refusal', 'withdrawal', 'unknown'}:
            raise ValueError('Invalid supplied receipt')
        if row['scope_ref'] != data['scope_ref'] or time(row['observed_at']) > now:
            continue
        ref = row['receipt_ref']
        if ref in by_ref and by_ref[ref] != row:
            conflicts.append(ref)
        else:
            by_ref[ref] = row
    history = sorted(by_ref.values(), key=lambda row: time(row['observed_at']))
    latest = [r for r in history if time(r['observed_at']) == time(history[-1]['observed_at'])] if history else []
    return {'history': history, 'conflicting_refs': conflicts, 'latest_supplied_evidence': latest,
            'actual_provider_permission': 'not_verified', 'send_permitted': None,
            'note': 'Human evidence review only; no rule inference, audience selection or messaging.'}


def case_handoff_draft(data):
    """F234: editable handoff note from explicit case facts; no assignment or transfer."""
    if set(data) != {'case_ref', 'facts', 'open_questions'} or not isinstance(data['facts'], list) or not isinstance(data['open_questions'], list):
        raise ValueError('Expected case_ref, facts, open_questions')
    facts = []
    for fact in data['facts']:
        if set(fact) != {'text', 'source_ref'} or not all(isinstance(v, str) and v.strip() for v in fact.values()):
            raise ValueError('Every fact requires text and source reference')
        facts.append(dict(fact))
    if not all(isinstance(q, str) for q in data['open_questions']):
        raise ValueError('Questions must be text')
    return {'case_ref': data['case_ref'], 'facts': facts, 'open_questions': data['open_questions'],
            'draft_only': True, 'assigned_or_transferred': False}

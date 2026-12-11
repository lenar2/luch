"""Read-only YooKassa order/receipt projection for an existing authorized store.

The host supplies an order binding from its own authoritative order registry
and its existing authenticated GET transport. This module never accepts a
payment credential, creates an order, changes privileges, or moves money.
Provider financial state is not a fiscal receipt or customer bank settlement.
"""
from dataclasses import dataclass
import re
import uuid
from urllib.parse import urlencode


class EvidenceError(ValueError):
    pass


def uuid_id(value):
    if not isinstance(value, str):
        raise EvidenceError('invalid_provider_id')
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError()
    except ValueError:
        raise EvidenceError('invalid_provider_id') from None
    return value


def minor(amount):
    if not isinstance(amount, dict) or amount.get('currency') != 'RUB':
        raise EvidenceError('currency_mismatch')
    value = amount.get('value')
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,14}\.[0-9]{2}', value):
        raise EvidenceError('invalid_amount')
    a, b = value.split('.')
    return int(a) * 100 + int(b)


@dataclass(frozen=True)
class OrderBinding:
    # Construct only from the host's canonical, account-owned order registry.
    shop_id: str
    account_id: str
    order_id: str
    payment_id: str
    total_minor: int
    test: bool

    def __post_init__(self):
        if not isinstance(self.shop_id, str) or not re.fullmatch(r'[0-9]{1,20}', self.shop_id):
            raise EvidenceError('invalid_shop')
        for value in (self.account_id, self.order_id):
            if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value):
                raise EvidenceError('invalid_order_binding')
        uuid_id(self.payment_id)
        if type(self.total_minor) is not int or not 0 < self.total_minor < 10**16 or type(self.test) is not bool:
            raise EvidenceError('invalid_order_binding')


def fiscal_status(value):
    return value if value in ('pending', 'succeeded', 'canceled') else 'unverified'


def payment_state(payment, binding):
    if not isinstance(payment, dict):
        raise EvidenceError('invalid_payment')
    recipient = payment.get('recipient')
    metadata = payment.get('metadata')
    if (payment.get('id') != binding.payment_id or payment.get('test') is not binding.test
            or not isinstance(recipient, dict) or recipient.get('account_id') != binding.shop_id
            or not isinstance(metadata, dict) or metadata.get('order_id') != binding.order_id
            or minor(payment.get('amount')) != binding.total_minor):
        raise EvidenceError('payment_binding_mismatch')
    if 'account_id' in metadata and metadata['account_id'] != binding.account_id:
        raise EvidenceError('payment_account_mismatch')
    status = payment.get('status')
    paid = payment.get('paid')
    if status not in ('pending', 'waiting_for_capture', 'succeeded', 'canceled') or type(paid) is not bool:
        raise EvidenceError('invalid_payment_status')
    if paid != (status in ('waiting_for_capture', 'succeeded')):
        raise EvidenceError('inconsistent_paid_flag')
    refunded = payment.get('refunded_amount')
    refunded = minor(refunded) if refunded is not None else None
    if refunded is not None and (refunded > binding.total_minor or (status != 'succeeded' and refunded != 0)):
        raise EvidenceError('invalid_refunded_amount')
    return {'status': status, 'paid_minor': binding.total_minor if status == 'succeeded' else 0,
            'authorized_minor': binding.total_minor if status == 'waiting_for_capture' else 0,
            'refunded_minor': refunded, 'refundable': payment.get('refundable') is True,
            'fiscal_receipt_status': fiscal_status(payment.get('receipt_registration'))}


def refund_state(refund, binding, expected_id=None):
    if not isinstance(refund, dict):
        raise EvidenceError('invalid_refund')
    rid = uuid_id(refund.get('id'))
    if (expected_id is not None and rid != expected_id) or refund.get('payment_id') != binding.payment_id:
        raise EvidenceError('refund_binding_mismatch')
    # A refund response need not contain the payment's test flag or recipient.
    # When provided, they must agree; the parent payment is independently read.
    if 'test' in refund and refund['test'] is not binding.test:
        raise EvidenceError('refund_mode_mismatch')
    status = refund.get('status')
    amount = minor(refund.get('amount'))
    if status not in ('pending', 'succeeded', 'canceled') or not 0 < amount <= binding.total_minor:
        raise EvidenceError('invalid_refund_status')
    return {'refund_id': rid, 'status': status, 'amount_minor': amount,
            'fiscal_receipt_status': fiscal_status(refund.get('receipt_registration'))}


def read_order(get, binding):
    """Authenticated GET callback accepts a relative /v3 resource path.

    Return only provider-derived values and host-owned IDs, never raw metadata
    or payment details. A changed snapshot is not silently reconciled.
    """
    path = '/payments/' + binding.payment_id
    before = payment_state(get(path), binding)
    rows = []
    seen_ids, seen_cursors = set(), set()
    cursor = None
    while True:
        query = {'payment_id': binding.payment_id, 'limit': 100}
        if cursor is not None:
            query['cursor'] = cursor
        page = get('/refunds?' + urlencode(query))
        if not isinstance(page, dict) or page.get('type') != 'list' or not isinstance(page.get('items'), list) or len(page['items']) > 100:
            raise EvidenceError('invalid_refund_list')
        for refund in page['items']:
            row = refund_state(refund, binding)
            if row['refund_id'] in seen_ids:
                raise EvidenceError('duplicate_refund')
            seen_ids.add(row['refund_id'])
            rows.append(row)
        cursor = page.get('next_cursor')
        if cursor is None:
            break
        if not isinstance(cursor, str) or not 1 <= len(cursor) <= 1024 or cursor in seen_cursors:
            raise EvidenceError('invalid_refund_cursor')
        seen_cursors.add(cursor)
    after = payment_state(get(path), binding)
    succeeded = sum(r['amount_minor'] for r in rows if r['status'] == 'succeeded')
    pending = sum(r['amount_minor'] for r in rows if r['status'] == 'pending')
    consistent = (before == after and after['refunded_minor'] is not None
                  and succeeded == after['refunded_minor'] and succeeded + pending <= after['paid_minor'])
    # A missing aggregate is unknown, not zero. Older refunds may be absent from
    # the list; a disagreement must never be treated as a confirmed refund.
    return {'account_id': binding.account_id, 'order_id': binding.order_id,
            'payment_id': binding.payment_id, 'test': binding.test, 'currency': 'RUB',
            'total_minor': binding.total_minor, **after, 'refunds': rows,
            'refunds_confirmed_minor': succeeded, 'refunds_pending_minor': pending,
            'reconciliation': 'verified' if consistent else 'unverified',
            'bank_settlement_status': 'unverified'}


def read_refund(get, binding, refund_id, expected_amount_minor):
    """Reconcile a provider-issued refund ID; never infer success from amount alone."""
    uuid_id(refund_id)
    if type(expected_amount_minor) is not int or not 0 < expected_amount_minor <= binding.total_minor:
        raise EvidenceError('invalid_expected_refund')
    snapshot = read_order(get, binding)
    row = refund_state(get('/refunds/' + refund_id), binding, refund_id)
    matches = [r for r in snapshot['refunds'] if r['refund_id'] == refund_id]
    verified = (snapshot['reconciliation'] == 'verified' and row['amount_minor'] == expected_amount_minor
                and matches == [row])
    return {'account_id': binding.account_id, 'order_id': binding.order_id,
            'payment_id': binding.payment_id, **row, 'currency': 'RUB', 'test': binding.test,
            'outcome': row['status'] if verified else 'unverified',
            'bank_settlement_status': 'unverified'}

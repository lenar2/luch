"""LUCH marketplace calculations on caller-supplied data only.

No provider, account, filesystem, network or transaction side effects. Monetary
amounts are Decimal internally; JSON-facing numerical outputs are decimal strings.
Expected scenario values are not realized profits, actual prices, or forecasts
certified by a marketplace. Integrators retain the existing authority/envelope.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_CEILING, localcontext
from typing import Any, Sequence

Amount = Decimal | str | int | float
ZERO = Decimal(0)
ONE = Decimal(1)


def _number(value: Amount, name: str, *, negative: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not result.is_finite() or (not negative and result < ZERO):
        raise ValueError(f"{name} must be finite" + ("" if negative else " and nonnegative"))
    # Bound processing of an individual value to ordinary decimal quantities.
    # This rejects rather than silently rounds out-of-contract input precision.
    if abs(result) > Decimal("1e15") or result.as_tuple().exponent < -12:
        raise ValueError(f"{name} exceeds numeric range or precision")
    return result


def _fraction(value: Amount, name: str) -> Decimal:
    result = _number(value, name)
    if result > ONE:
        raise ValueError(f"{name} must be a fraction in [0,1], not percent")
    return result


def _int(value: int, name: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < int(positive):
        raise ValueError(f"{name} must be {'positive' if positive else 'nonnegative'} integer")
    return value


def _sku(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("sku must be a nonempty string")
    return value


def _currency(value: str) -> str:
    if not isinstance(value, str) or len(value) != 3 or not value.isascii() or not value.isalpha():
        raise ValueError("currency must be an explicit three-letter currency code")
    return value.upper()


def _out(value: Decimal | None) -> str | None:
    if value is None:
        return None
    if not value:
        return "0"
    return format(value.normalize(), "f")


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _date(value: str) -> date:
    try:
        result = date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise ValueError("as_of/arrival dates must use YYYY-MM-DD") from exc
    if result.isoformat() != value:
        raise ValueError("date must use YYYY-MM-DD")
    return result


def _add_days(start: date, days: int) -> str | None:
    try:
        return (start + timedelta(days=days)).isoformat()
    except OverflowError:
        return None  # date outside representable calendar, not a concrete date


@dataclass(frozen=True)
class OrderEconomics:
    """Explicit modeled cost/revenue per placed order (one SKU, one currency).

    Rates are fractions. Revenue is refunded fully on a returned order; fees and
    modeled turnover taxes are charged on retained revenue (or use effective
    rates that match that basis). The original goods cost is incurred on each
    placed order, and only the explicitly supplied net returned-goods recovery
    value is credited for a return. Inputs may be None if unknown; never default
    missing expenses to zero. No jurisdiction-specific tax calculation.
    """

    sku: str
    currency: str
    sale_price: Amount | None
    goods_cost: Amount | None
    commission_rate: Amount | None
    tax_rate: Amount | None
    outbound_logistics: Amount | None
    ads_cost: Amount | None
    other_cost: Amount | None
    return_rate: Amount | None
    return_logistics: Amount | None
    goods_recovery_on_return: Amount | None


_COST_FIELDS = (
    "goods_cost", "commission_rate", "tax_rate", "outbound_logistics", "ads_cost",
    "other_cost", "return_rate", "return_logistics", "goods_recovery_on_return",
)
_RATE_FIELDS = {"commission_rate", "tax_rate", "return_rate"}


def _economics_inputs(data: OrderEconomics, *, need_price: bool) -> tuple[dict[str, Decimal], list[str]]:
    _sku(data.sku)
    _currency(data.currency)
    fields = (*_COST_FIELDS, "sale_price") if need_price else _COST_FIELDS
    numbers: dict[str, Decimal] = {}
    missing = []
    for field in fields:
        value = getattr(data, field)
        if value is None:
            missing.append(field)
        else:
            numbers[field] = (_fraction if field in _RATE_FIELDS else _number)(value, field)
    if "goods_cost" in numbers and "goods_recovery_on_return" in numbers:
        if numbers["goods_recovery_on_return"] > numbers["goods_cost"]:
            raise ValueError("goods recovery cannot exceed original goods cost")
    return numbers, missing


def _economics_base(n: dict[str, Decimal]) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    r = n["return_rate"]
    net_goods = n["goods_cost"] - r * n["goods_recovery_on_return"]
    net_reverse = r * n["return_logistics"]
    cost = net_goods + net_reverse + n["outbound_logistics"] + n["ads_cost"] + n["other_cost"]
    return ONE - r, net_goods, net_reverse, cost


def unit_economics(data: OrderEconomics) -> dict[str, Any]:
    """F385: modeled expected unit economics per placed order."""
    n, missing = _economics_inputs(data, need_price=True)
    result: dict[str, Any] = {"sku": data.sku, "currency": _currency(data.currency), "basis": "expected_per_placed_order"}
    if missing:
        return {**result, "status": "incomplete", "missing_fields": missing, "profit": None, "margin": None}
    with localcontext() as ctx:
        ctx.prec = 40
        retained, goods, reverse, fixed = _economics_base(n)
        revenue = n["sale_price"] * retained
        commission = revenue * n["commission_rate"]
        tax = revenue * n["tax_rate"]
        total_cost = fixed + commission + tax
        profit = revenue - total_cost
        return {
            **result, "status": "modeled", "retained_revenue": _out(revenue),
            "costs": {"net_goods": _out(goods), "commission": _out(commission), "tax": _out(tax),
                      "outbound_logistics": _out(n["outbound_logistics"]), "return_logistics_expected": _out(reverse),
                      "advertising": _out(n["ads_cost"]), "other": _out(n["other_cost"])},
            "total_cost": _out(total_cost), "profit": _out(profit),
            "margin": _out(profit / revenue) if revenue else None,
            "margin_basis": "retained_revenue", "margin_unknown_reason": None if revenue else "zero_retained_revenue",
        }


@dataclass(frozen=True)
class ProcurementScenario:
    name: str
    quantity: int
    supplier_unit_price: Amount | None
    shipping_total: Amount | None
    other_landed_cost_total: Amount | None
    lead_days: int | None


def procurement_scenarios(*, sku: str, currency: str, as_of: str, cash_budget: Amount | None,
                          scenarios: Sequence[ProcurementScenario]) -> dict[str, Any]:
    """F386: compare caller-described supplier scenarios; no purchase or recommendation."""
    _sku(sku)
    code = _currency(currency)
    start = _date(as_of)
    budget = None if cash_budget is None else _number(cash_budget, "cash_budget")
    rows = []
    seen = set()
    for scenario in scenarios:
        if not scenario.name.strip() or scenario.name in seen:
            raise ValueError("scenario names must be nonempty and unique")
        seen.add(scenario.name)
        qty = _int(scenario.quantity, "quantity", positive=True)
        lead = None if scenario.lead_days is None else _int(scenario.lead_days, "lead_days")
        missing = [k for k in ("supplier_unit_price", "shipping_total", "other_landed_cost_total", "lead_days")
                   if getattr(scenario, k) is None]
        n = {k: _number(getattr(scenario, k), k) for k in ("supplier_unit_price", "shipping_total", "other_landed_cost_total")
             if getattr(scenario, k) is not None}
        total = None if len(n) != 3 else qty * n["supplier_unit_price"] + n["shipping_total"] + n["other_landed_cost_total"]
        rows.append({"name": scenario.name, "quantity": qty, "status": "incomplete" if missing else "modeled",
                     "missing_fields": missing, "landed_total": _out(total),
                     "landed_unit_cost": None if total is None else _out(total / qty),
                     "arrival_date": None if lead is None else _add_days(start, lead),
                     "fits_cash_budget": None if total is None or budget is None else total <= budget,
                     "budget_remaining": None if total is None or budget is None else _out(budget - total)})
    return {"sku": sku, "currency": code, "as_of": as_of, "cash_budget": _out(budget), "scenarios": rows,
            "landed_cost_note": "Supplier price + total shipping + other landed costs; subsequent selling costs excluded"}


def price_corridor(data: OrderEconomics, *, target_margin: Amount, price_tick: Amount,
                   maximum_price: Amount | None) -> dict[str, Any]:
    """F394: break-even and target-margin price floors for the explicit F385 model."""
    n, missing = _economics_inputs(data, need_price=False)
    target = _fraction(target_margin, "target_margin")
    tick = _number(price_tick, "price_tick")
    if tick == ZERO:
        raise ValueError("price_tick must be positive")
    ceiling = None if maximum_price is None else _number(maximum_price, "maximum_price")
    result: dict[str, Any] = {"sku": data.sku, "currency": _currency(data.currency), "target_margin": _out(target),
                              "margin_basis": "retained_revenue", "maximum_price": _out(ceiling),
                              "price_tick": _out(tick)}
    if missing:
        return {**result, "status": "incomplete", "missing_fields": missing, "break_even_price": None,
                "minimum_target_price": None, "corridor_feasible": None}
    with localcontext() as ctx:
        ctx.prec = 40
        retained, _, _, fixed = _economics_base(n)
        retained_after_fees = ONE - n["commission_rate"] - n["tax_rate"]
        break_den = retained * retained_after_fees
        target_den = retained * (retained_after_fees - target)
        # A nonpositive denominator cannot substantiate a positive-revenue
        # economic floor; even zero fixed costs would need explicit treatment.
        def rounded_floor(den: Decimal) -> Decimal | None:
            if den <= ZERO:
                return None
            floor = Decimal(_ceil(fixed / den / tick)) * tick
            # Validate the inequality with the actual retained-revenue basis
            # to avoid undershooting at a tick boundary after division.
            if floor * den < fixed:
                floor += tick
            return max(tick, floor)

        break_even = rounded_floor(break_den)
        required = rounded_floor(target_den)
        usable_ceiling = None if ceiling is None else (ceiling // tick) * tick
        feasible = False if required is None else None if usable_ceiling is None else required <= usable_ceiling
        return {**result, "status": "modeled" if required is not None else "unattainable_under_model",
                "break_even_price": _out(break_even), "minimum_target_price": _out(required),
                "maximum_price_on_tick": _out(usable_ceiling), "corridor_feasible": feasible,
                "reason": "nonpositive_retained_margin_factor" if required is None else
                          "maximum_below_floor" if feasible is False else
                          "maximum_not_provided" if ceiling is None else None}


@dataclass(frozen=True)
class SkuSeries:
    sku: str
    contribution: Amount | None
    period_units: Sequence[Amount | None]


def assortment_abc_xyz(rows: Sequence[SkuSeries], *, currency: str, contribution_basis: str,
                       abc_a: Amount = "0.80", abc_b: Amount = "0.95", xyz_x: Amount = "0.10",
                       xyz_y: Amount = "0.25") -> dict[str, Any]:
    """F400: contribution ABC plus population coefficient-of-variation XYZ.

    Input periods must have equal durations and be comparable across SKUs. A SKU
    crossing an ABC threshold stays in the class of its share-before-add, so the
    largest SKU is always A. Negative and zero contributions are separate, not
    implicitly included in the positive-pool denominator. Missing contribution
    prevents issuance of all ABC classes; missing observations prevent that XYZ.
    """
    code = _currency(currency)
    if contribution_basis not in {"revenue", "net_profit", "gross_profit"}:
        raise ValueError("contribution_basis must state revenue, net_profit or gross_profit")
    a, b = _fraction(abc_a, "abc_a"), _fraction(abc_b, "abc_b")
    x, y = _number(xyz_x, "xyz_x"), _number(xyz_y, "xyz_y")
    if not ZERO < a < b < ONE or not ZERO < x < y:
        raise ValueError("classification thresholds must be strictly increasing")
    seen: set[str] = set()
    data: dict[str, tuple[Decimal | None, list[Decimal | None]]] = {}
    for row in rows:
        sku = _sku(row.sku)
        if sku in seen:
            raise ValueError("duplicate sku")
        seen.add(sku)
        contribution = None if row.contribution is None else _number(row.contribution, "contribution", negative=True)
        if contribution_basis == "revenue" and contribution is not None and contribution < ZERO:
            raise ValueError("revenue contribution must not be negative")
        units = [None if u is None else _number(u, "period_units") for u in row.period_units]
        data[sku] = (contribution, units)
    if len({len(v[1]) for v in data.values()}) > 1:
        raise ValueError("series must represent the same number of equal-duration periods")
    missing = [sku for sku, (c, _) in data.items() if c is None]
    pool = sum((c for c, _ in data.values() if c is not None and c > ZERO), ZERO)
    ranked = sorted(((sku, c) for sku, (c, _) in data.items() if c is not None and c > ZERO),
                    key=lambda z: (-z[1], z[0]))
    abc: dict[str, tuple[str, Decimal, Decimal]] = {}
    with localcontext() as ctx:
        ctx.prec = 40
        acc = ZERO
        if not missing:
            for sku, c in ranked:
                share_before = acc / pool
                acc += c
                abc[sku] = ("A" if share_before < a else "B" if share_before < b else "C", c / pool, acc / pool)
        result = []
        for sku, contribution in data.items():
            c, series = contribution
            stats = abc.get(sku)
            abc_class = None if missing else stats[0] if stats else "nonpositive"
            cv = None
            reason = None
            if len(series) < 2:
                reason = "at_least_two_periods_required"
            elif any(v is None for v in series):
                reason = "missing_period_observations"
            else:
                measured = [v for v in series if v is not None]
                mean = sum(measured, ZERO) / len(measured)
                if mean == ZERO:
                    reason = "zero_mean_demand"
                else:
                    var = sum(((v - mean) ** 2 for v in measured), ZERO) / len(measured)
                    cv = var.sqrt() / mean
            result.append({"sku": sku, "contribution": _out(c), "abc_class": abc_class,
                           "positive_share": None if stats is None else _out(stats[1]),
                           "positive_cumulative_share": None if stats is None else _out(stats[2]),
                           "xyz_class": None if cv is None else "X" if cv <= x else "Y" if cv <= y else "Z",
                           "coefficient_variation": _out(cv), "xyz_unknown_reason": reason})
    return {"currency": code, "contribution_basis": contribution_basis, "positive_pool": _out(pool) if not missing else None,
            "abc_missing_skus": missing, "abc_thresholds": [_out(a), _out(b)], "xyz_thresholds": [_out(x), _out(y)],
            "rows": result}


@dataclass(frozen=True)
class InventorySnapshot:
    sku: str
    currency: str
    as_of: str
    on_hand: Amount | None  # effective usable units, not reserved/defective
    unit_landed_cost: Amount | None
    period_units: Sequence[Amount | None]  # observed sales/demand units per equal-duration period
    days_per_period: int


def _inventory(data: InventorySnapshot) -> tuple[date, Decimal | None, Decimal | None, Decimal | None, list[str]]:
    _sku(data.sku)
    _currency(data.currency)
    start = _date(data.as_of)
    days = _int(data.days_per_period, "days_per_period", positive=True)
    on_hand = None if data.on_hand is None else _number(data.on_hand, "on_hand")
    unit_cost = None if data.unit_landed_cost is None else _number(data.unit_landed_cost, "unit_landed_cost")
    periods = [None if v is None else _number(v, "period_units") for v in data.period_units]
    demand = None
    if periods and all(v is not None for v in periods):
        demand = sum((v for v in periods if v is not None), ZERO) / (len(periods) * days)
    missing = [k for k, v in (("on_hand", on_hand), ("unit_landed_cost", unit_cost), ("period_units", demand)) if v is None]
    return start, on_hand, unit_cost, demand, missing


def inventory_forecast(data: InventorySnapshot, *, horizon_days: int) -> dict[str, Any]:
    """F401: baseline linear demand scenario with no future receipts or seasonality."""
    horizon = _int(horizon_days, "horizon_days", positive=True)
    start, stock, cost, rate, missing = _inventory(data)
    result: dict[str, Any] = {"sku": data.sku, "currency": _currency(data.currency), "as_of": data.as_of,
                              "status": "incomplete" if missing else "modeled", "missing_fields": missing,
                              "daily_observed_rate": _out(rate), "horizon_days": horizon,
                              "model": "constant_observed_rate_no_future_receipts"}
    if stock is None or rate is None:
        return {**result, "demand_horizon": None, "stockout_date": None, "days_cover": None,
                "shortage_units": None, "excess_units": None, "capital_at_cost": _out(stock * cost) if stock is not None and cost is not None else None,
                "excess_capital_at_cost": None}
    demand = rate * horizon
    days_cover = stock / rate if rate else None
    stockout = _add_days(start, _ceil(days_cover)) if days_cover is not None else None
    excess = max(ZERO, stock - demand)
    return {**result, "demand_horizon": _out(demand), "stockout_date": stockout, "days_cover": _out(days_cover),
            "shortage_units": _out(max(ZERO, demand - stock)), "excess_units": _out(excess),
            "capital_at_cost": _out(stock * cost) if cost is not None else None,
            "excess_capital_at_cost": _out(excess * cost) if cost is not None else None,
            "coverage_note": "Projected depletion date at constant demand; zero historical rate is not proof of no future demand"}


@dataclass(frozen=True)
class InboundReceipt:
    arrival_date: str
    quantity: Amount


def replenishment_scenario(data: InventorySnapshot, *, lead_days: int, review_days: int, safety_days: int,
                           pack_size: int, minimum_order: int, confirmed_inbound: Sequence[InboundReceipt],
                           cash_budget: Amount | None) -> dict[str, Any]:
    """F402: reorder timing/quantity scenario, no purchase or inventory mutation.

    Receipts are actual caller-confirmed future quantities at start-of-day.
    Find next threshold crossing from the known inbound schedule without a daily
    loop. Estimate order quantity at that date for lead+review+safety demand,
    counting inbound due by its planned arrival. If stock would run out before
    delivery, expose that shortage as a separate risk; ordering cannot repair it.
    """
    lead = _int(lead_days, "lead_days")
    review = _int(review_days, "review_days", positive=True)
    safe = _int(safety_days, "safety_days")
    pack = _int(pack_size, "pack_size", positive=True)
    minimum = _int(minimum_order, "minimum_order")
    budget = None if cash_budget is None else _number(cash_budget, "cash_budget")
    start, stock, cost, rate, missing = _inventory(data)
    inbound: dict[int, Decimal] = {}
    for item in confirmed_inbound:
        offset = (_date(item.arrival_date) - start).days
        if offset < 0:
            raise ValueError("confirmed inbound arrival precedes as_of; reconcile effective stock first")
        inbound[offset] = inbound.get(offset, ZERO) + _number(item.quantity, "inbound.quantity")
    result: dict[str, Any] = {"sku": data.sku, "currency": _currency(data.currency), "as_of": data.as_of,
                              "status": "incomplete" if missing else "modeled", "missing_fields": missing,
                              "daily_observed_rate": _out(rate), "lead_days": lead, "review_days": review,
                              "safety_days": safe, "pack_size": pack, "minimum_order": minimum,
                              "cash_budget": _out(budget), "model": "constant_rate_confirmed_receipts_start_of_day"}
    if stock is None or rate is None:
        return {**result, "next_order_date": None, "quantity": None, "purchase_cost_at_current_landed_basis": None,
                "fits_cash_budget": None, "shortage_before_delivery_units": None}
    if rate == ZERO:
        return {**result, "next_order_date": None, "quantity": 0, "purchase_cost_at_current_landed_basis": "0",
                "fits_cash_budget": None if budget is None else True, "shortage_before_delivery_units": "0",
                "reason": "no_positive_observed_rate"}
    threshold = rate * (lead + safe)
    events = sorted(inbound.items())
    day, balance = 0, stock + inbound.get(0, ZERO)
    for event_day, amount in events:
        if event_day == 0:
            continue
        crossing = day + max(0, _ceil((balance - threshold) / rate))
        if crossing < event_day:
            break
        balance = max(ZERO, balance - rate * (event_day - day)) + amount
        day = event_day
    order_day = day + max(0, _ceil((balance - threshold) / rate))
    order_stock = max(ZERO, balance - rate * (order_day - day))
    delivery_day = order_day + lead
    horizon = lead + safe + review
    # Include receipts after the order date through lead-day arrival. Do not
    # count unconfirmed or later supply; it can be modeled as a separate case.
    in_lead = [(d, q) for d, q in events if order_day < d <= delivery_day]
    projected, unmet, last = order_stock, ZERO, order_day
    for event_day, qty in in_lead:
        needed = rate * (event_day - last)
        unmet += max(ZERO, needed - projected)
        projected = max(ZERO, projected - needed) + qty
        last = event_day
    needed = rate * (delivery_day - last)
    unmet += max(ZERO, needed - projected)
    projected = max(ZERO, projected - needed)
    # At receipt, stock covering review + safety days is the target. Past lost
    # demand is separately reported and is not placed into a fake backorder.
    need = max(ZERO, rate * (review + safe) - projected)
    quantity = 0 if need == ZERO else _ceil(max(need, Decimal(minimum)) / pack) * pack
    purchase_cost = None if cost is None and quantity else Decimal(quantity) * (cost or ZERO)
    return {**result, "next_order_date": _add_days(start, order_day), "planned_arrival_date": _add_days(start, delivery_day),
            "reorder_point_units": _out(threshold), "target_coverage_days": horizon,
            "expected_stock_on_order_date": _out(order_stock), "expected_stock_on_delivery_before_new_order": _out(projected),
            "shortage_before_delivery_units": _out(unmet), "quantity": quantity,
            "purchase_cost_at_current_landed_basis": _out(purchase_cost),
            "fits_cash_budget": None if purchase_cost is None or budget is None else purchase_cost <= budget,
            "purchase_cost_note": "Uses supplied current landed cost, not a supplier quote; no budget is inferred or spent"}

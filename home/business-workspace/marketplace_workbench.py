"""Human-operated, offline workspace for six existing SKU calculation functions."""
from __future__ import annotations

import json
import sys
from dataclasses import fields
from decimal import Decimal
from marketplace_calculations import (
    OrderEconomics, ProcurementScenario, SkuSeries, InventorySnapshot, InboundReceipt,
    unit_economics, procurement_scenarios, price_corridor, assortment_abc_xyz,
    inventory_forecast, replenishment_scenario,
)

def obj(value, required, optional=()):
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"Missing fields: {sorted(missing)}; unexpected fields: {sorted(extra)}")
    return value

def record(cls, value):
    return cls(**obj(value, [f.name for f in fields(cls)]))

def records(cls, value):
    if not isinstance(value, list):
        raise ValueError("Expected a JSON array")
    return [record(cls, item) for item in value]

def run_unit(data):
    return unit_economics(record(OrderEconomics, data))

def run_procurement(data):
    args = obj(data, ("sku", "currency", "as_of", "cash_budget", "scenarios"))
    return procurement_scenarios(
        sku=args["sku"], currency=args["currency"], as_of=args["as_of"],
        cash_budget=args["cash_budget"], scenarios=records(ProcurementScenario, args["scenarios"]),
    )

def run_price(data):
    args = obj(data, ("data", "target_margin", "price_tick", "maximum_price"))
    return price_corridor(
        record(OrderEconomics, args["data"]), target_margin=args["target_margin"],
        price_tick=args["price_tick"], maximum_price=args["maximum_price"],
    )

def run_assortment(data):
    args = obj(data, ("rows", "currency", "contribution_basis"), ("abc_a", "abc_b", "xyz_x", "xyz_y"))
    limits = {name: args[name] for name in ("abc_a", "abc_b", "xyz_x", "xyz_y") if name in args}
    return assortment_abc_xyz(
        records(SkuSeries, args["rows"]), currency=args["currency"],
        contribution_basis=args["contribution_basis"], **limits,
    )

def run_inventory(data):
    args = obj(data, ("data", "horizon_days"))
    return inventory_forecast(record(InventorySnapshot, args["data"]), horizon_days=args["horizon_days"])

def run_replenishment(data):
    args = obj(data, ("data", "lead_days", "review_days", "safety_days", "pack_size",
                      "minimum_order", "confirmed_inbound", "cash_budget"))
    return replenishment_scenario(
        record(InventorySnapshot, args["data"]), lead_days=args["lead_days"],
        review_days=args["review_days"], safety_days=args["safety_days"], pack_size=args["pack_size"],
        minimum_order=args["minimum_order"],
        confirmed_inbound=records(InboundReceipt, args["confirmed_inbound"]),
        cash_budget=args["cash_budget"],
    )

# Fixed examples document the existing argument shapes. They never run automatically.
ORDER = {
    "sku": "SKU-1", "currency": "USD", "sale_price": "100", "goods_cost": "30",
    "commission_rate": "0.10", "tax_rate": "0.05", "outbound_logistics": "8",
    "ads_cost": "5", "other_cost": "2", "return_rate": "0.10",
    "return_logistics": "4", "goods_recovery_on_return": "20",
}
INVENTORY = {
    "sku": "SKU-1", "currency": "USD", "as_of": "2026-12-07", "on_hand": "50",
    "unit_landed_cost": "2", "period_units": ["70", "70"], "days_per_period": 7,
}
MENU = (
    ("F385", "SKU unit economics", "Юнит-экономика SKU", run_unit, ORDER),
    ("F386", "Procurement scenarios", "Сценарии закупки", run_procurement, {
        "sku": "SKU-1", "currency": "USD", "as_of": "2026-12-07", "cash_budget": "120",
        "scenarios": [{"name": "Supplier A", "quantity": 10, "supplier_unit_price": "8",
                       "shipping_total": "15", "other_landed_cost_total": "5", "lead_days": 3}],
    }),
    ("F394", "Price corridor", "Ценовой коридор", run_price, {
        "data": ORDER, "target_margin": "0.20", "price_tick": "1", "maximum_price": "100",
    }),
    ("F400", "Assortment ABC/XYZ", "ABC/XYZ-анализ ассортимента", run_assortment, {
        "rows": [{"sku": "SKU-1", "contribution": "100", "period_units": ["10", "12"]}],
        "currency": "USD", "contribution_basis": "net_profit",
    }),
    ("F401", "Inventory forecast", "Прогноз остатков", run_inventory, {
        "data": INVENTORY, "horizon_days": 7,
    }),
    ("F402", "Replenishment scenario", "Сценарий пополнения", run_replenishment, {
        "data": INVENTORY, "lead_days": 3, "review_days": 7, "safety_days": 1,
        "pack_size": 5, "minimum_order": 5, "confirmed_inbound": [],
        "cash_budget": "200",
    }),
)

def display(value):
    # JSON encoding protects the terminal from control characters contained in data.
    print(json.dumps(value, ensure_ascii=True, indent=2))

def main():
    ru = "--ru" in sys.argv
    def tr(en, russian):
        return russian if ru else en
    if "--help" in sys.argv:
        print("python3 -B home/business-workspace/marketplace_workbench.py [--ru]")
        return
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(tr("Open this workspace in an interactive local terminal.",
                 "Откройте рабочее пространство в локальном интерактивном терминале."))
        return
    print(tr("LUCH Marketplace Workspace · supplied SKU data, no provider actions",
             "LUCH Marketplace · расчёты по предоставленным SKU, без действий в сервисах"))
    while True:
        try:
            for index, (fid, en, russian, _, _) in enumerate(MENU, 1):
                print(f"{index}. {tr(en, russian)} · {fid}")
            choice = input(tr("Operation number, or q: ", "Номер операции, q — выход: ")).strip().lower()
            if choice == "q":
                return
            if choice not in tuple(str(i) for i in range(1, len(MENU) + 1)):
                continue
            fid, en, russian, handler, example = MENU[int(choice) - 1]
            print(tr("Example input (replace with your own supplied data):",
                     "Пример входных данных (замените своими данными):"))
            display(example)
            raw = input(tr("Paste one JSON object on a single line, b to go back: ",
                           "Вставьте один объект JSON одной строкой, b — назад: ")).strip()
            if raw.lower() == "q":
                return
            if raw.lower() == "b":
                continue
            try:
                data = json.loads(raw, parse_float=Decimal)
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object")
                display(handler(data))
            except (TypeError, ValueError, ArithmeticError, KeyError) as error:
                display({"ok": False, "error": str(error)})
        except (EOFError, KeyboardInterrupt):
            return

if __name__ == "__main__":
    main()

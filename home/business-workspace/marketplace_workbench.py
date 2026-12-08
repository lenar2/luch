"""Human-operated, offline workspace for seller economics and supplied evidence."""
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
from marketplace_evidence import (
    sku_mapping_review, fulfillment_model_compare, packing_list_draft,
    shipment_deadline_review, settlement_reconciliation, charge_discrepancy_review,
)
from marketplace_analytics import (
    seller_summary_review, visibility_snapshot_review, listing_experiment_review,
    promotion_margin_review, advertising_metrics_review, product_issue_review, shared_stock_review,
)
from marketplace_catalog import (
    niche_observation_review, product_comparison_review, keyword_cluster_review,
    listing_draft_review, listing_rejection_review, listing_keyword_review,
)
from marketplace_policy_evidence import (
    price_proposal_review, ad_budget_proposal_review, ad_spend_exception_review,
    supply_slot_preview, seller_order_status_review, seller_return_case_review,
    seller_health_snapshot_review, traffic_sales_evidence_review,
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
    ("F389", "Seller SKU mapping review", "Сопоставление SKU", sku_mapping_review, {
        "records": [{"platform": "market-a", "shop_ref": "shop-1", "record_ref": "record-1",
                     "seller_sku": "SKU-1", "barcode": "1234567890123", "variant_ref": "M",
                     "canonical_sku_ref": "catalog-1", "source_ref": "seller-report-1"}],
    }),
    ("F403", "Fulfillment cost comparison", "Сравнение схем отгрузки", fulfillment_model_compare, {
        "currency": "USD", "placed_orders": 100,
        "scenarios": [
            {"scenario_ref": "fbo-1", "platform": "market-a", "scheme": "FBO",
             "outbound_per_order": "5", "handling_per_order": "2", "storage_total": "50",
             "return_rate": "0.10", "return_logistics_per_return": "4", "other_total": "0",
             "delivery_days": "2", "source_ref": "fee-schedule-1", "risk_notes": ["supplied storage terms"]},
            {"scenario_ref": "fbs-1", "platform": "market-a", "scheme": "FBS",
             "outbound_per_order": "6", "handling_per_order": "1", "storage_total": "10",
             "return_rate": "0.10", "return_logistics_per_return": "3", "other_total": "0",
             "delivery_days": "3", "source_ref": "fee-schedule-2"},
        ],
    }),
    ("F406", "Packing-list draft", "Черновик упаковочного листа", packing_list_draft, {
        "shipment_ref": "shipment-1", "warehouse_ref": "warehouse-1", "document_date": "2026-12-07",
        "lines": [{"line_ref": "line-1", "order_ref": "order-1", "seller_sku": "SKU-1",
                   "barcode": "1234567890123", "quantity": 2}],
    }),
    ("F407", "Shipment deadline review", "Сроки отгрузки и исключения", shipment_deadline_review, {
        "as_of": "2026-12-07T12:00:00Z",
        "orders": [{"platform": "market-a", "shop_ref": "shop-1", "order_ref": "order-1",
                    "ship_by": "2026-12-07T10:00:00Z", "status": "open",
                    "confirmed_shipped_at": None, "exception_reason": "packing delayed",
                    "source_ref": "seller-orders-1"}],
    }),
    ("F411", "Seller payout reconciliation", "Сверка расходов и выплат", settlement_reconciliation, {
        "currency": "USD", "entries": [
            {"entry_ref": "entry-1", "payout_ref": "payout-1", "kind": "sale", "currency": "USD",
             "amount": "100", "source_ref": "sales-report-1"},
            {"entry_ref": "entry-2", "payout_ref": "payout-1", "kind": "commission", "currency": "USD",
             "amount": "10", "source_ref": "commission-report-1"}],
        "payouts": [{"payout_ref": "payout-1", "currency": "USD", "coverage_complete": True,
                     "reported_net": "90", "bank_received": "90", "provider_receipt_ref": "receipt-1",
                     "bank_receipt_ref": "bank-1"}],
    }),
    ("F412", "Seller charge discrepancy", "Проверка удержаний и тарифов", charge_discrepancy_review, {
        "currency": "USD", "tolerance": "0.01",
        "rules": [{"rule_ref": "rule-1", "kind": "commission", "currency": "USD", "method": "fraction",
                   "rate": "0.10", "valid_from": "2026-12-01", "valid_through": None,
                   "source_ref": "seller-terms-1"}],
        "charges": [{"charge_ref": "charge-1", "kind": "commission", "currency": "USD",
                     "charged_amount": "12", "observed_on": "2026-12-07", "rule_ref": "rule-1",
                     "basis_amount": "100", "basis_units": None, "source_ref": "charge-report-1"}],
    }),
    ("F381", "Seller summary review", "Сводка продавца", seller_summary_review, {
        "period_start": "2026-12-01", "period_end": "2026-12-07", "currency": "USD",
        "shops": [{"platform": "market-a", "shop_ref": "shop-1", "period_start": "2026-12-01",
                   "period_end": "2026-12-07", "currency": "USD", "orders": 50, "units": 52,
                   "gross_sales": "1000", "refunds": "50", "goods_cost": "400", "commission": "100",
                   "logistics": "80", "ads": "50", "other_cost": "20",
                   "coverage_complete": True, "source_ref": "seller-report-1"}],
    }),
    ("F392", "Listing visibility comparison", "Сравнение видимости карточек", visibility_snapshot_review, {
        "baseline_on": "2026-12-01", "current_on": "2026-12-07", "rows": [
            {"platform": "market-a", "shop_ref": "shop-1", "seller_sku": "SKU-1", "query": "coffee cup",
             "observed_on": "2026-12-01", "rank": 12, "indexed": True, "source_ref": "snapshot-1"},
            {"platform": "market-a", "shop_ref": "shop-1", "seller_sku": "SKU-1", "query": "coffee cup",
             "observed_on": "2026-12-07", "rank": 8, "indexed": True, "source_ref": "snapshot-2"},
        ],
    }),
    ("F393", "Listing experiment review", "Сравнение вариантов карточек", listing_experiment_review, {
        "experiments": [{"experiment_ref": "experiment-1", "platform": "market-a", "seller_sku": "SKU-1",
                         "period_start": "2026-12-01", "period_end": "2026-12-07",
                         "comparable": True, "randomized": True, "variants": [
                             {"variant_ref": "a", "role": "control", "impressions": 1000, "clicks": 80,
                              "click_attributed_orders": 10, "source_ref": "variant-a-report"},
                             {"variant_ref": "b", "role": "candidate", "impressions": 980, "clicks": 90,
                              "click_attributed_orders": 12, "source_ref": "variant-b-report"},
                         ]}],
    }),
    ("F396", "Promotion margin scenario", "Маржа акции", promotion_margin_review, {
        "baseline": ORDER, "promotion": {**ORDER, "sale_price": "90"}, "planned_placed_orders": 100,
    }),
    ("F397", "Advertising metrics review", "Рекламные метрики", advertising_metrics_review, {
        "currency": "USD", "rows": [{"platform": "market-a", "shop_ref": "shop-1", "campaign_ref": "campaign-1",
                                     "period_start": "2026-12-01", "period_end": "2026-12-07", "currency": "USD",
                                     "impressions": 1000, "clicks": 90, "click_attributed_orders": 10, "spend": "50",
                                     "attributed_sales": "400", "attribution_basis": "supplied click-attributed",
                                     "source_ref": "campaign-report-1", "query": "coffee cup"}],
    }),
    ("F410", "Product issue review", "Причины проблем товара", product_issue_review, {
        "records": [{"platform": "market-a", "shop_ref": "shop-1", "record_ref": "review-1",
                     "seller_sku": "SKU-1", "kind": "review", "reason_code": "packaging",
                     "observed_on": "2026-12-07", "source_ref": "review-export-1"}],
        "correction_catalog": [{"reason_code": "packaging", "area": "packaging",
                                "review_note": "Review supplied packaging specification", "source_ref": "quality-policy-1"}],
    }),
    ("F415", "Shared inventory review", "Сверка общих остатков", shared_stock_review, {
        "as_of": "2026-12-07T12:00:00Z", "allocations_complete": True, "open_orders_complete": True,
        "stock": [{"pool_ref": "warehouse-1", "canonical_sku_ref": "SKU-1", "on_hand": 20, "reserved": 3,
                   "coverage_complete": True, "source_ref": "stock-export-1"}],
        "allocations": [{"platform": "market-a", "shop_ref": "shop-1", "record_ref": "listing-1",
                         "pool_ref": "warehouse-1", "canonical_sku_ref": "SKU-1", "published_available": 10,
                         "source_ref": "listing-export-1"}],
        "open_orders": [{"platform": "market-a", "shop_ref": "shop-1", "order_ref": "order-1",
                         "line_ref": "line-1", "pool_ref": "warehouse-1", "canonical_sku_ref": "SKU-1",
                         "quantity": 2, "already_reserved": False, "source_ref": "order-export-1"}],
    }),
    ("F382", "Niche observations", "Спрос и конкуренция ниши", niche_observation_review, {
        "rows": [
            {"platform": "market-a", "niche_ref": "cups", "period_start": "2026-11-01", "period_end": "2026-11-30",
             "demand_basis": "supplied searches", "observed_demand": 3000, "active_offers": 150,
             "coverage_complete": True, "source_ref": "niche-report-1"},
            {"platform": "market-a", "niche_ref": "cups", "period_start": "2026-12-01", "period_end": "2026-12-07",
             "demand_basis": "supplied searches", "observed_demand": 840, "active_offers": 155,
             "coverage_complete": True, "source_ref": "niche-report-2"},
        ],
    }),
    ("F383", "Product metric comparison", "Сравнение товарных метрик", product_comparison_review, {
        "currency": "USD", "observed_on": "2026-12-07", "products": [
            {"platform": "market-a", "listing_ref": "listing-1", "product_ref": "product-1",
             "comparison_group": "cups-300ml", "currency": "USD", "observed_on": "2026-12-07",
             "price": "12", "visible_rank": 8, "rating": "4.6", "review_count": 40,
             "variant_count": 2, "source_ref": "product-report-1"},
        ],
    }),
    ("F384", "Keyword cluster review", "Кластеры товарных запросов", keyword_cluster_review, {
        "period_start": "2026-12-01", "period_end": "2026-12-07", "queries_nonoverlapping": True,
        "rows": [{"platform": "market-a", "query": "coffee cup", "cluster_ref": "cups",
                  "period_start": "2026-12-01", "period_end": "2026-12-07", "search_volume": 1000,
                  "competition_count": 80, "coverage_complete": True, "source_ref": "keyword-report-1"}],
    }),
    ("F387", "Listing draft and attribute review", "Черновик и характеристики карточки", listing_draft_review, {
        "platform": "market-a", "category_ref": "cups", "rules_ref": "category-rules-1",
        "title_max": 80, "description_max": 1000,
        "rules": [{"attribute_key": "color", "kind": "enum", "required": True,
                   "allowed_values": ["white", "blue"]}],
        "facts": [{"attribute_key": "color", "value": "white", "source_ref": "product-spec-1"}],
        "listing": {"seller_sku": "SKU-1", "title": "White cup", "description": "White cup.",
                    "attributes": {"color": "white"}},
    }),
    ("F390", "Listing rejection evidence", "Ошибки и дубли карточек", listing_rejection_review, {
        "listings": [{"platform": "market-a", "shop_ref": "shop-1", "listing_ref": "listing-1",
                      "seller_sku": "SKU-1", "source_ref": "catalog-export-1"}],
        "rejections": [{"platform": "market-a", "shop_ref": "shop-1", "listing_ref": "listing-1",
                        "receipt_ref": "rejection-1", "reason_code": "attribute_missing",
                        "attribute_key": "capacity", "source_ref": "rejection-report-1"}],
        "rule_notes": [{"platform": "market-a", "reason_code": "attribute_missing",
                        "review_note": "Review the supplied required-attribute rules", "rule_ref": "category-rules-1"}],
    }),
    ("F391", "Listing keyword and claim review", "Релевантность и достоверность текста", listing_keyword_review, {
        "platform": "market-a", "seller_sku": "SKU-1", "title": "White cup", "description": "A white cup.",
        "title_max": 80, "description_max": 1000,
        "approved_title_fragments": [{"text": "White coffee cup", "source_ref": "product-spec-1"}],
        "approved_description_fragments": [{"text": "White ceramic cup.", "source_ref": "product-spec-1"}],
        "queries": [{"phrase": "coffee cup", "search_volume": 1000,
                     "supported_by_product_fact": True, "source_ref": "keyword-report-1"}],
        "forbidden_claims": [{"phrase": "guaranteed best", "source_ref": "copy-policy-1"}],
    }),
    ("F395", "Price proposal review", "Проверка проекта изменения цены", price_proposal_review, {
        "economics": ORDER, "proposed_price": "95", "minimum_price": "80", "maximum_price": "110",
        "minimum_margin": "0.20", "available_stock": 50, "minimum_stock": 5, "policy_source_ref": "price-policy-1",
    }),
    ("F398", "Advertising budget proposal", "Проверка проекта рекламного бюджета", ad_budget_proposal_review, {
        "currency": "USD", "campaigns": [{"campaign_ref": "campaign-1", "current_spend": "50",
                                          "proposed_incremental_budget": "20", "total_budget_limit": "100",
                                          "proposed_bid": "0.80", "bid_limit": "1.00",
                                          "expected_net_margin": "0.25", "minimum_margin": "0.20",
                                          "policy_source_ref": "ad-policy-1", "source_ref": "ad-report-1"}],
    }),
    ("F399", "Observed advertising spend exception", "Отклонения расхода рекламы", ad_spend_exception_review, {
        "currency": "USD", "rows": [{"campaign_ref": "campaign-1", "period_start": "2026-12-01",
                                     "period_end": "2026-12-07", "observed_spend": "110", "window_limit": "100",
                                     "source_ref": "ad-report-1", "policy_source_ref": "ad-policy-1",
                                     "stop_receipt_ref": None}],
    }),
    ("F404", "Supply slot draft review", "Черновик поставки и слота склада", supply_slot_preview, {
        "supply_ref": "supply-1", "planned_date": "2026-12-10",
        "lines": [{"line_ref": "line-1", "seller_sku": "SKU-1", "quantity": 30}],
        "warehouse_options": [{"warehouse_ref": "warehouse-1", "slot_ref": "slot-1", "slot_date": "2026-12-10",
                               "capacity_units": 50, "available": True, "source_ref": "slot-report-1"}],
    }),
    ("F405", "Seller order status review", "История состояния заказов", seller_order_status_review, {
        "as_of": "2026-12-07T12:00:00Z",
        "orders": [{"platform": "market-a", "shop_ref": "shop-1", "order_ref": "order-1",
                    "expected_quantity": 2, "source_ref": "order-report-1"}],
        "events": [{"platform": "market-a", "shop_ref": "shop-1", "order_ref": "order-1",
                    "event_ref": "event-1", "observed_at": "2026-12-07T10:00:00Z",
                    "status": "packed", "quantity": 2, "source_ref": "status-report-1"}],
    }),
    ("F408", "Seller return evidence review", "Возвраты и документы продавца", seller_return_case_review, {
        "as_of": "2026-12-07", "cases": [{"case_ref": "return-1", "order_ref": "order-1", "seller_sku": "SKU-1",
                                          "opened_on": "2026-12-02", "status": "open", "deadline": "2026-12-10",
                                          "currency": "USD", "refund_amount": None, "refund_receipt_ref": None,
                                          "source_ref": "return-report-1",
                                          "required_documents": [{"kind": "return-evidence", "provided_ref": None}]}],
    }),
    ("F413", "Seller quality snapshot", "Состояние и уведомления продавца", seller_health_snapshot_review, {
        "as_of": "2026-12-07", "shops": [{"platform": "market-a", "shop_ref": "shop-1", "observed_on": "2026-12-07",
                                         "metrics": [{"metric_ref": "on-time-rate", "value": "0.92", "threshold": "0.95",
                                                      "direction": "at_least", "unit": "fraction", "source_ref": "quality-report-1",
                                                      "policy_source_ref": "quality-policy-1"}],
                                         "notices": [{"notice_ref": "notice-1", "status": "open", "due_on": "2026-12-10",
                                                      "source_ref": "notice-report-1"}]}],
    }),
    ("F414", "Traffic and sales evidence", "Связь трафика и продаж", traffic_sales_evidence_review, {
        "currency": "USD", "period_start": "2026-12-01", "period_end": "2026-12-07", "sales_coverage_complete": True,
        "channels": [{"channel_ref": "channel-1", "period_start": "2026-12-01", "period_end": "2026-12-07",
                      "clicks": 100, "spend": "50", "source_ref": "traffic-report-1"}],
        "sales": [{"sale_receipt_ref": "sale-1", "order_ref": "order-1", "currency": "USD", "observed_on": "2026-12-07",
                   "net_sales": "90", "explicit_channel_ref": "channel-1",
                   "attribution_evidence_ref": "association-1", "source_ref": "sales-report-1"}],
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

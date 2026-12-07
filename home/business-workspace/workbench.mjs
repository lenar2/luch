import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";
import { GETCOURSE_GC5_8_DESCRIPTORS, executeGetcourseGC5_8 } from "../app/core_getcourse_gc5_gc8.mjs";
import { PERSONAL_PA1_DESCRIPTORS, executePersonalPA1 } from "../app/core_personal_assistant_pa1.mjs";
import { FINANCIAL_FIN1_DESCRIPTORS, executeFinancialFIN1 } from "../app/core_financial_intelligence_fin1.mjs";
import { MARKETING_MKT1_DESCRIPTORS, executeMarketingMKT1 } from "../app/core_marketing_intelligence_mkt1.mjs";
import { REVENUE_REV1_DESCRIPTORS, executeRevenueREV1 } from "../app/core_revenue_decision_rev1.mjs";
import { REV2_DESCRIPTORS, executeREV2 } from "../app/core_revenue_policy_rev2.mjs";
import { IG1_DESCRIPTORS, executeInstagramIG1 } from "../app/core_instagram_analytics_ig1.mjs";
import { IG2_DESCRIPTORS, executeInstagramIG2 } from "../app/core_instagram_context_ig2.mjs";
import { KNOW1_DESCRIPTORS, executeKnowledgeKNOW1 } from "../app/core_knowledge_intelligence_know1.mjs";
import { IG3_DESCRIPTORS, executeInstagramIG3 } from "../app/core_instagram_ig3.mjs";
import { ORD1_DESCRIPTORS, executeOrdinaryORD1 } from "../app/core_ordinary_intelligence_ord1.mjs";
import { IG4_DESCRIPTORS, executeInstagramIG4 } from "../app/core_instagram_ig4.mjs";
import { INB1_DESCRIPTORS, executeInboxINB1 } from "../app/core_inbox_intelligence_inb1.mjs";
import { INB2_DESCRIPTORS, executeInboxINB2 } from "../app/core_inbox_intelligence_inb2.mjs";
import { INB3_DESCRIPTORS, executeInboxINB3 } from "../app/core_inbox_policy_inb3.mjs";
import { INB4_DESCRIPTORS, executeInboxINB4 } from "../app/core_inbox_media_evidence_inb4.mjs";
import { CRM7_DESCRIPTORS, executeCrmCRM7 } from "../app/core_crm_evidence_crm7.mjs";
import { CRM8_DESCRIPTORS, executeCrmCRM8 } from "../app/core_crm_stage_crm8.mjs";
import { CRM9_DESCRIPTORS, executeCrmCRM9 } from "../app/core_crm_intake_crm9.mjs";
import { IG5_DESCRIPTORS, executeInstagramIG5 } from "../app/core_instagram_referral_ig5.mjs";

import { GETCOURSE_DIAGNOSTICS_DESCRIPTORS, executeGetcourseDiagnostics } from "./education/core_getcourse_diagnostics.mjs";
import { GETCOURSE_LEARNING_DESCRIPTORS, executeGetcourseLearning } from "./education/core_getcourse_learning.mjs";
import { GETCOURSE_WEBINAR_DESCRIPTORS, executeGetcourseWebinar } from "./education/core_getcourse_webinar.mjs";
import { GETCOURSE_CURATOR_DESCRIPTORS, executeGetcourseCurator } from "./education/core_getcourse_curator.mjs";

import { CONTENT_DESCRIPTORS, executeContent } from "./content-crm/core_content_workflow.mjs";
import { CRM_FORECAST_DESCRIPTORS, executeCrmForecast } from "./content-crm/core_crm_forecast.mjs";
import { CRM_DEAL_INTELLIGENCE_DESCRIPTORS, executeCrmDealIntelligence } from "./content-crm/core_crm_deal_intelligence.mjs";
import { CRM_QUOTE_DESCRIPTORS, executeCrmQuote } from "./content-crm/core_crm_quote.mjs";
import { CRM_CUSTOMER_RETENTION_DESCRIPTORS, executeCrmCustomerRetention } from "./content-crm/core_crm_customer_retention.mjs";
import { CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS, executeCrmAllocationReconciliation } from "./content-crm/core_crm_allocation_reconciliation.mjs";

import { FORM_INTELLIGENCE_DESCRIPTORS, executeFormIntelligence } from "./office/core_form_intelligence.mjs";
import { PROJECT_PLAN_DESCRIPTORS, executeProjectPlan } from "./office/core_project_plan.mjs";

// This is an offline, operator-driven business workspace.
// No server, listener, tool registry, external provider, automation or agent API.
const domains = new Map([
  ["education", { en: "Courses, subscriptions and orders", ru: "Курсы, подписки и заказы", items: [] }],
  ["personal", { en: "Purchases, travel and services", ru: "Покупки, поездки и услуги", items: [] }],
  ["finance", { en: "Invoices, cash flow and tariffs", ru: "Счета, денежный поток и тарифы", items: [] }],
  ["marketing", { en: "Campaign and publication evidence", ru: "Кампании и публикации", items: [] }],
  ["revenue", { en: "Revenue and business decisions", ru: "Выручка и бизнес-решения", items: [] }],
  ["instagram", { en: "Owned Instagram content and analytics", ru: "Контент и аналитика Instagram", items: [] }],
  ["knowledge", { en: "Business records, tables and reusable notes", ru: "Бизнес-данные, таблицы и заметки", items: [] }],
  ["ordinary", { en: "Supplied opportunities and service receipts", ru: "Предоставленные возможности и квитанции", items: [] }],
  ["inbox", { en: "Customer support and inbox evidence", ru: "Поддержка и обращения", items: [] }],
  ["crm", { en: "CRM records and transaction evidence", ru: "CRM и подтверждения сделок", items: [] }]
]);
const menuNames = new Set();

function addBusinessSection(domain, descriptors, execute, names) {
  const target = domains.get(domain);
  const known = new Map(descriptors.map((descriptor) => [descriptor.name, descriptor]));
  if (!target) throw new Error("Unknown business section");
  for (const name of names) {
    const descriptor = known.get(name);
    if (!descriptor || descriptor.annotations?.readOnlyHint !== true ||
        descriptor.inputSchema?.type !== "object" || menuNames.has(name)) {
      throw new Error("Read-only business operation is unavailable: " + name);
    }
    menuNames.add(name);
    target.items.push(Object.freeze({
      name,
      title: descriptor.title ?? name,
      description: descriptor.description ?? "",
      schema: descriptor.inputSchema,
      apply: (data) => execute(name, data)
    }));
  }
}

// Explicit, fixed source bindings. Additional exports in any upstream module
// are not automatically surfaced. The Core registration functions are never used.
addBusinessSection("education", GETCOURSE_GC5_8_DESCRIPTORS, executeGetcourseGC5_8, [
  "getcourse_lesson_content_draft",
  "getcourse_lesson_view_review",
  "getcourse_certificate_record_review",
  "getcourse_lesson_question_evidence",
  "getcourse_school_comment_inbox_review",
  "getcourse_unpaid_order_review",
  "getcourse_checkout_diagnostics",
  "getcourse_duplicate_order_review",
  "getcourse_installment_schedule_review",
  "getcourse_partner_commission_review",
  "getcourse_subscription_renewal_review",
  "getcourse_failed_renewal_review",
  "getcourse_subscription_continuity_review",
  "getcourse_subscription_self_service_draft",
  "getcourse_subscription_plan_transition_draft",
  "getcourse_bundle_price_review",
  "getcourse_personal_promotion_review",
  "getcourse_prelaunch_checkout_review",
  "getcourse_paid_access_gap_review",
  "getcourse_refund_cancellation_review",
  "getcourse_group_membership_draft",
  "getcourse_mailing_draft_review",
  "getcourse_channel_customer_link_review",
  "getcourse_native_funnel_draft",
  "getcourse_native_process_draft",
  "getcourse_process_task_error_review"
]);
addBusinessSection("personal", PERSONAL_PA1_DESCRIPTORS, executePersonalPA1, [
  "personal_purchase_total_compare",
  "personal_cart_change_draft",
  "personal_checkout_handoff_review",
  "personal_order_delivery_review",
  "personal_route_transport_compare",
  "personal_lodging_stay_compare",
  "personal_local_service_compare",
  "personal_booking_change_draft",
  "personal_booking_receipt_review"
]);
addBusinessSection("finance", FINANCIAL_FIN1_DESCRIPTORS, executeFinancialFIN1, [
  "financial_invoice_draft",
  "financial_invoice_bank_reconciliation",
  "financial_invoice_reminder_draft",
  "financial_cashflow_budget_review",
  "financial_tariff_savings_compare",
  "financial_tariff_change_draft"
]);
addBusinessSection("marketing", MARKETING_MKT1_DESCRIPTORS, executeMarketingMKT1, [
  "marketing_campaign_effectiveness_review",
  "marketing_seo_page_audit",
  "marketing_keyword_evidence_review",
  "marketing_multichannel_publication_manifest",
  "marketing_multichannel_receipt_review"
]);
addBusinessSection("revenue", REVENUE_REV1_DESCRIPTORS, executeRevenueREV1, [
  "revenue_money_opportunity_radar",
  "revenue_content_outcome_map",
  "revenue_lost_money_radar",
  "revenue_experiment_review",
  "revenue_owner_priority_brief",
  "execution_economic_result_ledger"
]);
addBusinessSection("revenue", REV2_DESCRIPTORS, executeREV2, [
  "revenue_customer_evidence_map",
  "revenue_business_policy_review",
  "revenue_next_offer_draft"
]);
addBusinessSection("instagram", IG1_DESCRIPTORS, executeInstagramIG1, [
  "instagram_publication_link_manifest",
  "instagram_public_account_comparison",
  "instagram_hashtag_topic_review",
  "instagram_trend_evidence_review",
  "instagram_audience_aggregate_review",
  "instagram_engagement_funnel_review",
  "instagram_reel_retention_review",
  "instagram_story_sequence_review"
]);
addBusinessSection("instagram", IG2_DESCRIPTORS, executeInstagramIG2, [
  "instagram_incoming_content_context",
  "instagram_comment_classification_review",
  "instagram_complaint_priority_review",
  "instagram_ugc_permission_review",
  "instagram_draft_revision_review"
]);
addBusinessSection("knowledge", KNOW1_DESCRIPTORS, executeKnowledgeKNOW1, [
  "learning_method_card_capture",
  "learning_method_card_instantiate",
  "research_supplied_table_query",
  "research_supplied_table_aggregate",
  "execution_same_task_benchmark"
]);
addBusinessSection("instagram", IG3_DESCRIPTORS, executeInstagramIG3, [
  "instagram_conversation_entry_draft",
  "instagram_interactive_reply_draft",
  "instagram_conversation_goal_review",
  "instagram_brand_workspace_review",
  "instagram_content_experiment_review",
  "instagram_organic_paid_review"
]);
addBusinessSection("ordinary", ORD1_DESCRIPTORS, executeOrdinaryORD1, [
  "lead_supplied_opportunity_search",
  "lead_opportunity_fit_review",
  "automation_supplied_snapshot_monitor",
  "personal_call_intent_review",
  "personal_call_receipt_review"
]);
addBusinessSection("instagram", IG4_DESCRIPTORS, executeInstagramIG4, [
  "instagram_owned_media_trigger_review",
  "instagram_keyword_condition_review",
  "instagram_business_intent_review",
  "instagram_inbound_event_context_review"
]);
addBusinessSection("inbox", INB1_DESCRIPTORS, executeInboxINB1, [
  "inbox_business_availability_review",
  "inbox_sla_policy_review",
  "inbox_sla_escalation_review",
  "inbox_satisfaction_review",
  "inbox_repeated_knowledge_gap_review"
]);
addBusinessSection("inbox", INB2_DESCRIPTORS, executeInboxINB2, [
  "inbox_repeated_issue_review",
  "inbox_draft_continuity_preview",
  "inbox_verified_snippet_draft",
  "inbox_missed_call_followup_review"
]);
addBusinessSection("inbox", INB3_DESCRIPTORS, executeInboxINB3, [
  "inbox_queue_rule_review",
  "inbox_case_priority_review",
  "inbox_style_correction_card",
  "inbox_case_next_action_review"
]);
addBusinessSection("inbox", INB4_DESCRIPTORS, executeInboxINB4, [
  "inbox_translation_pair_review",
  "inbox_transcript_revision_review",
  "inbox_attachment_context_review"
]);
addBusinessSection("crm", CRM7_DESCRIPTORS, executeCrmCRM7, [
  "crm_support_sales_cohort_review",
  "crm_signature_receipt_review",
  "crm_meeting_evidence_brief",
  "crm_meeting_commitment_review"
]);
addBusinessSection("crm", CRM8_DESCRIPTORS, executeCrmCRM8, [
  "crm_stage_snapshot_report",
  "crm_literal_field_review",
  "crm_stage_event_review"
]);
addBusinessSection("crm", CRM9_DESCRIPTORS, executeCrmCRM9, [
  "crm_inbound_origin_review"
]);
addBusinessSection("instagram", IG5_DESCRIPTORS, executeInstagramIG5, [
  "instagram_direct_referral_asset_draft"
]);
addBusinessSection("education", GETCOURSE_DIAGNOSTICS_DESCRIPTORS, executeGetcourseDiagnostics, [
  "getcourse_funnel_diagnostics",
  "getcourse_mailing_diagnostics"
]);
addBusinessSection("education", GETCOURSE_LEARNING_DESCRIPTORS, executeGetcourseLearning, [
  "getcourse_learning_progress",
  "getcourse_learning_inactivity_review"
]);
addBusinessSection("education", GETCOURSE_WEBINAR_DESCRIPTORS, executeGetcourseWebinar, [
  "getcourse_webinar_funnel_draft",
  "getcourse_webinar_reminder_draft"
]);
addBusinessSection("education", GETCOURSE_CURATOR_DESCRIPTORS, executeGetcourseCurator, [
  "getcourse_curator_queue_review",
  "getcourse_assignment_feedback_draft"
]);
addBusinessSection("instagram", CONTENT_DESCRIPTORS, executeContent, [
  "instagram_content_brand",
  "instagram_content_audit",
  "instagram_content_plan",
  "instagram_content_draft",
  "instagram_content_preflight",
  "instagram_content_export"
]);
addBusinessSection("crm", CRM_FORECAST_DESCRIPTORS, executeCrmForecast, [
  "crm_revenue_forecast",
  "crm_plan_risk"
]);
addBusinessSection("crm", CRM_DEAL_INTELLIGENCE_DESCRIPTORS, executeCrmDealIntelligence, [
  "crm_next_actions",
  "crm_deal_health",
  "crm_feedback_analytics"
]);
addBusinessSection("crm", CRM_QUOTE_DESCRIPTORS, executeCrmQuote, [
  "crm_quote_calculate",
  "crm_quote_policy_check",
  "crm_quote_draft"
]);
addBusinessSection("crm", CRM_CUSTOMER_RETENTION_DESCRIPTORS, executeCrmCustomerRetention, [
  "crm_customer_retention_risk",
  "crm_repeat_purchase_suggestions",
  "crm_cohort_retention_ltv"
]);
addBusinessSection("crm", CRM_ALLOCATION_RECONCILIATION_DESCRIPTORS, executeCrmAllocationReconciliation, [
  "crm_lead_allocation_recommendations",
  "crm_cross_source_reconciliation"
]);
addBusinessSection("knowledge", FORM_INTELLIGENCE_DESCRIPTORS, executeFormIntelligence, [
  "form_prepare_definition",
  "form_analyze_responses"
]);
addBusinessSection("knowledge", PROJECT_PLAN_DESCRIPTORS, executeProjectPlan, [
  "project_plan_review"
]);
for (const value of domains.values()) Object.freeze(value.items);

const locale = process.argv.includes("--ru") ? "ru" : "en";
const t = (en, ru) => locale === "ru" ? ru : en;
const encode = (value) => JSON.stringify(value, null, 2).replace(/[\u0080-\u009f\u2028\u2029]/g, (char) =>
  "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));

function promptObject(text) {
  const input = JSON.parse(text, (key, value) => {
    if (key === "__proto__" || key === "constructor" || key === "prototype") {
      throw new Error(t("Unsupported JSON field.", "Недопустимое поле JSON."));
    }
    return value;
  });
  if (input === null || typeof input !== "object" || Array.isArray(input)) {
    throw new Error(t("Supply one JSON object.", "Вставьте один объект JSON."));
  }
  return input;
}

function indexOfChoice(value, length) {
  if (!/^[1-9][0-9]*$/.test(value)) return -1;
  const number = Number(value);
  return Number.isSafeInteger(number) && number <= length ? number - 1 : -1;
}

async function main() {
  if (process.argv.includes("--help")) {
    stdout.write("LUCH Business Workspace\nnode home/business-workspace/workbench.mjs [--ru]\n");
    return;
  }
  if (!stdin.isTTY || !stdout.isTTY) {
    stdout.write(t("Open this workspace in an interactive local terminal.\n",
      "Откройте рабочее пространство в локальном интерактивном терминале.\n"));
    process.exitCode = 1;
    return;
  }

  const rl = createInterface({ input: stdin, output: stdout });
  let closed = false;
  rl.on("close", () => { closed = true; });
  rl.on("SIGINT", () => rl.close());
  const ask = async (label) => {
    if (closed) return null;
    try {
      return (await rl.question(label)).trim();
    } catch (error) {
      if (closed || error?.code === "ERR_USE_AFTER_CLOSE") return null;
      throw error;
    }
  };
  const sections = [...domains.values()].filter((section) => section.items.length > 0);
  const quit = (answer) => answer === null || answer.toLowerCase() === "q";
  try {
    stdout.write("\nLUCH Business Workspace · " + menuNames.size + " " +
      t("read-only operations", "операций с предоставленными данными") + "\n");
    stdout.write(t("Private local session. No provider actions, messages, payments or network requests.\n",
      "Локальный сеанс. Нет внешних действий, сообщений, платежей и запросов в сеть.\n"));
    while (!closed) {
      stdout.write("\n" + t("Choose a business section", "Выберите бизнес-раздел") + ":\n");
      sections.forEach((section, index) => {
        stdout.write(`${index + 1}. ${section[locale]} (${section.items.length})\n`);
      });
      const sectionChoice = await ask(t("Section number, or q to exit: ", "Номер раздела, q — выход: "));
      if (quit(sectionChoice)) break;
      const section = sections[indexOfChoice(sectionChoice, sections.length)];
      if (!section) continue;

      while (!closed) {
        stdout.write(`\n${section[locale]}\n`);
        section.items.forEach((entry, index) => {
          stdout.write(`${index + 1}. ${entry.title} · ${entry.name}\n`);
        });
        const choice = await ask(t("Operation number, b to go back, or q to exit: ",
          "Номер операции, b — назад, q — выход: "));
        if (quit(choice)) return;
        if (choice.toLowerCase() === "b") break;
        const entry = section.items[indexOfChoice(choice, section.items.length)];
        if (!entry) continue;

        stdout.write(`\n${entry.title}\n${entry.description}\n`);
        stdout.write(t("Expected input schema:\n", "Схема входных данных:\n"));
        stdout.write(encode(entry.schema) + "\n");
        const raw = await ask(t("Paste one JSON object on a single line (b to go back): ",
          "Вставьте один объект JSON одной строкой (b — назад): "));
        if (quit(raw)) return;
        if (raw.toLowerCase() === "b") continue;
        try {
          const supplied = promptObject(raw);
          // One explicit operator selection; no chained execution and no
          // automatic processing of instructions contained in the supplied data.
          const result = await entry.apply(supplied);
          stdout.write(encode(result) + "\n");
        } catch (error) {
          stdout.write(encode({ ok: false, error: String(error?.message ?? error) }) + "\n");
        }
      }
    }
  } finally {
    if (!closed) rl.close();
  }
}

await main();

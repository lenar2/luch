"""Manual local office documents and calendar evidence for operator-owned typed data."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from workbook_xlsx import create_xlsx, edit_row
from presentation_pptx import create_pptx, edit_slide
from document_docx import create_docx, edit_docx_block
from office_evidence import workbook_summary, calendar_snapshot_view, availability_review, meeting_draft
from local_business_drafts import product_visual_draft, consent_history_review, case_handoff_draft
from document_media import pdf_document_export, pdf_fillable_form_export, business_bar_chart, subtitle_file_export
from research_supplied_evidence import (business_source_evidence_normalize,
                                       business_object_evidence_review, business_metric_comparison)
from business_receipt_review import (message_quote_review, message_receipt_history_review,
                                     publication_queue_evidence_review, school_period_summary)
from supplied_binary_review import (attachment_metadata_review, pdf_supplied_text_review,
                                    docx_supplied_text_review, xlsx_supplied_cell_review,
                                    pptx_supplied_slide_review, image_crop_resize_export, wav_clip_export)
from meeting_minutes_local import meeting_minutes_docx
from business_progress import goal_progress_review, business_case_timeline_review
from business_sale_review import digital_sale_completion_review
from static_business_page import business_information_page_export
from business_provenance import cross_source_business_state_review, business_provenance_journal_export
from business_records import (company_record_edit, deal_record_edit, customer_task_record_edit,
                              pipeline_stage_definition_replace, customer_interaction_append,
                              conversation_deal_link_record)
from case_queue_records import case_queue_handoff_record, case_queue_snooze_record, case_workspace_view_export
from appointment_product_review import manager_appointment_choice, product_question_answer_document
from document_bundle import business_document_bundle_export
from school_catalog_records import school_catalog_structure_edit, school_offer_definition_edit, school_promotion_definition_edit
from proposal_return_documents import business_opportunity_proposal_draft, retail_return_credit_review
from conversation_archive import (supplied_conversation_index, supplied_conversation_history,
                                  conversation_draft_version_edit, conversation_local_metadata_edit,
                                  supplied_thread_literal_search, supplied_thread_inbound_delta)
from professional_account_archive import (professional_account_snapshot_review, professional_media_inventory_review,
                                          professional_publication_comment_review, professional_comment_reply_draft,
                                          professional_comment_moderation_record, professional_account_period_document)
from school_order_records import (school_order_record_workbench, school_payment_ledger_document,
                                  local_order_total_discrepancy_repair)
from local_business_organizer import (local_human_reminder_series_export, supplied_document_manifest_lookup,
                                      project_notebook_snapshot_edit)
from retail_variant_review import supplied_product_variant_comparison
from receipt_resource_records import exact_message_delivery_evidence, resource_delivery_consent_record
from school_customer_access_records import known_school_customer_record_view, school_local_access_record_edit
from local_voice_message import supplied_voice_transcription_draft
from selected_business_evidence_search import selected_business_text_evidence_search
from ordinary_task_cost_choice import ordinary_task_total_cost_choice
from commercial_inquiry_company import (inbound_business_inquiry_record, inbound_business_inquiry_fit_score,
                                       supplied_company_criteria_match, supplied_company_fact_evidence_merge)
from creator_portfolio_review import supplied_creator_portfolio_match
from crm_identity_cleanup import local_company_duplicate_review_merge, local_case_contact_link_remove
from business_quote_apps import business_quote_calculator_web_export, business_quote_calculator_ios_source_export
from inventory_event_workflow import local_inventory_event_workflow_apply
from ordinary_skill_jobs import ordinary_business_calculation_skill, local_quote_batch_advance
from selected_conversation_lifecycle import (selected_inbound_case_branch_review, selected_requested_check_in_sequence_review,
                                             selected_deferred_reply_readiness, instagram_follow_beta_availability_draft)
from commercial_document_workflow import (commercial_quote_workflow_plan, commercial_quote_workflow_advance,
                                          portable_commercial_document_state)

# No arbitrary input path, provider retrieval or executable document format.
# For binary processing the operator supplies explicit base64 bytes of supported types.
# A generated document may be saved by explicit operator choice to one new file.
ROOT = Path(__file__).resolve().parent
SHEET = {"sheets": [{"name": "Budget", "rows": [
    [{"type": "text", "value": "Revenue"}, {"type": "number", "value": 100, "format": "USD"}]
]}]}
SLIDE = {"background": "FFFFFF", "shapes": [
    {"kind": "text", "x": 40, "y": 45, "w": 850, "h": 100,
     "text": "Business review", "size": 28, "color": "143C43"}
]}
PRESENTATION = {"slides": [SLIDE]}
DOCUMENT = {"title": "Business review", "blocks": [
    {"kind": "heading", "level": 1, "text": "Summary"},
    {"kind": "paragraph", "text": "Supplied business results."},
    {"kind": "table", "rows": [["Metric", "Value"], ["Revenue", "100 USD"]]},
]}
RESEARCH = {
    "sources": [{"id": "report-a", "url": "https://example.com/report-a", "published_on": "2026-12-01"},
                {"id": "report-b", "url": "https://example.com/report-b", "published_on": "2026-12-01"}],
    "rows": [{"source_id": "report-a", "object_id": "product-a", "metric": "orders",
              "kind": "number", "value": "100", "unit": "orders", "observed_on": "2026-12-01"},
             {"source_id": "report-b", "object_id": "product-b", "metric": "orders",
              "kind": "number", "value": "120", "unit": "orders", "observed_on": "2026-12-01"}],
}
SAMPLE_EVENTS = [{"calendar_ref": "calendar-1", "event_ref": "meeting-1", "title": "Team meeting",
                  "start": "2026-12-07T10:00:00+07:00", "end": "2026-12-07T11:00:00+07:00",
                  "status": "confirmed", "blocking": True, "source_ref": "calendar-export-1"}]

SALE_RECORD = {"workspace_ref": "business-1", "sale_ref": "sale-1", "observed_at": "2026-12-08T10:00:00+07:00"}
PAYMENT_RECORD = {"workspace_ref": "business-1", "subject_kind": "invoice_payment", "subject_ref": "invoice-1",
                  "revision_ref": "settlement-1", "state": "posted", "reported_amount_minor": 2500, "currency": "USD"}

CRM_COMPANY = {"company_ref": "company-1", "name": "Example company",
               "source_ref": "company-export-1", "note": None}
CRM_STAGE = {"stage_ref": "stage-1", "label": "Discussion", "position": 1, "kind": "open"}
CRM_DEAL = {"deal_ref": "deal-1", "company_ref": "company-1", "stage_ref": "stage-1",
            "title": "Business service", "currency": "USD", "amount_minor": 25000,
            "expected_close_on": "2026-12-20", "source_ref": "deal-export-1"}
CRM_SNAPSHOT = {"schema": "luch.local-crm.snapshot.v1", "workspace_ref": "business-1",
                "revision": 0, "companies": [CRM_COMPANY], "stages": [CRM_STAGE],
                "deals": [CRM_DEAL], "tasks": [], "interactions": [], "case_links": []}

CASE_QUEUE = {"schema": "luch.local-case-queue.v1", "workspace_ref": "business-1",
              "workspace_kind": "business", "revision": 0,
              "cases": [{"case_ref": "case-1", "channel_ref": "channel-1", "thread_ref": "thread-1",
                         "title": "Business question", "state": "open", "owner_ref": "manager-1",
                         "snoozed_until": None, "source_ref": "supplied-case-1"}],
              "handoff_history": [], "snooze_history": []}

SCHOOL_PROGRAM = {"program_ref": "program-1", "title": "Course program", "summary": None, "state": "draft"}
SCHOOL_PRODUCT = {"product_ref": "product-1", "title": "Course product", "summary": None,
                  "program_refs": ["program-1"], "state": "draft"}
SCHOOL_OFFER = {"offer_ref": "offer-1", "product_ref": "product-1", "title": "Standard",
                "currency": "USD", "price_minor": 2500, "access_days": 30, "state": "draft"}
SCHOOL_CATALOG = {"schema": "luch.local-school-catalog.v1", "workspace_ref": "school-1", "revision": 0,
                  "programs": [SCHOOL_PROGRAM], "lessons": [], "products": [SCHOOL_PRODUCT],
                  "offers": [SCHOOL_OFFER], "promotions": []}

CONVERSATION_THREAD = {"channel_ref": "channel-1", "thread_ref": "thread-1", "title": "Supplied business discussion",
    "state": "open", "category_ref": None, "priority": "normal", "unread_count": 1,
    "history_coverage": "partial_supplied_export", "history_observed_at": "2026-12-08T10:00:00+07:00",
    "source_ref": "supplied-thread-1", "metadata_source_ref": "supplied-thread-metadata-1"}
CONVERSATION_ARCHIVE = {"schema": "luch.local-conversation-archive.v1", "workspace_ref": "business-1", "revision": 0,
    "threads": [CONVERSATION_THREAD],
    "messages": [{"channel_ref": "channel-1", "thread_ref": "thread-1", "message_ref": "message-1",
                  "revision_ref": "message-revision-1", "sent_at": "2026-12-08T09:30:00+07:00",
                  "direction": "inbound", "text": "Question about the service.", "source_ref": "supplied-message-1"}],
    "draft_versions": []}
PRO_ACCOUNT = {"workspace_ref": "business-1", "account_ref": "owned-professional-account-1"}

PRO_COMMENT_SNAPSHOT = {**PRO_ACCOUNT, "media_ref": "media-1", "as_of": "2026-12-08T12:00:00+07:00",
    "coverage_complete": False,
    "comments": [{**PRO_ACCOUNT, "media_ref": "media-1", "comment_ref": "comment-1", "parent_comment_ref": None,
        "created_at": "2026-12-08T09:00:00+07:00", "observed_at": "2026-12-08T10:00:00+07:00",
        "text": "Supplied comment text", "state": "visible", "source_ref": "supplied-comment-1"}]}

SCHOOL_ORDER = {"order_ref": "order-1", "currency": "USD", "created_on": "2026-12-08",
    "record_state": "confirmed_in_supplied_record", "lines": [{"line_ref": "line-1", "offer_ref": "offer-1",
    "description": "Supplied course order line", "quantity": 1, "unit_price_minor": 2500, "discount_minor": 0}],
    "additional_fee_minor": 0, "declared_total_minor": 2500, "source_ref": "supplied-order-record-1"}
ORDER_BOOK = {"schema": "luch.local-order-book.v1", "workspace_ref": "school-1", "revision": 0, "orders": [SCHOOL_ORDER]}

LOCAL_INQUIRY = {"schema": "luch.local-inbound-business-inquiry.v1", "workspace_ref": "business-1",
    "inquiry_ref": "inquiry-1", "revision": 1, "company_ref": "company-1",
    "received_at": "2026-12-08T09:00:00+07:00", "scope_summary": "Supplied service request",
    "requested_service_refs": ["service-1"], "budget_min_minor": 25000, "budget_max_minor": 50000,
    "currency": "USD", "required_by": "2026-12-20", "source_ref": "supplied-inquiry-1"}

QUOTE_APP = {"locale": "en", "title": "Project estimate", "currency": "USD", "minor_unit_digits": 2,
    "items": [{"item_ref": "service-1", "label": "Design", "unit_price_minor": 12500, "quantity": 1, "maximum_quantity": 20},
              {"item_ref": "service-2", "label": "Implementation", "unit_price_minor": 20000, "quantity": 2, "maximum_quantity": 20}]}

SELECTED_CASE_SCOPE = {"workspace_ref": "business-1", "case_ref": "case-1", "channel_ref": "channel-1", "thread_ref": "thread-1"}
SELECTED_CASE_EVENTS = [
    {**SELECTED_CASE_SCOPE, "event_ref": "event-1", "kind": "inbound_question",
     "occurred_at": "2026-12-08T09:00:00+07:00", "source_ref": "supplied-question-1"},
    {**SELECTED_CASE_SCOPE, "event_ref": "event-2", "kind": "human_response_recorded",
     "occurred_at": "2026-12-08T09:30:00+07:00", "source_ref": "supplied-response-1"},
    {**SELECTED_CASE_SCOPE, "event_ref": "event-3", "kind": "customer_requested_check_in",
     "occurred_at": "2026-12-08T10:00:00+07:00", "source_ref": "supplied-customer-request-1"},
]
LOCAL_COMMERCIAL_REQUEST = {"workspace_ref": "business-1", "project_ref": "project-1", "task_ref": "quote-task-1",
    "intent": {"kind": "text", "text": "prepare quote and proposal", "source_ref": "supplied-request-1"},
    "company_label": "Example company", "scope_note": "Design and implementation as specified in the quote.", "quote": QUOTE_APP}
LOCAL_COMMERCIAL_PLAN = {"schema": "luch.local-commercial-document-plan.v1", **LOCAL_COMMERCIAL_REQUEST}
LOCAL_COMMERCIAL_PLAN_SHA256 = "e38401f3052e1d348673e88cebb0acea142a4e46c6fa3f1b7a05f829ade69e6c"

def workbook(data):
    return data, create_xlsx(data), "xlsx"

def workbook_edit(data):
    if set(data) != {"spec", "sheet_name", "row_number", "cells"}:
        raise ValueError("Expected spec, sheet_name, row_number and cells")
    updated = edit_row(data["spec"], data["sheet_name"], data["row_number"], data["cells"])
    return updated, create_xlsx(updated), "xlsx"

def presentation(data):
    return data, create_pptx(data), "pptx"

def presentation_edit(data):
    if set(data) != {"spec", "index", "slide"}:
        raise ValueError("Expected spec, zero-based slide index and slide")
    updated, artifact = edit_slide(data["spec"], data["index"], data["slide"])
    return updated, artifact, "pptx"

def document(data):
    return data, create_docx(data), "docx"

def document_edit(data):
    if set(data) != {"spec", "index", "block"}:
        raise ValueError("Expected spec, zero-based block index and block")
    updated, artifact = edit_docx_block(data["spec"], data["index"], data["block"])
    return updated, artifact, "docx"

MENU = (
    ("F230", "Create, review examples or reuse a fixed ordinary calculation skill", "Создать, проверить примеры или переиспользовать локальный вычислительный навык", ordinary_business_calculation_skill, {
        "mode": "save", "workspace_ref": "business-1", "skill_ref": "quote-skill-1", "expected_revision": 0,
        "previous_card": None, "definition": {"kind": "quote_totals", "label": "USD quote calculation",
            "settings": {"currency": "USD", "minor_unit_digits": 2}},
    }),
    ("F231", "Advance a resumable parallel quote calculation batch", "Обработать и возобновить пакет расчётов смет", local_quote_batch_advance, {
        "workspace_ref": "business-1", "job_ref": "quote-batch-1",
        "quotes": [{"quote_ref": "quote-1", "revision_ref": "revision-1", "spec": QUOTE_APP},
                   {"quote_ref": "quote-2", "revision_ref": "revision-1", "spec": QUOTE_APP}],
        "checkpoint": None, "expected_revision": 0, "items_this_call": None,
    }),
    ("F265", "Review supplied Instagram Follow-to-DM beta availability and draft", "Учесть beta-доступность приветствия Instagram и черновик", instagram_follow_beta_availability_draft, {
        "workspace_ref": "business-1", "account_ref": "owned-professional-account-1", "connection_ref": "connection-1",
        "as_of": "2026-12-08T12:00:00+07:00", "availability_observations": [],
        "welcome_draft": {"revision_ref": "draft-revision-1", "text": "Welcome. Thanks for your interest.", "source_ref": "supplied-draft-1"},
    }),
    ("F270", "Evaluate selected inbound case branches and internal review times", "Разобрать ветки входящего обращения и время внутреннего разбора", selected_inbound_case_branch_review, {
        **SELECTED_CASE_SCOPE, "as_of": "2026-12-08T12:00:00+07:00", "history_complete": True,
        "events": SELECTED_CASE_EVENTS, "review_policy": {"response_review_delay_minutes": 30, "requested_check_in_review_delay_minutes": 120},
    }),
    ("F319", "Review a selected deferred reply draft against its supplied thread observation", "Проверить срок и актуальность отложенного черновика ответа", selected_deferred_reply_readiness, {
        **SELECTED_CASE_SCOPE, "as_of": "2026-12-08T12:00:00+07:00",
        "draft": {**SELECTED_CASE_SCOPE, "draft_ref": "draft-1", "revision": 1, "message": "Here is the information you requested.",
                  "created_at": "2026-12-08T10:00:00+07:00", "not_before": "2026-12-08T11:00:00+07:00",
                  "expected_latest_message_ref": "message-1", "anchor_inbound_ref": "message-1", "source_ref": "supplied-draft-1"},
        "thread_observation": {**SELECTED_CASE_SCOPE, "provider": "instagram", "observed_at": "2026-12-08T11:30:00+07:00",
            "coverage_complete": True, "state": "open", "latest_message_ref": "message-1", "latest_inbound_ref": "message-1",
            "latest_inbound_at": "2026-12-08T09:30:00+07:00", "source_ref": "supplied-thread-observation-1"},
    }),
    ("F337", "Review requested check-in steps and stop events", "Разобрать запрошенную клиентом последовательность внутренних проверок", selected_requested_check_in_sequence_review, {
        **SELECTED_CASE_SCOPE, "as_of": "2026-12-08T12:00:00+07:00", "history_complete": True, "events": SELECTED_CASE_EVENTS,
        "request_event_ref": "event-3", "requested_review_steps": [{"step_ref": "check-in-1",
            "requested_review_at": "2026-12-08T12:00:00+07:00", "purpose": "check_service_status", "request_source_ref": "supplied-customer-request-1"}],
        "completed_reviews": [],
    }),
    ("F417", "Compile a fixed quote-and-proposal request to executable local document stages", "Составить исполняемый локальный план сметы и предложения", commercial_quote_workflow_plan, LOCAL_COMMERCIAL_REQUEST),
    ("F429", "Advance a fixed commercial document workflow and render its actual package", "Выполнить локальный процесс сметы и предложения с сохранением контекста", commercial_quote_workflow_advance, {
        "plan": LOCAL_COMMERCIAL_PLAN, "expected_plan_sha256": LOCAL_COMMERCIAL_PLAN_SHA256,
        "checkpoint": None, "expected_revision": 0, "steps_this_call": None,
    }),
    ("F435", "Export or import an exact portable local commercial task checkpoint", "Перенести файл состояния конкретной локальной задачи", portable_commercial_document_state, {
        "mode": "export", "plan": LOCAL_COMMERCIAL_PLAN, "expected_plan_sha256": LOCAL_COMMERCIAL_PLAN_SHA256,
        "checkpoint": None, "expected_revision": 0, "source_surface": "local_workbench",
    }),
    ("F205", "Apply supplied inventory events to a local branching review workflow", "Обработать события об остатках по локальному бизнес-процессу", local_inventory_event_workflow_apply, {
        "snapshot": {"schema": "luch.local-inventory-event-workflow.v1", "workspace_ref": "business-1",
                     "workflow_ref": "inventory-workflow-1", "revision": 0,
                     "item_policies": [{"item_ref": "item-1", "label": "Example inventory item",
                         "reorder_at_available_units": 5, "excess_at_available_units": 60, "source_ref": "supplied-inventory-policy-1"}],
                     "event_history": []},
        "expected_revision": 0, "as_of": "2026-12-08T12:00:00+07:00",
        "received_events": [{"workspace_ref": "business-1", "event_ref": "inventory-event-1", "item_ref": "item-1",
            "kind": "supplied_inventory_count_observed", "observed_at": "2026-12-08T10:00:00+07:00",
            "physical_units": 8, "committed_units": 4, "source_ref": "supplied-inventory-count-1"}],
    }),
    ("F245", "Create an interactive local business estimate website", "Создать интерактивное веб-приложение расчёта сметы", business_quote_calculator_web_export, QUOTE_APP),
    ("F246", "Create a native iOS quote-calculator project", "Создать исходники нативного приложения расчёта сметы для iPhone", business_quote_calculator_ios_source_export, QUOTE_APP),
    ("F233", "Record a supplied inbound business inquiry", "Записать предоставленную входящую заявку", inbound_business_inquiry_record, {
        "previous": None, "expected_revision": 0, "workspace_ref": "business-1", "inquiry_ref": "inquiry-1",
        "company_ref": "company-1", "received_at": "2026-12-08T09:00:00+07:00",
        "scope_summary": "Supplied service request", "requested_service_refs": ["service-1"],
        "budget_min_minor": 25000, "budget_max_minor": 50000, "currency": "USD",
        "required_by": "2026-12-20", "source_ref": "supplied-inquiry-1",
    }),
    ("F327", "Compare supplied inquiries against business terms", "Квалифицировать заявки по деловым критериям", inbound_business_inquiry_fit_score, {
        "workspace_ref": "business-1", "as_of": "2026-12-08T12:00:00+07:00", "inquiries": [LOCAL_INQUIRY],
        "supported_service_refs": ["service-1"], "minimum_fee_minor": 25000, "currency": "USD",
        "earliest_feasible_date": "2026-12-18",
        "weights": {"services": 4, "budget": 3, "delivery_date": 2, "terms_completeness": 1},
    }),
    ("F328", "Find matching companies in a supplied inventory", "Отобрать компании в предоставленном перечне", supplied_company_criteria_match, {
        "workspace_ref": "business-1", "as_of": "2026-12-08T12:00:00+07:00",
        "criteria": {"industry_refs": ["education"], "market_refs": ["market-1"], "size_bands": ["small", "medium"],
                     "required_business_need_refs": ["service-1"]},
        "companies": [{"workspace_ref": "business-1", "company_ref": "company-1", "revision_ref": "revision-1",
                       "name": "Example company", "industry_ref": "education", "market_ref": "market-1",
                       "size_band": "small", "business_need_refs": ["service-1"],
                       "observed_at": "2026-12-08T10:00:00+07:00", "source_ref": "supplied-company-1"}],
    }),
    ("F329", "Reconcile supplied organization facts and sources", "Сопоставить сведения о компании и источники", supplied_company_fact_evidence_merge, {
        "notebook": {"schema": "luch.local-company-facts.v1", "workspace_ref": "business-1",
                     "company_ref": "company-1", "revision": 0, "facts": []},
        "expected_revision": 0, "as_of": "2026-12-08T12:00:00+07:00",
        "append_facts": [{"fact_ref": "fact-1", "field": "industry", "value": "Education",
                          "observed_at": "2026-12-08T10:00:00+07:00", "source_ref": "supplied-company-fact-1"}],
    }),
    ("F300", "Match supplied creator portfolios for a collaboration", "Отобрать предоставленные портфолио для сотрудничества", supplied_creator_portfolio_match, {
        "workspace_ref": "business-1", "campaign_ref": "campaign-1", "as_of": "2026-12-08T12:00:00+07:00",
        "criteria": {"topic_refs": ["education"], "required_formats": ["short_video"], "language": "en",
                     "fee_currency": "USD", "maximum_fee_minor": 25000, "minimum_examples": 1},
        "portfolios": [{"workspace_ref": "business-1", "portfolio_ref": "portfolio-1", "revision_ref": "revision-1",
                        "display_label": "Supplied professional portfolio", "topic_refs": ["education"], "formats": ["short_video"],
                        "language": "en", "fee_minor": 20000, "currency": "USD", "period_start": "2026-11-01",
                        "period_end": "2026-11-30", "media_examples": [{"media_ref": "example-1", "views": 1000,
                        "engagements": 60, "source_ref": "supplied-media-report-1"}],
                        "observed_at": "2026-12-08T10:00:00+07:00", "source_ref": "supplied-portfolio-1"}],
    }),
    ("F330", "Review or consolidate exact duplicate company records", "Разобрать или объединить точные дубли компаний", local_company_duplicate_review_merge, {
        "snapshot": {**CRM_SNAPSHOT, "companies": [CRM_COMPANY, {**CRM_COMPANY, "company_ref": "company-2", "source_ref": "company-export-2"}]},
        "expected_revision": 0, "mode": "review", "identity_observations": [
            {"company_ref": "company-1", "registry_ref": "supplied-business-registry", "registration_ref": "example-organization-id",
             "source_ref": "supplied-registration-1"},
            {"company_ref": "company-2", "registry_ref": "supplied-business-registry", "registration_ref": "example-organization-id",
             "source_ref": "supplied-registration-2"}],
        "keep_company_ref": None, "duplicate_company_ref": None,
    }),
    ("F301", "Remove an exact erroneous case/contact association", "Удалить конкретную ошибочную связь контакта с обращением", local_case_contact_link_remove, {
        "snapshot": {**CRM_SNAPSHOT, "case_links": [{"case_ref": "case-1", "company_ref": "company-1", "deal_ref": "deal-1",
            "known_contact_ref": "known-contact-1", "confirmation_source_ref": "supplied-link-1"}]},
        "expected_revision": 0, "case_ref": "case-1", "expected_known_contact_ref": "known-contact-1",
        "reason_source_ref": "supplied-correction-1",
    }),
    ("F273", "Transcribe supplied PCM voice message locally", "Распознать предоставленное голосовое сообщение локально", supplied_voice_transcription_draft, {
        "workspace_ref": "business-1", "case_ref": "case-1", "voice_message_ref": "voice-message-1",
        "file": {"format": "wav", "content_base64": "PASTE_YOUR_FILE_BASE64"}, "language": "auto", "reply_text": None,
    }),
    ("F250", "Find text in explicitly selected supplied business records", "Найти текст в явно выбранных предоставленных материалах", selected_business_text_evidence_search, {
        "workspace_ref": "business-1", "project_ref": "project-1", "as_of": "2026-12-08T12:00:00+07:00",
        "selected_revisions": [{"record_ref": "document-1", "revision_ref": "revision-1"}], "query": "delivery", "case_sensitive": False,
        "records": [{"workspace_ref": "business-1", "project_ref": "project-1", "record_ref": "document-1",
                     "revision_ref": "revision-1", "kind": "document_excerpt", "title": "Supplied service terms",
                     "text": "The supplied delivery terms are in this excerpt.", "observed_at": "2026-12-08T10:00:00+07:00",
                     "source_ref": "supplied-document-1"}],
    }),
    ("F427", "Compare full supplied ordinary-task costs", "Сопоставить полную стоимость обычной бизнес-задачи", ordinary_task_total_cost_choice, {
        "workspace_ref": "business-1", "task_ref": "task-1", "measurement_ref": "comparison-1",
        "task_kind": "document_edit", "currency": "USD", "as_of": "2026-12-08T12:00:00+07:00", "human_hourly_cost_minor": 2500,
        "policy": {"minimum_trials": 2, "minimum_verified_success_rate_bps": 8000, "minimum_quality_bps": 8000,
                   "maximum_cost_per_success_minor": None, "maximum_elapsed_per_success_ms": None, "preference": "cost_first"},
        "candidates": [{"candidate_ref": "candidate-1", "service_label": "First supplied service", "model_label": None,
                        "supported_in_supplied_record": True, "support_source_ref": "supplied-service-1"},
                       {"candidate_ref": "candidate-2", "service_label": "Second supplied service", "model_label": None,
                        "supported_in_supplied_record": True, "support_source_ref": "supplied-service-2"}],
        "trials": [],
    }),
    ("F173", "Correlate exact supplied message delivery evidence", "Сверить точную квитанцию сообщения с предоставленным диалогом", exact_message_delivery_evidence, {
        "workspace_ref": "business-1", "channel_ref": "channel-1", "thread_ref": "thread-1", "action_ref": "action-1",
        "requested_at": "2026-12-08T10:00:00+07:00", "as_of": "2026-12-08T12:00:00+07:00",
        "expected_text": "The supplied intended reply.", "receipts": [], "message_observations": [],
    }),
    ("F268", "Record supplied resource delivery and consent evidence", "Записать предоставленные сведения о выдаче материала и согласиях", resource_delivery_consent_record, {
        "workspace_ref": "business-1", "case_ref": "case-1", "resource_ref": "resource-1", "revision_ref": "resource-revision-1",
        "title": "Supplied material", "resource": {"kind": "supplied_link", "file": None, "link": "https://example.com/material"},
        "consent_scope_ref": "consent-scope-1", "consent_records": [], "deliveries": [], "as_of": "2026-12-08T12:00:00+07:00",
    }),
    ("F184", "View one known supplied school customer record", "Просмотреть известную предоставленную карточку клиента", known_school_customer_record_view, {
        "workspace_ref": "school-1", "customer_ref": "known-customer-1", "as_of": "2026-12-08T12:00:00+07:00",
        "card_observations": [{"workspace_ref": "school-1", "customer_ref": "known-customer-1", "revision_ref": "card-revision-1",
                               "observed_at": "2026-12-08T10:00:00+07:00", "record_state": "active",
                               "display_label": None, "source_ref": "supplied-card-1"}],
        "history_records": [],
    }),
    ("F187", "Edit local access evidence notebook", "Записать ожидаемый доступ и сверить предоставленные сведения", school_local_access_record_edit, {
        "notebook": {"schema": "luch.local-school-access-notebook.v1", "workspace_ref": "school-1", "revision": 0, "records": []},
        "expected_revision": 0, "mode": "create",
        "record": {"entitlement_ref": "access-1", "customer_ref": "known-customer-1", "program_ref": "program-1", "order_ref": "order-1",
                   "expected_state": "active", "valid_from": "2026-12-08T10:00:00+07:00",
                   "valid_until": "2027-01-08T10:00:00+07:00", "terms_source_ref": "supplied-terms-1"},
        "as_of": "2026-12-08T12:00:00+07:00", "access_observations": [],
    }),
    ("F426", "Repair a stale local order total", "Исправить расхождение суммы локального заказа", local_order_total_discrepancy_repair, {
        "book": {**ORDER_BOOK, "orders": [{**SCHOOL_ORDER, "declared_total_minor": 2600}]},
        "expected_revision": 0, "order_ref": "order-1",
        "confirmed_terms": {"workspace_ref": "school-1", "order_ref": "order-1", "currency": "USD",
                            "lines": SCHOOL_ORDER["lines"], "additional_fee_minor": 0, "declared_total_minor": 2500,
                            "source_ref": "supplied-confirmed-order-terms-1"},
    }),
    ("F185", "View or edit exact local school order", "Просмотреть или изменить локальную запись заказа", school_order_record_workbench, {
        "book": ORDER_BOOK, "expected_revision": 0, "mode": "view", "order_ref": "order-1", "order": None,
    }),
    ("F186", "Create supplied school payment ledger", "Сформировать реестр предоставленных платежей XLSX", school_payment_ledger_document, {
        "book": ORDER_BOOK, "as_of": "2026-12-08T12:00:00+07:00", "coverage_complete_order_refs": [],
        "observations": [{"workspace_ref": "school-1", "order_ref": "order-1", "entry_ref": "payment-1", "kind": "charge",
                          "currency": "USD", "amount_minor": 2500, "state": "posted", "observed_at": "2026-12-08T11:00:00+07:00",
                          "source_ref": "supplied-payment-1"}],
    }),
    ("F204", "Create local recurring human reminder", "Создать календарную серию человеческих напоминаний", local_human_reminder_series_export, {
        "reminder_ref": "reminder-1", "revision": 0, "title": "Review business report", "description": "Human review of supplied data.",
        "first_start": "2026-12-09T10:00:00+07:00", "duration_minutes": 30, "frequency": "weekly",
        "interval": 1, "occurrence_count": 4, "display_alert_minutes": 15, "as_of": "2026-12-08T12:00:00+07:00",
    }),
    ("F207", "Compare supplied retail variants", "Сопоставить предоставленные варианты товара", supplied_product_variant_comparison, {
        "workspace_ref": "business-1", "product_ref": "product-1", "required_attributes": {"color": "white"}, "quantity": 1,
        "as_of": "2026-12-08T12:00:00+07:00",
        "offers": [{"workspace_ref": "business-1", "product_ref": "product-1", "merchant_ref": "merchant-1", "offer_ref": "offer-1",
                    "variant_ref": "variant-1", "title": "Example retail item", "attributes": {"color": "white"},
                    "currency": "USD", "unit_price_minor": 1000, "unit_discount_minor": 100, "available_quantity": 3,
                    "observed_at": "2026-12-08T11:00:00+07:00", "valid_until": "2026-12-08T18:00:00+07:00",
                    "source_ref": "supplied-variant-record-1"}],
    }),
    ("F215", "Look up file name in supplied manifest", "Найти имя файла в предоставленном манифесте", supplied_document_manifest_lookup, {
        "manifest": {"schema": "luch.local-document-bundle.v1", "workspace_ref": "business-1", "title": "Example bundle",
                     "entries": [], "total_supplied_bytes": 0, "note": "Replace this whole manifest with your supplied bundle manifest."},
        "query": "Summary", "match_mode": "name_contains", "case_sensitive": False, "format": None,
    }),
    ("F229", "Edit local project notebook", "Создать или изменить локальные записи проекта", project_notebook_snapshot_edit, {
        "previous": None, "expected_revision": 0, "workspace_ref": "business-1", "project_ref": "project-1",
        "title": "Project notebook", "summary": "Human-owned project notes.", "instructions_note": None, "state": "active",
        "file_refs": [], "append_notes": [{"entry_ref": "note-1", "kind": "decision", "text": "Decision recorded by the operator.",
                                        "recorded_at": "2026-12-08T10:00:00+07:00", "source_ref": "supplied-project-note-1"}],
    }),
    ("F169", "Find literal text in supplied selected thread", "Найти точный текст в выбранной предоставленной переписке", supplied_thread_literal_search, {
        "archive": CONVERSATION_ARCHIVE, "channel_ref": "channel-1", "thread_ref": "thread-1", "query": "service", "case_sensitive": False,
    }),
    ("F170", "Compare supplied inbound message snapshots", "Сверить новые сообщения двух предоставленных снимков", supplied_thread_inbound_delta, {
        "baseline_archive": CONVERSATION_ARCHIVE,
        "current_archive": {**CONVERSATION_ARCHIVE, "revision": 1,
            "threads": [{**CONVERSATION_THREAD, "history_observed_at": "2026-12-08T12:00:00+07:00"}],
            "messages": CONVERSATION_ARCHIVE["messages"] + [
                {"channel_ref": "channel-1", "thread_ref": "thread-1", "message_ref": "message-2", "revision_ref": "message-revision-1",
                 "sent_at": "2026-12-08T11:00:00+07:00", "direction": "inbound", "text": "Additional supplied question.",
                 "source_ref": "supplied-message-2"}]},
        "channel_ref": "channel-1", "thread_ref": "thread-1",
    }),
    ("F179", "Prepare local comment reply draft", "Подготовить черновик ответа на предоставленный комментарий", professional_comment_reply_draft, {
        "publication_snapshot": PRO_COMMENT_SNAPSHOT, "target_comment_ref": "comment-1", "draft_ref": "comment-reply-1",
        "reply_text": "Explicit reply draft for review.",
    }),
    ("F181", "Record explicit local moderation decisions", "Записать явные решения по модерации комментария", professional_comment_moderation_record, {
        "publication_snapshot": PRO_COMMENT_SNAPSHOT, "record_ref": "moderation-review-1",
        "decisions": [{"comment_ref": "comment-1", "expected_state": "visible", "decision": "keep", "reason": "Explicit review decision"}],
    }),
    ("F183", "Create supplied account period report", "Создать отчёт аккаунта по предоставленным метрикам", professional_account_period_document, {
        **PRO_ACCOUNT, "locale": "en", "title": "Account period review",
        "periods": [{"period_ref": "period-1", "start": "2026-12-01T00:00:00+07:00", "end": "2026-12-08T00:00:00+07:00",
                     "followers_start": 100, "followers_end": 110, "unique_reached_accounts": 200,
                     "aggregate_source_ref": "supplied-aggregate-1", "content_coverage_complete": False,
                     "content": [{"media_ref": "media-1", "media_kind": "reel", "source_ref": "supplied-content-metric-1",
                                  "views": 250, "impressions": 300, "engagements": 15, "link_clicks": 2}]}],
    }),
    ("F167", "List supplied conversations", "Список предоставленных переписок", supplied_conversation_index, {
        "archive": CONVERSATION_ARCHIVE,
    }),
    ("F168", "View supplied conversation history", "История выбранной предоставленной переписки", supplied_conversation_history, {
        "archive": CONVERSATION_ARCHIVE, "channel_ref": "channel-1", "thread_ref": "thread-1",
    }),
    ("F171", "Edit a local message draft version", "Создать или отредактировать версию черновика сообщения", conversation_draft_version_edit, {
        "archive": CONVERSATION_ARCHIVE, "expected_revision": 0, "channel_ref": "channel-1", "thread_ref": "thread-1",
        "draft_ref": "draft-1", "expected_draft_version": 0, "text": "Explicit draft text for review.",
        "input_kind": "typed", "input_source_ref": None, "style_note": None, "base_message_ref": "message-1",
        "base_revision_ref": "message-revision-1", "edited_at": "2026-12-08T10:00:00+07:00",
    }),
    ("F175", "Edit local conversation metadata", "Редактировать статус и метаданные локальной переписки", conversation_local_metadata_edit, {
        "archive": CONVERSATION_ARCHIVE, "expected_revision": 0, "channel_ref": "channel-1", "thread_ref": "thread-1",
        "state": "waiting", "category_ref": "business-category-1", "priority": "high", "unread_count": 0,
        "metadata_source_ref": "explicit-operator-note-1",
    }),
    ("F176", "Review supplied professional profile", "Просмотреть предоставленный профиль бизнеса", professional_account_snapshot_review, {
        **PRO_ACCOUNT, "as_of": "2026-12-08T12:00:00+07:00",
        "observations": [{**PRO_ACCOUNT, "observed_at": "2026-12-08T10:00:00+07:00", "display_name": "Example business",
                          "account_type": "business", "category": "Education", "bio": None, "followers_count": 100,
                          "publication_count": 10, "source_ref": "supplied-profile-1"}],
    }),
    ("F177", "Review supplied professional media inventory", "Список предоставленных публикаций аккаунта", professional_media_inventory_review, {
        **PRO_ACCOUNT, "window_start": "2026-12-01T00:00:00+07:00", "window_end": "2026-12-08T12:00:00+07:00",
        "as_of": "2026-12-08T12:00:00+07:00", "coverage_complete": False,
        "observations": [{**PRO_ACCOUNT, "media_ref": "media-1", "media_kind": "reel", "published_at": "2026-12-07T10:00:00+07:00",
                          "observed_at": "2026-12-08T10:00:00+07:00", "revision_ref": "media-revision-1",
                          "state": "available", "caption_excerpt": "Supplied caption", "source_ref": "supplied-media-1"}],
    }),
    ("F178", "Review supplied owned publication comments", "Просмотреть предоставленные комментарии к публикации", professional_publication_comment_review, {
        **PRO_ACCOUNT, "media_ref": "media-1", "as_of": "2026-12-08T12:00:00+07:00", "coverage_complete": False,
        "comments": [{**PRO_ACCOUNT, "media_ref": "media-1", "comment_ref": "comment-1", "parent_comment_ref": None,
                      "created_at": "2026-12-08T09:00:00+07:00", "observed_at": "2026-12-08T10:00:00+07:00",
                      "text": "Supplied comment text", "state": "visible", "source_ref": "supplied-comment-1"}],
    }),
    ("F188", "Edit local course structure", "Редактировать структуру учебного каталога", school_catalog_structure_edit, {
        "catalog": SCHOOL_CATALOG, "expected_revision": 0, "kind": "lesson", "mode": "create",
        "record": {"lesson_ref": "lesson-1", "program_ref": "program-1", "title": "Introduction",
                   "position": 1, "content_ref": None, "state": "draft"},
    }),
    ("F189", "Edit local course offer", "Редактировать черновик тарифа курса", school_offer_definition_edit, {
        "catalog": SCHOOL_CATALOG, "expected_revision": 0, "mode": "replace",
        "offer": {**SCHOOL_OFFER, "price_minor": 3000},
    }),
    ("F190", "Edit local promotion definition", "Редактировать черновик акции или промокода", school_promotion_definition_edit, {
        "catalog": SCHOOL_CATALOG, "expected_revision": 0, "mode": "create",
        "promotion": {"promotion_ref": "promotion-1", "title": "Example sale", "code": "EXAMPLE",
                      "offer_refs": ["offer-1"], "discount_mode": "percent_bps", "discount_value": 1000,
                      "currency": None, "valid_from": "2026-12-10", "valid_through": "2026-12-15", "state": "draft"},
    }),
    ("F203", "Draft response to supplied business opportunity", "Подготовить черновик отклика на предоставленный заказ", business_opportunity_proposal_draft, {
        "workspace_ref": "business-1", "opportunity_ref": "opportunity-1", "brief_revision_ref": "brief-1",
        "opportunity_title": "Business implementation proposal", "locale": "en", "intro": "Proposed scope and terms.",
        "currency": "USD", "currency_minor_exponent": 2,
        "requirements": [{"requirement_ref": "requirement-1", "text": "Prepare a report", "mandatory": True, "source_ref": "supplied-brief-1"}],
        "deliverables": [{"deliverable_ref": "deliverable-1", "title": "Report", "scope": "Editable report from supplied data",
                          "quantity": 1, "unit_price_minor": 10000}],
        "responses": [{"requirement_ref": "requirement-1", "status": "included", "response_text": "The specified report is included.",
                       "deliverable_refs": ["deliverable-1"]}],
        "delivery_terms": "Delivery in five business days after receipt of the required inputs.", "payment_terms": "Agreed terms only.",
        "valid_through": None, "negotiation_history": [],
    }),
    ("F252", "Review supplied retail return and posted credit", "Сверить возврат и предоставленные зачисления", retail_return_credit_review, {
        "workspace_ref": "business-1", "case_ref": "return-1", "order_ref": "order-1",
        "as_of": "2026-12-08T12:00:00+07:00", "currency": "USD", "currency_minor_exponent": 2,
        "paid_minor": 2500, "payment_source_ref": "supplied-order-payment-1", "requested_refund_minor": 2500,
        "request_summary": "Review supplied retail return records.", "seller_decision": None,
        "ledger_coverage_complete": False, "refund_observations": [], "locale": "en",
    }),
    ("F303", "Record local case handoff", "Записать передачу локального обращения", case_queue_handoff_record, {
        "snapshot": CASE_QUEUE, "expected_revision": 0, "case_ref": "case-1", "event_ref": "handoff-1",
        "expected_owner_ref": "manager-1", "new_owner_ref": "manager-2",
        "recorded_at": "2026-12-08T10:00:00+07:00", "reason": "Explicit team decision",
    }),
    ("F308", "Edit local case snooze", "Отложить локальное обращение", case_queue_snooze_record, {
        "snapshot": CASE_QUEUE, "expected_revision": 0, "case_ref": "case-1", "event_ref": "snooze-1",
        "until": "2026-12-09T10:00:00+07:00", "as_of": "2026-12-08T10:00:00+07:00",
        "reason": "Awaiting supplied document",
    }),
    ("F325", "Select an explicit local workspace", "Открыть выбранное локальное пространство", case_workspace_view_export, {
        "workspaces": [CASE_QUEUE, {**CASE_QUEUE, "workspace_ref": "personal-1", "workspace_kind": "personal", "cases": []}],
        "selected_workspace_ref": "business-1", "as_of": "2026-12-08T10:00:00+07:00",
    }),
    ("F338", "Choose manager appointment from supplied calendars", "Выбрать время встречи по предоставленным календарям", manager_appointment_choice, {
        "window_start": "2026-12-08T10:00:00+07:00", "window_end": "2026-12-08T18:00:00+07:00",
        "duration_minutes": 30, "required_service_refs": ["service-1"], "requester_calendar": None,
        "managers": [{"manager_ref": "manager-1", "service_refs": ["service-1"],
                      "calendar": {"calendar_ref": "calendar-1", "coverage_complete": True, "source_ref": "supplied-calendar-1"},
                      "qualification_source_ref": "supplied-service-list-1"}],
        "events": SAMPLE_EVENTS, "selection": None, "as_of": "2026-12-08T09:00:00+07:00",
    }),
    ("F409", "Draft product answer from supplied catalog", "Черновик ответа о товаре по данным каталога", product_question_answer_document, {
        "workspace_ref": "business-1", "case_ref": "case-1", "sku_ref": "sku-1", "revision_ref": "catalog-1",
        "product_title": "Example product", "question": "What is the volume?", "requested_attributes": ["volume"],
        "facts": [{"workspace_ref": "business-1", "sku_ref": "sku-1", "revision_ref": "catalog-1", "fact_ref": "fact-1",
                   "attribute": "volume", "label": "Volume", "value": "300 ml", "source_ref": "supplied-catalog-1"}],
        "locale": "en",
    }),
    ("F216", "Build local document bundle", "Собрать локальный пакет документов", business_document_bundle_export, {
        "workspace_ref": "business-1", "bundle_title": "Business documents",
        "entries": [{"folder_parts": ["Reports"], "file_stem": "Summary", "source_ref": "supplied-document-1",
                     "file": {"format": "txt", "content_base64": "PASTE_YOUR_FILE_BASE64"}}],
    }),
    ("F194", "Local company card edit", "Создать или изменить локальную карточку компании", company_record_edit, {
        "snapshot": CRM_SNAPSHOT, "expected_revision": 0, "mode": "create",
        "company": {"company_ref": "company-2", "name": "Second company", "source_ref": "provided-company-2", "note": None},
    }),
    ("F195", "Local deal edit", "Создать или изменить запись сделки", deal_record_edit, {
        "snapshot": CRM_SNAPSHOT, "expected_revision": 0, "mode": "replace",
        "deal": {**CRM_DEAL, "title": "Updated service scope", "amount_minor": 30000},
    }),
    ("F196", "Local deal task edit", "Создать или изменить задачу по сделке", customer_task_record_edit, {
        "snapshot": CRM_SNAPSHOT, "expected_revision": 0, "mode": "create",
        "task": {"task_ref": "task-1", "deal_ref": "deal-1", "title": "Prepare requested document",
                 "due_on": "2026-12-10", "assignee_ref": None, "state": "open", "note": None},
    }),
    ("F197", "Edit local pipeline stages", "Редактировать стадии локальной воронки", pipeline_stage_definition_replace, {
        "snapshot": CRM_SNAPSHOT, "expected_revision": 0,
        "stages": [CRM_STAGE, {"stage_ref": "stage-2", "label": "Completed", "position": 2, "kind": "won"}],
    }),
    ("F198", "Append observed interaction note", "Добавить предоставленную запись взаимодействия", customer_interaction_append, {
        "snapshot": CRM_SNAPSHOT, "expected_revision": 0,
        "interaction": {"interaction_ref": "interaction-1", "deal_ref": "deal-1", "kind": "meeting_note",
                        "occurred_at": "2026-12-08T10:00:00+07:00", "summary": "Scope discussed.",
                        "source_ref": "meeting-minutes-1"},
    }),
    ("F199", "Record an already confirmed case link", "Записать уже подтверждённую связь обращения", conversation_deal_link_record, {
        "snapshot": CRM_SNAPSHOT, "expected_revision": 0, "mode": "create",
        "link": {"case_ref": "case-1", "company_ref": "company-1", "deal_ref": "deal-1",
                 "known_contact_ref": "known-contact-1", "confirmation_source_ref": "supplied-confirmation-1"},
    }),
    ("F425", "Cross-source business evidence", "Сверка результата по независимым бизнес-источникам", cross_source_business_state_review, {
        "workspace_ref": "business-1", "subject_kind": "invoice_payment", "subject_ref": "invoice-1",
        "revision_ref": "settlement-1", "as_of": "2026-12-08T12:00:00+07:00",
        "receipts": [{**PAYMENT_RECORD, "source_system_ref": "checkout", "source_ref": "checkout-receipt-1",
                      "observed_at": "2026-12-08T10:00:00+07:00"}],
        "independent_observations": [{**PAYMENT_RECORD, "source_system_ref": "accounting-ledger", "source_ref": "ledger-observation-1",
                                      "observed_at": "2026-12-08T11:00:00+07:00"}],
    }),
    ("F432", "Business provenance journal", "Редактируемый журнал источников и результата", business_provenance_journal_export, {
        "workspace_ref": "business-1", "title": "Recorded order outcomes", "as_of": "2026-12-08T12:00:00+07:00",
        "sources": [{"workspace_ref": "business-1", "subject_ref": "order-1", "source_ref": "order-snapshot-1",
                     "captured_at": "2026-12-08T09:00:00+07:00", "kind": "order", "description": "Supplied order summary"},
                    {"workspace_ref": "business-1", "subject_ref": "order-1", "source_ref": "delivery-snapshot-1",
                     "captured_at": "2026-12-08T11:00:00+07:00", "kind": "delivery", "description": "Supplied delivery receipt"}],
        "events": [{"workspace_ref": "business-1", "subject_ref": "order-1", "event_ref": "event-1",
                    "occurred_at": "2026-12-08T10:00:00+07:00", "kind": "delivery_observed", "summary": "Recorded dispatch observation",
                    "input_source_refs": ["order-snapshot-1"]}],
        "receipts": [{"workspace_ref": "business-1", "subject_ref": "order-1", "receipt_ref": "receipt-1",
                      "event_ref": "event-1", "source_ref": "delivery-snapshot-1", "observed_at": "2026-12-08T11:00:00+07:00",
                      "outcome": "confirmed", "summary": "Delivery recorded in supplied evidence"}],
    }),
    ("F420", "Digital sale evidence chain", "Сверка цепочки цифровой продажи", digital_sale_completion_review, {
        "workspace_ref": "business-1", "sale_ref": "sale-1", "as_of": "2026-12-08T12:00:00+07:00",
        "question": {**SALE_RECORD, "question_ref": "question-1", "state": "received", "source_ref": "inbox-export-1"},
        "offer": {**SALE_RECORD, "offer_ref": "offer-1", "question_ref": "question-1", "state": "accepted",
                  "currency": "USD", "amount_minor": 2500, "source_ref": "offer-export-1"},
        "order": {**SALE_RECORD, "order_ref": "order-1", "offer_ref": "offer-1", "state": "confirmed",
                  "currency": "USD", "amount_minor": 2500, "required_access_refs": ["access-1"], "source_ref": "order-export-1"},
        "payment_evidence": {**SALE_RECORD, "order_ref": "order-1", "currency": "USD", "posted_charge_minor": 2500,
                             "posted_refund_minor": 0, "coverage_complete": True, "unresolved_receipts": False,
                             "posted_receipt_refs": ["payment-1"], "source_ref": "reconciled-ledger-1"},
        "access_observations": [{**SALE_RECORD, "order_ref": "order-1", "access_ref": "access-1", "state": "active",
                                 "source_ref": "access-export-1"}],
        "crm": {**SALE_RECORD, "order_ref": "order-1", "deal_ref": "deal-1", "state": "won",
                "recorded_payment_refs": ["payment-1"], "recorded_access_refs": ["access-1"], "source_ref": "crm-export-1"},
    }),
    ("F244", "Local information page", "Создать локальную информационную страницу", business_information_page_export, {
        "locale": "en", "business_name": "My business", "title": "A clear description of your service",
        "intro": "Replace this with your verified service description.", "facts": [],
        "sections": [{"heading": "Service details", "body": "Provide your actual terms and deliverables."}], "faq": [],
    }),
    ("F237", "Meeting minutes from supplied transcript", "Протокол встречи из предоставленной расшифровки", meeting_minutes_docx, {
        "mode": "supplied", "locale": "en", "title": "Business review", "meeting_date": "2026-12-08",
        "transcript": {"source_id": "transcript-1", "segments": [
            {"id": "segment-1", "kind": "decision", "text": "Retain the approved budget.", "start_ms": 1000, "end_ms": 3000},
            {"id": "segment-2", "kind": "action", "text": "Prepare the updated report.", "assignee": "Finance lead",
             "due_on": "2026-12-10", "start_ms": 3100, "end_ms": 6000},
        ]},
    }),
    ("F228", "Goal milestone progress review", "Сверка прогресса цели и контрольных точек", goal_progress_review, {
        "goal_ref": "goal-1", "title": "Monthly paid orders", "unit": "orders", "as_of": "2026-12-08",
        "baseline": {"on": "2026-12-01", "value": "0", "source_ref": "report-1"},
        "target": {"on": "2026-12-31", "value": "80"},
        "milestones": [{"milestone_ref": "week-1", "on": "2026-12-08", "value": "20"}],
        "observations": [{"on": "2026-12-08", "value": "18", "source_ref": "report-2"}],
    }),
    ("F302", "Already linked business case timeline", "Хронология уже связанного бизнес-обращения", business_case_timeline_review, {
        "workspace_ref": "business-1", "case_ref": "case-1", "as_of": "2026-12-08T12:00:00+07:00",
        "events": [{"workspace_ref": "business-1", "case_ref": "case-1", "kind": "order",
                    "record_ref": "order-1", "occurred_at": "2026-12-08T09:00:00+07:00",
                    "summary": "Order received", "source_ref": "order-summary-1"}],
    }),
    ("F174", "Supplied attachment metadata", "Метаданные предоставленного вложения", attachment_metadata_review, {
        "file": {"format": "pdf", "content_base64": "PASTE_YOUR_FILE_BASE64"},
    }),
    ("F248", "Read supplied PDF text", "Чтение текста предоставленного PDF", pdf_supplied_text_review, {
        "file": {"format": "pdf", "content_base64": "PASTE_YOUR_FILE_BASE64"},
        "first_page": 1, "last_page": 1,
    }),
    ("F217", "Read supplied DOCX text", "Чтение предоставленного DOCX", docx_supplied_text_review, {
        "file": {"format": "docx", "content_base64": "PASTE_YOUR_FILE_BASE64"},
    }),
    ("F218", "Read supplied XLSX cells", "Чтение ячеек предоставленного XLSX", xlsx_supplied_cell_review, {
        "file": {"format": "xlsx", "content_base64": "PASTE_YOUR_FILE_BASE64"},
        "sheet_name": "Budget", "row_limit": 10, "column_limit": 8,
    }),
    ("F224", "Read supplied PPTX slides", "Чтение текста предоставленной презентации", pptx_supplied_slide_review, {
        "file": {"format": "pptx", "content_base64": "PASTE_YOUR_FILE_BASE64"},
        "first_slide": 1, "last_slide": 1,
    }),
    ("F225", "Crop or resize supplied raster", "Кадрировать или изменить размер изображения", image_crop_resize_export, {
        "file": {"format": "png", "content_base64": "PASTE_YOUR_FILE_BASE64"},
        "crop": None, "resize": {"width": 1200, "height": 800},
    }),
    ("F226", "Edit supplied PCM audio clips", "Монтаж предоставленного PCM WAV", wav_clip_export, {
        "file": {"format": "wav", "content_base64": "PASTE_YOUR_FILE_BASE64"},
        "segments_ms": [{"start_ms": 0, "end_ms": 1000}],
    }),
    ("F248", "Create fillable PDF form", "Создать заполняемую форму PDF", pdf_fillable_form_export, {
        "title": "Business intake", "fields": [{"name": "reference", "label": "Order reference", "value": "", "max_length": 80}],
    }),
    ("F315", "Exact supplied quotation", "Цитата из предоставленного сообщения", message_quote_review, {
        "message_ref": "message-1", "revision_ref": "revision-1", "quote_start": 0, "quote_end": 5,
        "messages": [{"message_ref": "message-1", "revision_ref": "revision-1",
                      "text": "Order received", "source_ref": "message-export-1"}],
    }),
    ("F318", "Supplied receipt history", "История квитанций сообщения", message_receipt_history_review, {
        "action_ref": "action-1", "as_of": "2026-12-08T12:00:00+07:00",
        "receipts": [{"action_ref": "action-1", "attempt_ref": "attempt-1", "receipt_ref": "receipt-1",
                      "state": "accepted", "observed_at": "2026-12-08T10:00:00+07:00", "source_ref": "export-1"}],
    }),
    ("F289", "Manual publication queue review", "Ручной обзор очереди публикаций", publication_queue_evidence_review, {
        "as_of": "2026-12-08T12:00:00+07:00",
        "entries": [{"account_ref": "account-1", "entry_ref": "draft-1", "content_ref": "content-1",
                     "intended_at": "2026-12-10T12:00:00+07:00", "media_state": "ready",
                     "publication_state": "draft", "publication_receipt_ref": None,
                     "observed_at": "2026-12-08T10:00:00+07:00", "source_ref": "export-1"}],
    }),
    ("F193", "School period scorecard", "Сводка обучения, продаж и удержания", school_period_summary, {
        "period_start": "2026-12-01", "period_end": "2026-12-07", "currency": "USD",
        "programs_nonoverlapping": True, "programs": [
            {"program_ref": "course-1", "period_start": "2026-12-01", "period_end": "2026-12-07",
             "currency": "USD", "source_ref": "school-summary-1", "coverage_complete": True,
             "orders": 25, "paid_orders": 20, "learners_in_completion_cohort": 18, "completed_in_cohort": 12,
             "visitors_in_conversion_cohort": 100, "converted_in_cohort": 20,
             "learners_in_retention_cohort": 21, "retained_in_cohort": 19,
             "gross_received": "500", "refunds": "20"},
        ],
    }),
    ("F248", "Create typed PDF", "Создать PDF из предоставленного документа", pdf_document_export, DOCUMENT),
    ("F225", "Editable business chart", "Редактируемая бизнес-диаграмма", business_bar_chart, {
        "title": "Monthly contribution", "unit": "USD",
        "series": [{"label": "November", "value": "100", "source_ref": "report-1"},
                   {"label": "December", "value": "120", "source_ref": "report-2"}],
    }),
    ("F227", "Export supplied captions", "Экспорт субтитров SRT/VTT", subtitle_file_export, {
        "format": "srt", "cues": [{"start_ms": 0, "end_ms": 3500, "text": "Business review"}],
    }),
    ("F221", "Normalize source evidence", "Структурировать предоставленные источники", business_source_evidence_normalize, {"records": RESEARCH}),
    ("F222", "Review multiple business objects", "Свести данные по нескольким бизнес-объектам", business_object_evidence_review, {
        "records": RESEARCH, "object_ids": ["product-a", "product-b"],
    }),
    ("F223", "Comparable metric review", "Сравнение сопоставимых метрик", business_metric_comparison, {
        "records": RESEARCH, "comparisons": [{"baseline": "product-a", "target": "product-b",
                                              "metric": "orders", "unit": "orders", "observed_on": "2026-12-01"}],
    }),
    ("F388", "Product visual draft", "Черновик инфографики товара", product_visual_draft, {"title": "Product", "subtitle": "Verified facts", "facts": ["300 ml"]}),
    ("F269", "Consent history review", "История согласий и отказов", consent_history_review, {"scope_ref": "case-1", "as_of": "2026-12-08T10:00:00+07:00", "records": []}),
    ("F234", "Case handoff note", "Черновик передачи обращения", case_handoff_draft, {"case_ref": "case-1", "facts": [{"text": "Order received", "source_ref": "receipt-1"}], "open_questions": []}),
    ("F219", "Create editable workbook", "Создать редактируемую таблицу", workbook, SHEET),
    ("F219", "Replace workbook row", "Изменить строку таблицы", workbook_edit, {
        "spec": SHEET, "sheet_name": "Budget", "row_number": 1,
        "cells": [{"type": "text", "value": "Updated revenue"}, {"type": "number", "value": 120, "format": "USD"}],
    }),
    ("F224", "Create editable presentation", "Создать редактируемую презентацию", presentation, PRESENTATION),
    ("F224", "Replace presentation slide", "Изменить слайд презентации", presentation_edit, {
        "spec": PRESENTATION, "index": 0, "slide": SLIDE,
    }),
    ("F217", "Create editable document", "Создать редактируемый DOCX", document, DOCUMENT),
    ("F217", "Replace document block", "Изменить блок DOCX", document_edit, {
        "spec": DOCUMENT, "index": 1, "block": {"kind": "paragraph", "text": "Updated business summary."},
    }),
    ("F218", "Summarize typed workbook", "Анализ предоставленной таблицы", workbook_summary, SHEET),
    ("F212", "Supplied calendar snapshot", "Обзор предоставленного календаря", calendar_snapshot_view, {
        "window_start": "2026-12-07T09:00:00+07:00", "window_end": "2026-12-07T18:00:00+07:00",
        "events": SAMPLE_EVENTS,
    }),
    ("F213", "Common availability review", "Свободное время по предоставленным данным", availability_review, {
        "window_start": "2026-12-07T09:00:00+07:00", "window_end": "2026-12-07T18:00:00+07:00",
        "duration_minutes": 60, "calendars": [{"calendar_ref": "calendar-1", "coverage_complete": True,
                                              "source_ref": "calendar-export-1"}], "events": SAMPLE_EVENTS,
    }),
    ("F214", "Local meeting draft", "Локальный черновик встречи", meeting_draft, {
        "event_ref": "meeting-2", "title": "Business review", "description": "Review supplied results.",
        "location": "Office", "start": "2026-12-10T10:00:00+07:00",
        "end": "2026-12-10T11:00:00+07:00", "as_of": "2026-12-07T12:00:00+07:00",
    }),
)

def display(value):
    print(json.dumps(value, ensure_ascii=True, indent=2))

def save_artifact(artifact, extension, basename):
    if extension not in {"xlsx", "pptx", "docx", "ics", "svg", "pdf", "srt", "vtt", "png", "wav", "html", "json", "zip"}:
        raise ValueError("Unsupported local artifact extension")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", basename):
        raise ValueError("Use a filename stem with letters, digits, underscores or hyphens")
    directory = ROOT / "exports"
    # The only filesystem write is a new document within this local directory.
    if directory.is_symlink():
        raise ValueError("The export directory must not be a symbolic link")
    directory.mkdir(exist_ok=True)
    if directory.resolve().parent != ROOT or not directory.is_dir():
        raise ValueError("Invalid local export directory")
    path = directory / (basename + "." + extension)
    with path.open("xb") as stream:
        stream.write(artifact.data)
    return path

def main():
    ru = "--ru" in sys.argv
    def tr(en, russian):
        return russian if ru else en
    if "--help" in sys.argv:
        print("python3 -B home/business-workspace/office/documents_workbench.py [--ru]")
        return
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(tr("Open this workspace in an interactive local terminal.",
                 "Откройте рабочее пространство в локальном интерактивном терминале."))
        return
    print(tr("LUCH Office Workspace · typed documents and calendar evidence", "LUCH · документы и календарные данные"))
    while True:
        try:
            for index, (fid, en, russian, _, _) in enumerate(MENU, 1):
                print(f"{index}. {tr(en, russian)} · {fid}")
            choice = input(tr("Operation number or q: ", "Номер операции, q — выход: ")).strip().lower()
            if choice == "q":
                return
            if choice not in tuple(str(i) for i in range(1, len(MENU) + 1)):
                continue
            _, _, _, handler, sample = MENU[int(choice) - 1]
            print(tr("Example input (replace with your own data).", "Пример входных данных (замените своими)."))
            display(sample)
            raw = input(tr("Paste one JSON object or b: ", "Вставьте один объект JSON, b — назад: ")).strip()
            if raw.lower() == "q":
                return
            if raw.lower() == "b":
                continue
            try:
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise ValueError("Expected a JSON object")
                result = handler(value)
                if isinstance(result, dict):
                    display(result)
                    continue
                updated, artifact, extension = result
                display({"ok": True, "format": extension, "bytes": len(artifact.data),
                         "sha256": artifact.sha256, "editable_source": updated})
                name = input(tr("Optional new filename stem, blank to discard: ",
                                "Имя нового файла (без расширения), пусто — не сохранять: ")).strip()
                if name:
                    path = save_artifact(artifact, extension, name)
                    display({"saved": str(path), "sha256": artifact.sha256})
            except (TypeError, ValueError, ArithmeticError, KeyError, OSError) as error:
                display({"ok": False, "error": str(error)})
        except (EOFError, KeyboardInterrupt):
            return

if __name__ == "__main__":
    main()

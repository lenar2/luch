"""One fixed local commercial task: prepare a quote workbook and proposal.

F417/F429/F435 source portions: recognize a fixed ordinary-language intent,
derive the actual document stages, compute/render them, and preserve a portable
revision-bound checkpoint. No arbitrary workflow language, service dispatcher,
agent/session transfer, network call, or external action is supported.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from business_quote_apps import _spec, _money
from business_records import _revision
from document_docx import create_docx, normalize_document
from document_media import _artifact, _safe_text
from office_evidence import _object, _array, _text
from ordinary_skill_jobs import canonical_bytes, value_digest, _sha, _json_artifact, quote_calculation
from workbook_xlsx import create_xlsx, normalize as normalize_workbook


_PLAN_SCHEMA = "luch.local-commercial-document-plan.v1"
_CHECKPOINT_SCHEMA = "luch.local-commercial-document-checkpoint.v1"
_PORTABLE_SCHEMA = "luch.local-commercial-document-portable.v1"
_SCOPE = ("workspace_ref", "project_ref", "task_ref")
_STAGES = ("calculate_quote", "prepare_typed_documents", "render_document_package")
_SURFACES = {"local_workbench", "home", "telegram", "companion", "mobile"}
_REQUESTS = {"prepare quote and proposal", "prepare a quote and proposal", "create estimate and proposal",
             "подготовь смету и предложение", "подготовь смету и коммерческое предложение",
             "сделай смету и коммерческое предложение", "сделай смету и предложение", "смета и предложение"}


def _scope(row):
    return {key: _text(row[key], key) for key in _SCOPE}


def _intent(raw):
    row = _object(raw, ("kind", "text", "source_ref"))
    if row["kind"] not in {"text", "voice_transcript"}:
        raise ValueError("An explicitly supplied text or already transcribed voice request is required")
    body = _safe_text(row["text"])
    if " ".join(body.casefold().strip().rstrip(".!?").split()) not in _REQUESTS:
        raise ValueError("This fixed workflow supports only a quote-and-proposal request")
    return {"kind": row["kind"], "text": body, "source_ref": _text(row["source_ref"], "request source")}


def _plan(raw):
    row = _object(raw, ("schema",) + _SCOPE + ("intent", "company_label", "scope_note", "quote"))
    if row["schema"] != _PLAN_SCHEMA:
        raise ValueError("Expected a fixed local commercial-document plan")
    return {"schema": _PLAN_SCHEMA, **_scope(row), "intent": _intent(row["intent"]),
            "company_label": _safe_text(row["company_label"]), "scope_note": _safe_text(row["scope_note"], blank=True),
            "quote": _spec(row["quote"])}


def _text_cell(value):
    return {"type": "text", "value": str(value)}


def _number_cell(value):
    return {"type": "number", "value": value, "format": "integer"}


def _typed_documents(plan):
    spec, calculation = plan["quote"], quote_calculation(plan["quote"])
    russian = spec["locale"] == "ru"
    def tr(en, ru):
        return ru if russian else en
    labels = [tr("Item", "Позиция"), tr("Quantity", "Количество"), tr("Unit price, minor units", "Цена, минорные единицы"),
              tr("Subtotal, minor units", "Стоимость, минорные единицы"), tr("Currency", "Валюта")]
    # Keep integer money in minor units. Use formula cells only when all values
    # fit the workbook's exact decimal input budget; otherwise preserve text.
    precise = calculation["total_minor"] <= 999999999999999 and all(
        max(row["quantity"], row["unit_price_minor"], row["quantity"] * row["unit_price_minor"]) <= 999999999999999
        for row in spec["items"])
    rows = [[_text_cell(value) for value in labels]]
    document_rows = []
    for i, row in enumerate(spec["items"], 2):
        subtotal = row["quantity"] * row["unit_price_minor"]
        if precise:
            cells = [_number_cell(row["quantity"]), _number_cell(row["unit_price_minor"]), {"type": "formula", "value": f"=B{i}*C{i}", "format": "integer"}]
        else:
            cells = [_text_cell(row["quantity"]), _text_cell(row["unit_price_minor"]), _text_cell(subtotal)]
        rows.append([_text_cell(row["label"]), *cells, _text_cell(spec["currency"])])
        document_rows.append([row["label"], str(row["quantity"]), _money(row["unit_price_minor"], spec), _money(subtotal, spec)])
    total_cell = ({"type": "formula", "value": f"=SUM(D2:D{len(spec['items'])+1})", "format": "integer"}
                  if precise else _text_cell(calculation["total_minor"]))
    rows.append([_text_cell(tr("Total", "Итого")), None, None, total_cell, _text_cell(spec["currency"])])
    rows.append([_text_cell(tr("Quote currency minor-unit decimal digits", "Десятичных знаков минорных единиц валюты")),
                 _number_cell(spec["minor_unit_digits"])])
    workbook = normalize_workbook({"sheets": [{"name": tr("Estimate", "Смета"), "rows": rows}]})
    blocks = [{"kind": "paragraph", "text": tr("Prepared for: ", "Для: ") + plan["company_label"]},
              {"kind": "heading", "level": 1, "text": tr("Scope", "Объём работ")},
              {"kind": "paragraph", "text": plan["scope_note"]},
              {"kind": "heading", "level": 1, "text": tr("Estimate", "Смета")}]
    header = [tr("Item", "Позиция"), tr("Quantity", "Количество"), tr("Unit price", "Цена за единицу"), tr("Subtotal", "Стоимость")]
    for start in range(0, len(document_rows), 199):
        blocks.append({"kind": "table", "rows": [header] + document_rows[start:start+199]})
    blocks.extend([{"kind": "paragraph", "text": tr("Estimate total: ", "Итого по смете: ") + _money(calculation["total_minor"], spec)},
                   {"kind": "paragraph", "text": tr("Draft for human review; no order, payment or acceptance recorded.",
                                                       "Черновик для согласования человеком. Заказ, оплата и принятие не зарегистрированы.")}])
    document = normalize_document({"title": spec["title"], "blocks": blocks})
    return {"workbook_spec": workbook, "proposal_spec": document, "workbook_amounts_mode": "editable_integer_minor_unit_formulas" if precise else "exact_decimal_text"}


def commercial_quote_workflow_plan(request):
    """F417 — compile a supported natural-language request to fixed actual local stages."""
    data = _object(request, _SCOPE + ("intent", "company_label", "scope_note", "quote"))
    plan = _plan({"schema": _PLAN_SCHEMA, **data})
    # Check the typed document source shape through the existing builders'
    # normalizers; this does not create artifacts or exercise any service.
    _typed_documents(plan)
    result = {"plan": plan, "plan_sha256": value_digest(plan),
              "stages": [{"stage": _STAGES[0], "depends_on": [], "route": "local_quote_calculation"},
                         {"stage": _STAGES[1], "depends_on": [_STAGES[0]], "route": "existing_typed_workbook_and_document_sources"},
                         {"stage": _STAGES[2], "depends_on": [_STAGES[1]], "route": "existing_local_xlsx_docx_builders_and_zip"}],
              "readiness": "typed_local_source_ready", "external_service_readiness": "not_established_and_not_needed_for_this_local_task",
              "note": "An executable fixed local document workflow, not an arbitrary inter-service workflow or general agent action plan."}
    return _json_artifact(result, plan)


def _zip_write(files):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for name, payload in sorted(files.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = 0o600 << 16
            archive.writestr(entry, payload)
    return stream.getvalue()


def _stable_internal_zip(raw):
    # Only called with the bytes just produced by our own typed XLSX/DOCX
    # builder, not with user-supplied archives or arbitrary paths.
    with ZipFile(BytesIO(raw), "r") as source:
        names = source.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate generated document part")
        return _zip_write({name: source.read(name) for name in names})


def _render(plan, drafts):
    workbook = _stable_internal_zip(create_xlsx(drafts["workbook_spec"]).data)
    proposal = _stable_internal_zip(create_docx(drafts["proposal_spec"]).data)
    files = {"estimate.xlsx": workbook, "proposal.docx": proposal}
    manifest = {"schema": "luch.local-commercial-document-export.v1", **_scope(plan), "plan_sha256": value_digest(plan),
                "quote_total": quote_calculation(plan["quote"]),
                "entries": [{"path": name, "bytes": len(payload), "sha256": sha256(payload).hexdigest()} for name, payload in sorted(files.items())],
                "external_actions": 0}
    package = _zip_write({**files, "manifest.json": canonical_bytes(manifest) + b"\n"})
    return {"manifest": manifest, "package_sha256": sha256(package).hexdigest(), "package_bytes": len(package)}, package


def _stage(plan, records, name):
    if name == _STAGES[0]:
        value, package = quote_calculation(plan["quote"]), None
    elif name == _STAGES[1]:
        value, package = _typed_documents(plan), None
    elif name == _STAGES[2]:
        value, package = _render(plan, records[1]["value"])
    else:
        raise ValueError("Unknown local stage")
    return {"stage": name, "value": value, "value_sha256": value_digest(value)}, package


def _checkpoint(plan, raw, expected):
    """Return a validated ordered prefix; verify only deterministic local data."""
    records, package = [], None
    if raw is None:
        if expected != 0:
            raise ValueError("The initial revision is zero")
        return records, package
    row = _object(raw, ("schema",) + _SCOPE + ("plan_sha256", "revision", "stage_records"))
    if (row["schema"] != _CHECKPOINT_SCHEMA or _scope(row) != _scope(plan) or row["plan_sha256"] != value_digest(plan)
            or _revision(row["revision"]) != expected):
        raise ValueError("Checkpoint is not for this exact plan, workspace and revision")
    supplied = _array(row["stage_records"])
    if len(supplied) > len(_STAGES):
        raise ValueError("Invalid stage count")
    for stage_name, previous in zip(_STAGES, supplied):
        actual, output = _stage(plan, records, stage_name)
        if canonical_bytes(previous) != canonical_bytes(actual):
            raise ValueError("The supplied checkpoint cannot be reconciled to its deterministic local stage")
        records.append(actual)
        if output is not None:
            package = output
    return records, package


def _checkpoint_value(plan, revision, records):
    return {"schema": _CHECKPOINT_SCHEMA, **_scope(plan), "plan_sha256": value_digest(plan), "revision": revision, "stage_records": records}


def commercial_quote_workflow_advance(request):
    """F429 — actually process a fixed text/voice-transcript task through local document stages."""
    data = _object(request, ("plan", "expected_plan_sha256", "checkpoint", "expected_revision", "steps_this_call"))
    plan = _plan(data["plan"])
    if value_digest(plan) != _sha(data["expected_plan_sha256"]):
        raise ValueError("Plan digest mismatch")
    revision = _revision(data["expected_revision"])
    records, package = _checkpoint(plan, data["checkpoint"], revision)
    remaining = _STAGES[len(records):]
    count = data["steps_this_call"]
    if count is not None and (type(count) is not int or count < 1):
        raise ValueError("Use a positive step count or null for all remaining stages")
    selected = remaining if count is None else remaining[:count]
    for name in selected:
        record, output = _stage(plan, records, name)
        records.append(record)
        if output is not None:
            package = output
    checkpoint = _checkpoint_value(plan, revision + int(bool(selected)), records)
    result = {"plan_sha256": value_digest(plan), "checkpoint": checkpoint, "complete": len(records) == len(_STAGES),
              "newly_completed_stages": list(selected), "pending_stages": list(_STAGES[len(records):]),
              "external_actions": 0, "note": "Local workbook and document computations only; nothing posted, uploaded, ordered or sent."}
    if package is not None:
        return _artifact(result, package, "zip")
    return _json_artifact(result, checkpoint)


def _surface(value):
    if not isinstance(value, str) or value not in _SURFACES:
        raise ValueError("Use a supported descriptive surface label")
    return value


def portable_commercial_document_state(request):
    """F435 — manual export/import of one fixed local task's plan and exact checkpoint."""
    mode = request.get("mode") if isinstance(request, dict) else None
    if mode == "export":
        data = _object(request, ("mode", "plan", "expected_plan_sha256", "checkpoint", "expected_revision", "source_surface"))
        plan = _plan(data["plan"])
        if value_digest(plan) != _sha(data["expected_plan_sha256"]):
            raise ValueError("Plan digest mismatch")
        revision = _revision(data["expected_revision"])
        records, _ = _checkpoint(plan, data["checkpoint"], revision)
        envelope = {"schema": _PORTABLE_SCHEMA, **_scope(plan), "source_surface_label": _surface(data["source_surface"]),
                    "plan": plan, "plan_sha256": value_digest(plan), "checkpoint": _checkpoint_value(plan, revision, records)}
        result = {"portable_state": envelope, "portable_state_sha256": value_digest(envelope),
                  "completed_stages": [row["stage"] for row in records], "actual_surface_transfer": False}
        return _json_artifact(result, envelope)
    if mode == "import":
        data = _object(request, ("mode",) + _SCOPE + ("portable_state", "expected_state_sha256", "destination_surface"))
        envelope = _object(data["portable_state"], ("schema",) + _SCOPE + ("source_surface_label", "plan", "plan_sha256", "checkpoint"))
        plan = _plan(envelope["plan"])
        if (envelope["schema"] != _PORTABLE_SCHEMA or _scope(envelope) != _scope(data) or _scope(plan) != _scope(data)
                or value_digest(plan) != _sha(envelope["plan_sha256"]) or value_digest(envelope) != _sha(data["expected_state_sha256"])):
            raise ValueError("Portable state scope, plan or exact digest mismatch")
        _surface(envelope["source_surface_label"])
        destination = _surface(data["destination_surface"])
        revision = _revision(envelope["checkpoint"].get("revision") if isinstance(envelope["checkpoint"], dict) else None)
        records, _ = _checkpoint(plan, envelope["checkpoint"], revision)
        result = {"plan": plan, "plan_sha256": value_digest(plan), "checkpoint": _checkpoint_value(plan, revision, records),
                  "destination_surface_label": destination, "completed_stages": [row["stage"] for row in records],
                  "pending_stages": list(_STAGES[len(records):]), "actual_surface_transfer": False,
                  "note": "Validated manual local state import. Surface labels are descriptive, not authentication. No session, credential, provider or generic pending agent action is transferred."}
        return _json_artifact(result, {"plan": plan, "checkpoint": result["checkpoint"]})
    raise ValueError("Choose export or import")

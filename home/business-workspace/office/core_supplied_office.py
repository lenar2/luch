"""Pass supplied Core inputs to the existing office functions and return their bytes."""
from base64 import b64encode
from hashlib import sha256
from importlib import import_module
import json
import sys


FRAME = 480 * 1024


def _handler(operation):
    if operation == "office_presentation_create":
        from presentation_pptx import create_pptx

        def create_presentation(spec):
            return {"editable_source": spec}, create_pptx(spec), "pptx"

        return create_presentation, "pptx"
    if operation == "office_presentation_edit":
        from presentation_pptx import edit_slide

        def edit_presentation(request):
            if type(request) is not dict or set(request) != {"spec", "index", "slide"}:
                raise ValueError("invalid presentation edit")
            updated, artifact = edit_slide(request["spec"], request["index"], request["slide"])
            return {"editable_source": updated}, artifact, "pptx"

        return edit_presentation, "pptx"
    if operation == "meeting_minutes_docx":
        from meeting_minutes_local import meeting_minutes_docx

        return meeting_minutes_docx, "docx"
    if operation == "pdf_document_export":
        from document_media import pdf_document_export

        def export_pdf(spec):
            source, artifact, extension = pdf_document_export(spec)
            return {"editable_source": source}, artifact, extension

        return export_pdf, "pdf"
    if operation == "business_opportunity_proposal_draft":
        from proposal_return_documents import business_opportunity_proposal_draft

        return business_opportunity_proposal_draft, "docx"
    if operation == "supplied_document_manifest_lookup":
        from local_business_organizer import supplied_document_manifest_lookup

        return supplied_document_manifest_lookup, None
    if operation == "business_document_bundle_export":
        from document_bundle import business_document_bundle_export

        return business_document_bundle_export, "zip"
    if operation == "office_document_create":
        from document_docx import create_docx

        def create_document(spec):
            return {"editable_source": spec}, create_docx(spec), "docx"

        return create_document, "docx"
    if operation == "office_document_edit":
        from document_docx import edit_docx_block
        from office_evidence import _object

        def edit_document(request):
            args = _object(request, ("spec", "index", "block"))
            updated, artifact = edit_docx_block(args["spec"], args["index"], args["block"])
            return {"editable_source": updated}, artifact, "docx"

        return edit_document, "docx"
    if operation == "docx_supplied_text_review":
        from supplied_binary_review import docx_supplied_text_review

        return docx_supplied_text_review, None
    if operation == "workbook_summary":
        from office_evidence import _object, _text, workbook_summary

        def summarize_workbook(request):
            args = _object(request, ("source_ref", "workbook"))
            source = _text(args["source_ref"], "source_ref")
            report = workbook_summary(args["workbook"])
            for sheet, supplied in zip(report["sheets"], args["workbook"]["sheets"]):
                locations = {}
                for position, column in enumerate(sheet["columns"]):
                    label = column["column"]
                    column["source_range"] = f"{label}1:{label}{sheet['rows']}"
                    for stats in column["numeric_stats_by_supplied_format"]:
                        stats["cell_refs"] = []
                        locations[position, stats["format"]] = (label, stats["cell_refs"])
                for row_index, row in enumerate(supplied["rows"], 1):
                    for position, cell in enumerate(row):
                        if cell is not None and cell["type"] == "number":
                            column, cells = locations[position, cell.get("format", "general")]
                            cells.append(f"{column}{row_index}")
            return {**report, "source_ref": source}

        return summarize_workbook, None
    if operation == "xlsx_supplied_cell_review":
        from office_evidence import _column_name, _object, _text
        from supplied_binary_review import xlsx_supplied_cell_review

        import_module("openpyxl")

        def read_sheet(request):
            args = _object(request, ("source_ref", "file", "sheet_name", "row_limit", "column_limit"))
            source = _text(args["source_ref"], "source_ref")
            supplied = {key: value for key, value in args.items() if key != "source_ref"}
            report = xlsx_supplied_cell_review(supplied)
            for row in report.get("rows", ()):
                for cell in row["cells"]:
                    if cell is not None:
                        cell["cell_ref"] = f"{_column_name(cell['column'] - 1)}{row['row']}"
            return {**report, "source_ref": source, "sheet_name": args["sheet_name"]}

        return read_sheet, None
    return None, None


def prepare(request):
    if type(request) is not dict or set(request) != {"operation", "arguments"}:
        return {"ok": False, "error": "invalid_office_request"}
    if type(request["operation"]) is not str or type(request["arguments"]) is not dict:
        return {"ok": False, "error": "invalid_office_request"}
    try:
        handler, extension = _handler(request["operation"])
    except ImportError:
        return {"ok": False, "error": "office_engine_not_configured", "status": "not_configured"}
    if handler is None:
        return {"ok": False, "error": "unknown_office_artifact_operation"}
    try:
        prepared = handler(request["arguments"])
    except (ValueError, TypeError, UnicodeError) as error:
        if request["operation"] == "pdf_document_export" and (
            isinstance(error.__cause__, ImportError)
            or str(error) == "A trusted local Unicode TrueType font is required for PDF export"
        ):
            return {"ok": False, "error": "office_engine_not_configured", "status": "not_configured"}
        return {"ok": False, "error": "invalid_office_source_data", "detail": str(error)[:400]}
    if extension is None:
        if prepared.get("ok") is False:
            return {**prepared, "error": prepared.get("reason", "office_result_unavailable")}
        return {"ok": True, "result": prepared}
    summary, artifact, actual_extension = prepared
    data = artifact.data
    if actual_extension != extension or type(data) is not bytes or artifact.sha256 != sha256(data).hexdigest():
        return {"ok": False, "error": "office_artifact_integrity_failed"}
    if len(data) > FRAME:
        return {"ok": False, "error": "result_too_large"}
    return {
        "ok": True,
        "result": summary,
        "artifact": {
            "extension": extension,
            "bytes": len(data),
            "sha256": artifact.sha256,
            "content": b64encode(data).decode("ascii"),
        },
    }


def _encode(result):
    return json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def main():
    raw = sys.stdin.buffer.read(FRAME + 1)
    if len(raw) > FRAME:
        result = {"ok": False, "error": "input_too_large"}
    else:
        try:
            result = prepare(json.loads(raw))
        except (ValueError, UnicodeError, RecursionError):
            result = {"ok": False, "error": "invalid_office_request"}
    payload = _encode(result)
    if len(payload) > FRAME:
        payload = _encode({"ok": False, "error": "result_too_large"})
    sys.stdout.buffer.write(payload)


if __name__ == "__main__":
    main()

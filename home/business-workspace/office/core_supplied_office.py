"""Pass supplied Core inputs to the existing office functions and return their bytes."""
from base64 import b64encode
from hashlib import sha256
import json
import sys


FRAME = 480 * 1024


def _handler(operation):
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

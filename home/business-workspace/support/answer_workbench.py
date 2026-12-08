"""Manual supplied-policy support answers; no retrieval or sending."""
import json
import sys
from support_answer import prepare_support_answer

SAMPLE = {
    "mode": "supplied", "locale": "en", "as_of": "2026-12-07",
    "fact_ids": ["support-hours"], "case_scope": {"product": "course-1"},
    "records": [
        {"fact_id": "support-hours", "source_id": "policy-1",
         "applies_to": {"product": "course-1"}, "valid_from": "2026-12-01",
         "valid_through": None, "reply_text": "Support is available during the stated business hours."}
    ],
}

def batch_support_policy_review(request):
    """F324: separate, manual drafts for explicit supplied inbound cases."""
    if not isinstance(request, dict) or set(request) != {"cases"} or not isinstance(request["cases"], list):
        raise ValueError("Expected an explicit list of supplied cases")
    by_case = {}
    by_inbound = {}
    conflicts = set()
    for row in request["cases"]:
        if not isinstance(row, dict) or set(row) != {"case_ref", "inbound_ref", "request"}:
            raise ValueError("Each case requires case_ref, inbound_ref and request")
        for field in ("case_ref", "inbound_ref"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError("Each case requires explicit record references")
        ref = row["case_ref"]
        inbound = row["inbound_ref"]
        if inbound in by_inbound and by_inbound[inbound] != ref:
            conflicts.update((ref, by_inbound[inbound]))
        else:
            by_inbound[inbound] = ref
        if ref in by_case and by_case[ref] != row:
            conflicts.add(ref)
        else:
            by_case[ref] = row
    results = []
    for ref, row in by_case.items():
        if ref in conflicts:
            results.append({"case_ref": ref, "status": "conflicting_case_evidence", "draft": None})
            continue
        try:
            supplied = row["request"]
            if not isinstance(supplied, dict) or supplied.get("mode") != "supplied":
                raise ValueError("Each case must carry its own supplied policy records")
            answer = prepare_support_answer(supplied)
            results.append({"case_ref": ref, "inbound_ref": row["inbound_ref"],
                            "status": "draft_review", "answer": answer, "send_performed": False})
        except (TypeError, ValueError, KeyError) as error:
            results.append({"case_ref": ref, "inbound_ref": row["inbound_ref"],
                            "status": "invalid_supplied_case", "error": str(error), "draft": None})
    return {"ok": True, "cases": results, "send_performed": False,
            "note": "Each case uses only its own supplied records. No recipient selection, provider retrieval or dispatch."}

def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Open this workspace in an interactive local terminal.")
        return
    ru = "--ru" in sys.argv
    sample = dict(SAMPLE)
    sample["locale"] = "ru" if ru else "en"
    print("LUCH · F232 / F324 · Support drafts from supplied business policy")
    while True:
        try:
            print("1. Single case (F232)\n2. Separate supplied-case review (F324)")
            choice = input("Operation (q to exit): ").strip()
            if choice.lower() == "q":
                return
            if choice not in {"1", "2"}:
                continue
            print(json.dumps(sample if choice == "1" else {"cases": [
                {"case_ref": "case-1", "inbound_ref": "message-1", "request": sample}
            ]}, ensure_ascii=True, indent=2))
            raw = input("JSON (q to exit): ").strip()
            if raw.lower() == "q":
                return
            try:
                request = json.loads(raw)
                if choice == "1":
                    if not isinstance(request, dict) or request.get("mode") != "supplied":
                        raise ValueError("This local workspace accepts supplied mode only")
                    result = prepare_support_answer(request)
                else:
                    result = batch_support_policy_review(request)
                print(json.dumps(result, ensure_ascii=True, indent=2))
            except (TypeError, ValueError, KeyError) as error:
                print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=True))
        except (EOFError, KeyboardInterrupt):
            return

if __name__ == "__main__":
    main()

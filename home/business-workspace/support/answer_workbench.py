"""Manual supplied-policy support answer; no retrieval or sending."""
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

def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Open this workspace in an interactive local terminal.")
        return
    ru = "--ru" in sys.argv
    sample = dict(SAMPLE)
    sample["locale"] = "ru" if ru else "en"
    print("LUCH · F232 · Support answer draft from supplied business policy")
    print(json.dumps(sample, ensure_ascii=True, indent=2))
    while True:
        try:
            raw = input("JSON (q to exit): ").strip()
            if raw.lower() == "q":
                return
            try:
                request = json.loads(raw)
                if not isinstance(request, dict) or request.get("mode") != "supplied":
                    raise ValueError("This local workspace accepts supplied mode only")
                result = prepare_support_answer(request)
                print(json.dumps(result, ensure_ascii=True, indent=2))
            except (TypeError, ValueError, KeyError) as error:
                print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=True))
        except (EOFError, KeyboardInterrupt):
            return

if __name__ == "__main__":
    main()

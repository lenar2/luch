"""Write an isolated edge candidate. Never installs/reloads Caddy.
python edge_preview.py SOURCE_COPY NEW_TEST_COPY
"""
import hashlib
import re
import sys
from pathlib import Path

BEFORE="710721c21991bc79361b741242a727c8ba40551b99926a75dc02de35df73b736"
AFTER="c96efe375d22f2bd812ae55146770e111856ed265320eedb9e453e5516475304"
EXTRA=b" /home/install /home/install/ /home/install.js"
MATCH=rb"(?m)^(\s*@home_canonical_account path [^\r\n]+)$"


def compose(raw):
    if hashlib.sha256(raw).hexdigest()!=BEFORE:
        raise ValueError("Edge source changed. Stop and rebase.")
    matches=list(re.finditer(MATCH,raw))
    if len(matches)!=1 or b"/home/install" in matches[0][0]:
        raise ValueError("Unexpected install route.")
    candidate,n=re.subn(MATCH,lambda m:m[0]+EXTRA,raw)
    if n!=1 or hashlib.sha256(candidate).hexdigest()!=AFTER:
        raise ValueError("Edge output changed.")
    return candidate


if __name__=="__main__":
    source,out=map(Path,sys.argv[1:])
    if not source.is_file() or source.is_symlink() or out.resolve().is_relative_to("/etc"):
        raise SystemExit("Use regular isolated source and output copies, not the live edge.")
    candidate=compose(source.read_bytes())
    with out.open("xb") as f:
        f.write(candidate)

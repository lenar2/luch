"""Stage the guest form readiness fix against a fresh publisher source snapshot."""
import argparse
import hashlib
import json
from pathlib import Path


SOURCES = {
    "index.html": "5cff5f63582629a56b618996ece1c591ffb5c102e1f674bf7321cdf5d94fb544",
    "ru/index.html": "b7c20b07f894c134c639ea8bbf371df1c95223f1d9159427889df1a024d31c0b",
    "assets/guest-task-focus-1.js": "36a8b3c6cb1fb8dd6d4e9dd4805b4035decac2f09a62151541043672c1a847f7",
}
HTML = (
    (b'<form id="guest-form" class="guest-box">', b'<form id="guest-form" class="guest-box" aria-busy="true">'),
    (b'id="guest-send" class="guest-send" type="submit"', b'id="guest-send" class="guest-send" type="submit" disabled'),
    (b'src="/assets/guest-task-focus-1.js"', b'src="/assets/guest-task-focus-1.js?v=website-hea-r1-ready"'),
)
JS = ((b'token=loadToken();if(', b'form.removeAttribute("aria-busy");send.disabled=false;\ntoken=loadToken();if('),)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def stage(root, output):
    postimages = {}
    receipt = {}
    for name, expected in SOURCES.items():
        content = (root / name).read_bytes()
        if digest(content) != expected:
            raise ValueError(f"Source changed: {name}")
        for before, after in (JS if name.endswith(".js") else HTML):
            if content.count(before) != 1:
                raise ValueError(f"Expected a single match in {name}")
            content = content.replace(before, after, 1)
        postimages[name] = content
        receipt[name] = {"before": expected, "after": digest(content), "bytes": len(content)}

    output.mkdir(parents=True, exist_ok=False)
    for name, content in postimages.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    (output / "manifest.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.root, args.output)

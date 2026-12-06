"""Build exact forward and reverse archives for the three deployed F315 targets."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile

FILES = ("ordinary/server.mjs", "protected/server.mjs", "worker/home/app/unified_inbox.py")
BEFORE = dict(zip(FILES, (
    "684190af42912a18b8479503c5f6f101f0ce2db56fc6b603a4bd75a1afa871f2",
    "374d063a1cbb175d4656fa4da56711058b8a5d0a9f25b508f4afea9b9dea4516",
    "041442a12f74c55d46a49d0511b272e4c01722de22f8e601883eeaf167ee32fe",
)))
WORKER_PIN = "01fd76a2d10b7bbe3586603628911bbaa2293ee0c177ef1a90a54b4177bab84a"
REGISTRY_PIN = "f25dadedcaa24262788fbb56784b1284a3e0f7589410378c1865fe3d3c105191"

def digest(source):
    return hashlib.sha256(source).hexdigest()

def pinned(path, pin):
    value = path.read_bytes()
    if digest(value) != pin:
        raise ValueError(f"Release preimage changed: {path.name}")
    return value

def unique_line(source, prefix):
    matches = [line for line in source.splitlines(keepends=True) if line.startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one source marker: {prefix}")
    return matches[0]

def compose_gateway(original, registry):
    source = original.decode()
    start = registry.index("const INBOX_SOURCE_JSON=")
    stop = registry.index("const INBOX_PORT_DESCRIPTORS=", start)
    marker = unique_line(source, "const INBOX_PORT_DESCRIPTORS=")
    source = source.replace(marker, registry[start:stop] + marker, 1)
    for prefix in ('  {name:"inbox_history",', '    inbox_history:{'):
        source = source.replace(unique_line(source, prefix), unique_line(registry, prefix), 1)
    return source.encode()

def archive(path, before, after):
    records = {key: {"preimage":digest(before[key]), "candidate":digest(after[key])} for key in FILES}
    manifest = (json.dumps({"files": records}, sort_keys=True, indent=2) + "\n").encode()
    entries = {"manifest.json": manifest}
    for key in FILES:
        entries["prior/" + key] = before[key]
        entries["next/" + key] = after[key]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as dest:
        for key, content in sorted(entries.items()):
            record = tarfile.TarInfo(key)
            record.mode = 0o600
            record.size = len(content)
            dest.addfile(record, io.BytesIO(content))
    with path.open("xb") as out:
        with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as zipped:
            zipped.write(buf.getvalue())
    return {"filename": path.name, "archive_sha256": digest(path.read_bytes()), "manifest_sha256": digest(manifest)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ordinary", "protected", "worker", "product_home", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    before = {key: pinned(path, BEFORE[key]) for key,path in zip(FILES,(args.ordinary,args.protected,args.worker))}
    reg = pinned(args.product_home / "app/core_inbox_registration.mjs", REGISTRY_PIN).decode()
    after = {key: compose_gateway(before[key], reg) for key in FILES[:2]}
    after[FILES[2]] = pinned(args.product_home / "app/unified_inbox.py", WORKER_PIN)
    args.output.mkdir()
    for key in FILES[:2]:
        name = key.split("/")[0]
        (args.output / f"{name}.candidate.mjs").write_bytes(after[key])
    print(json.dumps({
        "before": BEFORE, "after": {key:digest(val) for key,val in after.items()},
        "forward": archive(args.output / "forward.tar.gz", before, after),
        "rollback": archive(args.output / "rollback.tar.gz", after, before),
    }, indent=2))

if __name__ == "__main__":
    main()

"""Compose PR38 on a pinned AWS Home SOURCE export. Never deploys.

python compose.py AWS_SOURCE PILOT_HOME NEW_TEST_OUTPUT
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
M = json.loads((ROOT / "manifest.json").read_text())
PATCH = ROOT.parent / "private-pilot-mounted-v1" / "backend.patch"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def read(root, name, digest):
    relative = Path(name)
    require(len(relative.parts) == 2 and relative.parts[0] in ("app", "frontend")
            and relative.name not in (".", "..") and root.is_dir()
            and not (root / relative.parent).is_symlink(), "Invalid source path: " + name)
    p = root / relative
    require(p.is_file() and not p.is_symlink(), "Missing or nonregular source: " + name)
    data = p.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, "Changed source: " + name)
    return data


def compose(source, pilot, out):
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(), "Output must be new.")
    require(source not in out.parents and pilot not in out.parents, "Output must be separate from input.")
    raw_patch = PATCH.read_bytes()
    require(hashlib.sha256(raw_patch).hexdigest() == M["patch_sha256"], "Unexpected patch bytes.")
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        candidate = Path(temp) / "home"
        for name, digest in M["aws_source"].items():
            data = read(source, name, digest)
            target = candidate / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
        for name,digest in M["pilot_overlay"].items():
            if name not in M["aws_source"]:
                p = source / name
                require(not p.exists() and not p.is_symlink(), "Unexpected existing pilot path: " + name)
            data = read(pilot, name, digest)
            (candidate / name).write_bytes(data)
        subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "--no-backup-if-mismatch", "-p1"],
                       cwd=candidate, input=raw_patch, check=True)
        expected = M["aws_source"] | M["pilot_overlay"] | M["patched"]
        require({str(p.relative_to(candidate)) for p in candidate.rglob("*") if not p.is_dir()}
                == set(expected), "Unexpected output files.")
        for name,digest in expected.items():
            read(candidate, name, digest)
        require(not out.exists() and not out.is_symlink(), "Output path appeared.")
        candidate.rename(out)
    print("Verified", len(M["aws_source"] | M["pilot_overlay"] | M["patched"]), "paths; source only.")


if __name__ == "__main__":
    require(len(sys.argv)==4, __doc__)
    source,pilot,out=map(Path,sys.argv[1:])
    require(not out.is_symlink(),"Output must not be a symlink.")
    compose(source.resolve(),pilot.resolve(),out.resolve())

"""Compose only the private-app delta on an authorized pinned Home SOURCE copy.

Usage: python compose.py BASELINE_HOME PILOT_HOME NEW_TEST_OUTPUT
This is deliberately not a deployment script. Use a disposable workspace and
source only: no production mounts, account state, credentials or runtime.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
M = json.loads((ROOT / "manifest.json").read_text())
OVERLAY = {
    "app/studio_install.py", "app/studio_private_result.py",
    "frontend/install.html", "frontend/install.js", "frontend/studio.html",
    "frontend/studio.js", "frontend/studio-sdk-check.py",
}

def exact(path, sha):
    return path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == sha

def require(test, message):
    if not test:
        raise SystemExit(message)

def compose(baseline, pilot, output):
    require(not output.exists() and not output.is_symlink() and output.parent.is_dir(), "Output must be new.")
    require(baseline not in output.parents and pilot not in output.parents, "Use a separate test directory.")
    require(set(M["pilot_overlay"]) == OVERLAY, "Unexpected overlay paths.")
    require(exact(ROOT/"backend.patch", M["patch_sha256"]), "Patch drift.")
    for path, digest in M["baseline"].items():
        require(exact(baseline/path, digest), "Baseline drift: "+path)
    for path,digest in M["pilot_overlay"].items():
        require(exact(pilot/path, digest), "Pilot drift: "+path)
    for new_path in OVERLAY - M["baseline"].keys():
        require(not (baseline/new_path).exists() and not (baseline/new_path).is_symlink(), "Unexpected preexisting path: "+new_path)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)/"candidate"
        shutil.copytree(baseline,work,symlinks=True)
        for path,digest in M["baseline"].items():
            require(exact(work/path,digest),"Copied baseline drift: "+path)
        with (ROOT/"backend.patch").open("rb") as patch:
            subprocess.run(["patch","--batch","--forward","--fuzz=0","-p1"],cwd=work,stdin=patch,check=True)
        for path in sorted(OVERLAY):
            shutil.copyfile(pilot/path,work/path)
        expected = M["baseline"] | M["pilot_overlay"] | M["patched"]
        for path,digest in expected.items():
            require(exact(work/path,digest),"Output drift: "+path)
        require(not output.exists() and not output.is_symlink(), "Output path appeared.")
        work.rename(output)
    print("Verified",len(expected),"source paths in composed test output.")

if __name__ == "__main__":
    if len(sys.argv)!=4:
        raise SystemExit(__doc__)
    baseline,pilot,output=map(Path,sys.argv[1:])
    require(not output.is_symlink(), "Output must not be a symlink.")
    compose(baseline.resolve(),pilot.resolve(),output.resolve())

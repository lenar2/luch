"""Generate-only overlay for the pinned, already deployed consent.js. Never installs."""
import argparse
from hashlib import sha256
from pathlib import Path

BASE = "21758c1e4318b576cfc39354390a6a798a9c66f9de83143261b49acf580d27cc"
HERE = Path(__file__).resolve().parent


def assemble(source):
    if sha256(source).hexdigest() != BASE:
        raise ValueError("unexpected_existing_consent_asset")
    s = source.decode("utf-8")
    def swap(old, new):
        nonlocal s
        if s.count(old) != 1:
            raise ValueError("consent_asset_anchor_changed")
        s = s.replace(old, new, 1)
    swap("  function scopeDescription(scope) {",
         (HERE / "permission-mode.js").read_text(encoding="utf-8") +
         "  function scopeDescription(scope) {")
    swap('    url.searchParams.set("authorization_id", authorizationId);', '''    if (permissionId !== null) url.searchParams.set("manage_client", permissionId);
    else url.searchParams.set("authorization_id", authorizationId);''')
    swap("  async function loadAuthorization() {",
         "  async function loadAuthorization() {\n    if (permissionId !== null) return loadPermission();")
    swap("if (busy || !client || !authorizationId) return;",
         "if (busy || !client || (!authorizationId && !permissionId)) return;")
    swap("    if (!authorizationId) throw", "    if (permissionId === \"\" || (!authorizationId && permissionId === null)) throw")
    return s.encode("utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("existing", type=Path)
    p.add_argument("output_copy", type=Path)
    a = p.parse_args()
    output = assemble(a.existing.read_bytes())
    # No in-place overwrite; operator owns deployment/rollback.
    with a.output_copy.open("xb") as f:
        f.write(output)
    print(sha256(output).hexdigest())

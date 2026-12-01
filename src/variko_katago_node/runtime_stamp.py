"""Digest the actual installed package and both packaged contract roots."""

import hashlib
import json
from pathlib import Path

CONTRACTS = {
    "compute": "protocol/pins.json",
    "pairing": "pairing/data/schema.json",
}


def package_digest(root):
    root = Path(root)
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in {".py", ".json"} and "__pycache__" not in path.parts:
            name = path.relative_to(root).as_posix().encode()
            digest.update(len(name).to_bytes(4, "big") + name)
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def make_stamp(package):
    package = Path(package)
    return {
        "schema_version": 1,
        "package_digest": package_digest(package),
        "contracts": {
            name: hashlib.sha256((package / relative).read_bytes()).hexdigest()
            for name, relative in CONTRACTS.items()
            if (package / relative).is_file()
        },
    }


def inspect_runtime(package=None, checkout=None, stamp=None):
    package = Path(package or Path(__file__).parent)
    installed = make_stamp(package)
    result = {
        "status": "native_unstamped",
        "installed_package_digest": installed["package_digest"],
        "contracts": installed["contracts"],
    }
    if checkout:
        checkout = Path(checkout)
        if checkout.is_dir():
            result["checkout_package_digest"] = package_digest(checkout)
    if stamp and Path(stamp).is_file():
        try:
            recorded = json.loads(Path(stamp).read_text(encoding="utf-8"))
            result["status"] = (
                "match"
                if recorded == installed
                and result.get("checkout_package_digest") == installed["package_digest"]
                else "mismatch"
            )
        except (OSError, ValueError):
            result["status"] = "mismatch"
    return result


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 3 or sys.argv[1] != "--write":
        raise SystemExit(2)
    Path(sys.argv[2]).write_text(json.dumps(make_stamp(Path(__file__).parent)), encoding="utf-8")

import json

from variko_katago_node.runtime_stamp import inspect_runtime, make_stamp


def test_installed_artifact_and_contracts_match_checkout_until_source_changes(tmp_path):
    package = tmp_path / "installed/variko_katago_node"
    checkout = tmp_path / "checkout/src/variko_katago_node"
    for root in (package, checkout):
        (root / "pairing/data").mkdir(parents=True)
        (root / "protocol").mkdir()
        (root / "__init__.py").write_text("VERSION='fixture'\n")
        (root / "pairing/data/schema.json").write_text('{"version":"1.0.0"}')
        (root / "protocol/pins.json").write_text('{"protocol":"1.0.0"}')
    stamp = tmp_path / "image-stamp.json"
    stamp.write_text(json.dumps(make_stamp(package)))
    first = inspect_runtime(package, checkout, stamp)
    assert first["status"] == "match"
    assert first["installed_package_digest"] == first["checkout_package_digest"]
    assert set(first["contracts"]) == {"compute", "pairing"}
    (checkout / "__init__.py").write_text("VERSION='changed'\n")
    assert inspect_runtime(package, checkout, stamp)["status"] == "mismatch"
    (checkout / "__init__.py").write_text("VERSION='fixture'\n")
    (package / "__init__.py").write_text("VERSION='tampered'\n")
    assert inspect_runtime(package, checkout, stamp)["status"] == "mismatch"


def test_runtime_stamp_does_not_depend_on_checkout_git_sha(tmp_path):
    package = tmp_path / "variko_katago_node"
    package.mkdir()
    (package / "__init__.py").write_text("x=1")
    assert inspect_runtime(package, None, None)["status"] == "native_unstamped"

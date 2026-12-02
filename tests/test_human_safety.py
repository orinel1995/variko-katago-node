import pytest


def test_human_fetch_never_overwrites_an_existing_different_artifact(tmp_path, monkeypatch):
    from variko_katago_node.onboarding import human
    from variko_katago_node.onboarding.artifacts import ArtifactError

    primary = tmp_path / "already-configured-rl.bin.gz"
    primary.write_bytes(b"working-primary")
    monkeypatch.setattr(
        human, "download", lambda _url, path, *_args, **_kw: path.write_bytes(b"human")
    )
    with pytest.raises(ArtifactError, match="artifact_destination_conflict"):
        human.fetch(primary)
    assert primary.read_bytes() == b"working-primary"


@pytest.mark.parametrize("missing", [True, False])
async def test_enable_missing_or_wrong_hash_preserves_working_config(
    bundle_configured, tmp_path, monkeypatch, missing
):
    import asyncio
    from pathlib import Path

    from variko_katago_node.config import ConfigError
    from variko_katago_node.onboarding import human
    from variko_katago_node.onboarding.storage import save_config

    _, _, dual = bundle_configured()
    _, _, rl = bundle_configured(human=False)
    monkeypatch.setattr(human, "PIN", {"sha256": dual.engine.human_model_sha256})
    path = tmp_path / "node.toml"
    save_config(rl, path, confirmed=True)
    before = await asyncio.to_thread(path.read_bytes)
    model = Path(dual.engine.human_model)
    if missing:
        await asyncio.to_thread(model.unlink)
    else:
        await asyncio.to_thread(model.write_bytes, b"corrupt")
    with pytest.raises(ConfigError, match="engine_artifact_missing|model_integrity_failed"):
        await human.activate(path, model=model)
    assert await asyncio.to_thread(path.read_bytes) == before

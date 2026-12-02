import sys
from pathlib import Path

import pytest


@pytest.fixture
def fake_command():
    path = Path(__file__).resolve().parents[1] / "src/variko_katago_node/reference/fake_engine.py"
    # Windows venv redirector retains inherited pipe handles even after the child
    # closes stdout. Use the underlying interpreter for this stdlib-only fixture.
    return [sys._base_executable, "-u", str(path)]


@pytest.fixture
def bundle_configured(tmp_path, fake_command, monkeypatch):
    import gzip
    import hashlib
    import json

    from variko_katago_node.config import from_dict
    from variko_katago_node.engine import Engine
    from variko_katago_node.resources import Resources

    def make(*, human=True, permitted=True, mutate=None, flags=()):
        rows = []
        settings = {"executable": fake_command[0], "config": str(tmp_path / "engine.cfg")}
        (tmp_path / "engine.cfg").write_text("reportAnalysisWinratesAs = BLACK\n")
        for role in ["rl", "human"] if human else ["rl"]:
            path = tmp_path / f"{role}.bin.gz"
            path.write_bytes(gzip.compress(f"SYNTHETIC-{role}\n14\n".encode(), mtime=0))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            key = "model" if role == "rl" else "human_model"
            settings[key], settings[key + "_sha256"] = str(path), digest
            rows.append(
                dict(
                    name=str(path),
                    internalName=f"SYNTHETIC-{role}",
                    usesHumanSLProfile=role == "human",
                    version=14,
                )
            )
        if mutate:
            mutate(rows)
        introspection = tmp_path / "models.json"
        introspection.write_text(json.dumps(rows))
        config = from_dict(
            {
                "engine": settings,
                "resources": {
                    "human_model": human and permitted,
                    "model": settings["model_sha256"],
                    "overrides": ["humanSLProfile", "conservativePass"],
                },
            }
        )
        if human:
            from variko_katago_node.bundle import PROFILE_MODELS

            monkeypatch.setitem(PROFILE_MODELS, settings["human_model_sha256"], "SYNTHETIC-human")
        resources = Resources(config.policy)
        engine = Engine(
            [*fake_command, "--models-json", str(introspection), "--human-output", *flags],
            configuration=config,
            resources=resources,
        )
        return engine, resources, config

    return make

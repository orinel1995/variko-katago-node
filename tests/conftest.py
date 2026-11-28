import sys
from pathlib import Path

import pytest


@pytest.fixture
def fake_command():
    path = Path(__file__).resolve().parents[1] / "src/variko_katago_node/reference/fake_engine.py"
    # Windows venv redirector retains inherited pipe handles even after the child
    # closes stdout. Use the underlying interpreter for this stdlib-only fixture.
    return [sys._base_executable, "-u", str(path)]

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture
def tiny_instance():
    # 2 jobs x 2 machines; all operations use both machines exactly once.
    return {
        "nombre": "tiny",
        "n_jobs": 2,
        "n_mach": 2,
        "jobs": [
            [[0, 3], [1, 2]],
            [[1, 2], [0, 2]],
        ],
        "bks": 5,
        "familia": "TEST",
    }


@pytest.fixture
def single_machine_instance():
    return {"n_jobs": 2, "n_mach": 1, "jobs": [[[0, 1]], [[0, 1]]], "bks": 1}

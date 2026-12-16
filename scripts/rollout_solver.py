"""Compatibility facade for the rollout core in :mod:`jssp.rollout`."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from jssp.rollout import CPP_SOURCE, canonicalize, core, resolver_rollout  # noqa: E402,F401

from __future__ import annotations

from types import SimpleNamespace

import pytest

import jssp.rollout as R
from jssp.gt import verify_schedule
from jssp.instances import scale_instance


@pytest.fixture(autouse=True)
def restore_rollout_state():
    old_core, old_tried = R._CORE, R._TRIED
    yield
    R._CORE, R._TRIED = old_core, old_tried


def test_canonicalize(tiny_instance):
    jobs, mean_raw = R.canonicalize(tiny_instance)
    assert mean_raw == pytest.approx(2.25)
    assert jobs[0][0] == (0, round(3 / 2.25, 9))
    scaled = scale_instance(tiny_instance, 10.0)
    jobs2, mean2 = R.canonicalize(scaled)
    assert mean2 == pytest.approx(22.5)
    assert jobs == jobs2


def test_core_compile_cache_and_missing_compiler(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "CACHE_DIR", tmp_path / "cache")
    R._CORE, R._TRIED = None, False
    binary = R.core()
    assert (tmp_path / "cache").exists()
    # Second call hits the existing binary branch inside _compile.
    assert R._compile() == binary

    monkeypatch.setattr(R, "CACHE_DIR", tmp_path / "empty_cache")
    monkeypatch.setattr(R.shutil, "which", lambda name: None)
    R._CORE, R._TRIED = None, False
    assert R._compile() is None
    with pytest.raises(RuntimeError, match="C\\+\\+ compiler unavailable"):
        R.core()


def test_resolver_rollout_b1_b4_and_invalid_B(tiny_instance):
    R._CORE, R._TRIED = None, False
    r1 = R.resolver_rollout(tiny_instance, B=1, return_agenda=True)
    ok, rec, msg = verify_schedule(tiny_instance, r1["agenda"])
    assert ok, msg
    assert rec == pytest.approx(r1["makespan"])
    assert r1["B"] == 1 and r1["motor"] == "cpp" and r1["valido"] is True
    assert len(r1["secuencia"]) == 4

    r4 = R.resolver_rollout(tiny_instance, B=4, return_agenda=False)
    assert r4["agenda"] is None and r4["makespan"] <= r1["makespan"]
    with pytest.raises(ValueError, match="B must be"):
        R.resolver_rollout(tiny_instance, B=0)


def test_resolver_rollout_error_guards(monkeypatch):
    monkeypatch.setattr(R, "core", lambda: "fake-core")

    def fake_run(stdout):
        def run(*args, **kwargs):
            return SimpleNamespace(stdout=stdout)
        return run

    tiny = {"n_jobs": 2, "n_mach": 2,
            "jobs": [[[0, 1], [1, 1]], [[1, 1], [0, 1]]]}
    monkeypatch.setattr(R.subprocess, "run", fake_run("2\n0 1\n"))
    with pytest.raises(RuntimeError, match="Invalid sequence length"):
        R.resolver_rollout(tiny)

    one = {"n_jobs": 1, "n_mach": 1, "jobs": [[[0, 2]]]}
    monkeypatch.setattr(R.subprocess, "run", fake_run("999\n0\n"))
    with pytest.raises(RuntimeError, match="Makespan mismatch"):
        R.resolver_rollout(one)

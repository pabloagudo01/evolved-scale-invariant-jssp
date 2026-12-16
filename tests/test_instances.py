from __future__ import annotations

import hashlib
import json

import pytest

from jssp.instances import (
    data_root,
    load_benchmarks,
    load_internal,
    parse_instance,
    scale_instance,
    verify_checksums,
)


def test_data_root_env_and_explicit(tmp_path, monkeypatch):
    monkeypatch.delenv("JSSP_DATA_DIR", raising=False)
    assert data_root().name == "data"
    monkeypatch.setenv("JSSP_DATA_DIR", str(tmp_path))
    assert data_root() == tmp_path
    assert data_root(tmp_path / "x") == tmp_path / "x"


def test_parse_instance_ok_and_incomplete(tmp_path):
    p = tmp_path / "i.txt"
    p.write_text("# comment\n2 2\n0 3 1 2\n1 2 0 2\n")
    inst = parse_instance(p)
    assert inst == {"n_jobs": 2, "n_mach": 2,
                    "jobs": [[[0, 3], [1, 2]], [[1, 2], [0, 2]]]}
    bad = tmp_path / "bad.txt"
    bad.write_text("2 2\n0 3 1 2\n1 2\n")
    with pytest.raises(ValueError, match="incomplete job"):
        parse_instance(bad)


def test_load_benchmarks_and_checksums_real_data():
    insts = load_benchmarks()
    assert len(insts) == 138
    assert insts[0]["nombre"] == "abz5"
    assert {"bks", "lb", "optimo", "sha256", "familia"} <= set(insts[0])
    ok, details = verify_checksums()
    assert ok is True
    assert len(details) == 138
    assert all(x["ok"] for x in details)


def test_load_benchmarks_metadata_mismatch_and_bad_checksum(tmp_path):
    root = tmp_path / "data"
    (root / "benchmarks").mkdir(parents=True)
    (root / "benchmarks" / "x.txt").write_text("2 2\n0 1 1 1\n1 1 0 1\n")
    good_hash = hashlib.sha256((root / "benchmarks" / "x.txt").read_bytes()).hexdigest()
    meta = {"instancias": [{
        "nombre": "x", "familia": "T", "n_jobs": 2, "n_mach": 2,
        "bks": 2, "lb": 2, "optimo": 2, "referencia_tipo": "optimo_probado",
        "sha256": good_hash,
    }]}
    (root / "benchmarks_meta.json").write_text(json.dumps(meta))
    insts = load_benchmarks(root)
    assert insts[0]["nombre"] == "x"
    ok, details = verify_checksums(root)
    assert ok is True and details[0]["ok"] is True

    # Tamper the instance: checksum verification must fail.
    (root / "benchmarks" / "x.txt").write_text("2 2\n0 1 1 1\n1 2 0 1\n")
    ok, details = verify_checksums(root)
    assert ok is False and details[0]["ok"] is False

    # Metadata dimensions disagree with parsed file.
    meta["instancias"][0]["n_jobs"] = 3
    (root / "benchmarks_meta.json").write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="Metadata mismatch"):
        load_benchmarks(root)


def test_load_internal_and_scale_instance():
    insts = load_internal()
    assert len(insts) == 131
    assert {x["_suite"] for x in insts} == {"entrenamiento", "desarrollo", "validacion_oculta"}
    inst = {"n_jobs": 1, "n_mach": 2, "jobs": [[[0, 2], [1, 4]]]}
    scaled = scale_instance(inst, 0.5)
    assert scaled["jobs"] == [[[0, 1.0], [1, 2.0]]]
    assert inst["jobs"] == [[[0, 2], [1, 4]]]  # original untouched

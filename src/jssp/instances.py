"""Instance loading, SHA-256 verification, and scaling utilities."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, List, Tuple


REPO_ROOT = Path(__file__).resolve().parents[2]


def data_root(data_dir: str | os.PathLike | None = None) -> Path:
    """Return the data directory (environment override allowed)."""
    if data_dir is not None:
        return Path(data_dir)
    env = os.environ.get("JSSP_DATA_DIR")
    return Path(env) if env else REPO_ROOT / "data"


def parse_instance(path: str | os.PathLike) -> Dict:
    """Parse one JSSP instance in the standard JSPLIB text format."""
    with open(path, "r", encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
    n, m = map(int, lines[0].split()[:2])
    jobs = []
    for j in range(n):
        vals = list(map(int, lines[1 + j].split()))
        if len(vals) < 2 * m:
            raise ValueError(f"{path}: incomplete job {j}")
        jobs.append([[int(vals[2 * k]), int(vals[2 * k + 1])] for k in range(m)])
    return {"n_jobs": n, "n_mach": m, "jobs": jobs}


def load_benchmarks(data_dir: str | os.PathLike | None = None) -> List[Dict]:
    """Load the 138 benchmark instances and their reference metadata."""
    root = data_root(data_dir)
    with open(root / "benchmarks_meta.json", "r", encoding="utf-8") as f:
        meta = json.load(f)
    out = []
    for x in meta["instancias"]:
        inst = parse_instance(root / "benchmarks" / f"{x['nombre']}.txt")
        if inst["n_jobs"] != x["n_jobs"] or inst["n_mach"] != x["n_mach"]:
            raise ValueError(f"Metadata mismatch for {x['nombre']}")
        inst.update({
            "nombre": x["nombre"], "familia": x["familia"], "bks": x["bks"],
            "lb": x["lb"], "optimo": x["optimo"],
            "referencia_tipo": x["referencia_tipo"], "sha256": x["sha256"],
        })
        out.append(inst)
    return out


def verify_checksums(data_dir: str | os.PathLike | None = None) -> Tuple[bool, List[Dict]]:
    """Verify every benchmark file against the SHA-256 in benchmarks_meta.json."""
    root = data_root(data_dir)
    with open(root / "benchmarks_meta.json", "r", encoding="utf-8") as f:
        meta = json.load(f)
    details = []
    ok_all = True
    for x in meta["instancias"]:
        path = root / "benchmarks" / f"{x['nombre']}.txt"
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        ok = h == x["sha256"]
        ok_all = ok_all and ok
        details.append({"instancia": x["nombre"], "sha256": h, "ok": ok})
    return ok_all, details


def load_internal(data_dir: str | os.PathLike | None = None) -> List[Dict]:
    """Load the 131 internal train/dev/hidden instances used in the invariance audit."""
    root = data_root(data_dir)
    out = []
    for suite in ["entrenamiento", "desarrollo", "validacion_oculta"]:
        with open(root / "internal" / f"{suite}.json", "r", encoding="utf-8") as f:
            for inst in json.load(f)["instancias"]:
                x = dict(inst)
                x["_suite"] = suite
                out.append(x)
    return out


def scale_instance(inst: Dict, lam: float) -> Dict:
    """Return a copy with every processing time multiplied by ``lam``."""
    out = dict(inst)
    out["jobs"] = [[[int(m), float(d) * lam] for m, d in job] for job in inst["jobs"]]
    return out

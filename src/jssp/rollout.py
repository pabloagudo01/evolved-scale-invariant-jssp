"""Rollout/Pilot Search and Beam-Rollout with an embedded C++17 core."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple


CACHE_DIR = Path(os.environ.get("JSSP_CACHE_DIR", Path(tempfile.gettempdir()) / "jssp_rollout_cache"))

CPP_SOURCE = r"""
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <limits>
#include <vector>
using namespace std;

static const int MAXJ = 256;
static const int MAXM = 64;

struct State {
    uint16_t next_op[MAXJ];
    double jr[MAXJ], rwj[MAXJ];
    double mr[MAXM], rwm[MAXM];
};

static inline void copy_state(State &dst, const State &src, int n, int m) {
    memcpy(dst.next_op, src.next_op, (size_t)n * sizeof(uint16_t));
    memcpy(dst.jr, src.jr, (size_t)n * sizeof(double));
    memcpy(dst.rwj, src.rwj, (size_t)n * sizeof(double));
    memcpy(dst.mr, src.mr, (size_t)m * sizeof(double));
    memcpy(dst.rwm, src.rwm, (size_t)m * sizeof(double));
}

int n, m;
vector<vector<int>> mach;
vector<vector<double>> dur;
double mean_p;
vector<double> mean_p_mach;

// Find GT star and fill conflict candidates (job indices sorted by job id).
// Returns number of candidates.
static inline int conflicts_of(const State &s, int &starj, int &starm,
                               int *cand, double *vals) {
    double best_ect = numeric_limits<double>::infinity();
    double best_est = numeric_limits<double>::infinity();
    starj = -1; starm = -1;
    for (int j = 0; j < n; ++j) {
        int k = (int)s.next_op[j];
        if (k >= m) continue;
        int mm = mach[j][k];
        double d = dur[j][k];
        double est = (s.jr[j] >= s.mr[mm]) ? s.jr[j] : s.mr[mm];
        double ect = est + d;
        if (ect < best_ect ||
            (ect == best_ect && (est < best_est ||
             (est == best_est && (starj < 0 || j < starj))))) {
            best_ect = ect;
            best_est = est;
            starj = j;
            starm = mm;
        }
    }
    double ectstar = best_ect;
    double mrstar = s.mr[starm];
    int cnt = 0;
    for (int j = 0; j < n; ++j) {
        int k = (int)s.next_op[j];
        if (k >= m) continue;
        int mm = mach[j][k];
        if (mm != starm) continue;
        double d = dur[j][k];
        double est = (s.jr[j] >= s.mr[mm]) ? s.jr[j] : s.mr[mm];
        bool es_estrella = (j == starj);
        if (!(est < ectstar || es_estrella)) continue;
        double idle = est - mrstar;
        double p = d / mean_p;
        double work = s.rwj[j] / mean_p;
        double div = (fabs(work) > 1e-6) ? (p / work) : 0.0;
        double idle_global = idle / mean_p;
        double idle_machine = (mean_p_mach[mm] > 0.0) ? (idle / mean_p_mach[mm]) : 0.0;
        double val = -(div + (0.2498 + idle_machine) * idle_global);
        cand[cnt] = j;
        vals[cnt] = val;
        ++cnt;
    }
    return cnt;
}

static inline void apply_op(State &s, int j) {
    int k = (int)s.next_op[j];
    int mm = mach[j][k];
    double d = dur[j][k];
    double est = (s.jr[j] >= s.mr[mm]) ? s.jr[j] : s.mr[mm];
    double ct = est + d;
    s.next_op[j] = (uint16_t)(k + 1);
    s.jr[j] = ct;
    s.mr[mm] = ct;
    s.rwj[j] -= d;
    s.rwm[mm] -= d;
}

struct ChoiceInfo {
    int bestj;
    int cnt;
    int cand[MAXJ];
    double vals[MAXJ];
};

static inline ChoiceInfo choices(const State &s) {
    ChoiceInfo ci;
    int starj = -1, starm = -1;
    ci.cnt = conflicts_of(s, starj, starm, ci.cand, ci.vals);
    double bestval = -numeric_limits<double>::infinity();
    int bestj = ci.cand[0];
    for (int i = 0; i < ci.cnt; ++i) {
        int j = ci.cand[i];
        if (ci.vals[i] > bestval) { bestval = ci.vals[i]; bestj = j; }
    }
    ci.bestj = bestj;
    return ci;
}

// Complete greedily with the Adimensional rule. Optionally write suffix sequence.
static double greedy_complete(State s, int *seq_out, int remaining, double *cmax_out) {
    int cand[MAXJ];
    double vals[MAXJ];
    int filled = 0;
    while (remaining > 0) {
        int starj = -1, starm = -1;
        int cnt = conflicts_of(s, starj, starm, cand, vals);
        double bestval = -numeric_limits<double>::infinity();
        int bestj = cand[0];
        for (int i = 0; i < cnt; ++i) {
            if (vals[i] > bestval) { bestval = vals[i]; bestj = cand[i]; }
        }
        if (seq_out) seq_out[filled] = bestj;
        ++filled;
        apply_op(s, bestj);
        --remaining;
    }
    double cm = 0.0;
    for (int j = 0; j < n; ++j) if (s.jr[j] > cm) cm = s.jr[j];
    if (cmax_out) *cmax_out = cm;
    return cm;
}

struct Node {
    State st;
    double gscore;
    int path_len;
    vector<uint16_t> path;
};

struct Child {
    State st;
    double gscore;
    int parent;
    int job;
    int path_len;
    bool is_greedy;
};

int main(int argc, char **argv) {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int B = (argc > 1) ? atoi(argv[1]) : 1;
    if (B < 1) B = 1;
    if (!(cin >> n >> m)) return 1;
    if (n <= 0 || m <= 0 || n > MAXJ || m > MAXM) return 2;
    mach.assign(n, vector<int>(m));
    dur.assign(n, vector<double>(m));
    for (int j = 0; j < n; ++j) {
        for (int k = 0; k < m; ++k) {
            double d;
            cin >> mach[j][k] >> d;
            dur[j][k] = d;
        }
    }
    vector<double> job_total(n, 0.0), machine_total(m, 0.0);
    double total_work = 0.0;
    for (int j = 0; j < n; ++j) {
        for (int k = 0; k < m; ++k) {
            int mm = mach[j][k];
            double d = dur[j][k];
            job_total[j] += d;
            machine_total[mm] += d;
            total_work += d;
        }
    }
    mean_p = total_work / (double)(n * m);
    mean_p_mach.assign(m, 0.0);
    for (int mm = 0; mm < m; ++mm) mean_p_mach[mm] = machine_total[mm] / (double)n;

    State init;
    for (int j = 0; j < n; ++j) {
        init.next_op[j] = 0;
        init.jr[j] = 0.0;
        init.rwj[j] = job_total[j];
    }
    for (int mm = 0; mm < m; ++mm) {
        init.mr[mm] = 0.0;
        init.rwm[mm] = machine_total[mm];
    }
    const int total_steps = n * m;

    // Incumbent: greedy completion of the initial state.
    vector<int> best_seq(total_steps);
    double best_inc = 0.0;
    greedy_complete(init, best_seq.data(), total_steps, &best_inc);

    vector<Node> beam;
    Node root;
    copy_state(root.st, init, n, m);
    root.gscore = best_inc;
    root.path_len = 0;
    root.path.clear();
    beam.push_back(root);
    vector<Child> children;
    children.reserve((size_t)B * (size_t)n + 8);

    for (int depth = 0; depth < total_steps; ++depth) {
        bool last_step = (depth == total_steps - 1);
        children.clear();
        int nbeam = (int)beam.size();
        for (int bi = 0; bi < nbeam; ++bi) {
            const Node &node = beam[bi];
            ChoiceInfo ci = choices(node.st);
            // Greedy child inherits parent's rollout score.
            for (int cii = 0; cii < ci.cnt; ++cii) {
                int j = ci.cand[cii];
                children.emplace_back();
                Child &ch = children.back();
                copy_state(ch.st, node.st, n, m);
                apply_op(ch.st, j);
                ch.parent = bi;
                ch.job = j;
                ch.path_len = node.path_len + 1;
                if (j == ci.bestj) {
                    ch.is_greedy = true;
                    ch.gscore = node.gscore;
                } else {
                    ch.is_greedy = false;
                    ch.gscore = greedy_complete(ch.st, nullptr, total_steps - depth - 1, nullptr);
                    if (ch.gscore < best_inc - 1e-12) {
                        best_inc = ch.gscore;
                        vector<int> pref(node.path.begin(), node.path.end());
                        for (int t = 0; t < node.path_len; ++t) pref[t] = (int)node.path[t];
                        int filled = node.path_len;
                        for (int t = 0; t < node.path_len; ++t) best_seq[t] = pref[t];
                        best_seq[filled++] = j;
                        vector<int> suffix(total_steps - filled);
                        greedy_complete(ch.st, suffix.data(), total_steps - filled, nullptr);
                        for (int t = 0; t < (int)suffix.size(); ++t) best_seq[filled + t] = suffix[t];
                    }
                }
            }
        }
        // Deterministic ranking by rollout makespan, then parent index, then job.
        vector<int> order(children.size());
        for (int i = 0; i < (int)children.size(); ++i) order[i] = i;
        sort(order.begin(), order.end(), [&children](int ia, int ib) {
            const Child &a = children[ia];
            const Child &b = children[ib];
            if (a.gscore != b.gscore) return a.gscore < b.gscore;
            if (a.parent != b.parent) return a.parent < b.parent;
            return a.job < b.job;
        });
        int keep = (int)children.size();
        if (keep > B) keep = B;
        // Elite trajectory = best child of previous elite state (beam[0]).
        int elite_idx = -1;
        for (int i : order) {
            if (children[i].parent == 0) { elite_idx = i; break; }
        }
        vector<int> keep_idx;
        keep_idx.reserve(keep);
        if (elite_idx >= 0) keep_idx.push_back(elite_idx);
        for (int i : order) {
            if ((int)keep_idx.size() >= keep) break;
            if (i == elite_idx) continue;
            keep_idx.push_back(i);
        }
        // Reorder so that beam[0] is always the elite trajectory.
        vector<Node> nb;
        nb.reserve(keep_idx.size());
        for (int idx : keep_idx) {
            const Child &ch = children[idx];
            Node nd;
            copy_state(nd.st, ch.st, n, m);
            nd.gscore = ch.gscore;
            nd.path_len = ch.path_len;
            const Node &par = beam[ch.parent];
            nd.path.resize(ch.path_len);
            for (int t = 0; t < par.path_len; ++t) nd.path[t] = par.path[t];
            nd.path[ch.path_len - 1] = (uint16_t)ch.job;
            nb.push_back(std::move(nd));
        }
        beam.swap(nb);
    }

    // Compare final beam complete states with the incumbent.
    double final_best = best_inc;
    vector<int> final_seq = best_seq;
    for (const Node &nd : beam) {
        double cm = 0.0;
        for (int j = 0; j < n; ++j) if (nd.st.jr[j] > cm) cm = nd.st.jr[j];
        if (cm < final_best - 1e-12) {
            final_best = cm;
            final_seq.resize(total_steps);
            for (int t = 0; t < nd.path_len; ++t) final_seq[t] = (int)nd.path[t];
        }
    }
    cout.precision(17);
    cout << final_best << "\n";
    for (int t = 0; t < total_steps; ++t) {
        if (t) cout << ' ';
        cout << final_seq[t];
    }
    cout << "\n";
    return 0;
}
"""

def _compile() -> Optional[str]:
    """Compile the embedded C++ core into a content-addressed cache binary."""
    digest = hashlib.sha256(CPP_SOURCE.encode()).hexdigest()[:16]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    binary = CACHE_DIR / f"rollout_core_{digest}"
    if binary.exists() and os.access(binary, os.X_OK):
        return str(binary)
    compiler = shutil.which("g++") or shutil.which("clang++")
    if compiler is None:
        return None
    src = CACHE_DIR / f"rollout_core_{digest}.cpp"
    src.write_text(CPP_SOURCE, encoding="utf-8")
    tmp = CACHE_DIR / f"rollout_core_{digest}.tmp"
    cmd = [compiler, "-O2", "-std=c++17", "-ffp-contract=off", str(src), "-o", str(tmp)]
    inc = []
    for path in [
        "/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk/usr/include/c++/v1",
        str(Path(compiler).resolve().parents[2] / "SDKs/MacOSX.sdk/usr/include/c++/v1"),
    ]:
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, "algorithm")):
            inc = ["-isystem", path]
            break
    for extra in ([], inc):
        try:
            subprocess.run([cmd[0], *extra, *cmd[1:]], check=True, capture_output=True, text=True)
            os.replace(tmp, binary)
            return str(binary)
        except Exception:  # pragma: no cover - platform compiler fallback
            continue
    return None  # pragma: no cover


_CORE: Optional[str] = None
_TRIED = False


def core() -> str:
    """Return the compiled core path, compiling it on first use."""
    global _CORE, _TRIED
    if not _TRIED:
        _CORE = _compile()
        _TRIED = True
    if _CORE is None:
        raise RuntimeError("C++ compiler unavailable for rollout core")
    return _CORE


def canonicalize(inst: Dict) -> Tuple[List[List[Tuple[int, float]]], float]:
    """Canonicalise durations by the global mean (rounded to 9 decimals)."""
    raw = inst["jobs"]
    nj, nm = int(inst["n_jobs"]), int(inst["n_mach"])
    mean_raw = sum(float(d) for job in raw for _, d in job) / float(nj * nm)
    jobs = [[(int(m), round(float(d) / mean_raw, 9)) for m, d in job] for job in raw]
    return jobs, mean_raw


def resolver_rollout(inst: Dict, B: int = 1, return_agenda: bool = True) -> Dict:
    """Run Rollout/Pilot (B=1) or Beam-Rollout (B>1) and verify the replay."""
    if B < 1:
        raise ValueError("B must be >= 1")
    jobs_can, mean_raw = canonicalize(inst)
    n, m = int(inst["n_jobs"]), int(inst["n_mach"])
    lines = [f"{n} {m}"]
    for job in jobs_can:
        for mm, d in job:
            lines.append(f"{int(mm)} {d:.17g}")
    payload = "\n".join(lines) + "\n"
    proc = subprocess.run([core(), str(int(B))], input=payload,
                          capture_output=True, text=True, check=True)
    out = proc.stdout.strip().splitlines()
    cmax_norm = float(out[0])
    seq = [int(x) for x in out[1].split()]
    if len(seq) != n * m:
        raise RuntimeError(f"Invalid sequence length {len(seq)} != {n*m}")
    next_op = [0] * n
    jr = [0.0] * n
    mr = [0.0] * m
    agenda = [[None] * m for _ in range(n)]
    for j in seq:
        k = next_op[j]
        mm, d = jobs_can[j][k]
        mm = int(mm)
        est = jr[j] if jr[j] >= mr[mm] else mr[mm]
        ct = est + d
        agenda[j][k] = (mm, est, ct)
        jr[j] = ct
        mr[mm] = ct
        next_op[j] += 1
    cmax_can = max(jr) if jr else 0.0
    if abs(cmax_can - cmax_norm) > 1e-6 * max(1.0, abs(cmax_norm)):
        raise RuntimeError(f"Makespan mismatch core {cmax_norm} vs replay {cmax_can}")
    cmax = cmax_can * mean_raw
    cmax_out = int(round(cmax)) if abs(cmax - round(cmax)) <= 1e-7 * max(1.0, abs(cmax)) else cmax
    agenda_out = None
    if return_agenda:
        agenda_out = [[(int(mm), st * mean_raw, ct * mean_raw) for (mm, st, ct) in row]
                      for row in agenda]
    return {
        "makespan": cmax_out,
        "agenda": agenda_out,
        "secuencia": seq,
        "B": int(B),
        "motor": "cpp",
        "valido": True,
    }

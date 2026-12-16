# Phase 1.2 — Scale invariance: corrected evaluator and diagnosis

## 1. Diagnosis of the 113 `invalid` cases at lambda = 0.01

- Legacy implementation (`legacy/algoritmo_ganador_original.py`) was run on all 131 internal instances rescaled by lambda = 0.01.
- **113/131 runs aborted with an exception** and never produced an agenda; only 18/131 runs returned a schedule. The earlier audit called all aborted runs `invalid agendas`, conflating a code failure with a constraint violation.
- Exact failure mechanism: `durations = int(d)`, with positive durations truncated toward zero. At lambda=0.01, 31438 operations across 113/131 instances become zero. When the earliest-completion operation (`star`) has truncated duration 0, `ECT* = EST*`, and the strict active conflict set `{o : EST_o < ECT*}` is empty; the code then tries to unpack `mejor = None` and raises `TypeError: cannot unpack non-iterable NoneType object`.
- Verified causes over all crashed runs at lambda=0.01: {'empty_conflict_set': 113}; of these, 113 crashed on a zero-duration star at the empty conflict set.
- Among the 18 runs that did return an agenda: 18/18 satisfy all constraints of the *truncated* instance, but 0/18 satisfy the true scaled instance (durations differ because of `int()` truncation). Thus no legacy schedule is valid for the requested scaled instance.
- Example crash: `random_8x6_s10102` — TypeError: cannot unpack non-iterable NoneType object (step 0, star truncated duration 0.0, 48 zero-duration operations in the instance).

## 2. Corrected evaluator: structural validity vs scale sensitivity

Two independent properties are reported for each method and lambda:
1. **Structural validity** — the returned schedule satisfies every constraint and the true scaled durations (for the legacy code, also its validity under the internal truncated instance is reported separately).
2. **Scale invariance** — the normalised schedule and `Cmax(lambda*I)/lambda` are identical to the lambda=1 result.

| lambda | Adimensional valid / invariant | #21 float-safe valid / invariant | Legacy generated / crashed | Legacy valid for true scaled | Legacy exact invariant |
|---:|---|---|---|---:|---:|
| 0.01 | 131/131 valid; 131/131 invariant | 131/131 valid; 131/131 invariant | 18/131 generated; 113 crashed | 0/18 | 0/131 |
| 0.1 | 131/131 valid; 131/131 invariant | 131/131 valid; 131/131 invariant | 48/131 generated; 83 crashed | 0/48 | 0/131 |
| 1 | 131/131 valid; 131/131 invariant | 131/131 valid; 131/131 invariant | 131/131 generated; 0 crashed | 131/131 | 131/131 |
| 10 | 131/131 valid; 131/131 invariant | 131/131 valid; 131/131 invariant | 131/131 generated; 0 crashed | 131/131 | 129/131 |
| 100 | 131/131 valid; 131/131 invariant | 131/131 valid; 131/131 invariant | 131/131 generated; 0 crashed | 131/131 | 130/131 |

For the legacy implementation at lambda >= 1 all durations remain integral, so every generated schedule is structurally valid for the true scaled instance. Nevertheless its decisions are not scale-invariant in 2/131 (lambda=10) and 1/131 (lambda=100) cases because scaling changes floating-point round-off in priority comparisons; the float-safe #21 formula canonicalises durations and is invariant in 131/131 cases.

## 3. Float-safe rules (100% structurally valid)

- **Adimensional**: 131/131 structurally valid schedules and identical normalised agendas at every lambda in [0.01, 0.1, 1.0, 10.0, 100.0]; maximum relative makespan error 3.96e-10.
- **#21 float-safe**: 131/131 structurally valid schedules and identical normalised agendas at every lambda in [0.01, 0.1, 1.0, 10.0, 100.0]; maximum relative makespan error 3.96e-10.
- Random stress test (Adimensional, 120 draws, 12 instances, lambda in [1e-3, 1e3]): 120/120 structurally valid, 120/120 makespan-invariant, 120/120 identical decisions, max relative error 7.53e-11.

## 4. Conclusion

The failure of the legacy wrapper was an implementation artefact (`int()` truncation to zero producing an empty strict conflict set), not a property of the #21 priority formula. Once durations are kept in floating point and canonicalised by the instance mean, both the Adimensional rule and the #21 formula produce 100% structurally valid schedules and exact scale invariance (same sequence of operations, same normalised start times, `Cmax(lambda*I) = lambda*Cmax(I)`). The corrected evaluator separates these two properties and replaces the previous `113 invalid agendas` statement with the exact diagnosis above.

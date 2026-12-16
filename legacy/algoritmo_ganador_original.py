"""Algoritmo ganador para Job Shop Scheduling (JSSP).

Regla de prioridad evolutiva (equivalente exacta de la expresión bruta del
récord #21, generación 140, isla 1; ver explicacion_matematica.md):

    prioridad(c) = - ( p / work + 12 * midle + 0.246 * 1[midle > 0] )

donde, para la operación candidata dentro del conjunto de conflictos de
Giffler-Thompson:
    p      = duración de la operación / duración media de operación
    work   = trabajo restante del trabajo (incluida la operación actual) / duración media
    midle  = (EST - disponibilidad_de_la_máquina) / horizonte >= 0

El algoritmo construye una agenda activa con Giffler-Thompson y elige, en cada
conjunto de conflictos, la operación con mayor prioridad (menor coste
p/work + 12*midle + 0.246*1[midle>0]).

Uso como módulo:
    from algoritmo_ganador import resolver, prioridad
    resultado = resolver(instancia)   # {"makespan": int, "agenda": [...], "valido": True}

`instancia` es un diccionario:
    {"n_jobs": n, "n_mach": m, "jobs": [[[maquina, duracion], ...], ...]}
"""
import math


def prioridad(c):
    """Regla ganadora: maximiza -(p/work + 12*midle + 0.246*1[midle>0])."""
    p = c["p"]
    work = c["work"]
    midle = c["midle"]
    ratio = p / work if abs(work) > 1e-6 else 0.0
    return -(ratio + 12.0 * midle + (0.246 if midle > 0.0 else 0.0))


def generar_agenda(inst, prioridad_fn=None, devolver_agenda=False):
    """Genera una agenda activa mediante Giffler-Thompson.

    Devuelve (makespan, agenda).  La agenda es agenda[j][k] = (maquina, inicio, fin).
    """
    if prioridad_fn is None:
        prioridad_fn = prioridad
    jobs = inst["jobs"]
    nj = int(inst["n_jobs"])
    nm = int(inst["n_mach"])

    next_op = [0] * nj
    job_ready = [0] * nj
    mach_ready = [0] * nm
    job_total = [sum(int(d) for _, d in job) for job in jobs]
    rem_work = job_total[:]
    total_work = sum(job_total)
    scale = total_work / float(nj * nm)
    horizon = float(max(max(job_total) if job_total else 1, total_work / float(nm), 1))

    agenda = [[(0, 0, 0) for _ in range(nm)] for _ in range(nj)] if devolver_agenda else None
    pendientes = nj * nm
    isfinite = math.isfinite
    neg_inf = float("-inf")

    while pendientes:
        # Operaciones disponibles: (est, j, m, d, k)
        avail = []
        for j in range(nj):
            k = next_op[j]
            if k < nm:
                m, d = int(jobs[j][k][0]), int(jobs[j][k][1])
                jr = job_ready[j]
                mr = mach_ready[m]
                est = jr if jr >= mr else mr
                avail.append((est, j, m, d, k))

        # Operación con menor finalización temprana (máquina crítica m*)
        estrella = min(avail, key=lambda x: (x[0] + x[3], x[0], x[1]))
        mstar = estrella[2]
        ectstar = estrella[0] + estrella[3]

        # Conjunto de conflictos: operaciones disponibles en m* con EST < ECT*
        conflictos = [x for x in avail if x[2] == mstar and x[0] < ectstar]
        mr_star = mach_ready[mstar]

        mejor = None
        mejor_clave = (neg_inf, 0)
        for est, j, m, d, k in conflictos:
            k_actual = next_op[j]
            c = {
                "p": d / scale,
                "work": rem_work[j] / scale,
                "ops": (nm - k_actual) / float(nm),
                "idx": k_actual / float(nm),
                "jtotal": job_total[j] / scale,
                "est": est / horizon,
                "jready": job_ready[j] / horizon,
                "mready": mr_star / horizon,
                "midle": (est - mr_star) / horizon,
                "jwait": (est - job_ready[j]) / horizon,
                "frac": rem_work[j] / float(job_total[j]),
            }
            val = prioridad_fn(c)
            if not isfinite(val):
                raise ValueError("La regla de prioridad devolvió un valor no finito")
            clave = (float(val), -j)
            if clave > mejor_clave:
                mejor_clave = clave
                mejor = (est, j, m, d, k)

        est, j, m, d, k = mejor
        st = est
        ct = st + d
        if agenda is not None:
            agenda[j][k] = (m, st, ct)
        mach_ready[m] = ct
        job_ready[j] = ct
        rem_work[j] -= d
        next_op[j] += 1
        pendientes -= 1

    cmax = max(job_ready) if job_ready else 0
    return int(cmax), agenda


def verificar_agenda(inst, agenda):
    """Verifica todas las restricciones del JSSP y recalcula el makespan."""
    n_jobs = int(inst["n_jobs"])
    n_mach = int(inst["n_mach"])
    jobs = inst["jobs"]
    if len(agenda) != n_jobs:
        return False, 0, "Número de trabajos incorrecto"
    por_maquina = {m: [] for m in range(n_mach)}
    cmax = 0
    for j in range(n_jobs):
        if len(agenda[j]) != len(jobs[j]):
            return False, 0, f"Trabajo {j}: número de operaciones incorrecto"
        t_prev = 0
        for k, (m, st, ct) in enumerate(agenda[j]):
            m_real, d_real = int(jobs[j][k][0]), int(jobs[j][k][1])
            if not (isinstance(m, int) and isinstance(st, int) and isinstance(ct, int)):
                return False, 0, f"Tiempos no enteros en ({j},{k})"
            if m != m_real:
                return False, 0, f"Máquina incorrecta en ({j},{k})"
            if ct - st != d_real:
                return False, 0, f"Duración incorrecta en ({j},{k})"
            if st < t_prev or st < 0:
                return False, 0, f"Precedencia violada en ({j},{k})"
            t_prev = ct
            cmax = max(cmax, ct)
            por_maquina[m].append((st, ct, j, k))
    for m in range(n_mach):
        ops = sorted(por_maquina[m])
        for a, b in zip(ops, ops[1:]):
            if b[0] < a[1]:
                return False, 0, f"Solapamiento en máquina {m}: {a} y {b}"
    return True, int(cmax), "ok"


def resolver(instancia):
    """Resuelve una instancia y devuelve makespan, agenda y validez."""
    cmax, agenda = generar_agenda(instancia, prioridad, devolver_agenda=True)
    ok, cmax_recalc, msg = verificar_agenda(instancia, agenda)
    if not ok or cmax_recalc != cmax:
        raise ValueError(f"Agenda inválida: {msg}")
    return {"makespan": cmax, "agenda": agenda, "valido": True}

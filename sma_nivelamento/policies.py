"""Linhas de base (sem agentes) para comparação experimental. Operam sobre o mesmo
simulador, com o mesmo número de atividades por aluno."""
from __future__ import annotations

import random

from .agents import GapAgent
from .domain import DEFAULT_MODEL, GAP_THRESHOLD, ORDER, PREREQ, build_item_bank, diagnose_topic_local, level_of
from .simulation import SimStudent

BANK = build_item_bank()


def _diagnose(s: SimStudent, n_items: int) -> dict[str, float]:
    return {t: diagnose_topic_local(lambda it, t=t: s.answer(t, it.difficulty), BANK[t], n_items).mean()
            for t in ORDER}


def aleatorio(s: SimStudent, rounds: int, seed: int = 0, **_):
    rng = random.Random(f"{seed}-{s.sid}")
    traj = [s.mean()]
    for _r in range(rounds):
        s.do_activity(rng.choice(ORDER), rng.uniform(0.1, 0.9))
        traj.append(s.mean())
    return traj


def sequencia_fixa(s: SimStudent, rounds: int, **_):
    """Mesma sequência curricular e dificuldade média para todos (aula 'única')."""
    traj = [s.mean()]
    for r in range(rounds):
        s.do_activity(ORDER[r % len(ORDER)], 0.5)
        traj.append(s.mean())
    return traj


def por_nivel(s: SimStudent, rounds: int, n_diag_items: int = 5, **_):
    """Diagnóstico + nível global; ordem curricular; sem análise de lacunas."""
    est = _diagnose(s, n_diag_items)
    target = sum(est.values()) / len(est) + 0.15
    traj = [s.mean()]
    for r in range(rounds):
        s.do_activity(ORDER[r % len(ORDER)], target)
        traj.append(s.mean())
    return traj


def plano_estatico(s: SimStudent, rounds: int, n_diag_items: int = 5, per_topic: int = 3, **_):
    """Agente único tradicional: diagnostica e analisa lacunas UMA vez e executa um
    plano fixo (sem reavaliação, sem estratégias concorrentes, sem alertas)."""
    est = _diagnose(s, n_diag_items)
    gaps = [g["topic"] for g in GapAgent.analyze(est)]
    rest = sorted((t for t in ORDER if t not in gaps and est[t] < 0.75 and all(est[p] >= 0.6 for p in PREREQ[t])),
                  key=lambda t: est[t])
    plan = [t for t in gaps + rest for _ in range(per_topic)][:rounds]
    traj = [s.mean()]
    for t in plan:
        s.do_activity(t, est[t] + 0.15)
        traj.append(s.mean())
    while len(traj) < rounds + 1:
        traj.append(traj[-1])
    return traj


POLICIES = {"Aleatório": aleatorio, "Sequência fixa": sequencia_fixa, "Por nível": por_nivel,
            "Plano estático": plano_estatico}

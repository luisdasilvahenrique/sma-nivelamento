"""Montagem e execução do SMNE sobre uma turma de alunos (simulados)."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from .agents import (STRATEGIES, ClassifierAgent, Coordinator, DiagnosticAgent, GapAgent,
                     RecommenderAgent, StudentAgent, TeacherAgent, TrackerAgent)
from .core import Agent, MessageBus
from .simulation import SimStudent


class ClientAgent(Agent):
    """Ponto de entrada externo (ex.: escola/UI) que inicia conversas com o sistema."""

    async def handle(self, msg):  # não recebe pedidos
        return None


@dataclass
class RunResult:
    reports: list[dict]
    teacher_report: dict
    messages: int
    by_performative: dict
    seconds: float
    strategy_wins: dict
    trajectories: dict[str, list[float]] = field(default_factory=dict)
    trace: list = field(default_factory=list)


async def run_class(students: list[SimStudent], rounds: int = 12, n_diag_items: int = 5,
                    concurrency: int = 25, keep_log: bool = False) -> RunResult:
    bus = MessageBus(keep_log=keep_log)
    traj: dict[str, list[float]] = {s.sid: [s.mean()] for s in students}
    by_id = {s.sid: s for s in students}
    observer = lambda sid: traj[sid].append(by_id[sid].mean())   # noqa: E731 (apenas métricas)

    system = [DiagnosticAgent(bus, n_diag_items), ClassifierAgent(bus), GapAgent(bus),
              RecommenderAgent(bus), TrackerAgent(bus), TeacherAgent(bus),
              Coordinator(bus, rounds, observer)]
    system += [cls(bus) for cls in STRATEGIES]
    pupils = [StudentAgent(bus, s) for s in students]
    client = ClientAgent("client", bus)
    agents = system + pupils + [client]
    for a in agents:
        a.start()

    sem = asyncio.Semaphore(concurrency)
    asker = client

    async def onboard(s: SimStudent):
        async with sem:
            return await asker.call("coordinator", "onboard", {"student": s.sid})

    t0 = time.perf_counter()
    reports = await asyncio.gather(*[onboard(s) for s in students])
    teacher_report = await asker.call("teacher", "report")
    dt = time.perf_counter() - t0

    wins = {n: a for n, a in system[3].wins.items()}
    result = RunResult(list(reports), teacher_report, bus.count, dict(bus.by_performative), dt,
                       wins, traj, bus.trace)
    for a in agents:
        await a.stop()
    return result


def run_class_sync(*args, **kwargs) -> RunResult:
    return asyncio.run(run_class(*args, **kwargs))

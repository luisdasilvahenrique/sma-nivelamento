"""Agentes do Sistema Multiagente de Nivelamento Estudantil (SMNE).

Papéis:
  AgenteAluno        – interface com o estudante (aqui, simulada) ........ StudentAgent
  AgenteDiagnóstico  – avaliação diagnóstica adaptativa ................... DiagnosticAgent
  AgenteClassificador– classificação em 4 níveis ........................... ClassifierAgent
  AgenteLacunas      – detecção e priorização de lacunas (grafo) ........... GapAgent
  AgentesEstratégia  – reforço / prática / desafio (propõem no CNP) ....... Remediation/Practice/EnrichmentAgent
  AgenteRecomendador – gerente do Contract Net Protocol .................... RecommenderAgent
  AgenteAcompanhamento – estado do aluno, estagnação e domínio ............ TrackerAgent
  AgenteProfessor    – consolidação de eventos e relatório da turma ........ TeacherAgent
  Orquestrador       – conduz o ciclo diagnosticar→recomendar→acompanhar .. Coordinator
"""
from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from dataclasses import asdict

from .core import Agent, Message, MessageBus
from .domain import (GAP_THRESHOLD, MASTERY_THRESHOLD, N_DESC, NAME, ORDER, PREREQ, Belief,
                     Activity, build_catalog, build_item_bank, level_of, next_item)
from .simulation import SimStudent


# =============================================================================
# Aluno (interface simulada)
# =============================================================================
class StudentAgent(Agent):
    def __init__(self, bus: MessageBus, student: SimStudent):
        super().__init__(student.sid, bus)
        self.student = student

    async def handle(self, msg: Message) -> None:
        if msg.action == "answer_item":
            it = msg.content["item"]
            await self.reply(msg, "inform", {"correct": self.student.answer(it["topic"], it["difficulty"])})
        elif msg.action == "do_activity":
            act = msg.content["activity"]
            res = self.student.do_activity(act["topic"], act["difficulty"])
            await self.reply(msg, "inform", {"responses": res})


# =============================================================================
# Diagnóstico adaptativo
# =============================================================================
class DiagnosticAgent(Agent):
    def __init__(self, bus: MessageBus, n_items: int = 5):
        super().__init__("diagnostic", bus)
        self.n_items = n_items
        self.bank = build_item_bank()

    async def handle(self, msg: Message) -> None:
        if msg.action != "diagnose":
            return
        student, mastery, posteriors = msg.content["student"], {}, {}
        for topic in msg.content["topics"]:
            belief, asked = Belief(), set()
            for _ in range(self.n_items):
                it = next_item(self.bank[topic], asked, belief.mean())
                asked.add(it.id)
                ans = await self.call(student, "answer_item", {"item": asdict(it)})
                belief.update(it.difficulty, ans["correct"])
            mastery[topic], posteriors[topic] = belief.mean(), belief.p
        await self.reply(msg, "inform", {"mastery": mastery, "posteriors": posteriors})


# =============================================================================
# Classificação de nível
# =============================================================================
class ClassifierAgent(Agent):
    def __init__(self, bus: MessageBus):
        super().__init__("classifier", bus)

    async def handle(self, msg: Message) -> None:
        if msg.action == "classify":
            m = msg.content["mastery"]
            score = sum(m.values()) / len(m)
            await self.reply(msg, "inform", {"score": score, "level": level_of(score)})


# =============================================================================
# Lacunas (usa o grafo de pré-requisitos)
# =============================================================================
class GapAgent(Agent):
    def __init__(self, bus: MessageBus):
        super().__init__("gaps", bus)

    async def handle(self, msg: Message) -> None:
        if msg.action == "analyze":
            await self.reply(msg, "inform", {"gaps": self.analyze(msg.content["mastery"])})

    @staticmethod
    def analyze(mastery: dict[str, float], threshold: float = GAP_THRESHOLD) -> list[dict]:
        gap_set = {t for t, m in mastery.items() if m < threshold}
        gaps = []
        for t in gap_set:
            root = not any(p in gap_set for p in PREREQ[t])
            priority = (threshold - mastery[t]) * (1 + 0.25 * N_DESC[t])
            gaps.append({"topic": t, "mastery": mastery[t], "root": root, "priority": priority})
        gaps.sort(key=lambda g: (not g["root"], -g["priority"], ORDER.index(g["topic"])))  # desempate determinístico
        return gaps


# =============================================================================
# Estratégias pedagógicas (participantes do Contract Net)
# =============================================================================
class StrategyAgent(Agent):
    kind = ""
    offset = 0.15

    def __init__(self, bus: MessageBus):
        super().__init__(f"strategy_{self.kind}", bus)
        self.catalog = build_catalog()
        self.stats: Counter[str] = Counter()

    def utility(self, m: float, level: str) -> float | None:  # None → recusa
        raise NotImplementedError

    def pick(self, topic: str, m: float, done: set[str]) -> Activity:
        target = m + self.offset
        pool = [a for a in self.catalog[(topic, self.kind)] if a.id not in done]
        return min(pool or self.catalog[(topic, self.kind)], key=lambda a: abs(a.difficulty - target))

    async def handle(self, msg: Message) -> None:
        c = msg.content
        if msg.action == "cfp":
            u = self.utility(c["mastery"], c["level"])
            if u is None:
                await self.reply(msg, "refuse", {})
                return
            act = self.pick(c["topic"], c["mastery"], set(c["done"]))
            await self.reply(msg, "propose", {"activity": asdict(act), "utility": u})
        elif msg.action in ("accept", "reject"):
            self.stats[msg.action] += 1


class RemediationAgent(StrategyAgent):
    kind, offset = "reforço", 0.10

    def utility(self, m, level):
        if m >= 0.50:
            return None
        return 0.55 + 0.45 * (1 - m) + (0.05 if level == "Baixo" else 0.0)


class PracticeAgent(StrategyAgent):
    kind, offset = "prática", 0.15

    def utility(self, m, level):
        return 0.85 - 0.9 * abs(m - 0.50)


class EnrichmentAgent(StrategyAgent):
    kind, offset = "desafio", 0.20

    def utility(self, m, level):
        if m < 0.65:
            return None
        return 0.50 + 0.50 * m + (0.05 if level == "Alto" else 0.0)


STRATEGIES = (RemediationAgent, PracticeAgent, EnrichmentAgent)


# =============================================================================
# Recomendador (gerente do Contract Net Protocol)
# =============================================================================
class RecommenderAgent(Agent):
    def __init__(self, bus: MessageBus):
        super().__init__("recommender", bus)
        self.done: dict[str, set[str]] = defaultdict(set)
        self.wins: Counter[str] = Counter()

    def choose_topic(self, mastery, gaps, avoid, prefer) -> str | None:
        if prefer and prefer not in avoid:
            return prefer
        for g in gaps:
            if g["topic"] not in avoid:
                return g["topic"]
        cands = [t for t in ORDER if t not in avoid and mastery[t] < MASTERY_THRESHOLD
                 and all(mastery[p] >= 0.6 for p in PREREQ[t])]
        return min(cands, key=lambda t: mastery[t]) if cands else None

    async def handle(self, msg: Message) -> None:
        if msg.action != "recommend":
            return
        c = msg.content
        topic = self.choose_topic(c["mastery"], c["gaps"], set(c["avoid"]), c.get("prefer"))
        if topic is None:
            await self.reply(msg, "inform", {"status": "done"})
            return
        m, student = c["mastery"][topic], c["student"]
        cfp = {"topic": topic, "mastery": m, "level": c["level"], "done": list(self.done[student])}
        names = [f"strategy_{s.kind}" for s in STRATEGIES]
        replies = await asyncio.gather(*[self.request(n, "cfp", cfp, performative="cfp") for n in names])
        proposals = [(r.sender, r.content) for r in replies if r.performative == "propose"]
        if not proposals:
            await self.reply(msg, "inform", {"status": "done"})
            return
        winner, best = max(proposals, key=lambda p: p[1]["utility"])
        for n in names:
            await self.tell(n, "accept" if n == winner else "reject", {"student": student},
                            performative="accept" if n == winner else "reject")
        self.done[student].add(best["activity"]["id"])
        self.wins[winner] += 1
        await self.reply(msg, "inform", {"status": "ok", "activity": best["activity"],
                                         "strategy": winner, "utility": best["utility"],
                                         "n_proposals": len(proposals)})


# =============================================================================
# Acompanhamento
# =============================================================================
class TrackerAgent(Agent):
    def __init__(self, bus: MessageBus, temper: float = 0.10, window: int = 3, min_gain: float = 0.03):
        super().__init__("tracker", bus)
        self.temper, self.window, self.min_gain = temper, window, min_gain
        self.beliefs: dict[str, dict[str, Belief]] = {}
        self.history: dict[str, dict[str, list[float]]] = {}

    def state(self, s: str) -> dict[str, float]:
        return {t: b.mean() for t, b in self.beliefs[s].items()}

    async def handle(self, msg: Message) -> None:
        c = msg.content
        if msg.action == "init":
            s = c["student"]
            self.beliefs[s] = {t: Belief(p) for t, p in c["posteriors"].items()}
            self.history[s] = {t: [b.mean()] for t, b in self.beliefs[s].items()}
            await self.reply(msg, "inform", {})
        elif msg.action == "state":
            await self.reply(msg, "inform", {"mastery": self.state(c["student"])})
        elif msg.action == "update":
            s, t = c["student"], c["topic"]
            b = self.beliefs[s][t]
            b.temper(self.temper)
            for d, ok in c["responses"]:
                b.update(d, ok)
            h = self.history[s][t]
            h.append(b.mean())
            mastered = b.mean() >= MASTERY_THRESHOLD
            stagnated = (not mastered and len(h) > self.window
                         and h[-1] - h[-1 - self.window] < self.min_gain)
            if stagnated:
                self.history[s][t] = [h[-1]]
            await self.reply(msg, "inform", {"topic_mastery": b.mean(), "mastered": mastered,
                                             "stagnated": stagnated, "mastery": self.state(s)})


# =============================================================================
# Professor (consolida eventos, gera relatório)
# =============================================================================
class TeacherAgent(Agent):
    def __init__(self, bus: MessageBus):
        super().__init__("teacher", bus)
        self.students: dict[str, dict] = {}
        self.events: list[dict] = []

    async def handle(self, msg: Message) -> None:
        c = msg.content
        if msg.action == "record":
            rec = self.students.setdefault(c["student"], {"alerts": []})
            ev = c["event"]
            if ev == "diagnosed":
                rec["level0"], rec["mastery0"] = c["level"], c["mastery"]
            elif ev == "stagnation":
                rec["alerts"].append(c["topic"])
            elif ev == "finished":
                rec["level1"], rec["mastery1"] = c["level"], c["mastery"]
            self.events.append({"student": c["student"], "event": ev})
        elif msg.action == "report":
            await self.reply(msg, "inform", self.report())

    def report(self) -> dict:
        done = {s: r for s, r in self.students.items() if "level1" in r}
        lv0 = Counter(r["level0"] for r in done.values())
        lv1 = Counter(r["level1"] for r in done.values())
        gaps0 = Counter()
        for r in done.values():
            gaps0.update(NAME[t] for t, m in r["mastery0"].items() if m < GAP_THRESHOLD)
        gaps1 = Counter()
        for r in done.values():
            gaps1.update(NAME[t] for t, m in r["mastery1"].items() if m < GAP_THRESHOLD)
        at_risk = sorted(s for s, r in done.items() if len(r["alerts"]) >= 2)
        return {"n_students": len(done), "levels_initial": dict(lv0), "levels_final": dict(lv1),
                "top_gaps_initial": gaps0.most_common(5), "top_gaps_final": gaps1.most_common(5),
                "stagnation_alerts": sum(len(r["alerts"]) for r in done.values()),
                "at_risk": at_risk}


# =============================================================================
# Orquestrador
# =============================================================================
class Coordinator(Agent):
    def __init__(self, bus: MessageBus, rounds: int = 12, observer=None):
        super().__init__("coordinator", bus)
        self.rounds = rounds
        self.observer = observer       # callback(student_id) – só para métricas experimentais

    async def handle(self, msg: Message) -> None:
        if msg.action == "onboard":
            await self.reply(msg, "inform", await self.run_student(msg.content["student"]))

    async def run_student(self, s: str) -> dict:
        diag = await self.call("diagnostic", "diagnose", {"student": s, "topics": ORDER})
        await self.call("tracker", "init", {"student": s, "posteriors": diag["posteriors"]})
        cls = await self.call("classifier", "classify", {"mastery": diag["mastery"]})
        await self.tell("teacher", "record", {"student": s, "event": "diagnosed",
                                              "level": cls["level"], "mastery": diag["mastery"]})
        avoid: dict[str, int] = {}
        prefer: str | None = None
        trace = []
        for _ in range(self.rounds):
            mastery = (await self.call("tracker", "state", {"student": s}))["mastery"]
            gaps = (await self.call("gaps", "analyze", {"mastery": mastery}))["gaps"]
            rec = await self.call("recommender", "recommend", {
                "student": s, "mastery": mastery, "gaps": gaps, "level": cls["level"],
                "avoid": [t for t, n in avoid.items() if n > 0], "prefer": prefer})
            avoid = {t: n - 1 for t, n in avoid.items()}
            prefer = None
            if rec["status"] == "done":
                break
            act = rec["activity"]
            res = await self.call(s, "do_activity", {"activity": act})
            upd = await self.call("tracker", "update", {"student": s, "topic": act["topic"],
                                                        "responses": res["responses"]})
            trace.append({"topic": act["topic"], "strategy": rec["strategy"], "difficulty": act["difficulty"],
                          "mastery": upd["topic_mastery"]})
            if self.observer:
                self.observer(s)
            if upd["stagnated"]:
                t = act["topic"]
                await self.tell("teacher", "record", {"student": s, "event": "stagnation", "topic": t})
                weak = [p for p in PREREQ[t] if upd["mastery"][p] < MASTERY_THRESHOLD]
                if weak:                                   # escalonamento: revisar pré-requisito
                    prefer = min(weak, key=lambda p: upd["mastery"][p])
                else:
                    avoid[t] = 3
        final = (await self.call("tracker", "state", {"student": s}))["mastery"]
        cls1 = await self.call("classifier", "classify", {"mastery": final})
        await self.tell("teacher", "record", {"student": s, "event": "finished",
                                              "level": cls1["level"], "mastery": final})
        return {"student": s, "level0": cls["level"], "level1": cls1["level"],
                "estimated0": diag["mastery"], "estimated1": final, "trace": trace}

"""Estudantes sintéticos para validar o SMA sem dados reais de alunos.

O estado verdadeiro de domínio (m_true) é oculto dos agentes; eles só observam
respostas a itens/atividades. A aprendizagem ocorre quando a atividade está na
Zona de Desenvolvimento Proximal (ZDP) e os pré-requisitos estão razoavelmente
dominados.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .domain import ORDER, PREREQ, DEFAULT_MODEL, ResponseModel, level_of, p_correct

BASE = {"Baixo": 0.22, "Médio": 0.45, "Razoável": 0.65, "Alto": 0.85}
LEARN_RATE = 0.12
ZPD_OFFSET = 0.15
ZPD_WIDTH = 0.20
N_ITEMS_PER_ACTIVITY = 5


class SimStudent:
    def __init__(self, sid: str, mastery: dict[str, float], seed: int,
                 model: ResponseModel = DEFAULT_MODEL):
        self.sid = sid
        self.m = dict(mastery)
        self.model = model
        self.rng = random.Random(seed)

    # ---- observações -----------------------------------------------------
    def answer(self, topic: str, difficulty: float) -> bool:
        return self.rng.random() < p_correct(self.m[topic], difficulty, self.model)

    def do_activity(self, topic: str, difficulty: float) -> list[tuple[float, bool]]:
        """Resolve N itens da atividade e então aprende. Retorna [(dificuldade, acertou)]."""
        m = self.m[topic]
        responses = []
        for _ in range(N_ITEMS_PER_ACTIVITY):
            d = min(0.99, max(0.01, difficulty + self.rng.uniform(-0.1, 0.1)))
            responses.append((round(d, 3), self.rng.random() < p_correct(m, d, self.model)))
        pre = PREREQ[topic]
        prereq_ok = min(1.0, min(self.m[p] for p in pre) / 0.5) if pre else 1.0
        zpd = math.exp(-(((difficulty - (m + ZPD_OFFSET)) / ZPD_WIDTH) ** 2))
        self.m[topic] = min(1.0, m + LEARN_RATE * (1 - m) * zpd * prereq_ok)
        return responses

    # ---- apenas para avaliação experimental ------------------------------
    def mean(self) -> float:
        return sum(self.m.values()) / len(self.m)

    def true_level(self) -> str:
        return level_of(self.mean())


@dataclass(frozen=True)
class Scenario:
    name: str
    level_probs: dict[str, float]
    gap_prob: float = 0.3          # prob. de lacuna aleatória
    prereq_gap_prob: float = 0.0   # prob. de lacuna estrutural em frac/eq1
    model: ResponseModel = DEFAULT_MODEL
    description: str = ""


UNIFORM = {"Baixo": .25, "Médio": .25, "Razoável": .25, "Alto": .25}
SCENARIOS = {
    "C1": Scenario("C1", {"Razoável": 1.0}, description="Turma homogênea"),
    "C2": Scenario("C2", UNIFORM, description="Turma heterogênea"),
    "C3": Scenario("C3", UNIFORM, prereq_gap_prob=0.6,
                   description="Heterogênea com lacunas de pré-requisito"),
    "C4": Scenario("C4", UNIFORM, model=ResponseModel(k=5.0, g=0.20, s=0.10),
                   description="Heterogênea com modelo de resposta desajustado"),
}


def generate_students(n: int, scenario: Scenario, seed: int) -> list[SimStudent]:
    rng = random.Random(seed)
    students = []
    levels, probs = zip(*scenario.level_probs.items())
    for i in range(n):
        level = rng.choices(levels, probs)[0]
        base = BASE[level]
        m = {t: min(1.0, max(0.02, rng.gauss(base, 0.10))) for t in ORDER}
        # lacunas (aleatória e estrutural)
        if rng.random() < scenario.gap_prob:
            m[rng.choice(ORDER)] = rng.uniform(0.05, 0.25)
        if rng.random() < scenario.prereq_gap_prob:
            m[rng.choice(["frac", "eq1"])] = rng.uniform(0.05, 0.25)
        # consistência com pré-requisitos (domínio de t não excede muito o dos pré-requisitos)
        for t in ORDER:
            if PREREQ[t]:
                m[t] = min(m[t], min(m[p] for p in PREREQ[t]) + 0.20)
        students.append(SimStudent(f"aluno{i:03d}", m, seed * 100_003 + i, scenario.model))
    return students

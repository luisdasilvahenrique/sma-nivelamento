"""Domínio do problema: grafo de tópicos, banco de itens, catálogo de atividades,
modelo de resposta ao item e crença bayesiana sobre o domínio do aluno."""
from __future__ import annotations

import math
from dataclasses import dataclass

# --- Grafo de tópicos (Matemática básica) com pré-requisitos ----------------
TOPICS: dict[str, tuple[str, list[str]]] = {
    "ops":  ("Operações básicas", []),
    "frac": ("Frações", ["ops"]),
    "dec":  ("Decimais e porcentagem", ["frac"]),
    "prop": ("Razão e proporção", ["frac"]),
    "expr": ("Expressões algébricas", ["ops"]),
    "eq1":  ("Equações do 1º grau", ["expr"]),
    "sis":  ("Sistemas lineares", ["eq1"]),
    "fun":  ("Funções afins", ["eq1", "prop"]),
    "geo":  ("Geometria plana", ["ops", "prop"]),
    "eq2":  ("Equação do 2º grau", ["eq1"]),
}
ORDER = list(TOPICS)  # já em ordem topológica
PREREQ = {t: v[1] for t, v in TOPICS.items()}
NAME = {t: v[0] for t, v in TOPICS.items()}


def descendants(topic: str) -> set[str]:
    out: set[str] = set()
    stack = [topic]
    while stack:
        cur = stack.pop()
        for t, pre in PREREQ.items():
            if cur in pre and t not in out:
                out.add(t)
                stack.append(t)
    return out


N_DESC = {t: len(descendants(t)) for t in TOPICS}

# --- Níveis de conhecimento (ordem crescente) -------------------------------
LEVELS = [("Baixo", 0.35), ("Médio", 0.55), ("Razoável", 0.75), ("Alto", 1.01)]
GAP_THRESHOLD = 0.50
MASTERY_THRESHOLD = 0.75


def level_of(score: float) -> str:
    for name, upper in LEVELS:
        if score < upper:
            return name
    return LEVELS[-1][0]


# --- Modelo de resposta (2PL simplificado com acerto ao acaso e deslize) ----
@dataclass(frozen=True)
class ResponseModel:
    k: float = 8.0     # inclinação
    g: float = 0.25    # acerto ao acaso (4 alternativas)
    s: float = 0.05    # deslize


DEFAULT_MODEL = ResponseModel()


def p_correct(m: float, b: float, model: ResponseModel = DEFAULT_MODEL) -> float:
    return model.g + (1 - model.g - model.s) / (1 + math.exp(-model.k * (m - b)))


# --- Crença bayesiana discreta sobre o domínio m ∈ [0,1] --------------------
GRID = [i / 20 for i in range(21)]


class Belief:
    __slots__ = ("p",)

    def __init__(self, p: list[float] | None = None):
        self.p = list(p) if p else [1 / len(GRID)] * len(GRID)

    def update(self, difficulty: float, correct: bool, model: ResponseModel = DEFAULT_MODEL) -> None:
        for i, m in enumerate(GRID):
            pc = p_correct(m, difficulty, model)
            self.p[i] *= pc if correct else (1 - pc)
        z = sum(self.p)
        self.p = [x / z for x in self.p]

    def temper(self, eps: float = 0.10) -> None:
        """Mistura com uniforme: mantém a crença sensível a mudanças (aprendizagem)."""
        n = len(self.p)
        self.p = [(1 - eps) * x + eps / n for x in self.p]

    def mean(self) -> float:
        return sum(m * x for m, x in zip(GRID, self.p))

    def sd(self) -> float:
        mu = self.mean()
        return math.sqrt(sum(x * (m - mu) ** 2 for m, x in zip(GRID, self.p)))


# --- Banco de itens e catálogo de atividades (paramétricos) -----------------
@dataclass(frozen=True)
class Item:
    id: str
    topic: str
    difficulty: float


@dataclass(frozen=True)
class Activity:
    id: str
    topic: str
    kind: str          # reforço | prática | desafio
    difficulty: float
    title: str


def build_item_bank(n: int = 20) -> dict[str, list[Item]]:
    return {t: [Item(f"{t}-{i:02d}", t, round(0.04 + i * (0.92 / (n - 1)), 3)) for i in range(n)]
            for t in TOPICS}


KINDS = ("reforço", "prática", "desafio")


def build_catalog() -> dict[tuple[str, str], list[Activity]]:
    cat: dict[tuple[str, str], list[Activity]] = {}
    for t in TOPICS:
        for kind in KINDS:
            cat[(t, kind)] = [
                Activity(f"{t}-{kind[:3]}-{i:02d}", t, kind, round(0.10 + 0.05 * i, 2),
                         f"{kind.capitalize()} · {NAME[t]} · nível {i + 1}")
                for i in range(18)
            ]
    return cat


def next_item(bank: list[Item], asked: set[str], estimate: float) -> Item:
    """Seleciona o item não aplicado com dificuldade mais próxima da estimativa atual."""
    return min((it for it in bank if it.id not in asked), key=lambda it: abs(it.difficulty - estimate))


def diagnose_topic_local(answer_fn, bank: list[Item], n_items: int,
                         model: ResponseModel = DEFAULT_MODEL) -> Belief:
    """Diagnóstico adaptativo síncrono (usado pelas linhas de base sem agentes)."""
    belief, asked = Belief(), set()
    for _ in range(n_items):
        it = next_item(bank, asked, belief.mean())
        asked.add(it.id)
        belief.update(it.difficulty, answer_fn(it), model)
    return belief

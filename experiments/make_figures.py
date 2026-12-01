"""Gera figuras (arquitetura, resultados, escalabilidade) a partir de results_r30.json."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(__file__)
RES = os.path.join(HERE, "results")
FIG = os.path.join(HERE, "..", "docs", "figures")
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Serif", "font.size": 9})
POL = ["Aleatório", "Sequência fixa", "Por nível", "Plano estático", "SMA"]
COL = ["#bdbdbd", "#9e9e9e", "#80b1d3", "#fdb462", "#1b7837"]


def architecture():
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.set_xlim(0, 100); ax.set_ylim(0, 52); ax.axis("off")

    def box(x, y, w, h, text, fc="#ffffff", bold=False):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.0", fc=fc, ec="#333333", lw=1))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=6.8,
                fontweight="bold" if bold else "normal")

    def arrow(x1, y1, x2, y2, both=True):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="<->" if both else "->", lw=0.9, color="#444444"))

    # orquestrador
    box(36, 41, 28, 9, "Orquestrador\n(Coordinator)", "#e5f5e0", bold=True)
    # camada de serviços (7 caixas)
    names = [("Aluno\n(interface)", "#deebf7"), ("Diagnóstico\nadaptativo", "#ffffff"),
             ("Classificador\nde nível", "#ffffff"), ("Lacunas\n(grafo)", "#ffffff"),
             ("Recomendador\n(CNP)", "#fff7bc"), ("Acompanhamento\n(crença)", "#ffffff"),
             ("Professor\n(relatórios)", "#fde0dd")]
    w, gap, y = 12.4, 1.7, 22
    xs = [1 + i * (w + gap) for i in range(7)]
    for (t, c), x in zip(names, xs):
        box(x, y, w, 9, t, c, bold=(t.startswith("Recomendador")))
        arrow(50, 41, x + w / 2, y + 9)
    # estratégias (propõem no CNP)
    rx = xs[4] + w / 2
    sx = [rx - 27, rx - 9, rx + 9]
    for t, x in zip(("Estratégia\nReforço", "Estratégia\nPrática", "Estratégia\nDesafio"), sx):
        box(x - 0.0, 3, 17, 9, t, "#fff7bc")
        arrow(rx, y, x + 8.5, 12)
    ax.text(rx - 29, 16.5, "CFP → PROPOSE → ACCEPT/REJECT\n(Contract Net Protocol)", fontsize=6.5,
            style="italic", ha="right", va="center")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "arquitetura.pdf")); fig.savefig(os.path.join(FIG, "arquitetura.png"), dpi=200)
    plt.close(fig)


def load(r):
    with open(os.path.join(RES, f"results_r{r}.json"), encoding="utf-8") as f:
        return json.load(f)


def bars(res):
    sc = list(res["scenarios"])
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
    for ax, key, title in ((axes[0], "gain", "Ganho médio de domínio (todos os tópicos)"),
                           (axes[1], "gapgain", "Ganho nos tópicos que eram lacunas")):
        w = 0.16
        for i, p in enumerate(POL):
            m = [res["scenarios"][s]["summary"][p][f"{key}_mean"] for s in sc]
            e = [res["scenarios"][s]["summary"][p][f"{key}_sd"] for s in sc]
            ax.bar([j + (i - 2) * w for j in range(len(sc))], m, w, yerr=e, color=COL[i], label=p,
                   capsize=1.5, edgecolor="#333", linewidth=0.4, error_kw={"lw": 0.7})
        ax.set_xticks(range(len(sc))); ax.set_xticklabels(sc); ax.set_title(title, fontsize=8)
        ax.set_ylabel("Δ domínio"); ax.grid(axis="y", alpha=0.3)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=7, ncol=5, loc="lower center", frameon=False)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(os.path.join(FIG, "ganhos.pdf")); fig.savefig(os.path.join(FIG, "ganhos.png"), dpi=200)
    plt.close(fig)


def trajectories(res):
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.7), sharey=False)
    for ax, sc in zip(axes, ("C1", "C3")):
        for i, p in enumerate(POL):
            t = res["scenarios"][sc]["summary"][p]["traj"]
            ax.plot(range(len(t)), t, color=COL[i] if p != "SMA" else "#1b7837", lw=1.8 if p == "SMA" else 1.1, label=p)
        ax.set_title(f"Cenário {sc}", fontsize=8); ax.set_xlabel("Atividades realizadas")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("Domínio médio verdadeiro")
    axes[0].legend(fontsize=6.5, frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "trajetorias.pdf")); fig.savefig(os.path.join(FIG, "trajetorias.png"), dpi=200)
    plt.close(fig)


def scale(res):
    sc = res["scalability"]
    n = [r["n"] for r in sc]
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.5))
    ax[0].errorbar(n, [r["seconds"] for r in sc], yerr=[r["seconds_sd"] for r in sc], marker="o", color="#1b7837", capsize=2)
    ax[0].set_xlabel("Alunos"); ax[0].set_ylabel("Tempo total (s)"); ax[0].grid(alpha=0.3)
    ax[1].plot(n, [r["messages"] / 1000 for r in sc], marker="s", color="#d95f0e")
    ax[1].set_xlabel("Alunos"); ax[1].set_ylabel("Mensagens (milhares)"); ax[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "escala.pdf")); fig.savefig(os.path.join(FIG, "escala.png"), dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    r30 = load(30)
    bars(r30); trajectories(r30); scale(r30)
    print("figuras em", os.path.abspath(FIG))

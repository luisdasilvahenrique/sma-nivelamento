"""Gera fragmentos LaTeX das tabelas do artigo a partir de results_r{12,30}.json."""
import json, os
HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, "..", "docs", "article")
POL = ["Aleatório", "Sequência fixa", "Por nível", "Plano estático", "SMA"]
BASE = POL[:-1]
def load(r): return json.load(open(os.path.join(HERE, "results", f"results_r{r}.json"), encoding="utf-8"))
def f(x, n=3, sign=False):
    s = f"{x:+.{n}f}" if sign else f"{x:.{n}f}"
    return s.replace(".", ",").replace("-", "$-$")
def w(name, txt): open(os.path.join(OUT, name), "w", encoding="utf-8").write(txt)

r30, r12 = load(30), load(12)

# --- Tabela de resultados principais (30 atividades)
rows = []
for sc, v in r30["scenarios"].items():
    s = v["summary"]
    best = {k: max(s[p][k] for p in POL) for k in ("gain_mean", "gapgain_mean", "closure_mean")}
    for i, p in enumerate(POL):
        def cell(k, sd=None, scale=1, n=3):
            val = s[p][k] * scale
            t = f(val, n) + (f"$\\pm${f(s[p][sd]*scale, n)}" if sd else "")
            return f"\\textbf{{{t}}}" if abs(s[p][k] - best[k]) < 1e-12 else t
        rows.append(" & ".join([sc if i == 0 else "", p,
                                cell("gain_mean", "gain_sd"), cell("gapgain_mean", "gapgain_sd"),
                                cell("closure_mean", None, 100, 1)]) + r" \\")
    rows.append(r"\midrule")
w("tab_resultados.tex", "\\begin{tabular}{llccc}\n\\toprule\nCen. & Política & Ganho global & Ganho em lacunas & Lacunas fechadas (\\%) \\\\\n\\midrule\n"
  + "\n".join(rows[:-1]) + "\n\\bottomrule\n\\end{tabular}\n")

# --- Pareado (SMA − base): ganho em lacunas e ganho global
def paired_table(res, bases):
    out = []
    for sc, v in res["scenarios"].items():
        for i, b in enumerate(bases):
            g, a = v["paired_gap"][b], v["paired"][b]
            out.append(" & ".join([sc if i == 0 else "", b,
                f"{f(g['diff'],3,True)} [{f(g['ci'][0],3)}; {f(g['ci'][1],3)}]", f"{g['wins']}/{g['n']}",
                f"{f(a['diff'],3,True)} [{f(a['ci'][0],3)}; {f(a['ci'][1],3)}]", f"{a['wins']}/{a['n']}"]) + r" \\")
        out.append(r"\midrule")
    return out[:-1]
w("tab_pareado.tex", "\\begin{tabular}{llcccc}\n\\toprule\n & & \\multicolumn{2}{c}{$\\Delta$ ganho em lacunas} & \\multicolumn{2}{c}{$\\Delta$ ganho global} \\\\\n"
  "Cen. & SMA vs. & $\\Delta$ [IC 95\\%] & Vit. & $\\Delta$ [IC 95\\%] & Vit. \\\\\n\\midrule\n"
  + "\n".join(paired_table(r30, ["Sequência fixa", "Por nível", "Plano estático"])) + "\n\\bottomrule\n\\end{tabular}\n")

# --- Diagnóstico
rows = []
for sc, v in r30["scenarios"].items():
    d = v["diagnostic"]
    rows.append(" & ".join([sc, f(d["mae"]), f(d["level_acc"]*100, 1), f(d["gap_precision"]), f(d["gap_recall"]), f(d["gap_f1"])]) + r" \\")
w("tab_diag.tex", "\\begin{tabular}{lccccc}\n\\toprule\nCen. & EMA & Acurácia de nível (\\%) & Precisão (lacunas) & Revocação (lacunas) & F1 (lacunas) \\\\\n\\midrule\n"
  + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n")

# --- Escalabilidade
rows = [" & ".join([str(r["n"]), f"{f(r['seconds'],2)}$\\pm${f(r['seconds_sd'],2)}", f"{r['messages']:,.0f}".replace(",", "."),
                    f"{r['msgs_per_student']:.0f}", f(r["seconds"] / r["n"] * 1000, 1)]) + r" \\" for r in r30["scalability"]]
w("tab_escala.tex", "\\begin{tabular}{rcccc}\n\\toprule\nAlunos & Tempo (s) & Mensagens & Msg./aluno & ms/aluno \\\\\n\\midrule\n"
  + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n")

# --- Sensibilidade (12 atividades)
rows = []
for sc, v in r12["scenarios"].items():
    s = v["summary"]
    best = max(s[p]["gapgain_mean"] for p in POL)
    cells = [f"\\textbf{{{f(s[p]['gapgain_mean'])}}}" if abs(s[p]['gapgain_mean']-best) < 1e-12 else f(s[p]['gapgain_mean']) for p in POL]
    rows.append(" & ".join([sc] + cells + [f(s['SMA']['closure_mean']*100, 1) + " / " + f(s['Por nível']['closure_mean']*100, 1)]) + r" \\")
w("tab_sens.tex", "\\begin{tabular}{lccccccc}\n\\toprule\nCen. & Aleat. & Seq. fixa & Por nível & Plano est. & SMA & Fech. SMA / Por nível (\\%) \\\\\n\\midrule\n"
  + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n".replace("{lccccccc}", "{lcccccc}"))
w("tab_sens.tex", open(os.path.join(OUT, "tab_sens.tex")).read().replace("{lccccccc}", "{lcccccc}"))

# --- números úteis ao texto
sw = {sc: v["strategy_wins"] for sc, v in r30["scenarios"].items()}
print(json.dumps(sw, indent=1, ensure_ascii=False))
print("msgs/aluno", {sc: round(v["msgs_per_student"]) for sc, v in r30["scenarios"].items()})
print("tempo total r30", r30["total_seconds"])

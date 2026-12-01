"""Experimentos: SMA vs. linhas de base em 4 cenários + escalabilidade.

Uso:  python experiments/run_experiments.py [--seeds 20] [--students 40] [--rounds 12]
Saída: experiments/results/results.json e figuras PNG.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sma_nivelamento.domain import GAP_THRESHOLD, ORDER, level_of  # noqa: E402
from sma_nivelamento.policies import POLICIES  # noqa: E402
from sma_nivelamento.simulation import SCENARIOS, generate_students  # noqa: E402
from sma_nivelamento.system import run_class_sync  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "results")
POLICY_ORDER = ["Aleatório", "Sequência fixa", "Por nível", "Plano estático", "SMA"]


def snapshot(students):
    return {s.sid: dict(s.m) for s in students}


def metrics(init, students):
    gains, closed, n_gaps, finals, inits, ggain = [], 0, 0, [], [], []
    for s in students:
        m0, m1 = init[s.sid], s.m
        gains.append(np.mean([m1[t] - m0[t] for t in ORDER]))
        for t in ORDER:
            if m0[t] < GAP_THRESHOLD:
                n_gaps += 1
                closed += m1[t] >= GAP_THRESHOLD
                ggain.append(m1[t] - m0[t])
        finals.append(np.mean(list(m1.values())))
        inits.append(np.mean(list(m0.values())))
    return {"gain": float(np.mean(gains)),
            "gap_closure": closed / n_gaps if n_gaps else float("nan"),
            "gap_gain": float(np.mean(ggain)) if ggain else float("nan"),
            "sd_final": float(np.std(finals)), "sd_init": float(np.std(inits))}


def diag_metrics(init, reports):
    err, lv_ok, tp, fp, fn = [], 0, 0, 0, 0
    for r in reports:
        m0 = init[r["student"]]
        err += [abs(r["estimated0"][t] - m0[t]) for t in ORDER]
        lv_ok += r["level0"] == level_of(np.mean(list(m0.values())))
        for t in ORDER:
            true_gap, est_gap = m0[t] < GAP_THRESHOLD, r["estimated0"][t] < GAP_THRESHOLD
            tp += true_gap and est_gap
            fp += (not true_gap) and est_gap
            fn += true_gap and (not est_gap)
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else float("nan")
    return {"mae": float(np.mean(err)), "level_acc": lv_ok / len(reports), "gap_f1": f1,
            "gap_precision": prec, "gap_recall": rec}


def run_scenario(name, seeds, n_students, rounds):
    sc = SCENARIOS[name]
    rows = {p: [] for p in POLICY_ORDER}
    diag, traj_acc, msgs, secs, wins = [], {p: [] for p in POLICY_ORDER}, [], [], {}
    by_level = {p: {} for p in POLICY_ORDER}
    for seed in range(seeds):
        base = generate_students(n_students, sc, seed)
        init = snapshot(base)
        for pol in POLICY_ORDER[:-1]:
            studs = copy.deepcopy(base)
            trajs = [POLICIES[pol](s, rounds, seed=seed) for s in studs]
            rows[pol].append(metrics(init, studs))
            traj_acc[pol].append(np.mean(trajs, axis=0))
        studs = copy.deepcopy(base)
        res = run_class_sync(studs, rounds=rounds)
        rows["SMA"].append(metrics(init, studs))
        diag.append(diag_metrics(init, res.reports))
        traj_acc["SMA"].append(np.mean([res.trajectories[s.sid] + [res.trajectories[s.sid][-1]] *
                                        (rounds + 1 - len(res.trajectories[s.sid])) for s in studs], axis=0))
        msgs.append(res.messages / n_students)
        secs.append(res.seconds)
        for k, v in res.strategy_wins.items():
            wins[k] = wins.get(k, 0) + v
        # ganho por nível verdadeiro inicial
        for pol, st in [("SMA", studs)]:
            pass
    summary = {}
    for pol in POLICY_ORDER:
        g = np.array([r["gain"] for r in rows[pol]])
        c = np.array([r["gap_closure"] for r in rows[pol]])
        gg = np.array([r["gap_gain"] for r in rows[pol]])
        sd = np.array([r["sd_final"] for r in rows[pol]])
        summary[pol] = {"gain_mean": g.mean(), "gain_sd": g.std(ddof=1), "closure_mean": np.nanmean(c),
                        "closure_sd": np.nanstd(c, ddof=1), "gapgain_mean": np.nanmean(gg),
                        "gapgain_sd": np.nanstd(gg, ddof=1), "sd_final_mean": sd.mean(),
                        "sd_init_mean": np.mean([r["sd_init"] for r in rows[pol]]),
                        "gain_per_seed": g.tolist(), "gapgain_per_seed": gg.tolist(), "traj": np.mean(traj_acc[pol], axis=0).tolist()}
    # diferenças pareadas SMA - outras (IC bootstrap 95 %)
    rng = np.random.default_rng(0)
    sma = np.array(summary["SMA"]["gain_per_seed"])
    paired, paired_gap = {}, {}
    sma_gg = np.array(summary["SMA"]["gapgain_per_seed"])
    for pol in POLICY_ORDER[:-1]:
        for store, a_, b_ in ((paired, sma, np.array(summary[pol]["gain_per_seed"])),
                              (paired_gap, sma_gg, np.array(summary[pol]["gapgain_per_seed"]))):
            d = a_ - b_
            boots = [rng.choice(d, len(d)).mean() for _ in range(5000)]
            store[pol] = {"diff": float(d.mean()), "ci": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                          "wins": int((d > 0).sum()), "n": len(d)}
    dm = {k: float(np.mean([d[k] for d in diag])) for k in diag[0]}
    return {"summary": summary, "paired": paired, "paired_gap": paired_gap, "diagnostic": dm, "msgs_per_student": float(np.mean(msgs)),
            "seconds_mean": float(np.mean(secs)), "strategy_wins": wins}


def scalability(sizes, reps, rounds):
    out = []
    for n in sizes:
        t, m = [], []
        for r in range(reps):
            studs = generate_students(n, SCENARIOS["C2"], 1000 + r)
            res = run_class_sync(studs, rounds=rounds)
            t.append(res.seconds)
            m.append(res.messages)
        out.append({"n": n, "seconds": float(np.mean(t)), "seconds_sd": float(np.std(t)),
                    "messages": float(np.mean(m)), "msgs_per_student": float(np.mean(m) / n)})
        print("  escala", out[-1])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--students", type=int, default=40)
    ap.add_argument("--rounds", type=int, default=12)
    ap.add_argument("--no-scale", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    results = {"config": vars(a), "scenarios": {}}
    t0 = time.time()
    for name in SCENARIOS:
        print("Cenário", name, SCENARIOS[name].description)
        results["scenarios"][name] = run_scenario(name, a.seeds, a.students, a.rounds)
        s = results["scenarios"][name]["summary"]
        for p in POLICY_ORDER:
            print(f"   {p:15s} ganho={s[p]['gain_mean']:.3f}±{s[p]['gain_sd']:.3f}  lacunas fechadas={s[p]['closure_mean']:.2f}  ganho nas lacunas={s[p]['gapgain_mean']:.3f}")
    if not a.no_scale:
        results["scalability"] = scalability([10, 50, 100, 200, 400], 3, a.rounds)
    results["total_seconds"] = time.time() - t0
    with open(os.path.join(OUT, f"results_r{a.rounds}.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("ok ->", OUT)


if __name__ == "__main__":
    main()

import copy
import unittest

from sma_nivelamento.agents import GapAgent
from sma_nivelamento.domain import Belief, level_of, p_correct, descendants
from sma_nivelamento.simulation import SCENARIOS, generate_students
from sma_nivelamento.system import run_class_sync


class TestDomain(unittest.TestCase):
    def test_belief_moves_with_evidence(self):
        b = Belief()
        for _ in range(4):
            b.update(0.7, True)
        hi = b.mean()
        b2 = Belief()
        for _ in range(4):
            b2.update(0.7, False)
        self.assertGreater(hi, 0.6)
        self.assertLess(b2.mean(), 0.5)
        self.assertAlmostEqual(sum(b.p), 1.0)

    def test_p_correct_monotone(self):
        self.assertLess(p_correct(0.2, 0.5), p_correct(0.8, 0.5))

    def test_levels(self):
        self.assertEqual([level_of(x) for x in (0.1, 0.4, 0.6, 0.9)], ["Baixo", "Médio", "Razoável", "Alto"])

    def test_descendants(self):
        self.assertIn("sis", descendants("ops"))


class TestGaps(unittest.TestCase):
    def test_root_gap_first(self):
        m = {t: 0.8 for t in ["ops", "frac", "dec", "prop", "expr", "eq1", "sis", "fun", "geo", "eq2"]}
        m.update({"frac": 0.2, "dec": 0.3, "prop": 0.3})
        gaps = GapAgent.analyze(m)
        self.assertEqual(gaps[0]["topic"], "frac")
        self.assertTrue(gaps[0]["root"])
        self.assertFalse([g for g in gaps if g["topic"] == "dec"][0]["root"])


class TestSystem(unittest.TestCase):
    def test_end_to_end_improves_and_reports(self):
        studs = generate_students(12, SCENARIOS["C3"], seed=1)
        before = sum(s.mean() for s in studs) / len(studs)
        res = run_class_sync(studs, rounds=12)
        after = sum(s.mean() for s in studs) / len(studs)
        self.assertGreater(after, before)
        self.assertEqual(res.teacher_report["n_students"], 12)
        self.assertGreater(res.messages, 12 * 100)
        self.assertGreater(sum(res.strategy_wins.values()), 0)

    def test_reproducible(self):
        a = generate_students(6, SCENARIOS["C2"], seed=3)
        b = copy.deepcopy(a)
        r1 = run_class_sync(a, rounds=6)
        r2 = run_class_sync(b, rounds=6)
        self.assertEqual([x["level1"] for x in r1.reports], [x["level1"] for x in r2.reports])
        self.assertEqual(r1.messages, r2.messages)


class TestDeterminism(unittest.TestCase):
    def test_same_result_across_hash_seeds(self):
        import os, subprocess, sys, pathlib
        root = pathlib.Path(__file__).resolve().parents[1]
        code = ("from sma_nivelamento.simulation import SCENARIOS, generate_students;"
                "from sma_nivelamento.system import run_class_sync;"
                "st=generate_students(10,SCENARIOS['C3'],7);r=run_class_sync(st,rounds=15);"
                "print(r.messages, sorted(r.strategy_wins.items()), round(sum(s.mean() for s in st),9))")
        outs = {subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True,
                               env={**os.environ, "PYTHONHASHSEED": h}).stdout for h in ("1", "2")}
        self.assertEqual(len(outs), 1, outs)


if __name__ == "__main__":
    unittest.main()

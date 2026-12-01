"""Demonstração: turma de 8 alunos (cenário C3), relatório do professor e trecho do log de mensagens."""
from sma_nivelamento.simulation import SCENARIOS, generate_students
from sma_nivelamento.system import run_class_sync

students = generate_students(8, SCENARIOS["C3"], seed=42)
before = {s.sid: s.mean() for s in students}
res = run_class_sync(students, rounds=20, keep_log=True)

print("=== Alunos (nível diagnosticado -> final | domínio verdadeiro antes -> depois)")
for r, s in zip(res.reports, students):
    print(f"{r['student']}: {r['level0']:9s}-> {r['level1']:9s} | {before[s.sid]:.2f} -> {s.mean():.2f}")
print("\n=== Relatório do professor")
for k, v in res.teacher_report.items():
    print(f"  {k}: {v}")
print(f"\n=== {res.messages} mensagens em {res.seconds:.2f}s; vitórias por estratégia: {res.strategy_wins}")
print("\n=== Primeiras mensagens do log")
for m in res.trace[:12]:
    print(f"  {m.performative:8s} {m.sender:>12s} -> {m.receiver:<12s} {m.action}")

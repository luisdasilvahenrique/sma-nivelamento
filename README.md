# SMNE – Sistema Multiagente de Nivelamento Estudantil

Sistema multiagente (Python 3.10+, `asyncio`, sem dependências no núcleo) que diagnostica o nível de
estudantes, detecta lacunas em um grafo de pré-requisitos, negocia a atividade mais adequada via
**Contract Net Protocol** e acompanha a evolução. Projeto da disciplina de Sistemas Multiagentes (UECE).

## Agentes
Aluno (N) · Diagnóstico · Classificador · Lacunas · Recomendador (gerente CNP) · Estratégias Reforço/Prática/Desafio ·
Acompanhamento · Professor · Orquestrador. Mensagens inspiradas no FIPA-ACL (`request`, `inform`, `cfp`, `propose`,
`accept`, `reject`, `refuse`, `failure`).

## Uso
```bash
python run_demo.py                      # demonstração com 8 alunos + relatório do professor + trecho do log de mensagens
python -m unittest discover -s tests -v # 8 testes
pip install numpy matplotlib            # apenas para experimentos
python experiments/run_experiments.py --seeds 20 --students 40 --rounds 30   # principal
python experiments/run_experiments.py --seeds 20 --students 40 --rounds 12 --no-scale
python experiments/make_figures.py && python experiments/make_tables.py
```
Resultados salvos em `experiments/results/`. O artigo está em `docs/article/` (`pdflatex artigo.tex`).

## Estrutura
`sma_nivelamento/` core (barramento/agentes), domain (grafo, itens, crença bayesiana), simulation (estudantes sintéticos),
agents, system, policies (linhas de base) · `experiments/` · `tests/` · `docs/`

## Limitações
Estudantes e itens são sintéticos (sem enunciados reais); resultados não comprovam eficácia pedagógica real.

# paper-lab

A personal sandbox for exploring and reproducing inspiring frontier AI papers through small, hands-on experiments (local Mac + LLM APIs or Google Colab).

## Philosophy

- **Understand by building**: don't just read abstracts — isolate the core mechanism of a paper into a minimal, runnable experiment with a clear baseline vs. treatment comparison.
- **Keep experiments self-contained**: each paper lives in its own numbered folder under `experiments/` (local Python/API/MPS) or `notebooks/` (Colab GPU).
- **Record real outcomes**: log both what worked and what failed/didn't transfer at small scale.

## Experiment Log

| # | Experiment | Paper | Status | Key Takeaway |
|---|---|---|---|---|
| 01 | `experiments/01-memrsi-mini` | [MemRSI (arXiv:2611.36706)](https://arxiv.org/abs/2611.36706) | Done (`mock` + live LLM + Top-2 verified) | With BM25 Top-2 retrieval, live LLM evolved `E0 11/20 (State=36, Hist=0) -> E1 15/20 -> E2 17/20 -> E3 20/20 (State=22, Hist=10)`, inventing UPDATE/History + self-contained State rules |
| 02 | `experiments/02-basersi-toy` | [BaseRSI (arXiv:2611.24578)](https://arxiv.org/abs/2611.24578) | Planned | Training-free harness internalization into weights |

## Static Reader Site (Paper Lab + Follow Builders Archive)

All `paper-lab-scout` experiment cards and `follow-builders` digests are archived as structured JSON under `data/` and compiled into a single self-contained HTML page (`docs/index.html`) that works offline via `file://` and is ready for GitHub Pages (`main` / `docs`).

- Open locally: `open docs/index.html`
- Rebuild after adding a new issue: `python3 scripts/build_site.py`

## Directory Structure

- `skills/paper-lab-scout/`: the custom `paper-lab-scout` Agent Skill (symlinked to `~/.agents/skills/paper-lab-scout`)
- `data/papers/YYYY-MM-DD.json`: archived `paper-lab-scout` experiment cards
- `data/builders/YYYY-MM-DD.json`: archived `follow-builders` digests (X + podcasts + blogs)
- `scripts/build_site.py`: zero-dependency static HTML generator
- `docs/index.html`: compiled static reader site (GitHub Pages compatible)
- `experiments/`: self-contained local reproduction scripts and mini-labs (`NN-<short-name>/`)
- `notebooks/`: Google Colab `.ipynb` notebooks when CUDA / extra VRAM is helpful
- `notes/`: optional short paper teardowns or architecture comparisons tied to experiments

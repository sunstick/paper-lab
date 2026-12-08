# paper-lab

A personal sandbox for exploring and reproducing inspiring frontier AI papers through small, hands-on experiments (local Mac + LLM APIs or Google Colab).

## Philosophy

- **Understand by building**: don't just read abstracts — isolate the core mechanism of a paper into a minimal, runnable experiment with a clear baseline vs. treatment comparison.
- **Keep experiments self-contained**: each paper lives in its own numbered folder under `experiments/` (local Python/API/MPS) or `notebooks/` (Colab GPU).
- **Record real outcomes**: log both what worked and what failed/didn't transfer at small scale.

## Experiment Log

| # | Experiment | Paper | Status | Key Takeaway |
|---|---|---|---|---|
| 01 | `experiments/01-memrsi-mini` | [MemRSI (arXiv:2611.36706)](https://arxiv.org/abs/2611.36706) | Planned | Recursive policy-harness evolution for agent memory |
| 02 | `experiments/02-basersi-toy` | [BaseRSI (arXiv:2611.24578)](https://arxiv.org/abs/2611.24578) | Planned | Training-free harness internalization into weights |

## Directory Structure

- `experiments/`: self-contained local reproduction scripts and mini-labs (`NN-<short-name>/`)
- `notebooks/`: Google Colab `.ipynb` notebooks when CUDA / extra VRAM is helpful
- `notes/`: optional short paper teardowns or architecture comparisons tied to experiments

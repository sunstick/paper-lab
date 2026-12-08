# AGENTS.md — paper-lab

## Purpose

This repository is a hands-on AI paper exploration and reproduction lab, kept separate from the owner's personal knowledge base (`~/.meta`).

## Structure & Conventions

- `data/papers/YYYY-MM-DD.json`: archived bilingual (`zh` + `en`) `paper-lab-scout` experiment cards. Translatable text fields use `{"zh": "...", "en": "..."}`, translatable arrays (`signals`, `experiment_steps`) use `{"zh": [...], "en": [...]}`, and `tags` use `[{"zh": "...", "en": "..."}]` (keep `id`, exact English paper `title`, `published`, URLs, and `github_stars` shared). Plain strings remain backwards-compatible.
- `data/builders/YYYY-MM-DD.json`: archived bilingual (`zh` + `en`) `follow-builders` digests (`language: "bilingual"`, using `{"zh": "...", "en": "..."}` for issue `title`, tweet `role`/`summary`, blog `title`/`summary`, podcast `title`/`takeaway`, `{"zh": [...], "en": [...]}` for podcast `paragraphs`, and `[{"zh": "...", "en": "..."}]` for `tags`).
- `scripts/build_site.py`: run `python3 scripts/build_site.py` after adding or updating any JSON file in `data/` to regenerate `docs/index.html` (supports top-bar `中 / EN` toggle, Chinese default, `localStorage` persistence, and `?lang=en` / `?lang=zh` URL links).
- `experiments/NN-<slug>/`: each local experiment gets its own directory with:
  - `README.md`: plain-language context ("what problem is this solving?"), hypothesis, baseline vs. treatment design, exact run commands, and observed results.
  - self-contained code (`main.py` / `pyproject.toml` or `requirements.txt`).
- `notebooks/`: standalone Google Colab `.ipynb` notebooks when GPU/CUDA is needed.
- `notes/`: concise paper teardowns written in plain language (always explain acronyms/jargon on first mention).

## Working Rules

- Never commit API keys, `.env` files, large model weights, or raw dataset caches (keep them in `.gitignore`).
- Always start an experiment by defining:
  1. **Hypothesis**: what exact phenomenon from the paper are we testing?
  2. **Baseline vs. Variant**: what are we comparing against?
  3. **Success signal**: what measurable difference proves or disproves the claim at small scale?
- Be honest about simplifications when scaling a paper down (e.g., API-only loop or 3B–4B model vs. 27B/H200).
- When the user writes in Chinese, write explanations and notes in Chinese while keeping paper titles, code identifiers, and technical terms in English.

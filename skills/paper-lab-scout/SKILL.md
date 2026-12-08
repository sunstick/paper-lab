---
name: paper-lab-scout
description: "Curate ~15-20 cutting-edge, inspiring AI papers per week into plain-language Experiment Cards (archived to the local HTML Paper Lab site) that can be understood from scratch and tested in a 1-hour experiment locally (Mac + LLM APIs) or on Google Colab. Use when the user asks for inspiring AI papers, reproducible ML/LLM papers, weekly paper batches, or says things like '找几篇值得复现的 AI 论文', 'recommend inspiring AI papers', 'give me paper experiment cards', or 'scout frontier papers to reproduce'. Not for general AI industry news (use follow-builders) or archiving a known URL (use ingest)."
---

# Paper Lab Scout

Find **~15–20 high-inspiration, frontier AI papers per weekly batch** (or fewer if the user explicitly asks for a quick 1–3 pick) that an engineer can understand from scratch and **reproduce or test in a ~1-hour mini-experiment** (locally on Mac + LLM APIs, or on a single Google Colab GPU).

Full cards are written into the user's static HTML reader (`~/workspace/paper-lab/docs/index.html`) for effortless scanning, tag filtering, and starring; chat output stays concise with a scannable summary + Top 3 highlights.

This skill is **not** a generic paper digest or arXiv firehose. Every pick must pass two bars simultaneously:
1. **High conceptual inspiration** — counterintuitive finding, clean new abstraction, paradigm shift, or sharp mechanism insight (skip incremental +0.5% benchmark-maxing).
2. **Doable hands-on experiment** — either official code runs directly on local Mac/API or single-GPU Colab (**Tier A**), or the core idea is clean enough to write a ≤120-line toy reproduction script that demonstrates the phenomenon (**Tier B**).

## Sources (Zero API Keys Required)

All fetching is handled deterministically by `scripts/fetch_papers.py` (Python 3 stdlib only):
- **4 Primary Ranked Sources**:
  1. **DAIR.AI `AI-Papers-of-the-Week`** (weekly human-curated Top 10, strong on LLM/Agent/RL/Memory/Systems)
  2. **Hugging Face Daily Papers API** (community upvotes + linked GitHub repos/stars)
  3. **alphaXiv Public API v3** (`Hot` + `Comments` feeds; strong academic/researcher signal + full Markdown text via `alphaxiv.org/abs/<id>.md`)
  4. **Hacker News Algolia API** (`arxiv.org` stories with >40 points; strong engineer/contrarian filter)
- **4 Expert RSS Feeds** (last 30 days):
  - **Sebastian Raschka (Ahead of AI)** & **Jack Clark (Import AI)**: cross-source endorsement boost + hidden-gem recent papers.
  - **Nathan Lambert (Interconnects)**: endorsement boost only (does not push paywalled essays).
  - **Alignment Forum (`curated-rss`)**: endorsement boost + optional non-arXiv mechanistic-interpretability / agent-behavior research posts.

## Workflow

### Step 1: Run the Deterministic Fetcher

Run the bundled script (from the skill directory, writing to a temp path to inspect cleanly):

```bash
python3 ~/.agents/skills/paper-lab-scout/scripts/fetch_papers.py --days 14 --top 28 --out /tmp/paper-lab-scout.json
```

Useful flags:
- `--days 14` (default; expand to `30` if the user wants a broader window)
- `--top 28` (default; enriches 28 top-scored candidates + up to 6 expert hidden gems with GitHub Raw `README.md` + HF details so you have plenty of vetted candidates to select ~15–20 strong cards)
- `--no-seen-filter` (include papers previously marked as seen in `~/.paper-lab-scout/seen.json`)

### Step 2: Audit the Top Candidates

Inspect `/tmp/paper-lab-scout.json` (`source_stats`, `candidates`, `expert_hidden_gems`, and `alignment_forum_posts`).

**Topic Preferences (baked into script scoring and final selection):**
- **Prioritize**: Recursive Self-Improvement (RSI), self-improving / self-evolving agents, agent harnesses & new agent paradigms, continual learning, agent memory evolution, and test-time scaling breakthroughs.
- **Downweight**: Pure vision, video generation, 3D rendering, avatars, and multimodal generation papers — only surface them if they introduce a major transferable RSI or agent paradigm (e.g., BaseRSI).

For the top 6–8 candidates (plus any standout Alignment Forum post), evaluate strictly on both axes:
1. **Inspiration (1–5)**: Does it challenge a mainstream assumption, reveal a surprising mechanism, or introduce a clean new paradigm?
2. **1-Hour Reproducibility (1–5)**: Check `readme_excerpt` and `repro_signals` honestly:
   - **Tier A — Official code runs directly**: Pure Python + LLM API, MacBook (CPU/MPS/MLX), or single Google Colab GPU (e.g., 3B–8B models, forward hooks, lightweight evals).
   - **Tier B — Clean-room Toy Reproduction**: Original paper used big GPUs (e.g., 27B/80GB) or lacks full code, **but** the core mechanism is mathematically/algorithmically simple enough to reproduce on a small model or synthetic/API setup in ≤120 lines.
   - **Drop**: Multi-node pretraining, massive proprietary datasets, physical robot hardware requirements, or minor benchmark bumps with no transferable mechanism.

If an abstract is vague for a finalist, fetch its clean Markdown full text directly (no PDF parsing needed):
```bash
curl -sL "https://www.alphaxiv.org/abs/<arxiv_id>.md" | head -n 250
```
(Fallback: `https://www.alphaxiv.org/overview/<arxiv_id>.md` or `https://arxiv.org/html/<arxiv_id>`.)

### Step 3: Pick ~15–20 Diverse Finalists and Write Experiment Cards

Default to **~15–20 Experiment Cards** per weekly batch for the HTML reader (unless the user explicitly asks for a smaller count like "3 picks", or fewer than 15 genuinely clear the bar — never pad with weak papers). Aim for broad coverage while respecting the RSI / Agent Paradigm boost and Vision/Multimodal downweight.

When outputting a large batch (≥6 cards) to the HTML site:
- Write **all** full cards into `~/workspace/paper-lab/data/papers/<YYYY-MM-DD>.json` in **bilingual format (`zh` + `en`)** so the reader site's `中 / EN` toggle works seamlessly:
  - Translatable strings (`title` at issue level, `headline`, `affiliation` when localized, `tier`, `compute_summary`, `context`, `insight`): `{"zh": "...", "en": "..."}`
  - Translatable lists (`signals`, `experiment_steps`): `{"zh": [...], "en": [...]}`
  - Tags (`tags`): `[{"zh": "...", "en": "..."}, ...]`
  - Shared fields: `id`, exact English paper `title`, `published`, `arxiv_url`, `github_url`, `github_stars`, `starred_default`
- Run `python3 ~/workspace/paper-lab/scripts/build_site.py`.
- In chat, keep the reply scannable: highlight the **Top 3 must-reads** briefly and show a compact numbered index of the rest + the clickable link to `docs/index.html` (avoid dumping 20 long cards directly into chat unless the user asks).

In chat, match the user's language (Chinese if requested in Chinese, English otherwise; keep paper titles, repo names, and technical terms in English). Always write both `zh` and `en` in the archived JSON.

### Output Template (Per Paper)

Write like a sharp friend explaining a breakthrough from scratch — **never drop the reader into Season 5 Episode 12**. Every jargon term or acronym (e.g., `RLM`, `Harness`, `MoE`, `RLVR`, `SAE`, `Muon`) MUST be translated into plain language on first mention.

```markdown
### 实验卡 N｜<一句抓人的大白话主题，不堆英文黑话>
**<Exact Paper Title>**（<Affiliation/Author if verified>, <YYYY-MM-DD>）
- 📄 [arXiv:<id>](https://arxiv.org/abs/<id>) · 💻 [<owner/repo>](https://github.com/<owner>/<repo>)（<stars>★，若无则注明「无官方仓库」）
- 🏷️ **命中信号**：<e.g. DAIR.AI 周榜 + HF 103↑ + alphaXiv 热门 + 被 Raschka 点名>
- 🗺️ **前情提要（它在干嘛？之前卡在哪？）**：<2–3 句纯大白话：先说明它属于 AI 哪一块、解决什么具体问题、之前主流做法怎么干以及为什么卡壳；必要时用 1 个类比，并解释核心前置概念/前作>
- 💡 **这篇论文的脑洞（颠覆了什么？）**：<2–3 句承接上面的痛点，讲清它提出的新做法或反直觉结论，让读者立刻 get 到「妙在哪」>
- 🖥️ **运行环境 / 复现成本**：<Tier A 官方直跑 / Tier B 缩小版复现> — <如实说明：本机纯 Python+API / 本机 Mac 小模型 / Colab 单卡，以及原论文真实硬件门槛，绝不虚报>
- 🧪 **1 小时最小实验**：
  1. <具体场景与输入准备（说明测的是什么）>
  2. <对照组（旧做法）vs 实验组（论文做法）>
  3. <预期亲眼看到的现象差异>
```

### Step 4: Archive to Paper Lab Site & Track Seen Papers

After presenting the cards:
1. **Archive to the static reader site** (when running on the owner's machine where `~/workspace/paper-lab/scripts/build_site.py` exists):
   - Append/merge the newly presented paper cards into `~/workspace/paper-lab/data/papers/<YYYY-MM-DD>.json` using the bilingual (`zh` + `en`) JSON schema in `~/workspace/paper-lab/data/papers/` (deduplicating by `id`).
   - Run `python3 ~/workspace/paper-lab/scripts/build_site.py` to refresh `~/workspace/paper-lab/docs/index.html`.
2. Ask which card (if any) the user wants to **immediately reproduce** (default workspace: `~/workspace/paper-lab/experiments/` for local runs or `~/workspace/paper-lab/notebooks/` for Colab `.ipynb` notebooks — keep experiments out of `~/.meta`).
3. Record the presented arXiv IDs so future runs surface fresh papers (unless the user ran with `--no-seen-filter`):
   ```bash
   python3 ~/.agents/skills/paper-lab-scout/scripts/fetch_papers.py --mark-seen <id1,id2,id3>
   ```

## Gotchas

- **Never drop the reader into the middle of a subfield debate without context.** Always include the `前情提要` block explaining what real problem is being solved, what the baseline/prior approach was, and translating every acronym/jargon term (`RLM`, `MoE`, `Harness`, `SAE`, `Muon`, etc.) into plain language on first use.
- **Never fabricate repo links, hardware requirements, or metrics.** Only report GitHub URLs, model sizes, and VRAM requirements verified from the script JSON, `README.md`, or `alphaxiv.org/abs/<id>.md`.
- **Be honest about Tier B reductions.** If a paper trained a 27B/70B model on 80GB GPUs, state that explicitly up front before proposing the 3B–4B or API toy experiment.
- **Don't over-emphasize Colab.** If an experiment runs cleanly on the user's local machine (Python + LLM API or Apple Silicon MPS/MLX), prefer local first; only suggest Colab when CUDA or extra VRAM actually helps.
- **Avoid HF `sort=trending` with `week=`/`month=`** — HF's API overrides the time filter when `sort=trending` is attached. The bundled script uses rolling `?date=` queries to avoid this bug.
- **Avoid `alphaxiv.org/abs/<id>` HTML** — it sits behind Cloudflare 403. Always use `api.alphaxiv.org/papers/v3/...` or the `.md` endpoints (`/abs/<id>.md`, `/overview/<id>.md`).

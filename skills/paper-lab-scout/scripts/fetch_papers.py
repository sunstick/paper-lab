#!/usr/bin/env python3
"""
Paper Lab Scout — Deterministic Multi-Source AI Paper Fetcher

Fetches high-signal AI papers from 4 primary sources + 4 expert RSS feeds
(zero API keys, Python 3 stdlib only), deduplicates by arXiv ID, scores by
cross-source consensus and code signals, and enriches the top candidates
with GitHub Raw READMEs and HF linked artifacts.

Usage:
  python3 fetch_papers.py [--days 14] [--top 12] [--no-seen-filter] [--out file.json]
  python3 fetch_papers.py --mark-seen 2612.02442,2612.07331
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import email.utils
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

USER_AGENT = "paper-lab-scout/1.0 (+https://github.com/agents)"
STATE_DIR = Path.home() / ".paper-lab-scout"
SEEN_PATH = STATE_DIR / "seen.json"

AI_ARXIV_CATEGORIES = {
    "cs.AI", "cs.LG", "cs.CL", "cs.CV", "cs.RO", "cs.MA", "cs.NE", "stat.ML",
}

BOOST_STRONG_KEYWORDS = [
    "recursive self-improv", "self-improv", "self-evolv", "self-play",
    "basersi", "memrsi", "rsi-dojo", "harness evolution", "harness internalization",
    "agent harness", "meta-harness", "recursive language model", "continual learning",
    "test-time training", "autonomous research", "ai scientist", "memory agent",
    "memory evolution", "policy-harness", "policy–harness",
]

BOOST_MEDIUM_KEYWORDS = [
    "agentic", "multi-agent", "coding agent", "agent paradigm", "harness",
    "test-time compute", "test-time scaling", "rlvr", "self-distillation",
    "self-correction", "agent memory",
]

DOWNWEIGHT_VISION_KEYWORDS = [
    "video generation", "video diffusion", "text-to-3d", "image-to-3d",
    "3d shape", "streaming avatar", "avatar", "pixel-space", "view synthesis",
    "gaussian splatting", "dexterous manipulation", "embodied", "vision-language-action",
    "image editing", "visual grounding", "gui grounding", "video reasoning",
    "multimodal creation", "generative renderer", "3d scene", "4d understanding",
    "multi-view", "driving video", "physical intelligence",
]

JUNK_GITHUB_REPOS = {
    "simple-icons/simple-icons",
    "sponsors/",
    "topics/",
    "features/",
}

ARXIV_ID_RE = re.compile(r"\b(\d{4}\.\d{4,5})(?:v\d+)?\b")
GITHUB_URL_RE = re.compile(r"https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")


def http_get(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_get_json(url: str, timeout: int = 15) -> Any:
    return json.loads(http_get(url, timeout=timeout))


def normalize_arxiv_id(raw: str | None) -> str | None:
    if not raw:
        return None
    m = ARXIV_ID_RE.search(str(raw))
    return m.group(1) if m else None


def arxiv_id_is_recent(arxiv_id: str, max_months: int = 6) -> bool:
    """Quick filter using YYMM prefix of arXiv ID to drop throwback classics."""
    try:
        yy = int(arxiv_id[:2])
        mm = int(arxiv_id[2:4])
        if not (1 <= mm <= 12):
            return False
        pub_year = 2000 + yy
        now = dt.datetime.now(dt.timezone.utc)
        months_diff = (now.year - pub_year) * 12 + (now.month - mm)
        return -1 <= months_diff <= max_months
    except Exception:
        return True


def clean_github_url(url: str | None) -> str | None:
    if not url:
        return None
    m = GITHUB_URL_RE.search(url)
    if not m:
        return None
    slug = m.group(1).rstrip("/").removesuffix(".git")
    lower = slug.lower()
    if any(bad in lower for bad in JUNK_GITHUB_REPOS):
        return None
    if slug.count("/") != 1:
        return None
    return f"https://github.com/{slug}"


def load_seen() -> set[str]:
    if not SEEN_PATH.exists():
        return set()
    try:
        data = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return set(data)
        if isinstance(data, dict):
            return set(data.get("seen", []))
    except Exception:
        pass
    return set()


def save_seen(new_ids: list[str]) -> list[str]:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    existing = load_seen()
    for i in new_ids:
        norm = normalize_arxiv_id(i) or i.strip()
        if norm:
            existing.add(norm)
    ordered = sorted(existing)
    SEEN_PATH.write_text(
        json.dumps({"updated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "seen": ordered}, indent=2),
        encoding="utf-8",
    )
    return ordered


# ---------------------------------------------------------------------------
# Primary Source 1: DAIR.AI AI Papers of the Week
# ---------------------------------------------------------------------------

def fetch_dair_ai(weeks: int = 2) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    year = dt.datetime.now(dt.timezone.utc).year
    years_to_try = [year] if dt.datetime.now(dt.timezone.utc).month > 1 else [year, year - 1]

    md_text = ""
    for y in years_to_try:
        url = f"https://raw.githubusercontent.com/dair-ai/AI-Papers-of-the-Week/main/years/{y}.md"
        try:
            md_text += "\n" + http_get(url)
        except Exception as e:
            errors.append(f"dair_ai({y}): {e}")

    if not md_text.strip():
        return results, errors

    sections = re.split(r"^##\s+", md_text, flags=re.MULTILINE)
    week_sections = [s for s in sections if "Top AI Papers of the Week" in s or "Top ML Papers of the Week" in s]
    for sec in week_sections[:weeks]:
        header = sec.splitlines()[0].strip()
        for line in sec.splitlines():
            if not line.startswith("|"):
                continue
            arxiv_id = normalize_arxiv_id(line)
            if not arxiv_id:
                continue
            title_m = re.search(r"\*\*([^*]+)\*\*", line)
            short_title = title_m.group(1).strip() if title_m else ""
            # Strip HTML tags and markdown links for clean summary
            clean = re.sub(r"<br\s*/?>", " ", line)
            clean = re.sub(r"\[[^\]]+\]\([^)]+\)", "", clean)
            cells = [c.strip() for c in clean.strip("|").split("|")]
            blurb = cells[0] if cells else ""
            results.append({
                "arxiv_id": arxiv_id,
                "short_title": short_title,
                "week": header,
                "blurb": blurb[:600],
            })
    return results, errors


# ---------------------------------------------------------------------------
# Primary Source 2: Hugging Face Daily Papers
# ---------------------------------------------------------------------------

def fetch_hf_daily_papers(days: int = 12) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    today = dt.datetime.now(dt.timezone.utc).date()
    dates = [(today - dt.timedelta(days=d)).isoformat() for d in range(0, min(days, 14))]

    by_id: dict[str, dict[str, Any]] = {}

    def fetch_day(d_str: str) -> list[dict[str, Any]]:
        url = f"https://huggingface.co/api/daily_papers?date={d_str}"
        data = http_get_json(url, timeout=15)
        return data if isinstance(data, list) else []

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_day, d): d for d in dates}
        for fut in concurrent.futures.as_completed(futs):
            d_str = futs[fut]
            try:
                items = fut.result()
                for item in items:
                    p = item.get("paper", {}) or {}
                    pid = normalize_arxiv_id(p.get("id"))
                    if not pid:
                        continue
                    upvotes = int(p.get("upvotes") or 0)
                    prev = by_id.get(pid)
                    if prev is None or upvotes > prev["upvotes"]:
                        by_id[pid] = {
                            "arxiv_id": pid,
                            "title": (p.get("title") or "").strip(),
                            "summary": (p.get("summary") or "").strip(),
                            "ai_summary": (p.get("ai_summary") or "").strip(),
                            "upvotes": upvotes,
                            "github_url": clean_github_url(p.get("githubRepo")),
                            "github_stars": int(p.get("githubStars") or 0),
                            "published_at": (p.get("publishedAt") or "")[:10],
                        }
            except Exception as e:
                errors.append(f"hf({d_str}): {e}")

    ranked = sorted(by_id.values(), key=lambda x: x["upvotes"], reverse=True)
    return ranked[:60], errors


# ---------------------------------------------------------------------------
# Primary Source 3: alphaXiv Public API v3
# ---------------------------------------------------------------------------

def fetch_alphaxiv(days: int = 14) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    interval = "7%20Days" if days <= 10 else "30%20Days"
    urls = [
        f"https://api.alphaxiv.org/papers/v3/feed?sort=Hot&pageNum=0&pageSize=40&interval={interval}",
        f"https://api.alphaxiv.org/papers/v3/feed?sort=Comments&pageNum=0&pageSize=20&interval={interval}",
    ]
    by_id: dict[str, dict[str, Any]] = {}

    for url in urls:
        try:
            data = http_get_json(url, timeout=15)
            papers = data.get("papers", []) if isinstance(data, dict) else []
            for p in papers:
                pid = normalize_arxiv_id(p.get("universal_paper_id") or p.get("canonical_id"))
                if not pid:
                    continue
                metrics = p.get("metrics") or {}
                visits = (metrics.get("visits_count") or {}).get("last_7_days") or 0
                votes = int(metrics.get("public_total_votes") or metrics.get("total_votes") or 0)
                entry = {
                    "arxiv_id": pid,
                    "title": (p.get("title") or "").strip(),
                    "abstract": (p.get("abstract") or "").strip(),
                    "votes": votes,
                    "views_7d": int(visits),
                    "github_url": clean_github_url(p.get("github_url")),
                    "github_stars": int(p.get("github_stars") or 0),
                    "topics": p.get("topics") or [],
                    "published_at": (p.get("publication_date") or p.get("first_publication_date") or "")[:10],
                }
                prev = by_id.get(pid)
                if prev is None or entry["votes"] > prev["votes"]:
                    by_id[pid] = entry
        except Exception as e:
            errors.append(f"alphaxiv: {e}")

    return list(by_id.values()), errors


# ---------------------------------------------------------------------------
# Primary Source 4: Hacker News (Algolia API)
# ---------------------------------------------------------------------------

def fetch_hn_arxiv(days: int = 14, min_points: int = 40) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    since_ts = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).timestamp())
    url = (
        "https://hn.algolia.com/api/v1/search_by_date?"
        f"query=arxiv.org&tags=story&numericFilters=points>{min_points},created_at_i>{since_ts}&hitsPerPage=30"
    )
    try:
        data = http_get_json(url, timeout=15)
        for hit in data.get("hits", []):
            story_url = hit.get("url") or ""
            pid = normalize_arxiv_id(story_url)
            if not pid or not arxiv_id_is_recent(pid, max_months=6):
                continue
            results.append({
                "arxiv_id": pid,
                "hn_title": (hit.get("title") or "").strip(),
                "points": int(hit.get("points") or 0),
                "comments": int(hit.get("num_comments") or 0),
                "hn_url": f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
            })
    except Exception as e:
        errors.append(f"hn: {e}")
    return results, errors


# ---------------------------------------------------------------------------
# Expert Layer: Curated RSS Feeds (Boost + Hidden Gems + Alignment Forum)
# ---------------------------------------------------------------------------

EXPERT_FEEDS = [
    {"key": "raschka", "label": "Sebastian Raschka (Ahead of AI)", "url": "https://magazine.sebastianraschka.com/feed", "boost_only": False},
    {"key": "import_ai", "label": "Jack Clark (Import AI)", "url": "https://importai.substack.com/feed", "boost_only": False},
    {"key": "interconnects", "label": "Nathan Lambert (Interconnects)", "url": "https://www.interconnects.ai/feed", "boost_only": True},
    {"key": "alignment_forum", "label": "Alignment Forum (Curated)", "url": "https://www.alignmentforum.org/feed.xml?view=curated-rss", "boost_only": False},
]


def parse_rss_date(raw: str | None) -> dt.datetime | None:
    if not raw:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(raw.strip())
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except Exception:
        return None


def fetch_expert_rss(rss_days: int = 30) -> tuple[dict[str, list[dict[str, str]]], list[dict[str, str]], list[str]]:
    """
    Returns:
      - mentions_by_arxiv: {arxiv_id: [{expert, boost_only, post_title, post_url, post_date}]}
      - alignment_posts: recent curated Alignment Forum standalone posts
      - errors
    """
    mentions_by_arxiv: dict[str, list[dict[str, str]]] = {}
    alignment_posts: list[dict[str, str]] = []
    errors: list[str] = []
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=rss_days)

    def fetch_one(feed: dict[str, Any]) -> tuple[dict[str, Any], str]:
        return feed, http_get(feed["url"], timeout=15)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(fetch_one, f) for f in EXPERT_FEEDS]
        for fut in concurrent.futures.as_completed(futs):
            try:
                feed, xml_text = fut.result()
                root = ET.fromstring(xml_text)
                for item in root.findall(".//item"):
                    pub_dt = parse_rss_date(item.findtext("pubDate"))
                    is_af = feed["key"] == "alignment_forum"
                    if pub_dt and not is_af and pub_dt < cutoff:
                        continue
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_str = pub_dt.date().isoformat() if pub_dt else ""
                    blob = " ".join(filter(None, [
                        title,
                        item.findtext("description") or "",
                        item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "",
                    ]))
                    found_ids = set(re.findall(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", blob))
                    if not (pub_dt and pub_dt < cutoff):
                        for pid in found_ids:
                            mentions_by_arxiv.setdefault(pid, []).append({
                                "expert": feed["label"],
                                "boost_only": feed["boost_only"],
                                "post_title": title[:120],
                                "post_url": link,
                                "post_date": pub_str,
                            })
                    if is_af and len(alignment_posts) < 3:
                        plain_desc = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")
                        plain_desc = re.sub(r"\s+", " ", plain_desc).strip()
                        alignment_posts.append({
                            "title": title,
                            "url": link,
                            "published_at": pub_str,
                            "excerpt": plain_desc[:500],
                            "linked_arxiv_ids": sorted(found_ids),
                        })
            except Exception as e:
                errors.append(f"rss: {e}")

    return mentions_by_arxiv, alignment_posts, errors


# ---------------------------------------------------------------------------
# Metadata & Reproducibility Enrichment
# ---------------------------------------------------------------------------

def fetch_arxiv_metadata(arxiv_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not arxiv_ids:
        return {}
    meta: dict[str, dict[str, Any]] = {}
    batch_size = 25
    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    for i in range(0, len(arxiv_ids), batch_size):
        chunk = arxiv_ids[i:i + batch_size]
        url = f"https://export.arxiv.org/api/query?id_list={','.join(chunk)}&max_results={len(chunk)}"
        try:
            xml_text = http_get(url, timeout=20)
            root = ET.fromstring(xml_text)
            for entry in root.findall("atom:entry", ns):
                eid = normalize_arxiv_id(entry.findtext("atom:id", default="", namespaces=ns))
                if not eid:
                    continue
                cats = [c.attrib.get("term", "") for c in entry.findall("atom:category", ns)]
                authors = [a.findtext("atom:name", default="", namespaces=ns) for a in entry.findall("atom:author", ns)]
                meta[eid] = {
                    "title": re.sub(r"\s+", " ", entry.findtext("atom:title", default="", namespaces=ns)).strip(),
                    "abstract": re.sub(r"\s+", " ", entry.findtext("atom:summary", default="", namespaces=ns)).strip(),
                    "published_at": (entry.findtext("atom:published", default="", namespaces=ns) or "")[:10],
                    "categories": cats,
                    "authors": authors[:6],
                }
        except Exception:
            pass
    return meta


def compute_topic_adjustment(c: dict[str, Any]) -> tuple[float, list[str]]:
    """Boost RSI / self-improving / agent-paradigm papers; downweight pure vision/multimodal."""
    text_parts = [
        c.get("title") or "",
        c.get("abstract") or "",
        c.get("ai_summary") or "",
        (c.get("source_details", {}).get("dair_ai", {}) or {}).get("blurb") or "",
        " ".join((c.get("source_details", {}).get("alphaxiv", {}) or {}).get("topics") or []),
    ]
    blob = " ".join(text_parts).lower()
    title_low = (c.get("title") or "").lower()
    cats = set(c.get("categories") or [])

    adj = 0.0
    tags: list[str] = []

    has_strong_rsi = any(k in blob for k in BOOST_STRONG_KEYWORDS) or bool(re.search(r"\brsi\b", title_low))
    has_medium_agent = any(k in blob for k in BOOST_MEDIUM_KEYWORDS)

    if has_strong_rsi:
        adj += 22.0
        tags.append("boost:rsi/self-improving")
    elif has_medium_agent:
        adj += 10.0
        tags.append("boost:agent-paradigm")

    is_vision_heavy = (
        any(k in blob for k in DOWNWEIGHT_VISION_KEYWORDS)
        or ("cs.CV" in cats and not (cats & {"cs.AI", "cs.LG", "cs.CL"}))
    )
    # Only penalize vision/multimodal if it is NOT a strong RSI / self-improving paper (e.g. keep BaseRSI)
    if is_vision_heavy and not has_strong_rsi:
        adj -= 18.0
        tags.append("downweight:vision/multimodal")

    return adj, tags


def inspect_readme_signals(readme: str) -> dict[str, Any]:
    low = readme.lower()
    green_flags = []
    if "colab.research.google.com" in low:
        green_flags.append("colab_notebook")
    if "pip install" in low or "uv tool" in low or "uv run" in low:
        green_flags.append("easy_install")
    if any(k in low for k in ["1b", "1.5b", "2b", "3b", "4b", "7b", "8b", "gpt-2", "gpt2"]):
        green_flags.append("small_model_supported")
    if any(k in low for k in ["training-free", "zero-shot", "api_key", "openai_api_key", "anthropic_api_key", "cpu"]):
        green_flags.append("api_or_lightweight")

    heavy_flags = []
    if any(k in low for k in ["8x h100", "8xh100", "8x a100", "8xa100", "64x", "megatron", "zero-3", "80 gb", "80gb"]):
        heavy_flags.append("heavy_gpu_mentioned")

    return {"green_flags": green_flags, "heavy_flags": heavy_flags}


def enrich_candidate(cand: dict[str, Any]) -> dict[str, Any]:
    pid = cand["arxiv_id"]
    # 1. HF paper detail for linked models/spaces/repo if missing
    try:
        hf_detail = http_get_json(f"https://huggingface.co/api/papers/{pid}", timeout=10)
        if isinstance(hf_detail, dict):
            if not cand.get("github_url"):
                cand["github_url"] = clean_github_url(hf_detail.get("githubRepo"))
            if not cand.get("github_stars") and hf_detail.get("githubStars"):
                cand["github_stars"] = int(hf_detail.get("githubStars") or 0)
            if not cand.get("ai_summary") and hf_detail.get("ai_summary"):
                cand["ai_summary"] = hf_detail.get("ai_summary", "").strip()
            cand["hf_upvotes_verified"] = int(hf_detail.get("upvotes") or cand.get("hf_upvotes") or 0)
    except Exception:
        pass

    # 2. GitHub Raw README (no GitHub API rate limit!)
    gh_url = cand.get("github_url")
    if gh_url:
        slug = gh_url.removeprefix("https://github.com/")
        for branch in ("HEAD", "main", "master"):
            try:
                readme = http_get(f"https://raw.githubusercontent.com/{slug}/{branch}/README.md", timeout=10)
                cand["readme_excerpt"] = readme[:4000]
                cand["repro_signals"] = inspect_readme_signals(readme)
                break
            except Exception:
                continue

    cand["urls"] = {
        "arxiv": f"https://arxiv.org/abs/{pid}",
        "alphaxiv_md": f"https://www.alphaxiv.org/abs/{pid}.md",
        "alphaxiv_overview": f"https://www.alphaxiv.org/overview/{pid}.md",
        "github": cand.get("github_url"),
    }
    return cand


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch and rank inspiring, reproducible AI papers.")
    parser.add_argument("--days", type=int, default=14, help="Lookback window in days (default: 14)")
    parser.add_argument("--rss-days", type=int, default=30, help="Lookback window for expert RSS feeds (default: 30)")
    parser.add_argument("--top", type=int, default=28, help="Number of top candidates to enrich (default: 28)")
    parser.add_argument("--no-seen-filter", action="store_true", help="Do not skip previously seen arXiv IDs")
    parser.add_argument("--mark-seen", type=str, default="", help="Comma-separated arXiv IDs to mark as seen and exit")
    parser.add_argument("--out", type=str, default="", help="Optional path to write JSON output")
    args = parser.parse_args()

    if args.mark_seen:
        ids = [x.strip() for x in args.mark_seen.split(",") if x.strip()]
        all_seen = save_seen(ids)
        print(json.dumps({"status": "ok", "marked": ids, "total_seen": len(all_seen)}))
        return

    seen_ids = set() if args.no_seen_filter else load_seen()
    errors: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        f_dair = ex.submit(fetch_dair_ai, 2)
        f_hf = ex.submit(fetch_hf_daily_papers, args.days)
        f_ax = ex.submit(fetch_alphaxiv, args.days)
        f_hn = ex.submit(fetch_hn_arxiv, args.days, 40)
        f_rss = ex.submit(fetch_expert_rss, args.rss_days)

        dair_items, e1 = f_dair.result()
        hf_items, e2 = f_hf.result()
        ax_items, e3 = f_ax.result()
        hn_items, e4 = f_hn.result()
        expert_mentions, af_posts, e5 = f_rss.result()
        errors.extend(e1 + e2 + e3 + e4 + e5)

    # Merge into unified candidate map keyed by arxiv_id
    pool: dict[str, dict[str, Any]] = {}

    def ensure(pid: str) -> dict[str, Any]:
        if pid not in pool:
            pool[pid] = {
                "arxiv_id": pid,
                "title": "",
                "abstract": "",
                "ai_summary": "",
                "published_at": "",
                "sources": [],
                "source_details": {},
                "expert_mentions": [],
                "github_url": None,
                "github_stars": 0,
            }
        return pool[pid]

    for it in dair_items:
        c = ensure(it["arxiv_id"])
        if "dair_ai" not in c["sources"]:
            c["sources"].append("dair_ai")
        c["source_details"]["dair_ai"] = {"week": it["week"], "blurb": it["blurb"]}
        if not c["title"] and it["short_title"]:
            c["title"] = it["short_title"]

    for it in hf_items:
        c = ensure(it["arxiv_id"])
        if "hf_daily" not in c["sources"]:
            c["sources"].append("hf_daily")
        c["source_details"]["hf_daily"] = {"upvotes": it["upvotes"]}
        c["hf_upvotes"] = it["upvotes"]
        if it["title"]:
            c["title"] = it["title"]
        if it["summary"] and not c["abstract"]:
            c["abstract"] = it["summary"]
        if it["ai_summary"]:
            c["ai_summary"] = it["ai_summary"]
        if it["published_at"] and not c["published_at"]:
            c["published_at"] = it["published_at"]
        if it["github_url"]:
            c["github_url"] = it["github_url"]
            c["github_stars"] = max(c["github_stars"], it["github_stars"])

    for it in ax_items:
        c = ensure(it["arxiv_id"])
        if "alphaxiv" not in c["sources"]:
            c["sources"].append("alphaxiv")
        c["source_details"]["alphaxiv"] = {"votes": it["votes"], "views_7d": it["views_7d"], "topics": it["topics"]}
        if it["title"] and (not c["title"] or len(it["title"]) > len(c["title"])):
            c["title"] = it["title"]
        if it["abstract"] and not c["abstract"]:
            c["abstract"] = it["abstract"]
        if it["published_at"] and not c["published_at"]:
            c["published_at"] = it["published_at"]
        if it["github_url"] and not c["github_url"]:
            c["github_url"] = it["github_url"]
            c["github_stars"] = max(c["github_stars"], it["github_stars"])

    for it in hn_items:
        c = ensure(it["arxiv_id"])
        if "hacker_news" not in c["sources"]:
            c["sources"].append("hacker_news")
        c["source_details"]["hacker_news"] = {"points": it["points"], "comments": it["comments"], "url": it["hn_url"]}
        if not c["title"]:
            c["title"] = it["hn_title"]

    # Attach expert RSS mentions (boost existing + add recent non-boost-only hidden gems)
    for pid, mentions in expert_mentions.items():
        has_primary_expert = any(not m["boost_only"] for m in mentions)
        if pid in pool or (has_primary_expert and arxiv_id_is_recent(pid, max_months=3)):
            c = ensure(pid)
            if "expert_rss" not in c["sources"]:
                c["sources"].append("expert_rss")
            c["expert_mentions"].extend(mentions)

    # Fetch arXiv metadata for papers missing abstract/categories (especially HN, DAIR-only, expert-only)
    need_meta = [
        pid for pid, c in pool.items()
        if not c["abstract"] or "hacker_news" in c["sources"] or "expert_rss" in c["sources"]
    ]
    arxiv_meta = fetch_arxiv_metadata(need_meta[:80])
    for pid, m in arxiv_meta.items():
        if pid not in pool:
            continue
        c = pool[pid]
        if m["title"]:
            c["title"] = m["title"]
        if m["abstract"] and not c["abstract"]:
            c["abstract"] = m["abstract"]
        if m["published_at"]:
            c["published_at"] = m["published_at"]
        c["categories"] = m["categories"]
        c["authors"] = m["authors"]

    # Filter out seen IDs and non-AI papers (e.g. pure physics/gr-qc on HN or alphaXiv)
    filtered: list[dict[str, Any]] = []
    for pid, c in pool.items():
        if pid in seen_ids:
            continue
        cats = set(c.get("categories") or [])
        if cats and not (cats & AI_ARXIV_CATEGORIES) and "dair_ai" not in c["sources"] and "hf_daily" not in c["sources"]:
            continue
        # Compute deterministic score
        n_src = len(c["sources"])
        score = 0.0
        if n_src >= 3:
            score += 70.0
        elif n_src == 2:
            score += 35.0

        if "dair_ai" in c["sources"]:
            score += 34.0
        if "hf_daily" in c["sources"]:
            score += min(25.0, 6.0 * math.log1p(c["source_details"]["hf_daily"]["upvotes"]))
        if "alphaxiv" in c["sources"]:
            axd = c["source_details"]["alphaxiv"]
            score += min(25.0, 4.5 * math.log1p(axd["votes"]) + 3.0 * math.log1p(axd["views_7d"] / 100.0))
        if "hacker_news" in c["sources"]:
            score += min(22.0, 4.5 * math.log1p(c["source_details"]["hacker_news"]["points"]))
        if "expert_rss" in c["sources"]:
            unique_experts = {m["expert"] for m in c["expert_mentions"]}
            score += min(45.0, 32.0 * len(unique_experts))
        if c["github_url"]:
            score += 14.0
            if c["github_stars"] >= 50:
                score += 8.0

        topic_adj, topic_tags = compute_topic_adjustment(c)
        score += topic_adj
        c["topic_adjustment"] = topic_adj
        c["topic_tags"] = topic_tags
        c["score"] = round(score, 1)
        filtered.append(c)

    filtered.sort(key=lambda x: (-x["score"], -len(x["sources"])))
    top_candidates = filtered[:args.top]
    top_ids = {c["arxiv_id"] for c in top_candidates}
    expert_hidden_gems = [
        c for c in filtered
        if "expert_rss" in c["sources"] and c["arxiv_id"] not in top_ids
    ][:6]

    # Enrich top candidates + expert hidden gems concurrently with HF details + GitHub Raw README
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        enriched = list(ex.map(enrich_candidate, top_candidates))
        enriched_gems = list(ex.map(enrich_candidate, expert_hidden_gems))

    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "params": {"days": args.days, "rss_days": args.rss_days, "top": args.top},
        "source_stats": {
            "dair_ai": len(dair_items),
            "hf_daily": len(hf_items),
            "alphaxiv": len(ax_items),
            "hacker_news": len(hn_items),
            "expert_rss_arxiv_mentions": len(expert_mentions),
            "alignment_forum_posts": len(af_posts),
            "unique_pool": len(pool),
            "after_filter": len(filtered),
            "enriched_top": len(enriched),
            "expert_hidden_gems": len(enriched_gems),
        },
        "errors": errors,
        "candidates": enriched,
        "expert_hidden_gems": enriched_gems,
        "alignment_forum_posts": af_posts,
    }

    out_str = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(out_str, encoding="utf-8")
        print(json.dumps({"status": "ok", "out": args.out, "stats": payload["source_stats"]}))
    else:
        print(out_str)


if __name__ == "__main__":
    main()

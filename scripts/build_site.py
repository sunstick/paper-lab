#!/usr/bin/env python3
"""
Static Site Generator for ~/workspace/paper-lab

Reads structured JSON issues from:
  - data/papers/*.json    (Paper Lab Scout experiment cards)
  - data/builders/*.json  (Follow Builders daily/weekly digests)
  - data/notes/*.json     (Hands-on Experiment Notes linking to notes/*.html)

And compiles a self-contained, file:// and GitHub Pages compatible:
  - docs/index.html
  - docs/notes/*.html     (copied from notes/*.html referenced by data/notes/*.json)

Zero external dependencies (Python 3 stdlib only).
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
NOTES_SRC_DIR = ROOT / "notes"
DOCS_NOTES_DIR = ROOT / "docs" / "notes"
OUT_HTML = ROOT / "docs" / "index.html"


def load_issues(subdir: str) -> list[dict[str, Any]]:
    folder = DATA_DIR / subdir
    if not folder.exists():
        return []
    issues: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json"), reverse=True):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                obj.setdefault("date", path.stem)
                issues.append(obj)
        except Exception as e:
            print(f"[warn] skipping {path}: {e}")
    issues.sort(key=lambda x: str(x.get("date", "")), reverse=True)
    return issues


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Paper Lab &amp; Builders Digest</title>
  <style>
    :root {
      --bg: #f8f7f4;
      --surface: #ffffff;
      --surface-soft: #f3f1ec;
      --context-bg: #fbf8f1;
      --context-border: #d97706;
      --border: #e6e3db;
      --text: #1c1917;
      --text-secondary: #57534e;
      --text-muted: #78716c;
      --accent: #2563eb;
      --accent-soft: #eff6ff;
      --accent-text: #1d4ed8;
      --rsi-bg: #fef3c7;
      --rsi-text: #92400e;
      --tier-a-bg: #dcfce7;
      --tier-a-text: #166534;
      --tier-b-bg: #ede9fe;
      --tier-b-text: #5b21b6;
      --shadow: 0 1px 3px rgba(28, 25, 23, 0.05), 0 1px 2px rgba(28, 25, 23, 0.03);
      --radius: 14px;
    }

    [data-theme="dark"] {
      --bg: #0f1115;
      --surface: #171a21;
      --surface-soft: #1f242f;
      --context-bg: #1e1b14;
      --context-border: #f59e0b;
      --border: #282e3b;
      --text: #f3f4f6;
      --text-secondary: #c7cdd8;
      --text-muted: #8b94a6;
      --accent: #60a5fa;
      --accent-soft: #172554;
      --accent-text: #93c5fd;
      --rsi-bg: #3b2a0c;
      --rsi-text: #fcd34d;
      --tier-a-bg: #0d3320;
      --tier-a-text: #86efac;
      --tier-b-bg: #2e1d54;
      --tier-b-text: #d8b4fe;
      --shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
    }

    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }

    /* Header */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      background: color-mix(in srgb, var(--surface) 92%, transparent);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
    }

    .topbar-inner {
      max-width: 1220px;
      margin: 0 auto;
      padding: 12px 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 14px;
      justify-content: space-between;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      font-size: 16px;
      letter-spacing: -0.02em;
    }

    .brand-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: linear-gradient(135deg, #2563eb, #d97706);
      display: inline-block;
    }

    .tabs {
      display: flex;
      gap: 6px;
      background: var(--surface-soft);
      padding: 4px;
      border-radius: 10px;
    }

    .tab-btn {
      border: 0;
      background: transparent;
      color: var(--text-secondary);
      padding: 7px 14px;
      border-radius: 8px;
      font-size: 13.5px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s ease;
    }

    .tab-btn.active {
      background: var(--surface);
      color: var(--text);
      box-shadow: var(--shadow);
    }

    .tab-count {
      font-size: 11px;
      padding: 1px 6px;
      border-radius: 999px;
      background: var(--surface-soft);
      color: var(--text-muted);
    }

    .tab-btn.active .tab-count {
      background: var(--accent-soft);
      color: var(--accent-text);
    }

    .top-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex: 1;
      max-width: 420px;
      justify-content: flex-end;
    }

    .search-input {
      width: 100%;
      padding: 7px 12px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      font-size: 13.5px;
      outline: none;
    }

    .search-input:focus {
      border-color: var(--accent);
    }

    .lang-switch {
      display: inline-flex;
      align-items: center;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 2px;
      flex-shrink: 0;
    }

    .lang-btn {
      border: 0;
      background: transparent;
      color: var(--text-secondary);
      font-size: 12px;
      font-weight: 700;
      padding: 5px 9px;
      border-radius: 7px;
      cursor: pointer;
      line-height: 1;
      transition: all 0.15s ease;
    }

    .lang-btn:hover { color: var(--text); }

    .lang-btn.active {
      background: var(--surface);
      color: var(--accent-text);
      box-shadow: var(--shadow);
    }

    .icon-btn {
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 9px;
      padding: 7px 10px;
      cursor: pointer;
      font-size: 14px;
      line-height: 1;
      flex-shrink: 0;
    }

    .icon-btn:hover { background: var(--surface-soft); }

    /* Layout */
    .layout {
      max-width: 1220px;
      margin: 0 auto;
      padding: 24px 20px 64px;
      display: grid;
      grid-template-columns: 230px minmax(0, 1fr);
      gap: 28px;
      align-items: start;
    }

    @media (max-width: 860px) {
      .layout { grid-template-columns: 1fr; }
      .sidebar { position: static !important; }
      .top-actions { max-width: 100%; width: 100%; }
    }

    /* Sidebar */
    .sidebar {
      position: sticky;
      top: 76px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    .side-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px;
      box-shadow: var(--shadow);
    }

    .side-title {
      font-size: 11.5px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--text-muted);
      font-weight: 700;
      margin: 0 0 10px;
    }

    .date-list {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .date-item {
      border: 0;
      background: transparent;
      color: var(--text-secondary);
      text-align: left;
      padding: 7px 10px;
      border-radius: 8px;
      font-size: 13px;
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .date-item:hover { background: var(--surface-soft); color: var(--text); }
    .date-item.active {
      background: var(--accent-soft);
      color: var(--accent-text);
      font-weight: 600;
    }

    .tag-cloud {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .tag-filter {
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text-secondary);
      padding: 4px 9px;
      border-radius: 999px;
      font-size: 12px;
      cursor: pointer;
      transition: all 0.12s ease;
    }

    .tag-filter:hover { border-color: var(--accent); color: var(--text); }
    .tag-filter.active {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }

    .meta-footer {
      font-size: 11.5px;
      color: var(--text-muted);
      padding: 0 4px;
    }

    /* Main Content */
    .section-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 10px;
      margin-bottom: 18px;
    }

    .section-title {
      margin: 0;
      font-size: 22px;
      letter-spacing: -0.02em;
    }

    .section-sub {
      color: var(--text-muted);
      font-size: 13.5px;
      margin: 0;
    }

    .cards {
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    /* Paper Experiment Card */
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 22px 24px;
      box-shadow: var(--shadow);
      transition: border-color 0.15s ease;
    }

    .card:hover { border-color: color-mix(in srgb, var(--accent) 40%, var(--border)); }

    .card-top {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      margin-bottom: 10px;
    }

    .badges {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }

    .badge {
      font-size: 11.5px;
      font-weight: 600;
      padding: 2px 9px;
      border-radius: 999px;
      background: var(--surface-soft);
      color: var(--text-secondary);
    }

    .badge.signal {
      background: var(--accent-soft);
      color: var(--accent-text);
    }

    .badge.rsi {
      background: var(--rsi-bg);
      color: var(--rsi-text);
    }

    .badge.tier-a {
      background: var(--tier-a-bg);
      color: var(--tier-a-text);
    }

    .badge.tier-b {
      background: var(--tier-b-bg);
      color: var(--tier-b-text);
    }

    .star-btn {
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text-secondary);
      border-radius: 9px;
      padding: 5px 11px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.15s ease;
    }

    .star-btn:hover { border-color: #d97706; color: #d97706; }
    .star-btn.starred {
      background: #fef3c7;
      border-color: #f59e0b;
      color: #92400e;
    }
    [data-theme="dark"] .star-btn.starred {
      background: #3b2a0c;
      border-color: #f59e0b;
      color: #fcd34d;
    }

    .paper-headline {
      margin: 0 0 4px;
      font-size: 18.5px;
      line-height: 1.38;
      letter-spacing: -0.015em;
    }

    .paper-title-en {
      font-size: 13.5px;
      color: var(--text-muted);
      margin: 0 0 14px;
      font-weight: 500;
    }

    .context-box {
      background: var(--context-bg);
      border-left: 3.5px solid var(--context-border);
      border-radius: 0 10px 10px 0;
      padding: 12px 15px;
      margin-bottom: 14px;
      font-size: 14.5px;
    }

    .block-label {
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
      margin-bottom: 4px;
      display: block;
    }

    .context-box .block-label { color: var(--context-border); }

    .insight-box {
      font-size: 14.5px;
      margin-bottom: 14px;
      color: var(--text);
    }

    .compute-box {
      background: var(--surface-soft);
      border-radius: 10px;
      padding: 10px 14px;
      font-size: 13.5px;
      color: var(--text-secondary);
      margin-bottom: 14px;
    }

    .exp-list {
      margin: 6px 0 0;
      padding-left: 20px;
      font-size: 14px;
      color: var(--text-secondary);
    }

    .exp-list li { margin-bottom: 5px; }

    .exp-details {
      margin-top: 10px;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px 12px;
      background: var(--bg);
    }

    .exp-details summary {
      cursor: pointer;
      font-size: 13px;
      font-weight: 600;
      color: var(--accent-text);
      user-select: none;
    }

    .exp-details[open] summary {
      margin-bottom: 10px;
    }

    .card-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 16px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      align-items: center;
    }

    .pill-link {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 12.5px;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      cursor: pointer;
      text-decoration: none;
    }

    .pill-link:hover {
      border-color: var(--accent);
      color: var(--accent);
      text-decoration: none;
    }

    .pill-link.primary {
      background: var(--accent-soft);
      border-color: transparent;
      color: var(--accent-text);
    }

    /* Follow Builders Layout */
    .builders-hero {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 18px;
    }

    .stat-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 12.5px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text-secondary);
    }
    .stat-pill.blue { background: var(--accent-soft); border-color: transparent; color: var(--accent-text); }
    .stat-pill.violet { background: var(--tier-b-bg); border-color: transparent; color: var(--tier-b-text); }
    .stat-pill.emerald { background: var(--tier-a-bg); border-color: transparent; color: var(--tier-a-text); }

    .podcast-card {
      position: relative;
      overflow: hidden;
      border-top: 4px solid transparent;
      background-image: linear-gradient(var(--surface), var(--surface)), linear-gradient(90deg, #6366f1, #ec4899, #f59e0b);
      background-origin: border-box;
      background-clip: padding-box, border-box;
    }

    .badge.podcast-show {
      background: #fce7f3;
      color: #9d174d;
    }
    [data-theme="dark"] .badge.podcast-show {
      background: #4c1130;
      color: #f9a8d4;
    }

    .badge.blog-show {
      background: var(--tier-a-bg);
      color: var(--tier-a-text);
    }

    .takeaway-banner {
      background: var(--context-bg);
      border-left: 3.5px solid var(--context-border);
      color: var(--text);
      border-radius: 0 10px 10px 0;
      padding: 13px 16px;
      font-size: 14.5px;
      margin: 12px 0 16px;
    }

    .takeaway-banner .block-label {
      color: var(--context-border);
    }

    .podcast-body p {
      margin: 0 0 12px;
      font-size: 14.5px;
      color: var(--text-secondary);
    }

    .podcast-shifts {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin: 12px 0 14px;
    }

    .shift-item {
      background: var(--surface-soft);
      border-left: 3px solid var(--shift-color, var(--accent));
      border-radius: 0 10px 10px 0;
      padding: 10px 14px;
      font-size: 14px;
      color: var(--text-secondary);
    }

    .shift-lead {
      font-weight: 700;
      color: var(--text);
    }

    .inline-quote {
      background: var(--rsi-bg);
      color: var(--rsi-text);
      padding: 1px 6px;
      border-radius: 5px;
      font-weight: 500;
    }

    .pill-link.youtube {
      background: #fee2e2;
      border-color: transparent;
      color: #b91c1c;
    }
    .pill-link.youtube:hover {
      background: #fecaca;
      color: #991b1b;
    }
    [data-theme="dark"] .pill-link.youtube {
      background: #451218;
      color: #fca5a5;
    }

    .blog-card {
      border-left: 4px solid #10b981;
    }

    .tweets-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 16px;
      margin-top: 14px;
    }

    .tweet-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-top: 3px solid var(--card-accent, var(--accent));
      border-radius: var(--radius);
      padding: 16px 18px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 14px;
      transition: transform 0.14s ease, border-color 0.14s ease;
    }

    .tweet-card:hover {
      transform: translateY(-1px);
      border-color: color-mix(in srgb, var(--card-accent, var(--accent)) 55%, var(--border));
      border-top-color: var(--card-accent, var(--accent));
    }

    .builder-head {
      display: flex;
      align-items: center;
      gap: 11px;
      margin-bottom: 10px;
    }

    .avatar {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 700;
      font-size: 13.5px;
      letter-spacing: 0.02em;
      flex-shrink: 0;
      background: var(--avatar-bg);
      color: var(--avatar-fg);
    }

    .tweet-author {
      font-weight: 700;
      font-size: 15px;
      line-height: 1.25;
    }

    .tweet-role {
      font-size: 12.5px;
      color: var(--text-muted);
      margin-top: 1px;
    }

    .tweet-text {
      font-size: 14px;
      color: var(--text-secondary);
      margin: 0;
      line-height: 1.62;
    }

    .tweet-footer {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding-top: 10px;
      border-top: 1px solid var(--border);
    }

    /* Semantic Tag Tints (light + dark) */
    .badge.tone-blue { background: #dbeafe; color: #1e40af; }
    .badge.tone-violet { background: #ede9fe; color: #5b21b6; }
    .badge.tone-emerald { background: #d1fae5; color: #065f46; }
    .badge.tone-amber { background: #fef3c7; color: #92400e; }
    .badge.tone-rose { background: #ffe4e6; color: #9f1239; }
    .badge.tone-teal { background: #ccfbf1; color: #115e59; }

    [data-theme="dark"] .badge.tone-blue { background: #172554; color: #93c5fd; }
    [data-theme="dark"] .badge.tone-violet { background: #2e1d54; color: #d8b4fe; }
    [data-theme="dark"] .badge.tone-emerald { background: #0d3320; color: #6ee7b7; }
    [data-theme="dark"] .badge.tone-amber { background: #3b2a0c; color: #fcd34d; }
    [data-theme="dark"] .badge.tone-rose { background: #4c1122; color: #fda4af; }
    [data-theme="dark"] .badge.tone-teal { background: #0d3331; color: #5eead4; }

    .sub-heading {
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--text-muted);
      margin: 26px 0 12px;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .empty-state {
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius);
      padding: 40px 24px;
      text-align: center;
      color: var(--text-muted);
    }

    .toast {
      position: fixed;
      bottom: 24px;
      right: 24px;
      background: var(--text);
      color: var(--bg);
      padding: 10px 16px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 600;
      opacity: 0;
      transform: translateY(10px);
      pointer-events: none;
      transition: all 0.2s ease;
      z-index: 50;
    }

    .toast.show { opacity: 1; transform: translateY(0); }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <span class="brand-dot"></span>
        <span>AI Paper Lab &amp; Builders</span>
      </div>

      <nav class="tabs" role="tablist">
        <button class="tab-btn active" data-tab="papers">
          🧪 <span id="tab-label-papers">Paper Lab</span> <span class="tab-count" id="count-papers">0</span>
        </button>
        <button class="tab-btn" data-tab="notes">
          📓 <span id="tab-label-notes">Experiment Notes</span> <span class="tab-count" id="count-notes">0</span>
        </button>
        <button class="tab-btn" data-tab="builders">
          📡 <span id="tab-label-builders">Follow Builders</span> <span class="tab-count" id="count-builders">0</span>
        </button>
        <button class="tab-btn" data-tab="saved">
          ★ <span id="tab-label-saved">想复现</span> <span class="tab-count" id="count-saved">0</span>
        </button>
      </nav>

      <div class="top-actions">
        <input type="search" id="search-input" class="search-input" placeholder="搜索论文、概念、Builder..." />
        <div class="lang-switch" id="lang-switch" role="group" aria-label="Language">
          <button class="lang-btn" data-lang="zh" title="切换到中文">中</button>
          <button class="lang-btn" data-lang="en" title="Switch to English">EN</button>
        </div>
        <button class="icon-btn" id="theme-toggle" title="切换深色/浅色主题">🌓</button>
      </div>
    </div>
  </header>

  <div class="layout">
    <aside class="sidebar">
      <div class="side-box">
        <h3 class="side-title" id="side-title-archive">历史归档</h3>
        <div class="date-list" id="date-list"></div>
      </div>

      <div class="side-box" id="tag-box">
        <h3 class="side-title" id="side-title-tags">主题筛选</h3>
        <div class="tag-cloud" id="tag-cloud"></div>
      </div>

      <div class="meta-footer">
        <div><span id="meta-built-label">构建时间：</span><span id="built-at"></span></div>
        <div style="margin-top:4px;" id="meta-compat-note">本地运行 &amp; 兼容 GitHub Pages</div>
      </div>
    </aside>

    <main id="main-view"></main>
  </div>

  <div class="toast" id="toast">已复制到剪贴板</div>

  <script id="site-data" type="application/json">__SITE_DATA_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById("site-data").textContent);

    // Local storage keys
    const STORAGE_STARS = "paper_lab_starred_v1";
    const STORAGE_THEME = "paper_lab_theme_v1";
    const STORAGE_LANG = "paper_lab_lang_v1";

    // UI dictionary
    const I18N = {
      zh: {
        htmlLang: "zh-CN",
        docTitle: "AI Paper Lab & Builders 精选归档",
        tabPapers: "Paper Lab",
        tabNotes: "Experiment Notes",
        tabBuilders: "Follow Builders",
        tabSaved: "想复现",
        notesHeader: "Experiment Notes",
        notesSub: (n) => `共 ${n} 篇动手复现记录 · 记录真实跑通结果、踩坑与架构拆解`,
        allNotes: "全部笔记",
        openNoteBtn: "📓 打开 Experiment Note",
        noteCodeBtn: "💻 GitHub 源码",
        paperNoteLinkBtn: "📓 Experiment Notes",
        highlightsLabel: "🔬 核心实测亮点",
        emptyNotes: "暂无匹配的 Experiment Notes，试试清空搜索或切换标签。",
        searchPlaceholder: "搜索论文、概念、Builder...",
        themeToggleTitle: "切换深色/浅色主题",
        sideArchive: "历史归档",
        sideTags: "主题筛选",
        builtLabel: "构建时间：",
        compatNote: "本地运行 & 兼容 GitHub Pages",
        allIssues: "全部期数",
        allTags: "全部",
        noArchive: "暂无归档",
        savedQueue: "收藏实验队列",
        noRepo: "无官方仓库（可从零极简复现）",
        computeLabel: "🖥️ 运行环境 / 复现成本：",
        expLabel: "🧪 1 小时最小实验",
        expandExp: "🧪 展开运行环境与 1 小时最小实验",
        starredBtn: "★ 已加入复现清单",
        starBtn: "☆ 想复现",
        contextLabel: "🗺️ 前情提要（它在干嘛？之前卡在哪？）",
        insightLabel: "💡 这篇论文的脑洞（颠覆了什么？）",
        copyPromptBtn: "⚡ 复制「让 Agent 复现」指令",
        savedHeader: "★ 想复现的论文队列",
        papersHeaderAll: "Paper Lab 实验卡",
        papersSub: (n) => `共 ${n} 张实验卡 · 优先展示 RSI / 自我进化 / Agent 范式突破`,
        toggleExpand: "📖 切换为完整展开",
        toggleCompact: "⚡ 扫读模式（折叠实验步骤）",
        exportMarkdown: "📋 复制复现清单 Markdown",
        emptyPapers: "没有匹配的论文卡片，试试清空搜索或切换筛选条件。",
        emptyBuildersArchive: "还没有 Follow Builders 归档数据。",
        emptyBuildersFilter: "当前搜索或筛选条件没有匹配的内容。",
        buildersStatTweets: (n) => `𝕏 ${n} 位 Builders`,
        buildersStatPodcasts: (n) => `🎙️ ${n} 期播客深读`,
        buildersStatBlogs: (n) => `📝 ${n} 篇官方博客`,
        buildersFilterPrefix: "筛选：",
        subPodcasts: "🎙️ 精选播客深读",
        podcastBadge: "播客精炼",
        takeawayLabel: "🎯 核心结论",
        watchYoutube: "▶ 去 YouTube 观看",
        subBlogs: "📝 官方博客",
        blogFallback: "官方博客",
        readArticle: "↗ 阅读原文",
        subTweets: "𝕏 AI Builders 动态",
        postLink: (idx, total) => `↗ 原帖${total > 1 ? ` ${idx + 1}` : ""}`,
        toastRemovedStar: "已移出复现清单",
        toastAddedStar: "已加入「想复现」清单 ★",
        toastCopiedPrompt: "已复制复现指令，可直接粘贴给 Agent！",
        toastCopyPromptFail: "复制失败，请手动复制链接",
        toastCopiedMd: "已复制复现清单 Markdown！",
        toastCopyFail: "复制失败",
        toastLangSwitched: "已切换为中文",
      },
      en: {
        htmlLang: "en",
        docTitle: "AI Paper Lab & Builders Digest",
        tabPapers: "Paper Lab",
        tabNotes: "Experiment Notes",
        tabBuilders: "Follow Builders",
        tabSaved: "Repro Queue",
        notesHeader: "Experiment Notes",
        notesSub: (n) => `${n} hands-on reproduction note${n === 1 ? "" : "s"} · Real local runs, pitfalls & architecture teardowns`,
        allNotes: "All Notes",
        openNoteBtn: "📓 Open Experiment Note",
        noteCodeBtn: "💻 GitHub Source",
        paperNoteLinkBtn: "📓 Experiment Notes",
        highlightsLabel: "🔬 Key Observed Highlights",
        emptyNotes: "No matching Experiment Notes. Try clearing your search or topic filter.",
        searchPlaceholder: "Search papers, concepts, builders...",
        themeToggleTitle: "Toggle light / dark theme",
        sideArchive: "Archive",
        sideTags: "Filter by Topic",
        builtLabel: "Built: ",
        compatNote: "Offline-ready & GitHub Pages compatible",
        allIssues: "All Issues",
        allTags: "All",
        noArchive: "No archives yet",
        savedQueue: "Saved Repro Queue",
        noRepo: "No official repo (clean-room mini repro)",
        computeLabel: "🖥️ Compute & Setup: ",
        expLabel: "🧪 1-Hour Mini-Experiment",
        expandExp: "🧪 Expand compute & 1-hour mini-experiment",
        starredBtn: "★ In Repro Queue",
        starBtn: "☆ Save to Repro",
        contextLabel: "🗺️ Context (What problem & what was stuck?)",
        insightLabel: "💡 Core Insight (What's new?)",
        copyPromptBtn: "⚡ Copy Agent Repro Prompt",
        savedHeader: "★ Saved Reproduction Queue",
        papersHeaderAll: "Paper Lab Experiment Cards",
        papersSub: (n) => `${n} experiment card${n === 1 ? "" : "s"} · Prioritizing RSI, self-improvement & agent paradigm shifts`,
        toggleExpand: "📖 Expand All Details",
        toggleCompact: "⚡ Compact Scan Mode",
        exportMarkdown: "📋 Copy Queue as Markdown",
        emptyPapers: "No matching experiment cards. Try clearing your search or topic filter.",
        emptyBuildersArchive: "No Follow Builders archives yet.",
        emptyBuildersFilter: "No matching items for the current search or filter.",
        buildersStatTweets: (n) => `𝕏 ${n} Builder${n === 1 ? "" : "s"}`,
        buildersStatPodcasts: (n) => `🎙️ ${n} Podcast Deep-Dive${n === 1 ? "" : "s"}`,
        buildersStatBlogs: (n) => `📝 ${n} Official Blog${n === 1 ? "" : "s"}`,
        buildersFilterPrefix: "Topic: ",
        subPodcasts: "🎙️ Featured Podcast Remix",
        podcastBadge: "Podcast Remix",
        takeawayLabel: "🎯 The Takeaway",
        watchYoutube: "▶ Watch on YouTube",
        subBlogs: "📝 Official Blogs",
        blogFallback: "Official Blog",
        readArticle: "↗ Read Article",
        subTweets: "𝕏 AI Builders Updates",
        postLink: (idx, total) => `↗ Post${total > 1 ? ` ${idx + 1}` : ""}`,
        toastRemovedStar: "Removed from Repro Queue",
        toastAddedStar: "Added to Repro Queue ★",
        toastCopiedPrompt: "Copied reproduction prompt — paste directly into your Agent!",
        toastCopyPromptFail: "Copy failed — please copy the link manually",
        toastCopiedMd: "Copied Repro Queue as Markdown!",
        toastCopyFail: "Copy failed",
        toastLangSwitched: "Switched to English",
      },
    };

    function detectInitialLang() {
      try {
        const params = new URLSearchParams(window.location.search);
        const qLang = (params.get("lang") || "").toLowerCase();
        if (qLang === "en" || qLang === "zh") return qLang;
      } catch {}
      const saved = localStorage.getItem(STORAGE_LANG);
      if (saved === "en" || saved === "zh") return saved;
      return "zh";
    }

    // Theme init
    const savedTheme = localStorage.getItem(STORAGE_THEME);
    if (savedTheme) {
      document.documentElement.setAttribute("data-theme", savedTheme);
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      document.documentElement.setAttribute("data-theme", "dark");
    }

    // Starred papers init (seed defaults on first visit)
    function loadStars() {
      const raw = localStorage.getItem(STORAGE_STARS);
      if (raw) {
        try { return new Set(JSON.parse(raw)); } catch {}
      }
      const seeded = new Set();
      for (const issue of DATA.papers || []) {
        for (const p of issue.papers || []) {
          if (p.starred_default) seeded.add(p.id);
        }
      }
      localStorage.setItem(STORAGE_STARS, JSON.stringify([...seeded]));
      return seeded;
    }

    function detectInitialTab() {
      try {
        const params = new URLSearchParams(window.location.search);
        const qTab = (params.get("tab") || "").toLowerCase();
        if (["papers", "notes", "builders", "saved"].includes(qTab)) return qTab;
      } catch {}
      return "papers";
    }

    const state = {
      lang: detectInitialLang(),
      tab: detectInitialTab(),
      selectedDate: "ALL",
      selectedTag: "ALL",
      query: "",
      compact: false,
      stars: loadStars(),
    };

    function ui() {
      return I18N[state.lang] || I18N.zh;
    }

    // Backwards-compatible localization helpers
    function loc(val, lang = state.lang) {
      if (val == null) return "";
      if (typeof val === "string" || typeof val === "number") return String(val);
      if (typeof val === "object" && !Array.isArray(val)) {
        return String(val[lang] ?? val.zh ?? val.en ?? "");
      }
      return "";
    }

    function locList(val, lang = state.lang) {
      if (!val) return [];
      if (Array.isArray(val)) return val.map((x) => loc(x, lang));
      if (typeof val === "object") {
        const arr = val[lang] || val.zh || val.en || [];
        return Array.isArray(arr) ? arr.map((x) => loc(x, lang)) : [];
      }
      return [];
    }

    function normTags(tags) {
      if (!tags) return [];
      if (Array.isArray(tags)) {
        return tags.map((t) => {
          if (typeof t === "string") return { key: t, zh: t, en: t };
          const zh = String(t.zh ?? t.en ?? "");
          const en = String(t.en ?? t.zh ?? "");
          return { key: en || zh, zh, en };
        });
      }
      if (typeof tags === "object") {
        const zhs = Array.isArray(tags.zh) ? tags.zh : [];
        const ens = Array.isArray(tags.en) ? tags.en : [];
        const len = Math.max(zhs.length, ens.length);
        const out = [];
        for (let i = 0; i < len; i++) {
          const zh = String(zhs[i] ?? ens[i] ?? "");
          const en = String(ens[i] ?? zhs[i] ?? "");
          out.push({ key: en || zh, zh, en });
        }
        return out;
      }
      return [];
    }

    function allSearchText(val) {
      if (val == null) return "";
      if (typeof val === "string" || typeof val === "number") return String(val);
      if (Array.isArray(val)) return val.map(allSearchText).join(" ");
      if (typeof val === "object") return Object.values(val).map(allSearchText).join(" ");
      return "";
    }

    function saveStars() {
      localStorage.setItem(STORAGE_STARS, JSON.stringify([...state.stars]));
    }

    function showToast(msg) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2000);
    }

    function escapeHtml(s) {
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function allPapersFlat() {
      const out = [];
      for (const issue of DATA.papers || []) {
        for (const p of issue.papers || []) {
          out.push({ ...p, issue_date: issue.date });
        }
      }
      return out;
    }

    function updateStaticChrome() {
      const t = ui();
      document.documentElement.lang = t.htmlLang;
      document.title = t.docTitle;
      document.getElementById("tab-label-papers").textContent = t.tabPapers;
      document.getElementById("tab-label-notes").textContent = t.tabNotes;
      document.getElementById("tab-label-builders").textContent = t.tabBuilders;
      document.getElementById("tab-label-saved").textContent = t.tabSaved;
      document.querySelectorAll(".tab-btn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.tab === state.tab);
      });
      document.getElementById("search-input").placeholder = t.searchPlaceholder;
      document.getElementById("theme-toggle").title = t.themeToggleTitle;
      document.getElementById("side-title-archive").textContent = t.sideArchive;
      document.getElementById("side-title-tags").textContent = t.sideTags;
      document.getElementById("meta-built-label").textContent = t.builtLabel;
      document.getElementById("meta-compat-note").textContent = t.compatNote;
      document.querySelectorAll(".lang-btn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.lang === state.lang);
      });
    }

    function updateCounts() {
      const totalPapers = allPapersFlat().length;
      const totalNotes = (DATA.notes || []).length;
      const totalBuilderIssues = (DATA.builders || []).length;
      document.getElementById("count-papers").textContent = totalPapers;
      document.getElementById("count-notes").textContent = totalNotes;
      document.getElementById("count-builders").textContent = totalBuilderIssues;
      document.getElementById("count-saved").textContent = state.stars.size;
      document.getElementById("built-at").textContent = DATA.built_at.slice(0, 16).replace("T", " ");
    }

    function renderSidebar() {
      const t = ui();
      const dateList = document.getElementById("date-list");
      const tagBox = document.getElementById("tag-box");
      const tagCloud = document.getElementById("tag-cloud");

      if (state.tab === "papers") {
        const issues = DATA.papers || [];
        let html = `<button class="date-item ${state.selectedDate === "ALL" ? "active" : ""}" data-date="ALL"><span>${escapeHtml(t.allIssues)}</span><span>${allPapersFlat().length}</span></button>`;
        for (const iss of issues) {
          html += `<button class="date-item ${state.selectedDate === iss.date ? "active" : ""}" data-date="${escapeHtml(iss.date)}"><span>${escapeHtml(iss.date)}</span><span>${(iss.papers || []).length}</span></button>`;
        }
        dateList.innerHTML = html;

        const tagMap = new Map();
        for (const p of allPapersFlat()) {
          for (const tg of normTags(p.tags)) {
            const cur = tagMap.get(tg.key) || { label: tg[state.lang] || tg.key, count: 0 };
            cur.count += 1;
            tagMap.set(tg.key, cur);
          }
        }
        tagBox.style.display = "block";
        let th = `<button class="tag-filter ${state.selectedTag === "ALL" ? "active" : ""}" data-tag="ALL">${escapeHtml(t.allTags)}</button>`;
        for (const [key, info] of [...tagMap.entries()].sort((a, b) => b[1].count - a[1].count)) {
          th += `<button class="tag-filter ${state.selectedTag === key ? "active" : ""}" data-tag="${escapeHtml(key)}">${escapeHtml(info.label)} (${info.count})</button>`;
        }
        tagCloud.innerHTML = th;
      } else if (state.tab === "notes") {
        const notes = DATA.notes || [];
        const byDate = new Map();
        for (const n of notes) {
          byDate.set(n.date, (byDate.get(n.date) || 0) + 1);
        }
        let html = `<button class="date-item ${state.selectedDate === "ALL" ? "active" : ""}" data-date="ALL"><span>${escapeHtml(t.allNotes)}</span><span>${notes.length}</span></button>`;
        for (const [d, cnt] of byDate.entries()) {
          html += `<button class="date-item ${state.selectedDate === d ? "active" : ""}" data-date="${escapeHtml(d)}"><span>${escapeHtml(d)}</span><span>${cnt}</span></button>`;
        }
        dateList.innerHTML = html;

        const tagMap = new Map();
        for (const n of notes) {
          for (const tg of normTags(n.tags)) {
            const cur = tagMap.get(tg.key) || { label: tg[state.lang] || tg.key, count: 0 };
            cur.count += 1;
            tagMap.set(tg.key, cur);
          }
        }
        if (tagMap.size) {
          tagBox.style.display = "block";
          let th = `<button class="tag-filter ${state.selectedTag === "ALL" ? "active" : ""}" data-tag="ALL">${escapeHtml(t.allTags)}</button>`;
          for (const [key, info] of [...tagMap.entries()].sort((a, b) => b[1].count - a[1].count)) {
            th += `<button class="tag-filter ${state.selectedTag === key ? "active" : ""}" data-tag="${escapeHtml(key)}">${escapeHtml(info.label)} (${info.count})</button>`;
          }
          tagCloud.innerHTML = th;
        } else {
          tagBox.style.display = "none";
        }
      } else if (state.tab === "builders") {
        const issues = DATA.builders || [];
        if (state.selectedDate === "ALL" && issues.length) {
          state.selectedDate = issues[0].date;
        }
        let html = "";
        for (const iss of issues) {
          const n = (iss.tweets || []).length + (iss.podcasts || []).length + (iss.blogs || []).length;
          html += `<button class="date-item ${state.selectedDate === iss.date ? "active" : ""}" data-date="${escapeHtml(iss.date)}"><span>${escapeHtml(iss.date)}</span><span>${n}</span></button>`;
        }
        dateList.innerHTML = html || `<div style="font-size:13px;color:var(--text-muted)">${escapeHtml(t.noArchive)}</div>`;

        const activeIssue = issues.find((x) => x.date === state.selectedDate) || issues[0];
        const tagMap = new Map();
        for (const tw of (activeIssue && activeIssue.tweets) || []) {
          for (const tg of normTags(tw.tags)) {
            const cur = tagMap.get(tg.key) || { label: tg[state.lang] || tg.key, count: 0 };
            cur.count += 1;
            tagMap.set(tg.key, cur);
          }
        }
        if (tagMap.size) {
          tagBox.style.display = "block";
          let th = `<button class="tag-filter ${state.selectedTag === "ALL" ? "active" : ""}" data-tag="ALL">${escapeHtml(t.allTags)}</button>`;
          for (const [key, info] of [...tagMap.entries()].sort((a, b) => b[1].count - a[1].count)) {
            th += `<button class="tag-filter ${state.selectedTag === key ? "active" : ""}" data-tag="${escapeHtml(key)}">${escapeHtml(info.label)} (${info.count})</button>`;
          }
          tagCloud.innerHTML = th;
        } else {
          tagBox.style.display = "none";
        }
      } else {
        dateList.innerHTML = `<button class="date-item active" data-date="ALL"><span>${escapeHtml(t.savedQueue)}</span><span>${state.stars.size}</span></button>`;
        tagBox.style.display = "none";
      }

      dateList.querySelectorAll(".date-item").forEach((btn) => {
        btn.onclick = () => {
          state.selectedDate = btn.dataset.date;
          render();
        };
      });
      tagCloud.querySelectorAll(".tag-filter").forEach((btn) => {
        btn.onclick = () => {
          state.selectedTag = btn.dataset.tag;
          render();
        };
      });
    }

    function renderPaperCard(p) {
      const t = ui();
      const isStarred = state.stars.has(p.id);
      const tierText = loc(p.tier) || "Experiment";
      const tierCls = tierText.includes("Tier A") ? "tier-a" : "tier-b";
      const tags = normTags(p.tags);
      const signals = locList(p.signals);
      const badges = [
        `<span class="badge ${tierCls}">${escapeHtml(tierText)}</span>`,
        ...tags.map((tg) => `<span class="badge ${tg.key.includes("RSI") ? "rsi" : ""}">${escapeHtml(tg[state.lang] || tg.key)}</span>`),
        ...signals.map((s) => `<span class="badge signal">${escapeHtml(s)}</span>`),
      ].join("");

      const stepsHtml = locList(p.experiment_steps)
        .map((st) => `<li>${escapeHtml(st)}</li>`)
        .join("");

      const ghBtn = p.github_url
        ? `<a class="pill-link" href="${escapeHtml(p.github_url)}" target="_blank" rel="noopener">💻 GitHub${p.github_stars ? ` (${p.github_stars}★)` : ""}</a>`
        : `<span class="pill-link" style="opacity:0.6;cursor:default;">${escapeHtml(t.noRepo)}</span>`;

      const reproBody = `
          <div class="compute-box">
            <strong>${escapeHtml(t.computeLabel)}</strong>${escapeHtml(loc(p.compute_summary))}
          </div>

          <div>
            <span class="block-label">${escapeHtml(t.expLabel)}</span>
            <ol class="exp-list">${stepsHtml}</ol>
          </div>
      `;

      const reproSection = state.compact
        ? `<details class="exp-details"><summary>${escapeHtml(t.expandExp)}</summary>${reproBody}</details>`
        : reproBody;

      const affiliation = loc(p.affiliation);

      const linkedNote = (DATA.notes || []).find((n) => n.paper_id === p.id && n.html_file);
      const noteBtn = linkedNote
        ? `<a class="pill-link primary" href="notes/${escapeHtml(linkedNote.html_file)}">${escapeHtml(t.paperNoteLinkBtn)}</a>`
        : "";

      return `
        <article class="card">
          <div class="card-top">
            <div class="badges">${badges}</div>
            <button class="star-btn ${isStarred ? "starred" : ""}" data-star="${escapeHtml(p.id)}">
              ${escapeHtml(isStarred ? t.starredBtn : t.starBtn)}
            </button>
          </div>
          <h2 class="paper-headline">${escapeHtml(loc(p.headline))}</h2>
          <p class="paper-title-en">${escapeHtml(p.title)}${affiliation ? ` · ${escapeHtml(affiliation)}` : ""} (${escapeHtml(p.published || p.issue_date)})</p>

          <div class="context-box">
            <span class="block-label">${escapeHtml(t.contextLabel)}</span>
            <div>${escapeHtml(loc(p.context))}</div>
          </div>

          <div class="insight-box">
            <span class="block-label">${escapeHtml(t.insightLabel)}</span>
            <div>${escapeHtml(loc(p.insight))}</div>
          </div>

          ${reproSection}

          <div class="card-actions">
            ${noteBtn}
            <a class="pill-link primary" href="${escapeHtml(p.arxiv_url)}" target="_blank" rel="noopener">📄 arXiv:${escapeHtml(p.id)}</a>
            ${ghBtn}
            <button class="pill-link" data-copy-prompt="${escapeHtml(p.id)}">${escapeHtml(t.copyPromptBtn)}</button>
          </div>
        </article>
      `;
    }

    function renderPapersView(onlyStarred = false) {
      const t = ui();
      const q = state.query.trim().toLowerCase();
      let papers = allPapersFlat();
      if (onlyStarred) {
        papers = papers.filter((p) => state.stars.has(p.id));
      } else {
        if (state.selectedDate !== "ALL") {
          papers = papers.filter((p) => p.issue_date === state.selectedDate);
        }
        if (state.selectedTag !== "ALL") {
          papers = papers.filter((p) => normTags(p.tags).some((tg) => tg.key === state.selectedTag));
        }
      }
      if (q) {
        papers = papers.filter((p) =>
          allSearchText([p.id, p.headline, p.title, p.affiliation, p.context, p.insight, p.compute_summary, p.tags, p.signals])
            .toLowerCase()
            .includes(q)
        );
      }

      const headerTitle = onlyStarred
        ? t.savedHeader
        : state.selectedDate === "ALL"
        ? t.papersHeaderAll
        : `Paper Lab — ${state.selectedDate}`;

      const headerActions = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <button class="pill-link" id="toggle-compact">${escapeHtml(state.compact ? t.toggleExpand : t.toggleCompact)}</button>
          ${onlyStarred && papers.length ? `<button class="pill-link primary" id="export-stars">${escapeHtml(t.exportMarkdown)}</button>` : ""}
        </div>
      `;

      const body = papers.length
        ? `<div class="cards">${papers.map(renderPaperCard).join("")}</div>`
        : `<div class="empty-state">${escapeHtml(t.emptyPapers)}</div>`;

      return `
        <div class="section-header">
          <div>
            <h1 class="section-title">${escapeHtml(headerTitle)}</h1>
            <p class="section-sub">${escapeHtml(t.papersSub(papers.length))}</p>
          </div>
          ${headerActions}
        </div>
        ${body}
      `;
    }

    const BUILDER_PALETTES = [
      { accent: "#3b82f6", bg: "#dbeafe", fg: "#1d4ed8", darkBg: "#172554", darkFg: "#93c5fd", tone: "tone-blue" },
      { accent: "#8b5cf6", bg: "#ede9fe", fg: "#6d28d9", darkBg: "#2e1d54", darkFg: "#d8b4fe", tone: "tone-violet" },
      { accent: "#10b981", bg: "#d1fae5", fg: "#047857", darkBg: "#0d3320", darkFg: "#6ee7b7", tone: "tone-emerald" },
      { accent: "#f59e0b", bg: "#fef3c7", fg: "#b45309", darkBg: "#3b2a0c", darkFg: "#fcd34d", tone: "tone-amber" },
      { accent: "#f43f5e", bg: "#ffe4e6", fg: "#be123c", darkBg: "#4c1122", darkFg: "#fda4af", tone: "tone-rose" },
      { accent: "#14b8a6", bg: "#ccfbf1", fg: "#0f766e", darkBg: "#0d3331", darkFg: "#5eead4", tone: "tone-teal" },
    ];

    function hashStr(s) {
      let h = 0;
      for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
      return h;
    }

    function tagToneClass(tagKey) {
      const low = String(tagKey || "").toLowerCase();
      if (low.includes("agent") || low.includes("system") || low.includes("engineering")) return "tone-blue";
      if (low.includes("product") || low.includes("tool") || low.includes("coding")) return "tone-violet";
      if (low.includes("enterprise") || low.includes("workflow") || low.includes("token")) return "tone-emerald";
      if (low.includes("builder") || low.includes("consumer")) return "tone-amber";
      if (low.includes("video") || low.includes("industry")) return "tone-rose";
      return BUILDER_PALETTES[hashStr(low) % BUILDER_PALETTES.length].tone;
    }

    function initials(name) {
      const parts = String(name || "?").trim().split(/\s+/);
      if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
      return String(name || "?").slice(0, 2).toUpperCase();
    }

    function formatPodcastParagraphs(paragraphs) {
      const shiftColors = ["#6366f1", "#ec4899", "#f59e0b", "#10b981", "#3b82f6"];
      const intro = [];
      const shifts = [];
      let shiftIdx = 0;
      for (const raw of paragraphs || []) {
        const escaped = escapeHtml(raw)
          .replace(/&quot;([^&]{12,180})&quot;/g, '<span class="inline-quote">“$1”</span>')
          .replace(/：「([^」]{12,120})」/g, '：<span class="inline-quote">「$1」</span>');
        const mEn = escaped.match(/^((?:First|Second|Third|Fourth|Finally),\s*[^.]{6,95}\.)\s*(.*)$/);
        const mZh = escaped.match(/^((?:第一|第二|第三|第四|首先|其次|最后)[，,：:]\s*[^。！]{4,55}[。！])\s*(.*)$/);
        const m = mEn || mZh;
        if (m) {
          const color = shiftColors[shiftIdx % shiftColors.length];
          shiftIdx++;
          shifts.push(`<div class="shift-item" style="--shift-color:${color}"><span class="shift-lead">${m[1]}</span> ${m[2]}</div>`);
        } else {
          intro.push(`<p>${escaped}</p>`);
        }
      }
      return intro.join("") + (shifts.length ? `<div class="podcast-shifts">${shifts.join("")}</div>` : "");
    }

    function renderBuildersView() {
      const t = ui();
      const issues = DATA.builders || [];
      if (!issues.length) {
        return `<div class="empty-state">${escapeHtml(t.emptyBuildersArchive)}</div>`;
      }
      const issue = issues.find((x) => x.date === state.selectedDate) || issues[0];
      const q = state.query.trim().toLowerCase();
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";

      const podcasts = (issue.podcasts || []).filter((p) =>
        state.selectedTag === "ALL" && (!q || allSearchText([p.show, p.title, p.takeaway, p.paragraphs]).toLowerCase().includes(q))
      );
      const blogs = (issue.blogs || []).filter((b) =>
        state.selectedTag === "ALL" && (!q || allSearchText([b.blog, b.title, b.summary]).toLowerCase().includes(q))
      );
      const tweets = (issue.tweets || []).filter((tw) =>
        (state.selectedTag === "ALL" || normTags(tw.tags).some((tg) => tg.key === state.selectedTag)) &&
        (!q || allSearchText([tw.author, tw.role, tw.summary, tw.tags]).toLowerCase().includes(q))
      );

      let activeTagLabel = state.selectedTag;
      if (state.selectedTag !== "ALL") {
        for (const tw of issue.tweets || []) {
          const found = normTags(tw.tags).find((tg) => tg.key === state.selectedTag);
          if (found) { activeTagLabel = found[state.lang] || found.key; break; }
        }
      }

      let html = `
        <div class="section-header">
          <div>
            <h1 class="section-title">${escapeHtml(loc(issue.title) || `AI Builders Digest — ${issue.date}`)}</h1>
          </div>
        </div>
        <div class="builders-hero">
          <span class="stat-pill blue">${escapeHtml(t.buildersStatTweets(tweets.length))}</span>
          <span class="stat-pill violet">${escapeHtml(t.buildersStatPodcasts(podcasts.length))}</span>
          ${blogs.length ? `<span class="stat-pill emerald">${escapeHtml(t.buildersStatBlogs(blogs.length))}</span>` : ""}
          ${state.selectedTag !== "ALL" ? `<span class="stat-pill">${escapeHtml(t.buildersFilterPrefix + activeTagLabel)}</span>` : ""}
        </div>
      `;

      if (podcasts.length) {
        html += `<div class="sub-heading">${escapeHtml(t.subPodcasts)}</div><div class="cards">`;
        for (const p of podcasts) {
          html += `
            <article class="card podcast-card">
              <div class="badges" style="margin-bottom:8px;">
                <span class="badge podcast-show">🎙️ ${escapeHtml(loc(p.show))}</span>
                <span class="badge tone-violet">${escapeHtml(t.podcastBadge)}</span>
                <span class="badge">${escapeHtml(issue.date)}</span>
              </div>
              <h2 class="paper-headline">${escapeHtml(loc(p.title))}</h2>
              <div class="takeaway-banner">
                <span class="block-label">${escapeHtml(t.takeawayLabel)}</span>
                <div>${escapeHtml(loc(p.takeaway))}</div>
              </div>
              <div class="podcast-body">
                ${formatPodcastParagraphs(locList(p.paragraphs))}
              </div>
              <div class="card-actions">
                <a class="pill-link youtube" href="${escapeHtml(p.url)}" target="_blank" rel="noopener">${escapeHtml(t.watchYoutube)}</a>
              </div>
            </article>
          `;
        }
        html += `</div>`;
      }

      if (blogs.length) {
        html += `<div class="sub-heading">${escapeHtml(t.subBlogs)}</div><div class="cards">`;
        for (const b of blogs) {
          html += `
            <article class="card blog-card">
              <div class="badges" style="margin-bottom:8px;"><span class="badge blog-show">📝 ${escapeHtml(loc(b.blog) || t.blogFallback)}</span></div>
              <h2 class="paper-headline">${escapeHtml(loc(b.title))}</h2>
              <p class="tweet-text">${escapeHtml(loc(b.summary))}</p>
              <div class="card-actions">
                <a class="pill-link primary" href="${escapeHtml(b.url)}" target="_blank" rel="noopener">${escapeHtml(t.readArticle)}</a>
              </div>
            </article>
          `;
        }
        html += `</div>`;
      }

      if (tweets.length) {
        html += `<div class="sub-heading">${escapeHtml(t.subTweets)}</div><div class="tweets-grid">`;
        for (const tw of tweets) {
          const pal = BUILDER_PALETTES[hashStr(tw.author || "") % BUILDER_PALETTES.length];
          const avatarBg = isDark ? pal.darkBg : pal.bg;
          const avatarFg = isDark ? pal.darkFg : pal.fg;
          const urls = tw.urls || [];
          const links = urls
            .map((u, idx) => `<a class="pill-link primary" href="${escapeHtml(u)}" target="_blank" rel="noopener">${escapeHtml(t.postLink(idx, urls.length))}</a>`)
            .join("");
          const tags = normTags(tw.tags)
            .map((tg) => `<span class="badge ${tagToneClass(tg.key)}">${escapeHtml(tg[state.lang] || tg.key)}</span>`)
            .join("");
          html += `
            <article class="tweet-card" style="--card-accent:${pal.accent};">
              <div>
                <div class="builder-head">
                  <div class="avatar" style="--avatar-bg:${avatarBg};--avatar-fg:${avatarFg};">${escapeHtml(initials(tw.author))}</div>
                  <div>
                    <div class="tweet-author">${escapeHtml(tw.author)}</div>
                    <div class="tweet-role">${escapeHtml(loc(tw.role))}</div>
                  </div>
                </div>
                <p class="tweet-text">${escapeHtml(loc(tw.summary))}</p>
              </div>
              <div class="tweet-footer">
                <div class="badges">${tags}</div>
                <div style="display:flex;flex-wrap:wrap;gap:6px;">${links}</div>
              </div>
            </article>
          `;
        }
        html += `</div>`;
      }

      if (!podcasts.length && !blogs.length && !tweets.length) {
        html += `<div class="empty-state">${escapeHtml(t.emptyBuildersFilter)}</div>`;
      }

      return html;
    }

    function buildReproPrompt(p) {
      const steps = locList(p.experiment_steps)
        .map((s, i) => `  ${i + 1}. ${s}`)
        .join("\n");
      if (state.lang === "en") {
        return `Help me build a 1-hour minimal reproduction experiment in ~/workspace/paper-lab/experiments/ for "${p.title}" (arXiv:${p.id}${p.github_url ? `, ${p.github_url}` : ""}):\n- Start with a plain-language hypothesis, baseline vs. variant design, and clear success signal\n- Prefer running locally on Mac + LLM APIs (or create a Google Colab notebook if CUDA is needed)\n- Suggested experiment outline:\n${steps}`;
      }
      return `帮我在 ~/workspace/paper-lab/experiments/ 里为论文《${p.title}》(arXiv:${p.id}${p.github_url ? `, ${p.github_url}` : ""}) 搭一个 1 小时最小复现实验：\n- 先用大白话写清假设和对照组\n- 优先本机可跑（必要时生成 Colab Notebook）\n- 实验参考思路：\n${steps}`;
    }

    function bindMainEvents() {
      const t = ui();
      const main = document.getElementById("main-view");
      main.querySelectorAll("[data-star]").forEach((btn) => {
        btn.onclick = () => {
          const id = btn.dataset.star;
          if (state.stars.has(id)) {
            state.stars.delete(id);
            showToast(t.toastRemovedStar);
          } else {
            state.stars.add(id);
            showToast(t.toastAddedStar);
          }
          saveStars();
          render();
        };
      });

      main.querySelectorAll("[data-copy-prompt]").forEach((btn) => {
        btn.onclick = () => {
          const id = btn.dataset.copyPrompt;
          const p = allPapersFlat().find((x) => x.id === id);
          if (!p) return;
          const prompt = buildReproPrompt(p);
          navigator.clipboard?.writeText(prompt).then(
            () => showToast(t.toastCopiedPrompt),
            () => showToast(t.toastCopyPromptFail)
          );
        };
      });

      const compactBtn = document.getElementById("toggle-compact");
      if (compactBtn) {
        compactBtn.onclick = () => {
          state.compact = !state.compact;
          render();
        };
      }

      const exportBtn = document.getElementById("export-stars");
      if (exportBtn) {
        exportBtn.onclick = () => {
          const items = allPapersFlat().filter((p) => state.stars.has(p.id));
          const md = items
            .map((p, i) => `${i + 1}. **${p.title}** ([arXiv:${p.id}](${p.arxiv_url})${p.github_url ? `, [GitHub](${p.github_url})` : ""}) — ${loc(p.headline)}`)
            .join("\n");
          navigator.clipboard?.writeText(md).then(
            () => showToast(t.toastCopiedMd),
            () => showToast(t.toastCopyFail)
          );
        };
      }
    }

    function renderNoteCard(n) {
      const t = ui();
      const tags = normTags(n.tags);
      const statusText = loc(n.status);
      const badges = [
        statusText ? `<span class="badge tier-a">${escapeHtml(statusText)}</span>` : "",
        `<span class="badge">${escapeHtml(n.date)}</span>`,
        ...tags.map((tg) => `<span class="badge ${tg.key.includes("RSI") ? "rsi" : ""}">${escapeHtml(tg[state.lang] || tg.key)}</span>`),
      ].join("");

      const metricsHtml = locList(n.metrics)
        .map((m, idx) => `<span class="stat-pill ${idx === 0 ? "blue" : idx === 1 ? "emerald" : idx === 2 ? "violet" : ""}">${escapeHtml(m)}</span>`)
        .join("");

      const highlightsHtml = locList(n.highlights)
        .map((h) => `<li>${escapeHtml(h)}</li>`)
        .join("");

      const noteHref = n.html_file ? `notes/${escapeHtml(n.html_file)}` : "#";

      return `
        <article class="card">
          <div class="card-top">
            <div class="badges">${badges}</div>
          </div>
          <h2 class="paper-headline"><a href="${noteHref}" style="color:inherit;">${escapeHtml(loc(n.headline))}</a></h2>
          <p class="paper-title-en">${escapeHtml(n.paper_title || "")}${n.experiment_path ? ` · <code>${escapeHtml(n.experiment_path)}</code>` : ""}</p>

          ${metricsHtml ? `<div class="builders-hero" style="margin-bottom:14px;">${metricsHtml}</div>` : ""}

          <div class="insight-box">
            <div>${escapeHtml(loc(n.summary))}</div>
          </div>

          ${highlightsHtml ? `
            <div class="context-box">
              <span class="block-label">${escapeHtml(t.highlightsLabel)}</span>
              <ul class="exp-list">${highlightsHtml}</ul>
            </div>
          ` : ""}

          <div class="card-actions">
            <a class="pill-link primary" href="${noteHref}">${escapeHtml(t.openNoteBtn)}</a>
            ${n.github_url ? `<a class="pill-link" href="${escapeHtml(n.github_url)}" target="_blank" rel="noopener">${escapeHtml(t.noteCodeBtn)}</a>` : ""}
          </div>
        </article>
      `;
    }

    function renderNotesView() {
      const t = ui();
      const q = state.query.trim().toLowerCase();
      let notes = [...(DATA.notes || [])];
      if (state.selectedDate !== "ALL") {
        notes = notes.filter((n) => n.date === state.selectedDate);
      }
      if (state.selectedTag !== "ALL") {
        notes = notes.filter((n) => normTags(n.tags).some((tg) => tg.key === state.selectedTag));
      }
      if (q) {
        notes = notes.filter((n) =>
          allSearchText([n.id, n.paper_id, n.paper_title, n.headline, n.summary, n.metrics, n.highlights, n.tags])
            .toLowerCase()
            .includes(q)
        );
      }
      const body = notes.length
        ? `<div class="cards">${notes.map(renderNoteCard).join("")}</div>`
        : `<div class="empty-state">${escapeHtml(t.emptyNotes)}</div>`;

      return `
        <div class="section-header">
          <div>
            <h1 class="section-title">${escapeHtml(t.notesHeader)}</h1>
            <p class="section-sub">${escapeHtml(t.notesSub(notes.length))}</p>
          </div>
        </div>
        ${body}
      `;
    }

    function render() {
      updateStaticChrome();
      updateCounts();
      renderSidebar();
      const main = document.getElementById("main-view");
      if (state.tab === "papers") {
        main.innerHTML = renderPapersView(false);
      } else if (state.tab === "notes") {
        main.innerHTML = renderNotesView();
      } else if (state.tab === "builders") {
        main.innerHTML = renderBuildersView();
      } else {
        main.innerHTML = renderPapersView(true);
      }
      bindMainEvents();
    }

    // Header events
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.onclick = () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.tab = btn.dataset.tab;
        state.selectedDate = state.tab === "builders" && DATA.builders.length ? DATA.builders[0].date : "ALL";
        state.selectedTag = "ALL";
        try {
          const url = new URL(window.location.href);
          url.searchParams.set("tab", state.tab);
          window.history.replaceState({}, "", url.toString());
        } catch {}
        render();
      };
    });

    document.querySelectorAll(".lang-btn").forEach((btn) => {
      btn.onclick = () => {
        const next = btn.dataset.lang;
        if (next !== "zh" && next !== "en") return;
        if (next === state.lang) return;
        state.lang = next;
        localStorage.setItem(STORAGE_LANG, next);
        try {
          const url = new URL(window.location.href);
          url.searchParams.set("lang", next);
          window.history.replaceState({}, "", url.toString());
        } catch {}
        render();
        showToast(ui().toastLangSwitched);
      };
    });

    document.getElementById("search-input").addEventListener("input", (e) => {
      state.query = e.target.value;
      render();
    });

    document.getElementById("theme-toggle").onclick = () => {
      const cur = document.documentElement.getAttribute("data-theme");
      const next = cur === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem(STORAGE_THEME, next);
      render();
    };

    render();
  </script>
</body>
</html>
"""


def main() -> None:
    papers = load_issues("papers")
    builders = load_issues("builders")
    notes = load_issues("notes")

    # Copy referenced HTML experiment notes into docs/notes/ so relative links work on file:// & GitHub Pages
    copied_notes = 0
    if notes:
        DOCS_NOTES_DIR.mkdir(parents=True, exist_ok=True)
        for note in notes:
            html_file = note.get("html_file")
            if not isinstance(html_file, str) or not html_file.strip():
                continue
            src = NOTES_SRC_DIR / Path(html_file).name
            if src.exists():
                shutil.copy2(src, DOCS_NOTES_DIR / src.name)
                copied_notes += 1
            else:
                print(f"[warn] note HTML missing: {src}")

    payload = {
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "papers": papers,
        "notes": notes,
        "builders": builders,
    }
    # Prevent accidental </script> termination inside inline JSON
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__SITE_DATA_JSON__", safe_json)
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html, encoding="utf-8")
    total_papers = sum(len(x.get("papers", [])) for x in papers)
    print(
        f"Built {OUT_HTML} ({len(html):,} bytes) — "
        f"{len(papers)} paper issue(s) ({total_papers} cards), "
        f"{len(notes)} experiment note(s) ({copied_notes} HTML copied), "
        f"{len(builders)} builder digest(s)."
    )


if __name__ == "__main__":
    main()

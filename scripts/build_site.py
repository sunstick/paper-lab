#!/usr/bin/env python3
"""
Static Site Generator for ~/workspace/paper-lab

Reads structured JSON issues from:
  - data/papers/*.json    (Paper Lab Scout experiment cards)
  - data/builders/*.json  (Follow Builders daily/weekly digests)

And compiles a single self-contained, file:// and GitHub Pages compatible:
  - docs/index.html

Zero external dependencies (Python 3 stdlib only).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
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
      max-width: 340px;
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
          🧪 Paper Lab <span class="tab-count" id="count-papers">0</span>
        </button>
        <button class="tab-btn" data-tab="builders">
          📡 Follow Builders <span class="tab-count" id="count-builders">0</span>
        </button>
        <button class="tab-btn" data-tab="saved">
          ★ 想复现 <span class="tab-count" id="count-saved">0</span>
        </button>
      </nav>

      <div class="top-actions">
        <input type="search" id="search-input" class="search-input" placeholder="搜索论文、概念、Builder..." />
        <button class="icon-btn" id="theme-toggle" title="切换深色/浅色主题">🌓</button>
      </div>
    </div>
  </header>

  <div class="layout">
    <aside class="sidebar">
      <div class="side-box">
        <h3 class="side-title">历史归档</h3>
        <div class="date-list" id="date-list"></div>
      </div>

      <div class="side-box" id="tag-box">
        <h3 class="side-title">主题筛选</h3>
        <div class="tag-cloud" id="tag-cloud"></div>
      </div>

      <div class="meta-footer">
        <div>构建时间：<span id="built-at"></span></div>
        <div style="margin-top:4px;">本地运行 &amp; 兼容 GitHub Pages</div>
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

    const state = {
      tab: "papers",
      selectedDate: "ALL",
      selectedTag: "ALL",
      query: "",
      compact: false,
      stars: loadStars(),
    };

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

    function updateCounts() {
      const totalPapers = allPapersFlat().length;
      const totalBuilderIssues = (DATA.builders || []).length;
      document.getElementById("count-papers").textContent = totalPapers;
      document.getElementById("count-builders").textContent = totalBuilderIssues;
      document.getElementById("count-saved").textContent = state.stars.size;
      document.getElementById("built-at").textContent = DATA.built_at.slice(0, 16).replace("T", " ");
    }

    function renderSidebar() {
      const dateList = document.getElementById("date-list");
      const tagBox = document.getElementById("tag-box");
      const tagCloud = document.getElementById("tag-cloud");

      if (state.tab === "papers") {
        const issues = DATA.papers || [];
        let html = `<button class="date-item ${state.selectedDate === "ALL" ? "active" : ""}" data-date="ALL"><span>全部期数</span><span>${allPapersFlat().length}</span></button>`;
        for (const iss of issues) {
          html += `<button class="date-item ${state.selectedDate === iss.date ? "active" : ""}" data-date="${escapeHtml(iss.date)}"><span>${escapeHtml(iss.date)}</span><span>${(iss.papers || []).length}</span></button>`;
        }
        dateList.innerHTML = html;

        const tagCounts = new Map();
        for (const p of allPapersFlat()) {
          for (const t of p.tags || []) tagCounts.set(t, (tagCounts.get(t) || 0) + 1);
        }
        tagBox.style.display = "block";
        let th = `<button class="tag-filter ${state.selectedTag === "ALL" ? "active" : ""}" data-tag="ALL">全部</button>`;
        for (const [tag, cnt] of [...tagCounts.entries()].sort((a, b) => b[1] - a[1])) {
          th += `<button class="tag-filter ${state.selectedTag === tag ? "active" : ""}" data-tag="${escapeHtml(tag)}">${escapeHtml(tag)} (${cnt})</button>`;
        }
        tagCloud.innerHTML = th;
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
        dateList.innerHTML = html || `<div style="font-size:13px;color:var(--text-muted)">暂无归档</div>`;

        const activeIssue = issues.find((x) => x.date === state.selectedDate) || issues[0];
        const tagCounts = new Map();
        for (const t of (activeIssue && activeIssue.tweets) || []) {
          for (const tg of t.tags || []) tagCounts.set(tg, (tagCounts.get(tg) || 0) + 1);
        }
        if (tagCounts.size) {
          tagBox.style.display = "block";
          let th = `<button class="tag-filter ${state.selectedTag === "ALL" ? "active" : ""}" data-tag="ALL">全部</button>`;
          for (const [tag, cnt] of [...tagCounts.entries()].sort((a, b) => b[1] - a[1])) {
            th += `<button class="tag-filter ${state.selectedTag === tag ? "active" : ""}" data-tag="${escapeHtml(tag)}">${escapeHtml(tag)} (${cnt})</button>`;
          }
          tagCloud.innerHTML = th;
        } else {
          tagBox.style.display = "none";
        }
      } else {
        dateList.innerHTML = `<button class="date-item active" data-date="ALL"><span>收藏实验队列</span><span>${state.stars.size}</span></button>`;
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
      const isStarred = state.stars.has(p.id);
      const tierCls = (p.tier || "").includes("Tier A") ? "tier-a" : "tier-b";
      const badges = [
        `<span class="badge ${tierCls}">${escapeHtml(p.tier || "Experiment")}</span>`,
        ...(p.tags || []).map((t) => `<span class="badge ${t.includes("RSI") ? "rsi" : ""}">${escapeHtml(t)}</span>`),
        ...(p.signals || []).map((s) => `<span class="badge signal">${escapeHtml(s)}</span>`),
      ].join("");

      const stepsHtml = (p.experiment_steps || [])
        .map((st) => `<li>${escapeHtml(st)}</li>`)
        .join("");

      const ghBtn = p.github_url
        ? `<a class="pill-link" href="${escapeHtml(p.github_url)}" target="_blank" rel="noopener">💻 GitHub${p.github_stars ? ` (${p.github_stars}★)` : ""}</a>`
        : `<span class="pill-link" style="opacity:0.6;cursor:default;">无官方仓库（可从零极简复现）</span>`;

      const reproBody = `
          <div class="compute-box">
            <strong>🖥️ 运行环境 / 复现成本：</strong>${escapeHtml(p.compute_summary)}
          </div>

          <div>
            <span class="block-label">🧪 1 小时最小实验</span>
            <ol class="exp-list">${stepsHtml}</ol>
          </div>
      `;

      const reproSection = state.compact
        ? `<details class="exp-details"><summary>🧪 展开运行环境与 1 小时最小实验</summary>${reproBody}</details>`
        : reproBody;

      return `
        <article class="card">
          <div class="card-top">
            <div class="badges">${badges}</div>
            <button class="star-btn ${isStarred ? "starred" : ""}" data-star="${escapeHtml(p.id)}">
              ${isStarred ? "★ 已加入复现清单" : "☆ 想复现"}
            </button>
          </div>
          <h2 class="paper-headline">${escapeHtml(p.headline)}</h2>
          <p class="paper-title-en">${escapeHtml(p.title)} · ${escapeHtml(p.affiliation || "")} (${escapeHtml(p.published || p.issue_date)})</p>

          <div class="context-box">
            <span class="block-label">🗺️ 前情提要（它在干嘛？之前卡在哪？）</span>
            <div>${escapeHtml(p.context)}</div>
          </div>

          <div class="insight-box">
            <span class="block-label">💡 这篇论文的脑洞（颠覆了什么？）</span>
            <div>${escapeHtml(p.insight)}</div>
          </div>

          ${reproSection}

          <div class="card-actions">
            <a class="pill-link primary" href="${escapeHtml(p.arxiv_url)}" target="_blank" rel="noopener">📄 arXiv:${escapeHtml(p.id)}</a>
            ${ghBtn}
            <button class="pill-link" data-copy-prompt="${escapeHtml(p.id)}">⚡ 复制「让 Agent 复现」指令</button>
          </div>
        </article>
      `;
    }

    function renderPapersView(onlyStarred = false) {
      const q = state.query.trim().toLowerCase();
      let papers = allPapersFlat();
      if (onlyStarred) {
        papers = papers.filter((p) => state.stars.has(p.id));
      } else {
        if (state.selectedDate !== "ALL") {
          papers = papers.filter((p) => p.issue_date === state.selectedDate);
        }
        if (state.selectedTag !== "ALL") {
          papers = papers.filter((p) => (p.tags || []).includes(state.selectedTag));
        }
      }
      if (q) {
        papers = papers.filter((p) =>
          [p.headline, p.title, p.context, p.insight, p.compute_summary, ...(p.tags || []), ...(p.signals || [])]
            .join(" ")
            .toLowerCase()
            .includes(q)
        );
      }

      const headerTitle = onlyStarred
        ? "★ 想复现的论文队列"
        : state.selectedDate === "ALL"
        ? "Paper Lab 实验卡"
        : `Paper Lab — ${state.selectedDate}`;

      const headerActions = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <button class="pill-link" id="toggle-compact">${state.compact ? "📖 切换为完整展开" : "⚡ 扫读模式（折叠实验步骤）"}</button>
          ${onlyStarred && papers.length ? `<button class="pill-link primary" id="export-stars">📋 复制复现清单 Markdown</button>` : ""}
        </div>
      `;

      const body = papers.length
        ? `<div class="cards">${papers.map(renderPaperCard).join("")}</div>`
        : `<div class="empty-state">没有匹配的论文卡片，试试清空搜索或切换筛选条件。</div>`;

      return `
        <div class="section-header">
          <div>
            <h1 class="section-title">${escapeHtml(headerTitle)}</h1>
            <p class="section-sub">共 ${papers.length} 张实验卡 · 优先展示 RSI / 自我进化 / Agent 范式突破</p>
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

    function tagToneClass(tag) {
      const low = String(tag || "").toLowerCase();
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
        const escaped = escapeHtml(raw).replace(/&quot;([^&]{12,180})&quot;/g, '<span class="inline-quote">“$1”</span>');
        const m = escaped.match(/^((?:First|Second|Third|Fourth|Finally),\s*[^.]{6,95}\.)\s*(.*)$/);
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
      const issues = DATA.builders || [];
      if (!issues.length) {
        return `<div class="empty-state">还没有 Follow Builders 归档数据。</div>`;
      }
      const issue = issues.find((x) => x.date === state.selectedDate) || issues[0];
      const q = state.query.trim().toLowerCase();
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";

      const podcasts = (issue.podcasts || []).filter((p) =>
        state.selectedTag === "ALL" && (!q || [p.show, p.title, p.takeaway, ...(p.paragraphs || [])].join(" ").toLowerCase().includes(q))
      );
      const blogs = (issue.blogs || []).filter((b) =>
        state.selectedTag === "ALL" && (!q || [b.blog, b.title, b.summary].join(" ").toLowerCase().includes(q))
      );
      const tweets = (issue.tweets || []).filter((t) =>
        (state.selectedTag === "ALL" || (t.tags || []).includes(state.selectedTag)) &&
        (!q || [t.author, t.role, t.summary, ...(t.tags || [])].join(" ").toLowerCase().includes(q))
      );

      let html = `
        <div class="section-header">
          <div>
            <h1 class="section-title">${escapeHtml(issue.title || `AI Builders Digest — ${issue.date}`)}</h1>
          </div>
        </div>
        <div class="builders-hero">
          <span class="stat-pill blue">𝕏 ${tweets.length} 位 Builders</span>
          <span class="stat-pill violet">🎙️ ${podcasts.length} 期播客深读</span>
          ${blogs.length ? `<span class="stat-pill emerald">📝 ${blogs.length} 篇官方博客</span>` : ""}
          ${state.selectedTag !== "ALL" ? `<span class="stat-pill">筛选：${escapeHtml(state.selectedTag)}</span>` : ""}
        </div>
      `;

      if (podcasts.length) {
        html += `<div class="sub-heading">🎙️ Featured Podcast Remix</div><div class="cards">`;
        for (const p of podcasts) {
          html += `
            <article class="card podcast-card">
              <div class="badges" style="margin-bottom:8px;">
                <span class="badge podcast-show">🎙️ ${escapeHtml(p.show)}</span>
                <span class="badge tone-violet">Podcast Remix</span>
                <span class="badge">${escapeHtml(issue.date)}</span>
              </div>
              <h2 class="paper-headline">${escapeHtml(p.title)}</h2>
              <div class="takeaway-banner">
                <span class="block-label">🎯 The Takeaway</span>
                <div>${escapeHtml(p.takeaway)}</div>
              </div>
              <div class="podcast-body">
                ${formatPodcastParagraphs(p.paragraphs)}
              </div>
              <div class="card-actions">
                <a class="pill-link youtube" href="${escapeHtml(p.url)}" target="_blank" rel="noopener">▶ Watch on YouTube</a>
              </div>
            </article>
          `;
        }
        html += `</div>`;
      }

      if (blogs.length) {
        html += `<div class="sub-heading">📝 Official Blogs</div><div class="cards">`;
        for (const b of blogs) {
          html += `
            <article class="card blog-card">
              <div class="badges" style="margin-bottom:8px;"><span class="badge blog-show">📝 ${escapeHtml(b.blog || "Official Blog")}</span></div>
              <h2 class="paper-headline">${escapeHtml(b.title)}</h2>
              <p class="tweet-text">${escapeHtml(b.summary)}</p>
              <div class="card-actions">
                <a class="pill-link primary" href="${escapeHtml(b.url)}" target="_blank" rel="noopener">↗ Read Article</a>
              </div>
            </article>
          `;
        }
        html += `</div>`;
      }

      if (tweets.length) {
        html += `<div class="sub-heading">𝕏 AI Builders Updates</div><div class="tweets-grid">`;
        for (const t of tweets) {
          const pal = BUILDER_PALETTES[hashStr(t.author || "") % BUILDER_PALETTES.length];
          const avatarBg = isDark ? pal.darkBg : pal.bg;
          const avatarFg = isDark ? pal.darkFg : pal.fg;
          const links = (t.urls || [])
            .map((u, idx) => `<a class="pill-link primary" href="${escapeHtml(u)}" target="_blank" rel="noopener">↗ Post${(t.urls || []).length > 1 ? ` ${idx + 1}` : ""}</a>`)
            .join("");
          const tags = (t.tags || [])
            .map((tg) => `<span class="badge ${tagToneClass(tg)}">${escapeHtml(tg)}</span>`)
            .join("");
          html += `
            <article class="tweet-card" style="--card-accent:${pal.accent};">
              <div>
                <div class="builder-head">
                  <div class="avatar" style="--avatar-bg:${avatarBg};--avatar-fg:${avatarFg};">${escapeHtml(initials(t.author))}</div>
                  <div>
                    <div class="tweet-author">${escapeHtml(t.author)}</div>
                    <div class="tweet-role">${escapeHtml(t.role || "")}</div>
                  </div>
                </div>
                <p class="tweet-text">${escapeHtml(t.summary)}</p>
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
        html += `<div class="empty-state">当前搜索或筛选条件没有匹配的内容。</div>`;
      }

      return html;
    }

    function bindMainEvents() {
      const main = document.getElementById("main-view");
      main.querySelectorAll("[data-star]").forEach((btn) => {
        btn.onclick = () => {
          const id = btn.dataset.star;
          if (state.stars.has(id)) {
            state.stars.delete(id);
            showToast("已移出复现清单");
          } else {
            state.stars.add(id);
            showToast("已加入「想复现」清单 ★");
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
          const prompt = `帮我在 ~/workspace/paper-lab/experiments/ 里为论文《${p.title}》(arXiv:${p.id}${p.github_url ? `, ${p.github_url}` : ""}) 搭一个 1 小时最小复现实验：\n- 先用大白话写清假设和对照组\n- 优先本机可跑（必要时生成 Colab Notebook）\n- 实验参考思路：\n${(p.experiment_steps || []).map((s, i) => `  ${i + 1}. ${s}`).join("\n")}`;
          navigator.clipboard?.writeText(prompt).then(
            () => showToast("已复制复现指令，可直接粘贴给 Agent！"),
            () => showToast("复制失败，请手动复制链接")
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
            .map((p, i) => `${i + 1}. **${p.title}** ([arXiv:${p.id}](${p.arxiv_url})${p.github_url ? `, [GitHub](${p.github_url})` : ""}) — ${p.headline}`)
            .join("\n");
          navigator.clipboard?.writeText(md).then(
            () => showToast("已复制复现清单 Markdown！"),
            () => showToast("复制失败")
          );
        };
      }
    }

    function render() {
      updateCounts();
      renderSidebar();
      const main = document.getElementById("main-view");
      if (state.tab === "papers") {
        main.innerHTML = renderPapersView(false);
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
        render();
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
    payload = {
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "papers": papers,
        "builders": builders,
    }
    # Prevent accidental </script> termination inside inline JSON
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__SITE_DATA_JSON__", safe_json)
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html, encoding="utf-8")
    total_papers = sum(len(x.get("papers", [])) for x in papers)
    print(f"Built {OUT_HTML} ({len(html):,} bytes) — {len(papers)} paper issue(s) ({total_papers} cards), {len(builders)} builder digest(s).")


if __name__ == "__main__":
    main()

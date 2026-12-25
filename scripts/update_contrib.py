#!/usr/bin/env python3
"""Fetch GitHub contribution calendar from public profile HTML and render adaptive light/dark SVGs."""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

THEMES = {
    "light": {
        "bg_start": "#ffffff",
        "bg_end": "#f8fafc",
        "border": "#cbd5e1",
        "divider": "#e2e8f0",
        "title": "#0f172a",
        "sub": "#475569",
        "muted": "#64748b",
        "pill_bg": "#f1f5f9",
        "pill_border": "#cbd5e1",
        "pill_text": "#1e293b",
        "cell_stroke": "#cbd5e1",
        "levels": ["#e2e8f0", "#bfdbfe", "#60a5fa", "#0f766e", "#1e3a8a"],
    },
    "dark": {
        "bg_start": "#0d1117",
        "bg_end": "#111827",
        "border": "#30363d",
        "divider": "#21262d",
        "title": "#f0f6fc",
        "sub": "#9ca3af",
        "muted": "#8b949e",
        "pill_bg": "#161b22",
        "pill_border": "#30363d",
        "pill_text": "#e2e8f0",
        "cell_stroke": "#21262d",
        "levels": ["#161b22", "#172554", "#1d4ed8", "#0d9488", "#2dd4bf"],
    },
}


def fetch_calendar(username: str) -> dict:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")

    header_match = re.search(r"([0-9,]+)\s+contributions?\s+in the last year", html)
    total_header = int(header_match.group(1).replace(",", "")) if header_match else None

    tips: dict[str, int] = {}
    for cid, count_str in re.findall(
        r'<tool-tip[^>]*\bfor="(contribution-day-component-[^"]+)"[^>]*>(\d+|No)\s+contributions?',
        html,
    ):
        tips[cid] = 0 if count_str == "No" else int(count_str)

    days_by_week: dict[int, list[dict]] = {}
    for tag in re.findall(r'<td\b[^>]*class="ContributionCalendar-day"[^>]*>', html):
        date_m = re.search(r'\bdata-date="(\d{4}-\d{2}-\d{2})"', tag)
        id_m = re.search(r'\bid="(contribution-day-component-(\d+)-(\d+))"', tag)
        lvl_m = re.search(r'\bdata-level="(\d)"', tag)
        if not (date_m and id_m and lvl_m):
            continue
        cid, weekday_s, week_s = id_m.group(1), id_m.group(2), id_m.group(3)
        count = tips.get(cid, int(lvl_m.group(1)))
        days_by_week.setdefault(int(week_s), []).append(
            {
                "date": date_m.group(1),
                "weekday": int(weekday_s),
                "level": int(lvl_m.group(1)),
                "contributionCount": count,
            }
        )

    weeks = []
    for wi in sorted(days_by_week):
        w_days = sorted(days_by_week[wi], key=lambda d: d["weekday"])
        weeks.append({"contributionDays": w_days})

    all_days = [d for w in weeks for d in w["contributionDays"]]
    total = total_header if total_header is not None else sum(d["contributionCount"] for d in all_days)
    return {"totalContributions": total, "weeks": weeks}


def bucket(count: int, fallback_level: int = 0) -> int:
    if count <= 0:
        return 0
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 11:
        return 3
    return 4 if count >= 12 else fallback_level


def compute_stats(cal: dict) -> dict:
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_day = max(days, key=lambda d: d["contributionCount"])
    longest = cur = 0
    for d in days:
        if d["contributionCount"] > 0:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 0
    current_streak = 0
    for i, d in enumerate(reversed(days)):
        if d["contributionCount"] > 0:
            current_streak += 1
        elif i == 0:
            continue
        else:
            break
    start_s = dt.date.fromisoformat(days[0]["date"]).strftime("%b %d, %Y")
    end_s = dt.date.fromisoformat(days[-1]["date"]).strftime("%b %d, %Y")
    return {
        "total": cal["totalContributions"],
        "active": active_days,
        "peak": peak_day["contributionCount"],
        "longest": longest,
        "current": current_streak,
        "range": f"{start_s} – {end_s}",
    }


def render_svg(cal: dict, stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    weeks = cal["weeks"][-53:]
    cell = 12.2
    gap = 3.2
    step = cell + gap
    grid_x = 46.0
    grid_y = 104.0

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 248" width="100%" role="img" '
        f'aria-label="{stats["total"]} GitHub Contributions ({escape(stats["range"])})">',
        "  <defs>",
        f'    <linearGradient id="cbg_{theme_name}" x1="0%" y1="0%" x2="100%" y2="100%">',
        f'      <stop offset="0%" stop-color="{t["bg_start"]}"/>',
        f'      <stop offset="100%" stop-color="{t["bg_end"]}"/>',
        "    </linearGradient>",
        f'    <linearGradient id="cscan_{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">',
        f'      <stop offset="0%" stop-color="{t["levels"][2]}" stop-opacity="0"/>',
        f'      <stop offset="50%" stop-color="{t["levels"][3]}" stop-opacity="0.85"/>',
        f'      <stop offset="100%" stop-color="{t["levels"][4]}" stop-opacity="0"/>',
        "    </linearGradient>",
        "    <style>",
        '      .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace; }',
        '      .sans { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }',
        "      @keyframes cscan { 0% { transform: translateX(-220px); } 100% { transform: translateX(920px); } }",
        "      @keyframes peakPulse { 0%, 100% { opacity: 0.85; } 50% { opacity: 1; } }",
        "      @keyframes liveDot { 0%, 100% { opacity: 0.4; } 50% { opacity: 1; } }",
        "      .cscan { animation: cscan 6s linear infinite; }",
        "      .lvl4 { animation: peakPulse 3s ease-in-out infinite; }",
        "      .liveDot { animation: liveDot 2.2s ease-in-out infinite; }",
        "    </style>",
        "  </defs>",
        f'  <rect x="2" y="2" width="896" height="244" rx="14" fill="url(#cbg_{theme_name})" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'  <clipPath id="cclip_{theme_name}"><rect x="2" y="2" width="896" height="244" rx="14"/></clipPath>',
        f'  <g clip-path="url(#cclip_{theme_name})"><rect class="cscan" x="0" y="2" width="220" height="2.6" fill="url(#cscan_{theme_name})"/></g>',
        f'  <circle cx="34" cy="34" r="4.5" fill="{t["levels"][3]}" class="liveDot"/>',
        f'  <text x="48" y="42" fill="{t["title"]}" font-size="25" font-weight="800" class="sans">{stats["total"]:,} Contributions</text>',
        f'  <text x="28" y="64" fill="{t["sub"]}" font-size="12.5" class="mono">{escape(stats["range"])}  •  Live Public &amp; Private Activity</text>',
    ]

    pills = [
        f'{stats["active"]} Active Days',
        f'{stats["longest"]}d Longest Streak',
        f'Peak: {stats["peak"]} / day',
    ]
    pill_widths = [132, 146, 122]
    px = 872 - sum(pill_widths) - 10 * (len(pills) - 1)
    for label, pw in zip(pills, pill_widths):
        lines.append(
            f'  <rect x="{px}" y="26" width="{pw}" height="28" rx="6" fill="{t["pill_bg"]}" stroke="{t["pill_border"]}" stroke-width="1"/>'
        )
        lines.append(
            f'  <text x="{px + pw / 2:.1f}" y="44" text-anchor="middle" fill="{t["pill_text"]}" font-size="11.5" font-weight="600" class="mono">{escape(label)}</text>'
        )
        px += pw + 10

    lines.append(f'  <line x1="28" y1="78" x2="872" y2="78" stroke="{t["divider"]}" stroke-width="1"/>')

    last_month = None
    for wi, week in enumerate(weeks):
        first_day = week["contributionDays"][0]["date"]
        m = dt.date.fromisoformat(first_day).strftime("%b")
        if m != last_month and wi > 0:
            x = grid_x + wi * step
            if x < 855:
                lines.append(f'  <text x="{x:.1f}" y="96" fill="{t["muted"]}" font-size="10.5" class="mono">{m}</text>')
        last_month = m

    for row, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = grid_y + row * step + 9.5
        lines.append(f'  <text x="20" y="{y:.1f}" fill="{t["muted"]}" font-size="10" class="mono">{name}</text>')

    for wi, week in enumerate(weeks):
        x = grid_x + wi * step
        for day in week["contributionDays"]:
            row = day["weekday"]
            y = grid_y + row * step
            lvl = bucket(day["contributionCount"], day.get("level", 0))
            fill = t["levels"][lvl]
            stroke_attr = f' stroke="{t["cell_stroke"]}" stroke-width="0.6"' if lvl == 0 else ""
            cls_attr = ' class="lvl4"' if lvl == 4 else ""
            lines.append(
                f'  <rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{fill}"{stroke_attr}{cls_attr}>'
                f'<title>{day["date"]}: {day["contributionCount"]} contributions</title></rect>'
            )

    lines.append(
        f'  <text x="28" y="231" fill="{t["muted"]}" font-size="11" class="mono">Current streak: {stats["current"]} days</text>'
    )
    lx = 738.0
    lines.append(f'  <text x="{lx - 34:.1f}" y="231" fill="{t["muted"]}" font-size="10.5" class="mono">Less</text>')
    for idx, color in enumerate(t["levels"]):
        stroke_attr = f' stroke="{t["cell_stroke"]}" stroke-width="0.6"' if idx == 0 else ""
        lines.append(
            f'  <rect x="{lx + idx * 16:.1f}" y="220.5" width="12" height="12" rx="2.5" fill="{color}"{stroke_attr}/>'
        )
    lines.append(f'  <text x="{lx + 5 * 16 + 4:.1f}" y="231" fill="{t["muted"]}" font-size="10.5" class="mono">More</text>')
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", default="Dilipsahu01")
    args = parser.parse_args()

    cal = fetch_calendar(args.user)
    stats = compute_stats(cal)
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        (assets_dir / f"contributions-{theme}.svg").write_text(render_svg(cal, stats, theme))
    print(f"Rendered contributions-light.svg & contributions-dark.svg ({stats['total']} contributions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

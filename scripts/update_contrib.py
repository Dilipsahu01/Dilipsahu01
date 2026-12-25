#!/usr/bin/env python3
"""Fetch GitHub contribution calendar via `gh` CLI and render adaptive light/dark SVGs."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

QUERY = """
query($userName:String!) {
  user(login: $userName){
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
            weekday
          }
        }
      }
    }
  }
}
"""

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
        "accent": "#1d4ed8",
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
        "accent": "#60a5fa",
        "cell_stroke": "#21262d",
        "levels": ["#161b22", "#172554", "#1d4ed8", "#0d9488", "#2dd4bf"],
    },
}


def fetch_calendar(username: str) -> dict:
    raw = subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"userName={username}"],
        text=True,
    )
    return json.loads(raw)["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def bucket(count: int) -> int:
    if count <= 0:
        return 0
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 11:
        return 3
    return 4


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
        "    <style>",
        '      .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace; }',
        '      .sans { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }',
        "    </style>",
        "  </defs>",
        f'  <rect x="2" y="2" width="896" height="244" rx="14" fill="url(#cbg_{theme_name})" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'  <text x="28" y="42" fill="{t["title"]}" font-size="25" font-weight="800" class="sans">{stats["total"]:,} Contributions</text>',
        f'  <text x="28" y="64" fill="{t["sub"]}" font-size="12.5" class="mono">{escape(stats["range"])}  •  Public &amp; Private Activity</text>',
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

    # Month headers
    last_month = None
    for wi, week in enumerate(weeks):
        first_day = week["contributionDays"][0]["date"]
        m = dt.date.fromisoformat(first_day).strftime("%b")
        if m != last_month and wi > 0:
            x = grid_x + wi * step
            if x < 855:
                lines.append(f'  <text x="{x:.1f}" y="96" fill="{t["muted"]}" font-size="10.5" class="mono">{m}</text>')
        last_month = m

    # Weekday labels
    for row, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = grid_y + row * step + 9.5
        lines.append(f'  <text x="20" y="{y:.1f}" fill="{t["muted"]}" font-size="10" class="mono">{name}</text>')

    # Heatmap cells
    for wi, week in enumerate(weeks):
        x = grid_x + wi * step
        for day in week["contributionDays"]:
            row = day["weekday"]
            y = grid_y + row * step
            lvl = bucket(day["contributionCount"])
            fill = t["levels"][lvl]
            stroke_attr = f' stroke="{t["cell_stroke"]}" stroke-width="0.6"' if lvl == 0 else ""
            lines.append(
                f'  <rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{fill}"{stroke_attr}>'
                f'<title>{day["date"]}: {day["contributionCount"]} contributions</title></rect>'
            )

    # Footer legend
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
    parser.add_argument("--from-json", type=Path, default=None)
    args = parser.parse_args()

    if args.from_json:
        cal = json.loads(args.from_json.read_text())["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    else:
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

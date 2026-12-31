"""
render_track_record.py

Renders output/track_record.json (built by grade_picks.py) into a static
"how good is this actually" results page -- output/track-record.html.
Deliberately a separate page from the main dashboard: this is a
retrospective record (what was picked vs. what happened), not a live
prop-decision tool, and mixing the two would bury the live picks under an
ever-growing history.

Reuses the main dashboard's STYLE/SCRIPT so it doesn't look or behave like
a different site (same masthead, theme toggle and collapsible rows).
Cumulative and per-day results render as plain data tables.
"""

import html
import json
import os

from render_dashboard import FAVICON, SCRIPT, STYLE, _fmt_date, fmt_long_date, fmt_timestamp, masthead_html

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output")
TRACK_RECORD_PATH = os.path.join(OUT_DIR, "track_record.json")

BATTER_COLS = ("AVG", "TB/game")
PITCHER_COLS = ("ERA", "K/start")


def _pct(x, digits=0):
    return f"{x:.{digits}%}" if x is not None else "&ndash;"


def _num(x, digits=2):
    """Fixed decimals so a column of numbers lines up (1.40, not 1.4)."""
    if x is None:
        return "&ndash;"
    try:
        return f"{float(x):.{digits}f}"
    except (TypeError, ValueError):
        return html.escape(str(x))


def _h(text):
    return f'<h3 class="tr-h">{html.escape(text)}</h3>'


def _graded(bucket):
    bucket = bucket or {}
    return (bucket.get("hits") or 0) + (bucket.get("misses") or 0)


def _rate_row(label, bucket, kind):
    bucket = bucket or {}
    games = bucket.get("games", 0)
    if not games:
        return f'<tr><td>{html.escape(label)}</td><td colspan="3" class="sub-cell">No graded games</td></tr>'
    if kind == "batter":
        avg_txt = f"{bucket['avg']:.3f}".lstrip("0") if bucket["avg"] is not None else "&ndash;"
        return f'<tr><td>{html.escape(label)}</td><td class="num">{games:,}</td><td class="num">{avg_txt}</td><td class="num">{_num(bucket["tb_per_game"])}</td></tr>'
    return f'<tr><td>{html.escape(label)}</td><td class="num">{games:,}</td><td class="num">{_num(bucket["era"])}</td><td class="num">{_num(bucket["k_per_game"])}</td></tr>'


def _rate_table(heading, bucket_dict, labels, kind):
    cols = BATTER_COLS if kind == "batter" else PITCHER_COLS
    rows = "".join(_rate_row(label, (bucket_dict or {}).get(key), kind) for label, key in labels)
    return f"""
    <div class="tr-block">{_h(heading)}
    <table class="data"><thead><tr><th>Group</th><th class="num">Games</th><th class="num">{cols[0]}</th><th class="num">{cols[1]}</th></tr></thead>
    <tbody>{rows}</tbody></table></div>
    """


def _signal_examples_html(bucket_dict, labels):
    """
    Player-level detail for the batter trend / batter matchup / pitcher
    form buckets -- these are categorizations (HOT/COLD, favorable/
    unfavorable, dominant/rough), not a graded pick with its own line, so
    there's no hit/miss to show, just who actually landed in each bucket
    and what they did that game.
    """
    rows = []
    for label, key in labels:
        examples = ((bucket_dict or {}).get(key) or {}).get("examples") or []
        if not examples:
            continue
        rows.append(f'<div class="tr-sublabel">{html.escape(label)}</div>')
        for e in examples:
            rows.append(
                f'<div class="grade-row grade-neutral"><span><b>{html.escape(e.get("name") or "?")}</b></span>'
                f'<span>{html.escape(e.get("line") or "")}</span></div>'
            )
    return "".join(rows)


def _game_pick_examples_html(examples):
    examples = examples or []
    if not examples:
        return '<div class="sub">No graded games that day.</div>'
    rows = []
    for e in examples:
        rows.append(
            f'<div class="grade-row grade-{e["outcome"]}">'
            f'<span><b>{html.escape(e["matchup"])}</b>: {html.escape(e["pick"])}</span>'
            f'<span>actual {html.escape(e["actual"])} &middot; {e["outcome"].upper()}</span></div>'
        )
    return "".join(rows)


def _record_row(label, bucket):
    """One line of the summary table: hit rate, W-L, graded count, DNP."""
    bucket = bucket or {}
    graded = _graded(bucket)
    # hit_rate itself is hits/(hits+misses) -- graded picks only, no_data/DNP
    # excluded, so the W-L shown next to it uses that same denominator.
    no_data = bucket.get("no_data") or 0
    if not graded:
        return (
            f'<tr><td>{html.escape(label)}</td><td class="num">&ndash;</td><td class="num">&ndash;</td>'
            f'<td class="num">0</td><td class="num">{no_data or ""}</td></tr>'
        )
    return (
        f'<tr><td>{html.escape(label)}</td><td class="num"><b>{_pct(bucket.get("hit_rate"), 1)}</b></td>'
        f'<td class="num">{bucket.get("hits", 0):,}-{bucket.get("misses", 0):,}</td>'
        f'<td class="num">{graded:,}</td><td class="num">{no_data or ""}</td></tr>'
    )


def _summary_table(source):
    """The headline results for one day, or for every day combined."""
    games = source.get("games") or {}
    rows = (
        _record_row("Top overs", source.get("top_overs"))
        + _record_row("Top unders", source.get("top_unders"))
        + _record_row("Best-prop star", source.get("best_prop_stars"))
        + _record_row("Predicted lean, every player", source.get("matchup_leans"))
        + _record_row("Moneyline", games.get("moneyline"))
        + _record_row("Run line", games.get("run_line"))
        + _record_row("Game total (O/U)", games.get("total"))
    )
    score = games.get("score_accuracy") or {}
    score_html = ""
    if score.get("n"):
        sign = "+" if (score.get("bias") or 0) >= 0 else ""
        score_html = (
            f'<div class="table-note">Projected game total vs actual: mean absolute error '
            f'<b>{_num(score["mae"])} runs</b> over {score["n"]:,} games, bias {sign}{_num(score.get("bias"))}.</div>'
        )
    return f"""
    <table class="data summary-table">
      <thead><tr><th>Pick type</th><th class="num">Hit rate</th><th class="num">W-L</th><th class="num">Graded</th><th class="num">DNP</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
    {score_html}
    """


def _pick_list_html(bucket, key="picks"):
    picks = (bucket or {}).get(key) or []
    if not picks:
        return '<div class="sub">No picks that day.</div>'
    rows = []
    for p in picks:
        actual = p["actual"] if p["actual"] is not None else "DNP"
        role_txt = f'{p["position"]}, {p.get("role", "batter")}' if p.get("position") else p.get("role", "batter")
        rows.append(
            f'<div class="grade-row grade-{p["outcome"]}">'
            f'<span><b>{html.escape(p["name"])}</b> <span class="sub">{html.escape(role_txt)}</span> '
            f'{html.escape(p["category"] or "?")} {p["line"]}</span>'
            f'<span>actual {actual} &middot; {p["outcome"].replace("_", " ").upper()}</span></div>'
        )
    return "".join(rows)


def _game_bucket_row(label, bucket):
    bucket = bucket or {}
    n = bucket.get("n") or 0
    if not n:
        return f'<tr><td>{html.escape(label)}</td><td colspan="2" class="sub-cell">No graded games</td></tr>'
    return f'<tr><td>{html.escape(label)}</td><td class="num">{bucket["hits"]}/{n}</td><td class="num">{_pct(bucket["hit_rate"], 1)}</td></tr>'


def _games_table(heading, games_bucket):
    games_bucket = games_bucket or {}
    labels = [("Moneyline (correct winner)", "moneyline"), ("Run line (spread)", "run_line"), ("Total (over/under)", "total")]
    rows = "".join(_game_bucket_row(label, games_bucket.get(key)) for label, key in labels)
    return f"""
    {_h(heading)}
    <table class="data"><thead><tr><th>Pick</th><th class="num">Record</th><th class="num">Hit rate</th></tr></thead>
    <tbody>{rows}</tbody></table>
    """


def _game_score_examples_html(examples):
    examples = examples or []
    if not examples:
        return '<div class="sub">No graded games that day.</div>'
    rows = []
    for e in examples:
        rows.append(
            f'<div class="grade-row grade-neutral">'
            f'<span><b>{html.escape(e["matchup"])}</b></span>'
            f'<span>projected {e["projected_away"]}&ndash;{e["projected_home"]} &middot; actual {e["actual_away"]}&ndash;{e["actual_home"]}</span></div>'
        )
    return "".join(rows)


def _projection_table(heading, category_stats):
    category_stats = category_stats or {}
    rows = []
    for label, s in sorted(category_stats.items(), key=lambda kv: -(kv[1].get("n") or 0)):
        if not s.get("n"):
            continue
        rows.append(
            f'<tr><td>{html.escape(label)}</td><td class="num">{s["n"]:,}</td>'
            f'<td class="num">{_num(s.get("avg_projected"))}</td><td class="num">{_num(s.get("avg_actual"))}</td>'
            f'<td class="num">{_num(s["mae"])}</td></tr>'
        )
    if not rows:
        return f'{_h(heading)}<div class="sub">No graded projections yet.</div>'
    return f"""
    {_h(heading)}
    <table class="data"><thead><tr><th>Stat</th><th class="num">N</th><th class="num">Avg projected</th><th class="num">Avg actual</th><th class="num">Mean abs. error</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table>
    """


def _projection_examples_html(examples):
    examples = examples or []
    if not examples:
        return '<div class="sub">No graded projections that day.</div>'
    rows = []
    for e in examples:
        role_txt = f'{e["position"]}, {e["role"]}' if e.get("position") else e["role"]
        rows.append(
            f'<div class="grade-row grade-neutral">'
            f'<span><b>{html.escape(e["name"])}</b> <span class="sub">{html.escape(role_txt)}</span> {html.escape(e["category"])}</span>'
            f'<span>projected {e["projected"]} &middot; actual {e["actual"]}</span></div>'
        )
    return "".join(rows)


def _day_has_results(day):
    games = day.get("games") or {}
    return bool(
        _graded(day.get("top_overs")) or _graded(day.get("top_unders")) or _graded(day.get("matchup_leans"))
        or _graded(day.get("best_prop_stars"))
        or any((games.get(k) or {}).get("n") for k in ("moneyline", "run_line", "total"))
        or any((v or {}).get("n") for v in (day.get("projection_accuracy") or {}).values())
    )


def _summary_cell(label, bucket):
    bucket = bucket or {}
    g = _graded(bucket)
    if not g:
        return f'<span class="day-stat"><span class="day-stat-label">{label}</span> &ndash;</span>'
    return f'<span class="day-stat"><span class="day-stat-label">{label}</span> <b>{_pct(bucket.get("hit_rate"))}</b> <span class="sub">{bucket.get("hits", 0)}/{g}</span></span>'


def _day_card_html(day, open_by_default):
    date = day["date"]
    to, tu = day["top_overs"], day["top_unders"]
    ml = day.get("matchup_leans") or {}
    ml_graded = _graded(ml)
    open_attr = " open" if open_by_default else ""
    games = day.get("games") or {}
    return f"""
    <details class="game-card day-card"{open_attr}>
      <summary class="game-summary">
        <span class="matchup-title">{html.escape(fmt_long_date(date))}</span>
        <span class="day-stats">
          {_summary_cell("Overs", to)}{_summary_cell("Unders", tu)}{_summary_cell("Leans", ml)}
        </span>
      </summary>
      <div class="game-body">
        {_summary_table(day)}
        <div class="tr-cols">
          <div>{_h("Top overs")}{_pick_list_html(to)}</div>
          <div>{_h("Top unders")}{_pick_list_html(tu)}</div>
        </div>
        <div class="tr-cols">
          <div>{_rate_table("Batter trend (every flagged batter)", day.get("batter_trend"), [("HOT", "hot"), ("COLD", "cold"), ("NEUTRAL", "neutral")], "batter")}
          {_signal_examples_html(day.get("batter_trend"), [("HOT", "hot"), ("COLD", "cold")])}</div>
          <div>{_rate_table("Batter matchup edge", day.get("batter_matchup"), [("Favorable", "favorable"), ("Unfavorable", "unfavorable"), ("Neutral", "neutral")], "batter")}
          {_signal_examples_html(day.get("batter_matchup"), [("Favorable", "favorable"), ("Unfavorable", "unfavorable")])}</div>
        </div>
        <div class="tr-cols">
          <div>{_rate_table("Pitcher form trend", day.get("pitcher_form"), [("Dominant", "dominant"), ("Rough", "rough"), ("Neutral", "neutral")], "pitcher")}
          {_signal_examples_html(day.get("pitcher_form"), [("Dominant", "dominant"), ("Rough", "rough")])}</div>
          <div>{_games_table("Game picks", games)}</div>
        </div>
        <div class="tr-cols">
          <div>{_h("Moneyline picks")}{_game_pick_examples_html((games.get("moneyline") or {}).get("examples"))}</div>
          <div>{_h("Run line picks")}{_game_pick_examples_html((games.get("run_line") or {}).get("examples"))}</div>
        </div>
        <div class="tr-cols">
          <div>{_h("Total (O/U) picks")}{_game_pick_examples_html((games.get("total") or {}).get("examples"))}</div>
          <div>{_h("Projected score vs actual")}{_game_score_examples_html(games.get("score_examples"))}</div>
        </div>
        {_h(f"Predicted-lean picks: {_pct(ml.get('hit_rate'))} ({ml.get('hits', 0)}/{ml_graded}), biggest hits and misses")}
        {_pick_list_html(day.get("matchup_leans"), key="examples")}
        {_h("Best-prop star picks")}
        {_pick_list_html(day.get("best_prop_stars"), key="examples")}
        <div class="tr-cols">
          <div>{_projection_table("Projected stat vs actual, by category", day.get("projection_accuracy"))}</div>
          <div>{_h("Biggest single-player projection misses")}{_projection_examples_html(day.get("projection_examples"))}</div>
        </div>
      </div>
    </details>
    """


PAGE_STYLE = """
<style>
  .tr-h { font-size: 13px; font-weight: 700; margin: 18px 0 6px; }
  .tr-sublabel { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-muted); margin: 10px 0 2px; }
  .tr-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 0 32px; }
  .tr-cols > div { min-width: 0; }
  .tr-block { min-width: 0; }
  .summary-table { max-width: 640px; }
  .day-card .game-body { padding-top: 10px; }
  .day-stats { display: flex; gap: 18px; font-size: 12.5px; flex-wrap: wrap; }
  .day-stat-label { color: var(--text-muted); margin-right: 2px; }
  .gap-note { color: var(--text-muted); font-size: 12.5px; padding: 10px 14px; border: 1px solid var(--border); border-top: none; background: var(--surface-1); }
  @media (max-width: 720px) {
    .tr-cols { grid-template-columns: 1fr; }
    .day-stats { gap: 12px; width: 100%; }
    table.data { font-size: 12px; }
    table.data th { white-space: normal; }
    table.data td, table.data th { padding-left: 4px; padding-right: 4px; }
    .day-card .game-body { padding-left: 10px; padding-right: 10px; }
  }
</style>
"""


def render_html():
    if os.path.exists(TRACK_RECORD_PATH):
        with open(TRACK_RECORD_PATH) as f:
            record = json.load(f)
    else:
        record = {"days": {}, "cumulative": {}, "updated_at": None}

    all_days = sorted(record.get("days", {}).values(), key=lambda d: d["date"], reverse=True)
    # Days with nothing graded (off days, the offseason) used to each get a
    # full card of empty tables; they're listed as one line instead.
    days = [d for d in all_days if _day_has_results(d)]
    empty_days = [d["date"] for d in all_days if not _day_has_results(d)]
    cum = record.get("cumulative") or {}

    if not days:
        body = '<div class="empty">No days graded yet. Results appear here the morning after each slate is final.</div>'
    else:
        body = "".join(_day_card_html(d, open_by_default=(i == 0)) for i, d in enumerate(days))
    gap_html = ""
    if empty_days:
        first, last = min(empty_days), max(empty_days)
        span = _fmt_date(first) if first == last else f"{_fmt_date(first)} to {_fmt_date(last)}"
        gap_html = f'<div class="gap-note">{len(empty_days)} more day(s) with no graded games ({span}) not shown.</div>'

    range_txt = ""
    if days:
        range_txt = f" &middot; {_fmt_date(days[-1]['date'])} to {_fmt_date(days[0]['date'])}, {days[0]['date'][:4]}"

    cum_rates = f"""
    <div class="tr-cols">
      <div>{_rate_table("Batter trend going into the game", cum.get("batter_trend"), [("HOT", "hot"), ("COLD", "cold"), ("NEUTRAL", "neutral")], "batter")}</div>
      <div>{_rate_table("Batter platoon matchup edge", cum.get("batter_matchup"), [("Favorable", "favorable"), ("Unfavorable", "unfavorable"), ("Neutral", "neutral")], "batter")}</div>
    </div>
    <div class="tr-cols">
      <div>{_rate_table("Pitcher form trend", cum.get("pitcher_form"), [("Dominant", "dominant"), ("Rough", "rough"), ("Neutral", "neutral")], "pitcher")}</div>
      <div></div>
    </div>
    {_projection_table("Projected stat vs actual, by category", cum.get("projection_accuracy"))}
    """
    updated = fmt_timestamp(record.get("updated_at"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>MLB Player Props: track record</title>
{FAVICON}
{STYLE}
{PAGE_STYLE}
</head>
<body>
  <div class="page">
    {masthead_html("track")}
    <div class="page-head">
      <h1>Track record</h1>
      <div class="meta">{len(days)} slates graded{range_txt} &middot; updated {html.escape(updated)}</div>
      <p class="lede">Every pick and signal from the dashboard, graded against final box scores. Hit rate counts graded picks only; DNP means the player did not appear.</p>
    </div>

    <div class="section-label">All graded days</div>
    {_summary_table(cum)}
    {cum_rates}

    <div class="section-label">Day by day</div>
    {body}
    {gap_html}
    <p class="site-link" style="text-align:center;font-size:13px;color:var(--text-muted);margin:28px 0 8px">Made by <a href="https://joshuamoy.com/" target="_blank" rel="noopener">Joshua Moy</a></p>
  </div>
{SCRIPT}
</body>
</html>"""


def run():
    os.makedirs(OUT_DIR, exist_ok=True)
    html_path = os.path.join(OUT_DIR, "track-record.html")
    with open(html_path, "w") as f:
        f.write(render_html())
    print(f"Wrote track record page to {html_path}")


if __name__ == "__main__":
    run()

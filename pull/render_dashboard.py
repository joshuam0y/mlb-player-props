"""
render_dashboard.py

Renders the report dict from build_props.py into a single static HTML
dashboard (output/index.html). No JS framework/build step -- plain HTML +
a small amount of vanilla JS for client-side filtering, inline CSS custom
properties, light+dark mode (auto via OS preference, or a manual toggle
that overrides it, persisted in localStorage).

Written for a casual sportsbook user, not a sabermetrician: stat names are
spelled out (Total Bases, not TB), advanced/jargon terms (ERA, WHIP, BABIP)
get a one-line plain-English explanation in the Glossary panel instead of
being assumed knowledge, and every prop category shows the plain hit-rate
at common lines ("went over 1.5 total bases in 8 of the last 10 games")
rather than a raw stat dump -- this project doesn't pull real sportsbook
lines (see README), so that hit-rate is what you compare against whatever
number FanDuel/Sleeper shows you, not a claim that we know their line.

Layout: text masthead (masthead_html), a ruled summary-number strip, a collapsed Injury
Report, collapsed Top Overs/Top Unders leaderboards (batters AND
pitchers), a filter toolbar (date / batter-or-pitcher / prop category /
team-or-player search / confirmed-only), then games grouped by date as
collapsible cards -- today's games open by default, later dates collapsed.
Each player row expands (click the row) into a per-category prop
breakdown with a recent-games bar chart: a dashed line marks the common
betting line for that category, bars are green/red for over/under it, and
hovering a bar shows the exact number and date.

`output/notes.md`, if present, is read (never written) and rendered as a
"Notes" panel -- a spot for manually-pasted expert-consensus takes that
survives regeneration because this script never touches that file.
"""

import html
import os
import re
from datetime import datetime
from itertools import groupby

NOTES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output", "notes.md")

STYLE = """
<style>
  :root {
    color-scheme: light;
    --surface-1: #ffffff; --surface-2: #f5f5f2; --surface-3: #ededea;
    --text-primary: #161616; --text-secondary: #474747; --text-muted: #737373;
    --gridline: #e3e3df; --border: #d4d4cf;
    --status-good: #1d7a3a; --status-warning: #a86400; --status-serious: #b4481f; --status-critical: #b42318;
    --badge-neutral-bg: #ededea; --badge-neutral-text: #474747;
    --series-1: #16457a; --series-1-bg: rgba(22,69,122,0.08);
    --header-grad: #16457a;
    --shadow: none;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      color-scheme: dark;
      --surface-1: #1c1c1c; --surface-2: #131313; --surface-3: #262626;
      --text-primary: #ededed; --text-secondary: #b8b8b8; --text-muted: #8c8c8c;
      --gridline: #2e2e2e; --border: #3d3d3d;
      --status-good: #57b56f; --status-warning: #d9a03a; --status-serious: #e07a4f; --status-critical: #e8665c;
      --badge-neutral-bg: #2a2a2a; --badge-neutral-text: #b8b8b8;
      --series-1: #7fb0e3; --series-1-bg: rgba(127,176,227,0.12);
      --header-grad: #1f3d5e;
      --shadow: none;
    }
  }
  :root[data-theme="dark"] {
    color-scheme: dark;
    --surface-1: #1c1c1c; --surface-2: #131313; --surface-3: #262626;
    --text-primary: #ededed; --text-secondary: #b8b8b8; --text-muted: #8c8c8c;
    --gridline: #2e2e2e; --border: #3d3d3d;
    --status-good: #57b56f; --status-warning: #d9a03a; --status-serious: #e07a4f; --status-critical: #e8665c;
    --badge-neutral-bg: #2a2a2a; --badge-neutral-text: #b8b8b8;
    --series-1: #7fb0e3; --series-1-bg: rgba(127,176,227,0.12);
    --header-grad: #1f3d5e;
    --shadow: none;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--surface-2); color: var(--text-primary);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 14px; line-height: 1.4; font-variant-numeric: tabular-nums;
    border-top: 3px solid var(--series-1);
  }
  a { color: var(--series-1); }
  .page { max-width: 1120px; margin: 0 auto; padding: 0 20px 80px; }

  /* Site masthead: plain text nav on the page background, one thin rule
     underneath. Shared by all three pages via masthead_html(). */
  .masthead {
    display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap;
    gap: 6px 20px; padding: 12px 0 10px; border-bottom: 1px solid var(--border);
  }
  .brand-name { font-weight: 700; font-size: 15px; color: var(--text-primary); text-decoration: none; letter-spacing: -0.01em; }
  .brand-tag { color: var(--text-muted); font-size: 12.5px; margin-left: 10px; }
  .masthead-nav { display: flex; align-items: baseline; gap: 18px; font-size: 13px; }
  .masthead-nav a { color: var(--text-secondary); text-decoration: none; padding-bottom: 2px; border-bottom: 2px solid transparent; }
  .masthead-nav a:hover { color: var(--text-primary); }
  .masthead-nav a.active { color: var(--text-primary); font-weight: 600; border-bottom-color: var(--series-1); }
  .theme-toggle {
    background: none; color: var(--text-secondary); border: 1px solid var(--border);
    border-radius: 3px; padding: 2px 8px; font-size: 12px; cursor: pointer; font-family: inherit;
  }
  .theme-toggle:hover { color: var(--text-primary); border-color: var(--text-muted); }
  .page-head { padding: 22px 0 4px; }
  .page-head h1 { font-size: 26px; line-height: 1.15; margin: 0; font-weight: 700; letter-spacing: -0.015em; }
  .page-head .meta { color: var(--text-muted); font-size: 13px; margin-top: 4px; }
  .page-head .lede { color: var(--text-secondary); font-size: 14px; margin: 8px 0 0; max-width: 720px; }
  @media (max-width: 640px) {
    .page { padding: 0 14px 80px; }
    .brand-tag { display: none; }
    .masthead-nav { gap: 14px; }
    .page-head h1 { font-size: 22px; }
  }

  .notes {
    background: var(--surface-1); border: 1px solid var(--border); border-radius: 3px;
    padding: 12px 14px; margin: 14px 0; font-size: 13px; color: var(--text-secondary); white-space: pre-wrap;
  }

  /* Summary numbers as one ruled strip, not a row of floating cards. */
  .stat-row {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 0;
    margin: 16px 0; border-top: 2px solid var(--text-primary); border-bottom: 1px solid var(--border);
  }
  .stat-tile { padding: 10px 14px 10px 0; }
  .stat-value { font-size: 24px; font-weight: 600; line-height: 1.1; letter-spacing: -0.01em; }
  .stat-label { font-size: 12px; color: var(--text-muted); margin-top: 3px; }
  @media (max-width: 640px) {
    .stat-row { grid-template-columns: repeat(3, 1fr); }
    .stat-value { font-size: 20px; }
  }

  .section-label {
    font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
    color: var(--text-primary); margin: 26px 0 8px; padding-bottom: 5px; border-bottom: 2px solid var(--text-primary);
  }
  /* Offseason / no-slate state */
  .empty-state { margin: 8px 0 0; }
  .empty-state h2 { font-size: 17px; margin: 0 0 4px; }
  .empty-state p { color: var(--text-secondary); margin: 0 0 6px; max-width: 680px; }
  table.data td.num, table.data th.num { text-align: right; }
  table.data td:first-child { color: var(--text-primary); }
  table.data td.sub-cell { color: var(--text-muted); }
  .table-note { color: var(--text-muted); font-size: 12px; margin-top: 6px; }

  .toolbar {
    position: sticky; top: 0; z-index: 5; display: flex; gap: 10px; flex-wrap: wrap; align-items: center;
    background: var(--surface-2); padding: 10px 0 14px; border-bottom: 1px solid var(--gridline); margin-bottom: 16px;
  }
  .toolbar select, .toolbar input[type="text"] {
    background: var(--surface-1); color: var(--text-primary); border: 1px solid var(--border);
    border-radius: 3px; padding: 7px 10px; font-size: 13px; font-family: inherit;
  }
  .toolbar input[type="text"] { min-width: 200px; }
  .toolbar label { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text-secondary); }
  .toolbar .count { font-size: 12px; color: var(--text-muted); margin-left: auto; }

  .date-heading {
    font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
    color: var(--text-primary); margin: 26px 0 0; padding-bottom: 5px; border-bottom: 2px solid var(--text-primary);
  }
  .date-heading:first-child { margin-top: 0; }
  .date-count { font-weight: 400; color: var(--text-muted); text-transform: none; letter-spacing: 0; margin-left: 6px; }

  details.game-card {
    /* No overflow:hidden here -- it would establish a clipping scroll
       container that breaks position:sticky on the summary below. Corners
       are rounded on the summary/body directly instead. */
    background: var(--surface-1); border: 1px solid var(--border); border-top: none; border-radius: 0;
  }
  details.game-card[open] { margin: 0 0 12px; border-top: 1px solid var(--border); }
  details.game-card[open] + details.game-card { border-top: 1px solid var(--border); }
  details.game-card:not([open]) summary.game-summary { border-radius: 0; }
  summary.game-summary:hover { background: var(--surface-2); }
  details.game-card[open] summary { border-bottom: 1px solid var(--gridline); }
  summary.game-summary {
    cursor: pointer; padding: 10px 14px; display: flex; justify-content: space-between;
    align-items: center; flex-wrap: wrap; gap: 8px; list-style: none;
    /* Sticky while a card is open and scrolled into -- the whole point of
       an open game card is its (long) body, so without this, closing it
       again meant scrolling all the way back up to find the header.
       top is the *toolbar's own height* (syncStickyOffset in SCRIPT below
       sets --sticky-offset), not 0 -- the toolbar above is ALSO sticky at
       top:0 with a higher z-index, so stacking both at top:0 let the
       toolbar paint over this summary's own title/score instead of
       sitting above it. Falls back to 0px on pages with no toolbar. */
    position: sticky; top: var(--sticky-offset, 0px); z-index: 3; background: var(--surface-1); border-radius: 0;
  }
  summary.game-summary::-webkit-details-marker, summary.picks-summary::-webkit-details-marker { display: none; }
  summary.game-summary::before, summary.picks-summary::before {
    content: ""; display: inline-block; width: 0; height: 0; margin-right: 10px; flex-shrink: 0;
    border-top: 4px solid transparent; border-bottom: 4px solid transparent;
    border-left: 5px solid var(--text-muted);
  }
  details[open] summary.game-summary::before, details[open] summary.picks-summary::before { transform: rotate(90deg); }
  .matchup-title { font-size: 14.5px; font-weight: 600; margin-right: auto; }
  /* Always its own full-width row (like .game-line below) with nowrap +
     ellipsis, so time/status/venue truncate instead of wrapping onto a
     second line -- min-width:0 is required here because it's a flex item:
     without it, flexbox's default min-width:auto floors its shrink at the
     full (nowrap) text width, and the ellipsis never gets a chance to
     engage. */
  .game-meta {
    color: var(--text-muted); font-size: 12px; width: 100%; min-width: 0;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .game-line { color: var(--text-secondary); font-size: 12.5px; width: 100%; margin-top: 4px; }
  .proj-score { font-weight: 600; color: var(--text-primary); }
  .proj-picks { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: var(--text-secondary); margin-top: 3px; }
  .proj-picks b { color: var(--text-primary); }
  .summary-flags { display: flex; gap: 6px; flex-wrap: wrap; }
  .game-body { padding: 4px 16px 16px; border-radius: 0 0 3px 3px; overflow: hidden; }

  .teams { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 8px; }
  /* Below 720px, side-by-side becomes stacked -- both teams' full batter
     tables one after another is roughly double the scroll of the desktop
     layout for the exact same content, which reads as a very long scroll
     to get through one game. team-tabs (below) shows only one team's
     column at a time on mobile instead, same "one thing expanded" idea
     already used for game cards themselves; desktop keeps the side-by-
     side layout untouched since there's no scroll problem to fix there. */
  .team-tabs { display: none; gap: 8px; margin-top: 8px; }
  @media (max-width: 720px) {
    .teams { grid-template-columns: 1fr; }
    .team-tabs { display: flex; }
    .teams[data-active-side="away"] .team-col[data-side="home"] { display: none; }
    .teams[data-active-side="home"] .team-col[data-side="away"] { display: none; }
  }
  .team-tab {
    flex: 1; padding: 8px 10px; border-radius: 3px; border: 1px solid var(--border);
    background: var(--surface-2); color: var(--text-secondary); font-family: inherit;
    font-size: 12.5px; font-weight: 600; cursor: pointer; text-align: center;
  }
  .team-tab.active { background: var(--series-1); color: #fff; border-color: var(--series-1); }
  .headline-mobile-only { display: none; }
  .team-col { border-top: 1px solid var(--gridline); padding-top: 10px; }
  .table-scroll { overflow-x: auto; -webkit-overflow-scrolling: touch; }

  /* Below 640px, a 5-column batter table has no honest way to fit --
     shrinking columns squeezes "Recent form" into an unreadable ribbon,
     and letting the table scroll horizontally (an earlier attempt) just
     hid that same column off-screen, leaving a tall, apparently-empty gray
     row with no visible hint there was more to see. A real per-player CARD
     (each cell stacked full-width, relabeled via ::before since the column
     headers no longer apply) is the only version of this that's actually
     readable on a phone -- the same pattern MLB.com's own mobile boxscore
     uses instead of a cramped table. */
  @media (max-width: 640px) {
    .table-scroll { overflow-x: visible; }
    .table-scroll table { min-width: 0; }
    .col-news { display: none; }
    .headline-mobile-only { display: block; margin-bottom: 8px; }
    .batter-block table, .batter-block tbody { display: block; width: 100%; }
    .batter-block thead { display: none; }
    .batter-block tr.player-row {
      display: block; border: 1px solid var(--border); border-radius: 3px;
      padding: 10px 12px; margin-bottom: 8px; background: var(--surface-1) !important;
    }
    .batter-block tr.prop-detail { display: block; }
    .batter-block td { display: block; padding: 3px 0; border: none; }
    .batter-block td[data-label]::before {
      content: attr(data-label); display: block; font-size: 9.5px; font-weight: 700;
      color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.03em;
    }
    .batter-block td[data-label="Batter"]::before,
    .batter-block td[data-label="Order"]::before { content: none; }
    .batter-block td[data-label="Order"] { display: inline; margin-right: 6px; font-weight: 700; color: var(--text-muted); }
    .batter-block td[data-label="Batter"] { display: inline; }
    .batter-block td[data-label="Flags"]:empty { display: none; }
    /* .batter-block td's own display:block above outranks the plain
       .col-news rule (higher specificity), so it has to be re-stated here
       against the actual cell selector to still take effect. */
    .batter-block td.col-news { display: none; }
  }
  /* Every collapsed game card's summary still renders its full projected
     picks (the whole point is browsing today's picks without opening each
     game) -- on a phone, the confidence percentage and venue are the least
     essential parts of that line and the first things pushing a pick onto
     its own extra wrapped line. Trimming them (not the actual pick/team/
     line, which stays) keeps every collapsed card shorter without losing
     the "at a glance" picks themselves. */
  @media (max-width: 640px) {
    .pick-pct, .game-venue { display: none; }
    .proj-picks { gap: 8px 12px; }
  }
  .team-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-weight: 600; font-size: 14px; margin-bottom: 2px; }
  .team-form { margin-bottom: 8px; }
  .team-form:empty { display: none; }
  .team-ai-summary {
    background: var(--surface-2); border-radius: 3px; padding: 8px 10px; margin-bottom: 10px;
    font-size: 12px; line-height: 1.45; color: var(--text-secondary);
  }
  .team-ai-summary b { color: var(--text-primary); }
  /* Flags are small outlined labels, not filled pills: color carries the
     meaning (green = favorable/hit, red = unfavorable/miss, amber =
     injury/streak, gray = neutral), and only graded results (HIT/MISS)
     and alerts get a solid fill so they stand out from pre-game context. */
  .badge {
    display: inline-flex; align-items: center; gap: 4px; font-size: 10px; font-weight: 600;
    letter-spacing: 0.03em; padding: 0 4px; border-radius: 2px; line-height: 16px; white-space: nowrap;
    border: 1px solid currentColor; background: transparent;
  }
  .badge-confirmed, .badge-matchup { color: var(--series-1); }
  .badge-projected, .badge-dnp, .badge-caveat { color: var(--text-muted); border-color: var(--border); }
  .badge-hot { color: var(--status-good); }
  .badge-cold { color: var(--status-critical); }
  .badge-injury, .badge-streak { color: var(--status-warning); }
  .badge-hit { background: var(--status-good); border-color: var(--status-good); color: var(--surface-1); }
  .badge-miss { background: var(--status-critical); border-color: var(--status-critical); color: var(--surface-1); }
  .badge-alert, .badge-favorite { background: var(--status-critical); border-color: var(--status-critical); color: var(--surface-1); }
  .game-time { font-variant-numeric: tabular-nums; }
  .pitcher-row { cursor: pointer; }
  .pitcher-line { font-size: 13px; margin-bottom: 4px; color: var(--text-secondary); }
  .pitcher-line b { color: var(--text-primary); }
  .team-summary { list-style: disc; margin: 0 0 8px; padding-left: 18px; font-size: 12.5px; color: var(--text-secondary); }
  .team-summary li { margin-bottom: 3px; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th { text-align: left; color: var(--text-muted); font-weight: 600; font-size: 11px; padding: 5px 6px; border-bottom: 1px solid var(--text-muted); white-space: nowrap; }
  td { padding: 6px; border-bottom: 1px solid var(--gridline); vertical-align: top; }
  tbody tr:last-child td { border-bottom: none; }
  tbody tr.player-row td { border-top: 1px solid var(--gridline); }
  tr.player-row { cursor: pointer; }
  tr.player-row:hover { background: var(--series-1-bg); }
  .name-cell { font-weight: 600; }
  /* Fetched straight from MLB's own CDN by permanent player id (see
     _player_photo_html()'s own comment) -- never cached or stored here,
     so a trade never leaves a stale photo behind. */
  .player-photo {
    width: 24px; height: 24px; border-radius: 50%; object-fit: cover;
    vertical-align: middle; margin-right: 6px; background: var(--surface-3); flex: none;
  }
  /* best_prop_star() in build_props.py -- one player per team side, batter
     or pitcher, with the single strongest pre-game Best prop signal. */
  .star-badge { color: #c58a00; font-size: 12px; vertical-align: middle; }
  /* User-toggled favorite -- a heart, not a star, so it's never visually
     confused with the model's own read-only "Best prop" star badge above. */
  .favorite-toggle {
    background: none; border: none; cursor: pointer; font-size: 15px; padding: 0 3px;
    color: var(--text-muted); line-height: 1; vertical-align: middle;
  }
  .favorite-toggle.active { color: var(--status-critical); }
  #favorites-btn {
    position: fixed; bottom: 20px; right: 20px; z-index: 50;
    background: var(--surface-1); color: var(--text-primary); border: 1px solid var(--text-muted); border-radius: 3px;
    padding: 6px 10px; font-weight: 600; font-size: 12.5px; cursor: pointer; font-family: inherit;
  }
  #favorites-panel {
    position: fixed; bottom: 58px; right: 20px; z-index: 50; width: 320px; max-height: 60vh;
    overflow-y: auto; background: var(--surface-1); border: 1px solid var(--border);
    border-radius: 3px; box-shadow: 0 4px 18px rgba(0,0,0,0.14); padding: 10px; display: none;
  }
  #favorites-panel.open { display: block; }
  #favorites-panel .picks-heading { margin: 2px 6px 8px; }
  .favorite-item { padding: 8px 6px; border-bottom: 1px solid var(--gridline); cursor: pointer; font-size: 13px; }
  .favorite-item:last-child { border-bottom: none; }
  .favorite-item:hover { background: var(--surface-2); }
  .favorite-item .sub { color: var(--text-secondary); font-size: 11.5px; }
  .favorite-item-missing { cursor: default; color: var(--text-muted); }
  .favorite-item-remove {
    float: right; background: none; border: none; color: var(--text-muted); cursor: pointer; font-size: 12px;
  }
  .favorite-empty { color: var(--text-muted); font-size: 13px; padding: 8px 6px; }
  @media (max-width: 640px) {
    #favorites-panel { left: 12px; right: 12px; width: auto; bottom: 52px; }
    #favorites-btn { right: 12px; bottom: 12px; }
  }

  #newDataBanner {
    position: fixed; top: 0; left: 0; right: 0; z-index: 100;
    display: flex; justify-content: center; align-items: center; gap: 12px;
    background: var(--header-grad); color: #fff; padding: 10px 16px;
    font-size: 13px; font-weight: 600;
  }
  #newDataBanner button {
    background: rgba(255,255,255,0.18); color: #fff; border: 1px solid rgba(255,255,255,0.35);
    border-radius: 3px; padding: 5px 14px; font-size: 12.5px; font-weight: 700;
    cursor: pointer; font-family: inherit;
  }
  #newDataBanner button:hover { background: rgba(255,255,255,0.28); }
  #newDataBanner .dismiss { background: none; border: none; color: rgba(255,255,255,0.75); font-size: 16px; padding: 0 4px; }
  /* Live-tracker highlights the batter/pitcher currently in the game --
     set/cleared by highlightActivePlayers() every poll, matched against
     these rows by the same person id the boxscore uses. A tinted row
     background plus a plain colored text label next to the name -- NOT
     another rounded .badge pill -- so "who's up right now" reads as a
     highlight on the row itself, distinct from the HOT/COLD/matchup
     bubbles rather than just one more bubble among them. */
  tr.player-row.is-batting { background: rgba(29,122,58,0.10); }
  tr.player-row.is-ondeck { background: rgba(168,100,0,0.08); }
  tr.player-row.is-batting td.name-cell, tr.player-row.is-ondeck td.name-cell { font-weight: 700; }
  .live-tag-text {
    margin-left: 6px; font-size: 10px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em;
  }
  tr.player-row.is-batting .live-tag-text { color: var(--status-good); }
  tr.player-row.is-ondeck .live-tag-text { color: var(--status-warning); }
  .pitcher-line.is-pitching { font-weight: 700; color: var(--text-primary); }
  .pitcher-line.is-pitching .live-tag-text { color: var(--status-good); }
  .expand-arrow {
    display: inline-block; width: 0; height: 0; margin-right: 6px; vertical-align: middle;
    border-top: 3px solid transparent; border-bottom: 3px solid transparent;
    border-left: 4px solid var(--text-muted);
  }
  .sub { color: var(--text-muted); font-size: 11px; }
  .headline-link { color: var(--series-1); text-decoration: none; font-size: 11px; }
  .headline-link:hover { text-decoration: underline; }
  .empty { color: var(--text-muted); font-size: 13px; padding: 16px 0; }

  /* Relief pitchers / pinch-hitters / defensive subs never get a table row
     of their own -- only players with a prop projection (the confirmed/
     projected lineup + probable starter) do. Rather than silently drop
     their live stats, updatePlayerBoxScores() appends a compact line here
     for anyone who shows up in the live boxscore without one -- no props
     for them (nothing was projected), just their actual line. */
  .subs-list:empty { display: none; }
  .subs-list { margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--border); }
  .subs-list-heading { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 6px; }
  /* Pitching always listed before Batting (upsertSubLine creates both up
     front, in this order); a group with nobody in it yet (e.g. no pinch
     hitters used, only relievers) just hides instead of showing an empty
     heading. */
  .subs-group:not(:has(.sub-player-line)) { display: none; }
  .subs-group + .subs-group { margin-top: 10px; }
  .subs-group-heading { font-size: 10.5px; font-weight: 600; color: var(--text-muted); margin-bottom: 6px; }
  .sub-player-line { margin-bottom: 8px; }
  .sub-player-name { font-size: 12.5px; font-weight: 600; margin-bottom: 4px; }
  .sub-player-name .sub { font-weight: 400; }

  .boxscore-line:empty { display: none; }
  .boxscore-line {
    background: var(--surface-1); border: 1px solid var(--gridline); border-radius: 2px;
    padding: 6px 8px; margin-bottom: 6px; max-width: 220px;
  }
  .bx-header { margin-bottom: 6px; display: flex; align-items: center; gap: 6px; }
  .bx-volume { font-size: 11px; color: var(--text-muted); }
  .bx-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px 4px; text-align: center; }
  .bx-grid + .bx-grid { margin-top: 6px; }
  .bx-stat { display: flex; flex-direction: column; align-items: center; }
  .bx-stat b { font-size: 13.5px; line-height: 1.15; }
  .bx-stat small { font-size: 9px; color: var(--text-muted); letter-spacing: 0.03em; }
  .badge-live { background: var(--status-critical); border-color: var(--status-critical); color: var(--surface-1); }
  .badge-final { color: var(--text-muted); border-color: var(--border); }

  /* Client-side live tracker (live_tracker in SCRIPT below) -- populated by
     polling MLB's own live-feed API directly from the browser, not by our
     periodic build pipeline, so it can update on a ~30s cadence instead of
     waiting on the next scheduled sync. Empty (and hidden) until JS fills
     it in for a game that's actually in progress.

     Split into two containers, not one: .live-tracker lives in <summary>
     (sticky + visible even collapsed) and is deliberately kept SHORT --
     score/inning/diamond/count/win-prob only. The heavier detail (strike
     zone, full matchup, pitch-by-pitch, recent notable event) lives in
     .live-detail inside the card body instead. A sticky element with the
     full detail's height (400px+) would sit pinned over the lineup table
     as you scroll past it, hiding whatever scrolled up underneath -- this
     way only the genuinely short summary strip ever gets pinned. */
  .live-tracker:empty, .live-detail:empty { display: none; }
  .live-tracker, .live-detail {
    width: 100%; padding: 12px 14px; border-radius: 3px;
    background: var(--surface-2); border: 1px solid var(--border); font-size: 12.5px;
  }
  .live-tracker { margin-top: 8px; }
  .live-detail { margin-bottom: 14px; }
  .live-top-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
  .live-score-line { font-weight: 700; font-size: 19px; letter-spacing: -0.02em; }
  .live-inning { color: var(--text-secondary); white-space: nowrap; font-weight: 600; }
  .live-updated { color: var(--text-muted); font-size: 10.5px; margin-left: auto; white-space: nowrap; }

  .live-field-row { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  .live-state-panel {
    display: flex; flex-direction: column; align-items: center; gap: 6px;
    background: var(--surface-1); border: 1px solid var(--border); border-radius: 3px;
    padding: 8px 12px; flex: none;
  }
  /* A thin outlined diamond path (the infield), not a filled background --
     a filled dirt-colored diamond behind similarly-sized base markers just
     blended into one cluttered shape instead of reading as "3 bases on a
     field." */
  .diamond { position: relative; width: 42px; height: 42px; flex: none; }
  .diamond::before {
    content: ""; position: absolute; top: 3px; left: 3px; right: 3px; bottom: 3px;
    border: 1.5px solid var(--border); transform: rotate(45deg);
  }
  .diamond .base {
    position: absolute; width: 11px; height: 11px; border: 2px solid var(--text-muted);
    background: var(--surface-2); transform: rotate(45deg); z-index: 1; box-sizing: border-box;
  }
  .diamond .base-2b { top: -3px; left: 15.5px; }
  .diamond .base-3b { top: 15.5px; left: -3px; }
  .diamond .base-1b { top: 15.5px; left: 34px; }
  .diamond .base-occupied { background: var(--status-warning); border-color: var(--status-warning); }
  .live-count-outs { display: flex; align-items: center; gap: 8px; }
  .live-count { font-variant-numeric: tabular-nums; font-weight: 700; color: var(--text-primary); white-space: nowrap; font-size: 13px; }
  .live-outs { display: inline-flex; gap: 3px; align-items: center; }
  .out-dot { width: 9px; height: 9px; border-radius: 50%; border: 1.5px solid var(--status-warning); display: inline-block; }
  .out-dot-filled { background: var(--status-warning); }

  /* Win probability: a statistical estimate from the live score/inning/
     outs/baserunner state (computeWinProbability in SCRIPT below), not a
     guarantee -- labeled "Est." throughout so it doesn't read as more
     certain than it is. */
  .wp-panel { display: flex; flex-direction: column; gap: 4px; min-width: 140px; flex: 1 1 140px; }
  .wp-panel-label { font-size: 9.5px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .wp-bar { display: flex; height: 8px; border-radius: 3px; overflow: hidden; background: var(--surface-3); }
  .wp-bar-away { background: var(--text-muted); }
  .wp-bar-home { background: var(--series-1); }
  .wp-teams { display: flex; justify-content: space-between; font-size: 11px; color: var(--text-secondary); white-space: nowrap; }
  .wp-teams b { color: var(--text-primary); }

  .sz-panel { display: flex; flex-direction: column; align-items: center; gap: 4px; flex: none; }
  .sz-panel-label { font-size: 9.5px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .strike-zone { flex: none; border-radius: 3px; }
  .sz-bg { fill: var(--surface-1); stroke: var(--border); stroke-width: 1; }
  .sz-zone { fill: rgba(127,127,127,0.06); stroke: var(--text-secondary); stroke-width: 1.75; }
  .pitch-dot-num { font-size: 8px; font-weight: 700; fill: white; pointer-events: none; }
  .pitch-dot { stroke: var(--surface-1); stroke-width: 1.5; }
  /* fill colors the SVG pitch-location dots; background colors the same
     classes reused as small HTML dots in the pitch-by-pitch list below --
     harmless on the element type that doesn't use it. */
  .pitch-dot-ball { fill: var(--series-1); background: var(--series-1); }
  .pitch-dot-strike { fill: var(--status-critical); background: var(--status-critical); }
  .pitch-dot-inplay { fill: var(--status-good); background: var(--status-good); }
  .pitch-dot-other { fill: var(--text-muted); background: var(--text-muted); }
  /* The most recent pitch's ring highlight -- a real CSS class, not the
     inline stroke="var(--text-primary)" SVG presentation attribute this
     used to be: presentation attributes take a literal <paint> value, not
     a CSS custom property, so that never actually resolved and every dot
     silently fell back to .pitch-dot's own thin stroke above (the larger
     radius was the only visible difference). */
  .pitch-dot-current { stroke: var(--text-primary); stroke-width: 2; }

  .pitch-seq { margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--border); display: flex; flex-direction: column; gap: 4px; }
  .pitch-seq-heading { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 2px; }
  .pitch-seq-row { display: flex; align-items: center; gap: 7px; font-size: 12px; color: var(--text-secondary); }
  .pitch-seq-num { color: var(--text-muted); font-variant-numeric: tabular-nums; width: 14px; flex: none; text-align: right; }
  .pitch-seq-dot { width: 9px; height: 9px; border-radius: 50%; flex: none; }
  .pitch-seq-speed { font-weight: 600; color: var(--text-primary); white-space: nowrap; }

  .live-matchup { display: flex; flex-direction: column; gap: 3px; font-size: 13px; }
  .live-matchup .sub { font-size: 12px; }
  .live-batter { color: var(--text-secondary); }
  .live-batter b { color: var(--text-primary); font-size: 14px; }
  .live-notable {
    display: block; width: 100%; font-style: italic; color: var(--text-secondary); font-size: 12px;
    margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--border);
  }
  .recent-plays:empty { display: none; }
  .recent-plays { margin-bottom: 14px; }
  .plays-heading { font-size: 13px; font-weight: 700; margin-bottom: 6px; }
  .play-row {
    font-size: 12.5px; padding: 5px 8px; border-radius: 3px; display: flex; gap: 8px;
    margin-bottom: 3px; background: var(--surface-2);
  }
  .play-inning { color: var(--text-muted); font-variant-numeric: tabular-nums; white-space: nowrap; text-transform: capitalize; min-width: 58px; }
  .play-action { background: var(--badge-neutral-bg); font-style: italic; color: var(--text-secondary); }
  /* A run actually scoring is the one event in this feed worth calling out
     at a glance -- MLB's own feed already flags it (about.isScoringPlay),
     no text-sniffing needed. */
  .play-row.play-scoring { background: rgba(168,100,0,0.12); }
  .play-row.play-scoring .play-inning { color: var(--text-primary); font-weight: 700; }
  .highlights-strip:empty { display: none; }
  .highlights-strip { margin-bottom: 14px; }
  .highlights-heading { font-size: 13px; font-weight: 700; margin-bottom: 6px; }
  .highlights-row { display: flex; gap: 10px; overflow-x: auto; padding-bottom: 4px; }
  .highlight-card { flex: none; width: 160px; cursor: pointer; }
  .highlight-thumb-wrap {
    position: relative; width: 160px; height: 90px; border-radius: 3px; overflow: hidden; background: var(--surface-2);
  }
  .highlight-thumb, .highlight-thumb-wrap video { width: 100%; height: 100%; object-fit: cover; display: block; background: #000; }
  .highlight-play {
    position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
    width: 32px; height: 32px; border-radius: 50%; background: rgba(0,0,0,0.55); color: #fff;
    display: flex; align-items: center; justify-content: center; font-size: 13px; pointer-events: none;
  }
  .highlight-duration {
    position: absolute; right: 4px; bottom: 4px; background: rgba(0,0,0,0.7); color: #fff;
    font-size: 10.5px; padding: 1px 5px; border-radius: 3px; font-variant-numeric: tabular-nums;
  }
  .highlight-title {
    font-size: 11.5px; color: var(--text-secondary); margin-top: 4px; line-height: 1.3;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }
  .best-prop { font-size: 11.5px; margin-top: 4px; padding: 0 0 0 6px; display: inline-block; border-left: 2px solid currentColor; }
  .best-prop-over { color: var(--series-1); }
  .best-prop-under { color: var(--status-critical); }
  /* Deliberately a plain colored line, not a pill like .best-prop above --
     this is a different signal (today's matchup-adjusted lean, next to
     the actual box score once the game's started) and shouldn't be
     visually interchangeable with it. */
  .matchup-lean { font-size: 11.5px; font-weight: 600; margin: 4px 0; }
  .matchup-explain { font-size: 11.5px; margin-top: 6px; padding: 2px 0 2px 8px; border-left: 2px solid currentColor; }
  .matchup-explain-good { color: var(--series-1); }
  .matchup-explain-tough { color: var(--status-critical); }
  .matchup-explain-caveat { color: var(--text-secondary); border-left-color: var(--border); }
  /* Graded-result lists on Track Record: plain ruled rows, outcome color
     only on the verdict text at the right. */
  .grade-row { font-size: 12.5px; padding: 5px 0; border-bottom: 1px solid var(--gridline); display: flex; justify-content: space-between; gap: 12px; color: var(--text-secondary); }
  .grade-row b { color: var(--text-primary); font-weight: 600; }
  .grade-row > span:last-child { text-align: right; white-space: nowrap; }
  .grade-hit > span:last-child { color: var(--status-good); font-weight: 600; }
  .grade-miss > span:last-child { color: var(--status-critical); font-weight: 600; }
  .grade-no_data > span:last-child, .grade-neutral > span:last-child { color: var(--text-muted); }
  @media (max-width: 640px) {
    .grade-row { flex-direction: column; gap: 1px; }
    .grade-row > span:last-child { text-align: left; white-space: normal; }
  }

  .prop-detail td { background: var(--surface-2); }
  .prop-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; padding: 6px 2px; }
  .prop-cat { background: var(--surface-1); border: 1px solid var(--border); border-radius: 3px; padding: 8px 10px; }
  .prop-cat-label { font-weight: 600; font-size: 12.5px; margin-bottom: 4px; }
  .prop-bars { position: relative; display: flex; align-items: flex-end; gap: 3px; height: 36px; margin: 6px 0 6px; }
  .prop-bar { position: relative; z-index: 1; flex: 1; border-radius: 2px 2px 0 0; min-height: 3px; cursor: default; }
  .prop-bar-over { background: var(--status-good); }
  .prop-bar-under { background: var(--status-critical); opacity: 0.85; }
  .prop-baseline {
    position: absolute; left: -2px; right: -2px; bottom: var(--baseline); z-index: 2;
    border-top: 1px dashed var(--text-muted);
  }
  .prop-projection { font-size: 11.5px; color: var(--text-secondary); margin-bottom: 2px; }
  .prop-projection b { color: var(--text-primary); }
  .prop-lean-over { color: var(--status-good); font-weight: 700; }
  .prop-lean-under { color: var(--status-critical); font-weight: 700; }
  .prop-rate { font-size: 11.5px; color: var(--text-secondary); }
  .prop-avg { font-size: 10.5px; color: var(--text-muted); margin-top: 4px; }
  .legend-dot { display: inline-block; width: 7px; height: 7px; border-radius: 2px; margin: 0 3px 0 1px; vertical-align: middle; }
  .legend-dot-over { background: var(--status-good); }
  .legend-dot-under { background: var(--status-critical); opacity: 0.85; }
  /* Custom tooltip for .prop-bar -- a plain title="" attribute doesn't fire
     on tap on mobile at all, and can't be styled to match the rest of the
     card. Positioned/shown by a single delegated listener in SCRIPT rather
     than one per bar (a multi-day dashboard can render hundreds of these). */
  .chart-tooltip {
    position: fixed; z-index: 60; background: var(--text-primary); color: var(--surface-1);
    font-size: 11.5px; font-weight: 600; padding: 5px 8px; border-radius: 3px;
    pointer-events: none; box-shadow: var(--shadow); white-space: nowrap;
    opacity: 0; transform: translate(-50%, -100%) translateY(-6px); transition: opacity 0.1s;
  }
  .chart-tooltip.show { opacity: 1; }
  .prop-line-input {
    display: flex; align-items: center; gap: 4px; font-size: 11.5px; color: var(--text-secondary); margin-bottom: 4px;
  }
  .prop-line-input input {
    width: 52px; padding: 2px 5px; border-radius: 3px; border: 1px solid var(--border);
    background: var(--surface-2); color: var(--text-primary); font-family: inherit; font-size: 11.5px;
  }
  .prop-line-reset {
    border: none; background: none; color: var(--text-muted); cursor: pointer; font-size: 13px;
    padding: 0 2px; line-height: 1;
  }
  .prop-line-reset:hover { color: var(--text-primary); }

  .injury-report { margin: 14px 0; }
  .injury-report table { margin-top: 8px; }

  .picks-section {
    background: var(--surface-1); border: 1px solid var(--border); border-radius: 3px;
    margin: 12px 0; overflow: hidden;
  }
  .picks-section[open] summary.picks-summary { border-bottom: 1px solid var(--gridline); }
  summary.picks-summary {
    cursor: pointer; padding: 10px 14px; display: flex; align-items: center; gap: 10px; list-style: none;
  }
  summary.picks-summary:hover { background: var(--surface-2); }
  .picks-heading { font-size: 15px; font-weight: 700; }
  .picks-count { font-size: 12px; color: var(--text-muted); margin-left: auto; white-space: nowrap; }
  .picks-subheading { font-size: 12.5px; color: var(--text-secondary); padding: 0 14px; margin-top: 10px; max-width: 820px; }
  .pick-group-label {
    font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
    color: var(--text-muted); padding: 14px 14px 4px; border-bottom: 1px solid var(--text-muted); margin: 0 14px; padding-left: 0;
  }
  /* Ranked picks render as dense list rows (rank | player | best angle |
     status), not a grid of cards. Same DOM as before, laid out with grid
     areas so the live-tracker hooks (.pick-badges etc.) are untouched. */
  .picks-grid { display: block; padding: 0 14px 12px; }
  .pick-card {
    display: grid; grid-template-columns: 76px minmax(0, 290px) minmax(0, 1fr) 170px;
    grid-template-areas: "rank name category badges" "rank matchup reasons badges";
    column-gap: 16px; row-gap: 1px; padding: 8px 0; border-bottom: 1px solid var(--gridline);
  }
  .pick-card:last-child { border-bottom: none; }
  .pick-rank { grid-area: rank; font-size: 12px; font-weight: 700; color: var(--text-muted); padding-top: 2px; white-space: nowrap; }
  .pick-card-over .pick-rank { color: var(--status-good); }
  .pick-card-under .pick-rank { color: var(--status-critical); }
  .pick-name { grid-area: name; font-size: 14px; font-weight: 600; display: flex; align-items: center; gap: 2px; flex-wrap: wrap; }
  .pick-name .sub { margin-left: 4px; }
  .pick-matchup { grid-area: matchup; font-size: 12px; color: var(--text-muted); }
  .pick-badges { grid-area: badges; display: flex; gap: 4px; flex-wrap: wrap; justify-content: flex-end; align-content: flex-start; padding-top: 3px; }
  .pick-reasons { grid-area: reasons; font-size: 12px; color: var(--text-secondary); margin: 0; padding: 0; list-style: none; }
  .pick-reasons li { display: inline; }
  .pick-reasons li + li::before { content: " \\00B7  "; color: var(--text-muted); }
  .pick-category { grid-area: category; font-size: 13px; font-weight: 600; color: var(--text-primary); padding-top: 2px; }
  @media (max-width: 720px) {
    .pick-card {
      grid-template-columns: 40px 1fr;
      grid-template-areas: "rank name" "rank matchup" "rank category" "rank reasons" "rank badges";
      row-gap: 3px;
    }
    .pick-badges { justify-content: flex-start; padding-top: 2px; }
    .pick-dir { display: none; }
  }

  /* Quick-look batting overlay (tap a game -> see both lineups without
     opening the full accordion) -- modeled on the tap-a-game batting
     overlay in the Fanatics Sportsbook app. Deliberately reads its content
     from the DOM this same card already rendered (see openBattingOverlay
     in SCRIPT below) instead of a second, separate data payload, so the
     two views can never drift out of sync with each other. */
  .batting-overlay-btn {
    background: var(--surface-1); color: var(--series-1); border: 1px solid var(--border);
    border-radius: 2px; padding: 0 6px; font-size: 11px; font-weight: 600; cursor: pointer;
    font-family: inherit; line-height: 16px;
  }
  .batting-overlay-btn:hover { border-color: var(--series-1); }
  .bo-backdrop {
    position: fixed; inset: 0; background: rgba(4,10,20,0.55); z-index: 200;
    display: none; align-items: flex-end; justify-content: center; padding: 0;
  }
  .bo-backdrop.open { display: flex; }
  @media (min-width: 640px) { .bo-backdrop { align-items: center; padding: 16px; } }
  .bo-sheet {
    background: var(--surface-1); width: 100%; max-width: 720px; max-height: 86vh;
    border-radius: 3px 3px 0 0; box-shadow: 0 4px 18px rgba(0,0,0,0.18); overflow-y: auto;
    padding: 14px 16px 20px;
  }
  @media (min-width: 640px) { .bo-sheet { border-radius: 3px; max-height: 80vh; } }
  .bo-header {
    display: flex; justify-content: space-between; align-items: center; gap: 10px;
    position: sticky; top: 0; background: var(--surface-1); padding-bottom: 8px;
    margin-bottom: 4px; border-bottom: 1px solid var(--gridline);
  }
  .bo-title { font-size: 15px; font-weight: 700; }
  .bo-subtitle { font-size: 11.5px; color: var(--text-muted); font-weight: 400; margin-top: 1px; }
  .bo-close {
    background: var(--surface-2); border: none; color: var(--text-secondary); border-radius: 3px;
    width: 28px; height: 28px; font-size: 16px; cursor: pointer; line-height: 1; flex: none;
  }
  .bo-close:hover { background: var(--surface-3); }
  .bo-columns { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 10px; }
  @media (max-width: 560px) { .bo-columns { grid-template-columns: 1fr; } }
  .bo-team-title { font-size: 13px; font-weight: 700; margin-bottom: 6px; }
  .bo-pitcher {
    display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-secondary);
    margin-bottom: 8px; padding-bottom: 8px; border-bottom: 1px dashed var(--gridline); flex-wrap: wrap;
  }
  .bo-pitcher b { color: var(--text-primary); }
  .bo-player-row { display: flex; align-items: flex-start; gap: 8px; padding: 6px 0; border-bottom: 1px solid var(--gridline); }
  .bo-player-row:last-child { border-bottom: none; }
  .bo-order { color: var(--text-muted); font-size: 11px; width: 18px; flex: none; margin-top: 2px; }
  .bo-player-info { flex: 1; min-width: 0; }
  .bo-player-name { font-size: 12.5px; font-weight: 600; display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
  .bo-player-name .badge { font-size: 9.5px; padding: 1px 5px; }
  .bo-player-info .best-prop { display: inline-block; margin-top: 3px; }
  .bo-empty { font-size: 12.5px; color: var(--text-muted); padding: 10px 0; }
</style>
"""

SCRIPT = """
<script>
function applyFilters() {
  const date = document.getElementById('dateFilter').value;
  const role = document.getElementById('roleFilter').value;
  const search = document.getElementById('searchBox').value.trim().toLowerCase();
  const confirmedOnly = document.getElementById('confirmedOnly').checked;
  let visible = 0;
  document.querySelectorAll('.game-card').forEach(function (card) {
    let show = true;
    if (date !== 'all' && card.dataset.date !== date) show = false;
    if (confirmedOnly && card.dataset.confirmed !== 'true') show = false;
    if (search && card.dataset.search.indexOf(search) === -1) show = false;
    card.style.display = show ? '' : 'none';
    if (show) visible++;
    card.querySelectorAll('.pitcher-block').forEach(function (el) {
      el.style.display = (role === 'pitchers' || role === 'all') ? '' : 'none';
    });
    card.querySelectorAll('.batter-block').forEach(function (el) {
      el.style.display = (role === 'batters' || role === 'all') ? '' : 'none';
    });
  });
  document.querySelectorAll('[data-date-group]').forEach(function (group) {
    let anyVisible = false;
    group.querySelectorAll('.game-card').forEach(function (c) { if (c.style.display !== 'none') anyVisible = true; });
    group.style.display = anyVisible ? '' : 'none';
  });
  document.getElementById('resultCount').textContent = visible + ' game' + (visible === 1 ? '' : 's') + ' shown';
}
function toggleDetail(id) {
  const row = document.getElementById(id);
  // '' (not a hardcoded 'table-row') so the CSS cascade decides the shown
  // display value -- a mobile media query turns this same row into a
  // stacked block instead of a table-row, and a hardcoded value here would
  // silently win over that rule (inline styles beat stylesheet rules).
  // Checking ONLY '=== none' (not the old "|| falsy" fallback) matters: an
  // empty string is falsy too, so that fallback made every row un-closable
  // after the first click open -- both branches of the old OR were true
  // forever once display became ''.
  if (row) row.style.display = (row.style.display === 'none') ? '' : 'none';
}

// Lets someone type in the REAL line their sportsbook is showing (this
// site never pulls real odds/lines -- see the prop-avg caption) and see
// the hit-rate/bar-chart recompute against that exact number instead of
// this site's own generated line. Pure client-side, off data already on
// the page (each bar's own data-value) -- no server round-trip needed.
function updatePropLine(input) {
  const newLine = parseFloat(input.value);
  if (isNaN(newLine)) return;
  const cat = input.closest('.prop-cat');
  if (!cat) return;
  const bars = cat.querySelectorAll('.prop-bar');
  const values = Array.from(bars).map(function (b) { return parseFloat(b.dataset.value); });
  const maxV = Math.max(newLine, ...values) || 1;
  let overCount = 0;
  bars.forEach(function (bar, i) {
    const v = values[i];
    const isOver = v > newLine;
    if (isOver) overCount++;
    bar.classList.toggle('prop-bar-over', isOver);
    bar.classList.toggle('prop-bar-under', !isOver);
    bar.style.height = Math.max(v / maxV * 100, 4) + '%';
  });
  const barsEl = cat.querySelector('.prop-bars');
  if (barsEl) {
    const baselinePct = Math.min(Math.max(newLine / maxV * 100, 0), 100);
    barsEl.style.setProperty('--baseline', baselinePct.toFixed(0) + '%');
  }
  const rateEl = cat.querySelector('.prop-rate');
  if (rateEl) {
    const n = bars.length;
    const pct = n ? Math.round(overCount / n * 100) : 0;
    rateEl.textContent = pct + '% over ' + newLine + ' (last ' + n + ')';
  }
}

function resetPropLine(button) {
  const wrap = button.closest('.prop-line-input');
  const input = wrap && wrap.querySelector('input');
  if (!input) return;
  input.value = input.dataset.modelLine;
  updatePropLine(input);
}

// Favorites are pure client-side (localStorage, per-browser) -- this is
// the anonymous public dashboard, not the signed-in My Bets page, so
// there's no account to sync them against. A player_id is enough to
// persist: everything else (name, whether they're playing today) is
// read fresh off whatever the SAME page already rendered for them,
// rather than caching a second, potentially-stale copy of their info.
const FAVORITES_KEY = 'mlbPropsFavorites';
// Favorites are explicitly a same-day-only scratchpad, not a persistent
// watchlist -- a player_id favorited today would otherwise silently keep
// showing as favorited tomorrow too (anyone who plays daily), and a team-
// pick favorite (keyed by that game's own game_pk) would just accumulate
// forever as "missing" entries once each game's date passes. Stamped
// alongside the favorites themselves; checked on every read, so the first
// read after midnight (the next click, page load, etc. -- there's no
// interval ticking this over mid-session) wipes yesterday's list instead
// of carrying it into a new day.
const FAVORITES_DATE_KEY = 'mlbPropsFavoritesDate';

function todayLocalDateString() {
  return new Date().toDateString();
}

function loadFavorites() {
  try {
    if (localStorage.getItem(FAVORITES_DATE_KEY) !== todayLocalDateString()) {
      localStorage.removeItem(FAVORITES_KEY);
      return [];
    }
    const raw = localStorage.getItem(FAVORITES_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch (e) {
    return [];
  }
}

function saveFavorites(ids) {
  try {
    localStorage.setItem(FAVORITES_KEY, JSON.stringify(ids));
    localStorage.setItem(FAVORITES_DATE_KEY, todayLocalDateString());
  } catch (e) { /* private-browsing/quota -- favorites just won't persist past this session */ }
}

function syncFavoriteButtons() {
  const keys = loadFavorites();
  document.querySelectorAll('.favorite-toggle').forEach(function (btn) {
    const key = btn.dataset.favoriteKey;
    const active = keys.indexOf(key) !== -1;
    btn.classList.toggle('active', active);
    btn.innerHTML = active ? '&#9829;' : '&#9825;';
  });
  const countEl = document.getElementById('favorites-count');
  if (countEl) countEl.textContent = keys.length;
}

// A game-pk badge next to each game's own matchup title, so "how many of
// my favorites are in THIS game" doesn't require opening the favorites
// panel and cross-referencing team names by eye. Player rows/pitcher rows/
// moneyline-run line-total spans all live inside their own game's
// .game-card, so closest('.game-card') resolves those; a pick card (Top
// Overs/Unders) sits outside every .game-card's DOM subtree, so it carries
// its own data-game-pk directly instead.
function updateFavoriteCounts() {
  const counts = {};
  loadFavorites().forEach(function (key) {
    const el = document.querySelector('[data-favorite-key="' + key + '"][data-name]');
    if (!el) return;
    const card = el.closest('.game-card');
    const gamePk = el.dataset.gamePk || (card && card.dataset.gamePk);
    if (!gamePk) return;
    counts[gamePk] = (counts[gamePk] || 0) + 1;
  });
  document.querySelectorAll('.fav-count-badge').forEach(function (badge) {
    const n = counts[badge.dataset.gamePk] || 0;
    if (n > 0) {
      badge.textContent = '♥ ' + n + (n === 1 ? ' favorite' : ' favorites');
      badge.style.display = '';
    } else {
      badge.style.display = 'none';
    }
  });
}

function toggleFavorite(e, key) {
  e.stopPropagation(); // don't also trigger the row's own toggleDetail() expand/collapse
  e.preventDefault(); // moneyline/run line/total hearts sit inside <summary>, which natively
  // toggles the whole game card open/closed on any click -- stopPropagation alone doesn't
  // stop that native behavior, only a JS listener further up the tree
  let keys = loadFavorites();
  if (keys.indexOf(key) === -1) {
    keys.push(key);
  } else {
    keys = keys.filter(function (k) { return k !== key; });
  }
  saveFavorites(keys);
  syncFavoriteButtons();
  renderFavoritesPanel();
}

function removeFavorite(e, key) {
  e.stopPropagation();
  saveFavorites(loadFavorites().filter(function (k) { return k !== key; }));
  syncFavoriteButtons();
  renderFavoritesPanel();
}

function renderFavoritesPanel() {
  const keys = loadFavorites();
  const listEl = document.getElementById('favorites-list');
  if (!listEl) return;
  if (!keys.length) {
    listEl.innerHTML = '<div class="favorite-empty">No favorites yet -- tap the heart next to any player or moneyline/run line/total pick to add one.</div>';
    return;
  }
  listEl.innerHTML = keys.map(function (key) {
    const el = document.querySelector('[data-favorite-key="' + key + '"][data-name]');
    const name = el ? el.dataset.name : ('Not in today\\'s games (' + key + ')');
    let sub = el ? '' : '<div class="sub">Not in today\\'s games</div>';
    if (el && el.dataset.gameTimeUtc) {
      sub = '<div class="sub game-time" data-utc="' + el.dataset.gameTimeUtc + '">' + el.dataset.gameTimeUtc + '</div>';
    }
    return (
      '<div class="favorite-item' + (el ? '' : ' favorite-item-missing') + '" onclick="jumpToFavorite(\\'' + key + '\\')">' +
      '<button type="button" class="favorite-item-remove" onclick="removeFavorite(event, \\'' + key + '\\')" title="Remove favorite">&times;</button>' +
      '<b>' + escapeHtml(name) + '</b>' + sub + '</div>'
    );
  }).join('');
  // New .game-time spans just introduced above need the same UTC->local
  // pass the rest of the page already got at DOMContentLoaded -- this
  // function is idempotent (re-reads data-utc, never mutates it), so
  // calling it again here is safe.
  localizeGameTimes();
  updateFavoriteCounts();
}

function toggleFavoritesPanel() {
  document.getElementById('favorites-panel').classList.toggle('open');
}

// "Tap into it just like the game stuff": a favorited player or team pick
// already on the page (a game-card row, a Top Overs/Unders pick card, or
// a moneyline/run line/total line) gets scrolled to and, for a row with
// its own expandable detail, opened the same way clicking it directly
// would -- reusing toggleDetail()'s own row rather than re-deriving a
// parallel view.
function jumpToFavorite(key) {
  document.getElementById('favorites-panel').classList.remove('open');
  const row = document.querySelector('.player-row[data-favorite-key="' + key + '"], .pitcher-row[data-favorite-key="' + key + '"]');
  if (row) {
    const details = row.closest('details.game-card');
    if (details && !details.open) details.open = true;
    requestAnimationFrame(function () {
      const detailRow = document.getElementById(row.dataset.rowId);
      if (detailRow && detailRow.style.display === 'none') row.click();
      row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    return;
  }
  const card = document.querySelector('.pick-card[data-favorite-key="' + key + '"]');
  if (card) {
    card.scrollIntoView({ behavior: 'smooth', block: 'center' });
    return;
  }
  // A moneyline/run line/total favorite has no row of its own to expand --
  // just open that game's card (if collapsed) and scroll to its line.
  const teamPick = document.querySelector('[data-favorite-key="' + key + '"]');
  if (teamPick) {
    const details = teamPick.closest('details.game-card');
    if (details && !details.open) details.open = true;
    requestAnimationFrame(function () { teamPick.scrollIntoView({ behavior: 'smooth', block: 'center' }); });
  }
}
function switchTeamTab(btn, side) {
  const tabsRow = btn.parentElement;
  tabsRow.querySelectorAll('.team-tab').forEach(function (b) { b.classList.remove('active'); });
  btn.classList.add('active');
  const teamsDiv = tabsRow.nextElementSibling;
  if (teamsDiv) teamsDiv.dataset.activeSide = side;
}

// Quick-look batting overlay -- tap "Batting" on a game's summary row to
// see both starting lineups at a glance without opening the full
// accordion body below. Built once and reused (repopulated on every open)
// rather than one overlay per game card, since only one can ever be open
// at a time. Deliberately reads its content straight out of the DOM this
// same card's full accordion body already rendered instead of a second,
// separate data payload -- the quick view can never show something the
// full expand disagrees with, and no new data plumbing was needed at all.
let battingOverlayBackdrop = null;

function ensureBattingOverlay() {
  if (battingOverlayBackdrop) return battingOverlayBackdrop;
  const backdrop = document.createElement('div');
  backdrop.className = 'bo-backdrop';
  backdrop.innerHTML =
    '<div class="bo-sheet" role="dialog" aria-modal="true">' +
      '<div class="bo-header">' +
        '<div><div class="bo-title" id="boTitle"></div><div class="bo-subtitle" id="boSubtitle"></div></div>' +
        '<button type="button" class="bo-close" id="boCloseBtn" aria-label="Close">&times;</button>' +
      '</div>' +
      '<div class="bo-columns" id="boColumns"></div>' +
    '</div>';
  document.body.appendChild(backdrop);
  backdrop.addEventListener('click', function (e) { if (e.target === backdrop) closeBattingOverlay(); });
  backdrop.querySelector('#boCloseBtn').addEventListener('click', closeBattingOverlay);
  battingOverlayBackdrop = backdrop;
  return backdrop;
}

function closeBattingOverlay() {
  if (battingOverlayBackdrop) battingOverlayBackdrop.classList.remove('open');
}

document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape' && battingOverlayBackdrop && battingOverlayBackdrop.classList.contains('open')) closeBattingOverlay();
});

function boBuildTeamColumn(details, side) {
  const col = details.querySelector('.team-col[data-side="' + side + '"]');
  if (!col) return '<div class="bo-empty">No lineup data yet</div>';
  const pitcherLine = col.querySelector('.pitcher-block .pitcher-line');
  let pitcherHtml = '<div class="bo-pitcher">No probable pitcher announced</div>';
  // _pitcher_html(None, ...) renders its own "No probable pitcher
  // announced" placeholder as a *different* div that still carries the
  // same .pitcher-line class (just with an extra "sub" class) -- data-name
  // only ever exists on the real, populated pitcher-line, so it's what
  // actually distinguishes "no pitcher yet" from "a pitcher is announced."
  if (pitcherLine && pitcherLine.dataset.name) {
    const photo = pitcherLine.querySelector('.player-photo');
    const badges = Array.from(pitcherLine.querySelectorAll('.badge')).map(function (b) { return b.outerHTML; }).join(' ');
    pitcherHtml = '<div class="bo-pitcher">' + (photo ? photo.outerHTML : '') +
      '<b>' + escapeHtml(pitcherLine.dataset.name || '') + '</b> ' + badges + '</div>';
  }
  const rows = Array.from(col.querySelectorAll('.batter-block tbody tr.player-row')).map(function (row) {
    const order = row.querySelector('[data-label="Order"]');
    const photo = row.querySelector('.player-photo');
    const flagsCell = row.querySelector('[data-label="Flags"]');
    const badges = flagsCell ? Array.from(flagsCell.querySelectorAll('.badge')).map(function (b) { return b.outerHTML; }).join(' ') : '';
    // _best_prop_html(b) renders inline in this SAME row's own "Recent
    // form" cell (not the separate hidden prop-detail row below it).
    const bestPropEl = row.querySelector('[data-label="Recent form"] .best-prop');
    return '<div class="bo-player-row">' +
      '<span class="bo-order">' + (order ? escapeHtml(order.textContent.trim()) : '') + '</span>' +
      (photo ? photo.outerHTML : '') +
      '<div class="bo-player-info"><div class="bo-player-name">' + escapeHtml(row.dataset.name || '') + ' ' + badges + '</div>' +
      (bestPropEl ? bestPropEl.outerHTML : '') + '</div></div>';
  }).join('');
  return pitcherHtml + (rows || '<div class="bo-empty">No batters announced yet</div>');
}

function openBattingOverlay(gamePk) {
  const details = document.querySelector('details.game-card[data-game-pk="' + gamePk + '"]');
  if (!details) return;
  const matchupTitle = details.querySelector('.matchup-title');
  const parts = matchupTitle ? matchupTitle.textContent.split(' @ ') : ['Away', 'Home'];
  const awayName = parts[0] || 'Away', homeName = parts[1] || 'Home';
  const gameTimeEl = details.querySelector('.game-time');
  const backdrop = ensureBattingOverlay();
  backdrop.querySelector('#boTitle').textContent = awayName + ' @ ' + homeName;
  backdrop.querySelector('#boSubtitle').textContent = gameTimeEl ? gameTimeEl.textContent : '';
  backdrop.querySelector('#boColumns').innerHTML =
    '<div><div class="bo-team-title">' + escapeHtml(awayName) + '</div>' + boBuildTeamColumn(details, 'away') + '</div>' +
    '<div><div class="bo-team-title">' + escapeHtml(homeName) + '</div>' + boBuildTeamColumn(details, 'home') + '</div>';
  backdrop.classList.add('open');
}
function playHighlight(el) {
  // Nothing is fetched for a collapsed/unclicked clip -- the <video> element
  // (and its network request) is only created the moment someone clicks.
  if (el.dataset.played === 'true') return;
  const url = el.dataset.videoUrl;
  const wrap = el.querySelector('.highlight-thumb-wrap');
  if (!url || !wrap) return;
  el.dataset.played = 'true';
  wrap.innerHTML = '';
  const video = document.createElement('video');
  video.controls = true;
  video.autoplay = true;
  video.playsInline = true;
  video.src = url;
  wrap.appendChild(video);
}
function localizeGameTimes() {
  document.querySelectorAll('.game-time').forEach(function (el) {
    const iso = el.dataset.utc;
    if (!iso) return;
    const d = new Date(iso);
    if (isNaN(d.getTime())) return;
    el.textContent = d.toLocaleString([], {
      weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'
    });
  });
}
// Accordion: opening one game card closes any other open one. With every
// card able to expand into a long batter/pitcher/live-tracker body, having
// several open at once made the page enormous and hard to navigate --
// only ever one open keeps the page scannable, and (with the sticky
// summary above) there's always exactly one header to find and click.
function initGameCardAccordion() {
  const cards = document.querySelectorAll('details.game-card');
  cards.forEach(function (card) {
    card.addEventListener('toggle', function () {
      if (!card.open) return;
      cards.forEach(function (other) {
        if (other !== card) other.open = false;
      });
    });
  });
}
// This page (and my-bets.html / track-record.html, which share this same
// script) only get new content when a GitHub Actions run rebuilds and
// redeploys output/ -- previously that meant a visitor had to remember to
// manually reload to ever see a newly-confirmed lineup or a fresher line,
// even if they left the tab open all afternoon. latest.json is the
// smallest file the build already produces every run, so polling just its
// top-level generated_at is enough to detect "a new build landed" without
// re-fetching the whole (100k+ line) page on every check.
const AUTO_REFRESH_POLL_MS = 45000;
const AUTO_REFRESH_IDLE_RELOAD_MS = 20000;
let lastKnownGeneratedAt = null;
let idleReloadTimer = null;

function initAutoRefresh() {
  checkForNewData();
  setInterval(checkForNewData, AUTO_REFRESH_POLL_MS);
  // A backgrounded tab isn't being read, so it's safe to just reload the
  // instant it's looked at again rather than waiting for the next poll or
  // making the visitor click anything.
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState !== 'visible') return;
    if (document.getElementById('newDataBanner')) { location.reload(); return; }
    checkForNewData();
  });
}

function checkForNewData() {
  if (document.visibilityState === 'hidden') return;
  fetch('latest.json', { cache: 'no-store' })
    .then(function (r) { return r.json(); })
    .then(function (data) {
      if (!data || !data.generated_at) return;
      // First check just learns the current build's timestamp -- there's
      // nothing to compare against yet, and the page the visitor already
      // has open IS that build.
      if (lastKnownGeneratedAt === null) { lastKnownGeneratedAt = data.generated_at; return; }
      if (data.generated_at !== lastKnownGeneratedAt) showNewDataBanner();
    })
    .catch(function () {}); // transient network hiccup -- just try again next poll
}

function showNewDataBanner() {
  if (document.getElementById('newDataBanner')) return;
  const banner = document.createElement('div');
  banner.id = 'newDataBanner';
  banner.innerHTML = 'New odds, lineups, or stats are available.' +
    '<button type="button" id="newDataRefreshBtn">Refresh now</button>' +
    '<button type="button" class="dismiss" id="newDataDismissBtn" aria-label="Dismiss">&times;</button>';
  document.body.appendChild(banner);
  document.getElementById('newDataRefreshBtn').addEventListener('click', function () { location.reload(); });
  document.getElementById('newDataDismissBtn').addEventListener('click', function () {
    banner.remove();
    clearTimeout(idleReloadTimer);
  });
  // Reload on its own once the visitor stops actively interacting, so
  // nobody has to remember to click "Refresh now" -- but never mid-scroll
  // or mid-read, since any of these events keeps pushing the reload back.
  const resetIdleTimer = function () {
    clearTimeout(idleReloadTimer);
    idleReloadTimer = setTimeout(function () { location.reload(); }, AUTO_REFRESH_IDLE_RELOAD_MS);
  };
  ['mousemove', 'keydown', 'touchstart', 'scroll', 'wheel'].forEach(function (evt) {
    document.addEventListener(evt, resetIdleTimer, { passive: true });
  });
  resetIdleTimer();
}

function initTheme() {
  const saved = localStorage.getItem('theme');
  if (saved) document.documentElement.setAttribute('data-theme', saved);
  const btn = document.getElementById('themeToggle');
  if (!btn) return;
  function updateLabel() {
    const current = document.documentElement.getAttribute('data-theme');
    const isDark = current ? current === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
    btn.textContent = isDark ? 'Light mode' : 'Dark mode';
  }
  btn.addEventListener('click', function () {
    const current = document.documentElement.getAttribute('data-theme');
    const isDark = current ? current === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
    const next = isDark ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('theme', next);
    updateLabel();
  });
  updateLabel();
}
// Live game tracker: polls MLB's own public live-feed API (CORS-open,
// verified: access-control-allow-origin: *) directly from the browser, on
// a short interval -- our own build only regenerates every ~15 minutes,
// which is far too slow for "is this at-bat still going." Only ever reads
// from MLB's API; never writes anything, so there's no auth/key needed.
const LIVE_POLL_MS = 30000;

function gameHasStarted(el) {
  const timeEl = el.querySelector('.game-time');
  const t = timeEl ? timeEl.dataset.utc : null;
  if (!t) return false;
  const startMs = new Date(t).getTime();
  return !isNaN(startMs) && startMs <= Date.now(); // don't waste requests on a game that hasn't started yet
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  });
}

// Real hover/tap tooltip for .prop-bar (recent-game prop-history bars) --
// a plain title="" attribute never fires on tap on mobile and can't be
// styled, and a dataset this size can render hundreds of these bars, so a
// single delegated listener (not one per bar) is what actually scales.
// Each bar's own aria-label carries the same "N stat on DATE — over/under
// the LINE line" text for screen readers, so this tooltip is a visual
// convenience layered on top of that, not the only way to get the info.
let chartTooltipEl = null;

function ensureChartTooltip() {
  if (!chartTooltipEl) {
    chartTooltipEl = document.createElement('div');
    chartTooltipEl.className = 'chart-tooltip';
    document.body.appendChild(chartTooltipEl);
  }
  return chartTooltipEl;
}

function showChartTooltip(bar, x, y) {
  const text = bar.dataset.tooltip;
  if (!text) return;
  const el = ensureChartTooltip();
  el.textContent = text;
  el.style.left = x + 'px';
  el.style.top = y + 'px';
  el.classList.add('show');
}

function hideChartTooltip() {
  if (chartTooltipEl) chartTooltipEl.classList.remove('show');
}

function initChartTooltip() {
  document.addEventListener('mouseover', function (e) {
    const bar = e.target.closest('.prop-bar');
    if (bar) showChartTooltip(bar, e.clientX, e.clientY - 8);
  });
  document.addEventListener('mousemove', function (e) {
    if (!chartTooltipEl || !chartTooltipEl.classList.contains('show')) return;
    if (e.target.closest('.prop-bar')) {
      chartTooltipEl.style.left = e.clientX + 'px';
      chartTooltipEl.style.top = (e.clientY - 8) + 'px';
    }
  });
  document.addEventListener('mouseout', function (e) {
    if (e.target.closest('.prop-bar')) hideChartTooltip();
  });
  document.addEventListener('touchstart', function (e) {
    const bar = e.target.closest('.prop-bar');
    if (!bar) { hideChartTooltip(); return; }
    const t = e.touches[0];
    showChartTooltip(bar, t.clientX, t.clientY - 8);
  }, { passive: true });
  document.addEventListener('touchend', function () {
    // Touch has no "hover and read" state, only a single tap -- leave the
    // tooltip up briefly after lifting a finger so it's actually readable.
    setTimeout(hideChartTooltip, 1500);
  }, { passive: true });
}

// Same MLB CDN as _player_photo_html() in the Python template -- kept in
// lockstep so a player looks the same whether their card came from the
// server-rendered build or this client-side live update.
function playerPhotoHtml(id) {
  if (!id) return '';
  const url = 'https://img.mlbstatic.com/mlb-photos/image/upload/w_56,h_56,c_fill,g_face,q_100/v1/people/' + id + '/headshot/67/current';
  return '<img class="player-photo" src="' + url + '" loading="lazy" alt="" onerror="this.style.display=\\'none\\'">';
}

function initLiveTracker() {
  const allCards = Array.from(document.querySelectorAll('details.game-card[data-game-pk]'));
  // A game already Final as of this build still gets exactly ONE poll of
  // MLB's real feed (not part of the recurring pollAllLiveGames sweep below
  // -- no point re-polling a decided game every 30s forever). Our own
  // server-rendered box score only has a container for players who had a
  // prop projection to begin with (the starting lineup + probable pitcher)
  // -- a reliever or pinch-hitter who never got one needs this one real
  // fetch for updatePlayerBoxScores' subs-list handling to ever see them.
  allCards.filter(function (el) { return el.dataset.final === 'true' && gameHasStarted(el); }).forEach(pollLiveGame);
  // Always start the recurring poll, even if every game is still Scheduled
  // right now -- pollAllLiveGames() re-checks which cards have started on
  // every tick instead of trusting a list frozen at page-load time. That
  // used to matter a lot: a morning visit (every game still hours from
  // first pitch) made the old liveTrackedEls list empty, which returned
  // here before setInterval/visibilitychange were ever registered -- so a
  // tab left open all day never picked up games that went live later
  // without a manual reload.
  pollAllLiveGames();
  setInterval(pollAllLiveGames, LIVE_POLL_MS);
  pollAllUpcomingLineups();
  setInterval(pollAllUpcomingLineups, LINEUP_POLL_MS);
  // A backgrounded tab shouldn't keep polling every game on its own timer;
  // catching back up the moment the tab is visible again feels just as
  // "live" without burning requests the whole time no one's looking.
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState !== 'visible') return;
    pollAllLiveGames();
    pollAllUpcomingLineups();
  });
}

function pollAllLiveGames() {
  if (document.visibilityState === 'hidden') return;
  document.querySelectorAll('details.game-card[data-game-pk]').forEach(function (el) {
    // data-final ones are handled by the one-time poll in initLiveTracker;
    // pollLiveGame's own data-live-done check (below) already skips a game
    // that went Final *during* this session, so re-checking gameHasStarted
    // here is the only additional filter this recurring sweep needs.
    if (el.dataset.final === 'true' || !gameHasStarted(el)) return;
    pollLiveGame(el);
  });
}

// Lineup confirmations land 1-2 hours before first pitch -- exactly the
// window pollAllLiveGames() above deliberately ignores (gameHasStarted()
// gates it). Without this, "PROJECTED" -> "CONFIRMED" only ever updated on
// the next full rebuild (every ~15 min at best, longer if that scheduled
// run gets delayed), so a visitor with the tab open had to reload to see a
// lineup drop even though the confirmation itself is public the moment
// MLB posts it. Reuses the exact same feed/live endpoint and battingOrder
// %100 filtering sync_lineups.py uses server-side (see its own docstring)
// so "confirmed" can never mean something different client-side than it
// does in the next real build. Deliberately does NOT try to reconstruct
// the actual batting order/positions here -- that needs each player's
// season stats, matchup analysis, and prop lines, which live only in the
// synced DB and are computed at build time, not in MLB's live feed -- so
// this only flips the CONFIRMED/PROJECTED badges live; the full lineup
// card still needs the next rebuild for names/props to catch up. 90s
// polling (vs. 30s for live in-game state) since a lineup posting isn't a
// bursty, second-to-second event.
const LINEUP_POLL_MS = 90000;

function sideHasConfirmedBattingOrder(teamBox) {
  const players = (teamBox && teamBox.players) || {};
  return Object.keys(players).some(function (k) {
    const bo = players[k] && players[k].battingOrder;
    return bo != null && Number(bo) % 100 === 0;
  });
}

function markSideConfirmed(details, side) {
  const col = details.querySelector('.team-col[data-side="' + side + '"]');
  const badge = col ? col.querySelector('.team-title .badge-projected') : null;
  if (badge) {
    badge.textContent = 'CONFIRMED';
    badge.classList.remove('badge-projected');
    badge.classList.add('badge-confirmed');
  }
  details.dataset.confirmed = 'true';
  if (!details.querySelector('.summary-flags .badge-confirmed')) {
    const flags = details.querySelector('.summary-flags');
    if (flags) flags.insertAdjacentHTML('afterbegin', '<span class="badge badge-confirmed">CONFIRMED</span>');
  }
}

function pollUpcomingLineup(el) {
  const pk = el.dataset.gamePk;
  fetch('https://statsapi.mlb.com/api/v1.1/game/' + pk + '/feed/live')
    .then(function (r) { return r.json(); })
    .then(function (data) {
      const box = (data.liveData || {}).boxscore || {};
      const teams = box.teams || {};
      ['home', 'away'].forEach(function (side) {
        if (sideHasConfirmedBattingOrder(teams[side])) markSideConfirmed(el, side);
      });
      if (document.getElementById('dateFilter')) applyFilters();
    })
    .catch(function () {}); // transient network hiccup -- just try again next cycle
}

function pollAllUpcomingLineups() {
  if (document.visibilityState === 'hidden') return;
  document.querySelectorAll('details.game-card[data-game-pk]').forEach(function (el) {
    if (el.dataset.final === 'true' || gameHasStarted(el)) return;
    // Nothing left to detect once both sides already show CONFIRMED --
    // .badge-projected being entirely absent is exactly that condition.
    if (!el.querySelector('.team-title .badge-projected')) return;
    pollUpcomingLineup(el);
  });
}

// MLB's own official win-probability endpoint -- computed from real
// historical play-by-play outcome frequencies (score/inning/outs/base-
// state), not a hand-rolled approximation. Free, keyless, same domain as
// everything else this tracker already polls. Updates once per COMPLETED
// play (not mid-at-bat), so it can lag the very latest pitch by one at-bat
// -- traded deliberately for being the more accurate number the rest of
// the time; computeWinProbability() below is the fallback for whenever
// this hasn't got a play yet (very start of a game) or the fetch fails.
function fetchGameWinProbability(gamePk) {
  return fetch('https://statsapi.mlb.com/api/v1/game/' + gamePk + '/winProbability')
    .then(function (r) { return r.json(); })
    .then(function (plays) {
      if (!Array.isArray(plays) || !plays.length) return null;
      const last = plays[plays.length - 1];
      return last.homeTeamWinProbability != null ? last.homeTeamWinProbability / 100 : null;
    })
    .catch(function () { return null; }); // never blocks the main live update below on this alone
}

function pollLiveGame(el) {
  if (el.dataset.liveDone === 'true') return; // confirmed Final by a previous poll -- stop hitting the API for it
  const pk = el.dataset.gamePk;
  Promise.all([
    fetch('https://statsapi.mlb.com/api/v1.1/game/' + pk + '/feed/live').then(function (r) { return r.json(); }),
    fetchGameWinProbability(pk),
  ])
    .then(function (results) { renderLiveState(el, results[0], results[1]); })
    .catch(function () { /* transient network hiccup -- keep last known state, just try again next cycle */ });
}

function statOr0(v) {
  return v == null ? 0 : v;
}

// Category label -> live box-score field, mirroring _BATTER_CATEGORY_FIELD/
// _PITCHER_CATEGORY_FIELD in build_props.py -- MLB's live feed uses
// camelCase where the synced DB schema uses snake_case, same stats.
const BATTER_LEAN_FIELD = {
  'Hits': 'hits', 'Total Bases': 'totalBases', 'Home Runs': 'homeRuns',
  'RBIs': 'rbi', 'Runs Scored': 'runs', 'Walks': 'baseOnBalls',
};
const PITCHER_LEAN_FIELD = {
  'Strikeouts': 'strikeOuts', 'Runs Allowed': 'earnedRuns',
  'Hits Allowed': 'hits', 'Walks Allowed': 'baseOnBalls',
};

// MLB's innings-pitched notation is whole innings + thirds after the
// decimal, NOT a real decimal ("6.1" = 6 innings + 1 out = 19 outs) --
// mirrors how the synced outs column is derived from this same raw field.
function outsFromInningsPitched(ip) {
  if (ip == null) return null;
  const parts = String(ip).split('.');
  const whole = parseInt(parts[0], 10) || 0;
  const thirds = parts[1] ? (parseInt(parts[1], 10) || 0) : 0;
  return whole * 3 + thirds;
}

function liveLeanValue(role, category, batting, pitching) {
  if (role === 'batter') {
    if (!batting || batting.atBats == null) return null; // hasn't batted yet
    // Combined stat -- no single live-feed field for it, mirrors h_r_rbi's
    // own derivation in build_props.py (hits + runs + rbi).
    if (category === 'Hits + Runs + RBIs') return statOr0(batting.hits) + statOr0(batting.runs) + statOr0(batting.rbi);
    const field = BATTER_LEAN_FIELD[category];
    return field ? statOr0(batting[field]) : null;
  }
  if (!pitching || pitching.inningsPitched == null) return null; // hasn't pitched yet
  if (category === 'Outs Recorded') return outsFromInningsPitched(pitching.inningsPitched);
  const field = PITCHER_LEAN_FIELD[category];
  return field ? statOr0(pitching[field]) : null;
}

// Mirrors pick_result()'s exact asymmetric logic in build_props.py: a
// cleared OVER/UNDER is a permanent fact the instant it happens (every one
// of these stats only ever goes up over a game), safe to show live; the
// reverse only locks in once the game's actually Final.
function liveLeanResult(value, line, direction, isFinal) {
  const cleared = value > line;
  if (!cleared && !isFinal) return null;
  return (direction === 'over' ? cleared : !cleared) ? 'hit' : 'miss';
}

// Closes the gap between this live 30s poll and the server-rendered
// "Predicted: X" verdict, which only updates on the next build_props.py
// run (up to an hour+ away) -- confirmed on a real case where the box
// score already showed a clearing hit while the server-side badge still
// showed nothing at all, because sync_stats.py hadn't synced that at-bat
// into the DB column pick_result() reads from yet.
function updateMatchupLeanLive(el, pid, batting, pitching, isFinal) {
  const leanEl = el.querySelector('.matchup-lean[data-player-id="' + pid + '"]');
  if (!leanEl) return;
  const role = leanEl.dataset.role;
  const category = leanEl.dataset.category;
  const line = parseFloat(leanEl.dataset.line);
  const direction = leanEl.dataset.direction;
  const value = liveLeanValue(role, category, batting, pitching);
  if (value == null) return;
  const result = liveLeanResult(value, line, direction, isFinal);
  if (!result) return;
  const existing = leanEl.querySelector('.badge');
  if (existing && existing.textContent === result.toUpperCase()) return;
  if (existing) existing.remove();
  leanEl.insertAdjacentHTML('beforeend', ' <span class="badge badge-' + result + '">' + result.toUpperCase() + '</span>');
}

// Same idea as updateMatchupLeanLive(), for the separate Top Overs/Unders
// leaderboard cards -- these live outside any single game's card element,
// so this queries the whole document by game_pk+player_id instead of a
// scoped .querySelector() within one game's own DOM subtree.
function updatePickCardLive(gamePk, pid, batting, pitching, isFinal) {
  const cards = document.querySelectorAll('.pick-card[data-game-pk="' + gamePk + '"][data-player-id="' + pid + '"]');
  cards.forEach(function (card) {
    const role = card.dataset.role;
    const category = card.dataset.category;
    const line = parseFloat(card.dataset.line);
    const direction = card.dataset.direction;
    const value = liveLeanValue(role, category, batting, pitching);
    if (value == null) return;
    const result = liveLeanResult(value, line, direction, isFinal);
    if (!result) return;
    const badgesEl = card.querySelector('.pick-badges');
    if (!badgesEl) return;
    const existing = badgesEl.querySelector('.badge-hit, .badge-miss, .badge-dnp');
    if (existing && existing.textContent === result.toUpperCase()) return;
    if (existing) existing.remove();
    badgesEl.insertAdjacentHTML('beforeend', '<span class="badge badge-' + result + '">' + result.toUpperCase() + '</span>');
  });
}

function boxHeader(isFinal, volumeLabel, volumeValue) {
  const badge = isFinal ? '<span class="badge badge-final">FINAL</span>' : '<span class="badge badge-live">LIVE</span>';
  const volume = volumeLabel ? '<span class="bx-volume">' + volumeValue + ' ' + volumeLabel + '</span>' : '';
  return '<div class="bx-header">' + badge + volume + '</div>';
}

function statCellHtml(label, value) {
  return '<div class="bx-stat"><b>' + value + '</b><small>' + label + '</small></div>';
}

// Main grid leads with IP then exactly PITCHER_PROP_CATEGORIES (Strikeouts,
// Runs Allowed = earned runs, Hits Allowed, Walks Allowed) -- see
// _pitcher_boxscore_html()'s own docstring. Shared by the known-player path
// (a container already on the page) and the subs path (a player who never
// got one) below, so the two can't drift out of sync.
function pitchingGridHtml(pitching) {
  const grid = [
    statCellHtml('IP', pitching.inningsPitched), statCellHtml('SO', statOr0(pitching.strikeOuts)),
    statCellHtml('ER', statOr0(pitching.earnedRuns)), statCellHtml('H', statOr0(pitching.hits)), statCellHtml('BB', statOr0(pitching.baseOnBalls)),
  ].join('');
  const extraCells = [];
  if (statOr0(pitching.runs) !== statOr0(pitching.earnedRuns)) extraCells.push(statCellHtml('R', statOr0(pitching.runs)));
  if (pitching.homeRuns) extraCells.push(statCellHtml('HR', pitching.homeRuns));
  // Not a graded prop category (see PITCHER_PROP_CATEGORIES), so it's an
  // extra rather than in the main 5-cell grid -- but genuinely live-only:
  // our own synced pitching_game_logs schema has no such column at all,
  // so this can only ever come from MLB's own live feed, never the
  // server-rendered initial box.
  if (pitching.numberOfPitches) extraCells.push(statCellHtml('NP', pitching.numberOfPitches));
  const extra = extraCells.length ? '<div class="bx-grid">' + extraCells.join('') + '</div>' : '';
  return '<div class="bx-grid">' + grid + '</div>' + extra;
}

// Main grid leads with AB then exactly BATTER_PROP_CATEGORIES (Hits, Total
// Bases, Home Runs, RBIs, Runs Scored, Walks).
function battingGridHtml(batting) {
  const grid = [
    statCellHtml('AB', statOr0(batting.atBats)), statCellHtml('H', statOr0(batting.hits)), statCellHtml('TB', statOr0(batting.totalBases)),
    statCellHtml('HR', statOr0(batting.homeRuns)), statCellHtml('RBI', statOr0(batting.rbi)), statCellHtml('R', statOr0(batting.runs)),
    statCellHtml('BB', statOr0(batting.baseOnBalls)),
  ].join('');
  const extraCells = [];
  if (batting.doubles) extraCells.push(statCellHtml('2B', batting.doubles));
  if (batting.triples) extraCells.push(statCellHtml('3B', batting.triples));
  if (batting.stolenBases) extraCells.push(statCellHtml('SB', batting.stolenBases));
  const extra = extraCells.length ? '<div class="bx-grid">' + extraCells.join('') + '</div>' : '';
  return '<div class="bx-grid">' + grid + '</div>' + extra;
}

// A reliever or pinch-hitter/defensive sub never got a table row -- only
// players with a prop projection (the confirmed/projected lineup + probable
// starter) do. Rather than silently drop their live stats, append a compact
// line to that side's .subs-list instead: no props (nothing was projected
// for them), just their actual line, so they're not just missing. Grouped
// into its own Pitching/Batting subsection (not one flat list) -- a reliever
// buried between two pinch-hitters read as a jumbled arrival-order list.
function upsertSubLine(el, side, pid, name, gridHtml, isFinal, kind) {
  const list = el.querySelector('.subs-list[data-side="' + side + '"]');
  if (!list) return;
  if (!list.querySelector('.subs-list-heading')) {
    // Both groups created together, in a fixed Pitching-then-Batting order,
    // regardless of which kind happens to be seen first in this poll.
    list.innerHTML =
      '<div class="subs-list-heading">Also appeared</div>' +
      '<div class="subs-group" data-kind="pitching"><div class="subs-group-heading">Pitching</div></div>' +
      '<div class="subs-group" data-kind="batting"><div class="subs-group-heading">Batting</div></div>';
  }
  const group = list.querySelector('.subs-group[data-kind="' + kind + '"]');
  let line = group.querySelector('.sub-player-line[data-player-id="' + pid + '"]');
  if (!line) {
    line = document.createElement('div');
    line.className = 'sub-player-line';
    line.dataset.playerId = pid;
    line.innerHTML = '<div class="sub-player-name">' + playerPhotoHtml(pid) + escapeHtml(name) + ' <span class="sub">(not projected)</span></div>';
    group.appendChild(line);
  }
  const nameDiv = line.querySelector('.sub-player-name').outerHTML;
  line.innerHTML = nameDiv + boxHeader(isFinal) + gridHtml;
}

// Every player in the boxscore (batting AND pitching stats keyed by
// person.id), re-rendered from the SAME fetch that drives the live strip
// above -- our own build only refreshes every ~15 minutes, so without
// this a player's card can sit on whatever partial line it had at the
// last build (see live_score's own docstring in build_props.py for a
// real example this bit us on) long after the real number moved on.
function updatePlayerBoxScores(el, data, isFinal) {
  const box = ((data.liveData || {}).boxscore || {}).teams || {};
  const gamePk = el.dataset.gamePk;
  ['home', 'away'].forEach(function (side) {
    const players = (box[side] || {}).players || {};
    Object.keys(players).forEach(function (key) {
      const p = players[key];
      const pid = p.person && p.person.id;
      if (!pid) return;
      const pitching = p.stats && p.stats.pitching;
      const batting = p.stats && p.stats.batting;
      updateMatchupLeanLive(el, pid, batting, pitching, isFinal);
      updatePickCardLive(gamePk, pid, batting, pitching, isFinal);
      const container = el.querySelector('.boxscore-line[data-player-id="' + pid + '"]');
      const pitched = pitching && pitching.inningsPitched && (pitching.inningsPitched !== '0.0' || statOr0(pitching.battersFaced) > 0);
      const batted = batting && (batting.atBats != null) && (batting.atBats > 0 || statOr0(batting.plateAppearances) > 0);
      if (container) {
        if (pitched) container.innerHTML = boxHeader(isFinal) + pitchingGridHtml(pitching);
        else if (batting && batting.atBats != null) container.innerHTML = boxHeader(isFinal) + battingGridHtml(batting);
        return;
      }
      // No pre-rendered container for this person id -- a reliever, pinch
      // hitter, or defensive sub who wasn't in the projected/confirmed
      // lineup. Only worth a line once they've actually done something.
      if (pitched) upsertSubLine(el, side, pid, p.person.fullName, pitchingGridHtml(pitching), isFinal, 'pitching');
      else if (batted) upsertSubLine(el, side, pid, p.person.fullName, battingGridHtml(batting), isFinal, 'batting');
    });
  });
}

// Only the "something actually happened" action events -- MLB's feed logs
// a lot of routine noise alongside these (batter timeouts, mound visits,
// game-status advisories) that isn't worth a line in a recap feed.
function isNotableAction(event) {
  if (!event) return false;
  if (event.indexOf('Stolen Base') === 0 || event.indexOf('Caught Stealing') === 0) return true;
  return ['Pitching Substitution', 'Offensive Substitution', 'Defensive Sub', 'Defensive Switch', 'Wild Pitch', 'Passed Ball', 'Balk', 'Injury', 'Ejection'].indexOf(event) !== -1;
}

// Shared by the full "Recent plays" list (in the expanded card) and the
// always-visible live strip's "most recent notable event" line below --
// one pass over the same fetch, not two.
function collectGameEvents(data) {
  const allPlays = ((data.liveData || {}).plays || {}).allPlays || [];
  const events = [];
  allPlays.forEach(function (p) {
    const inning = (p.about.halfInning || '') + ' ' + (p.about.inning || '');
    (p.playEvents || []).forEach(function (pe) {
      if (pe.type === 'action' && pe.details && isNotableAction(pe.details.event) && pe.details.description) {
        events.push({ inning: inning, text: pe.details.description, action: true });
      }
    });
    if (p.result && p.result.description) {
      events.push({ inning: inning, text: p.result.description, action: false, scoring: !!p.about.isScoringPlay });
    }
  });
  return events;
}

function renderRecentPlays(el, events) {
  const container = el.querySelector('.recent-plays');
  if (!container || !events.length) return;
  const recent = events.slice(-15).reverse();
  container.innerHTML =
    '<div class="plays-heading">Recent plays</div>' +
    recent
      .map(function (e) {
        const cls = (e.action ? ' play-action' : '') + (e.scoring ? ' play-scoring' : '');
        return (
          '<div class="play-row' + cls + '">' +
          '<span class="play-inning">' + escapeHtml(e.inning) + '</span>' +
          '<span class="play-text">' + escapeHtml(e.text) + '</span></div>'
        );
      })
      .join('');
}

// The full history lives in the expanded card (renderRecentPlays), which
// most visitors won't have open -- a pitching change or pinch-hitter is
// exactly the kind of thing worth surfacing without clicking in, so the
// SINGLE most recent one also gets a line in the always-visible strip.
// Only counts as "current" if it's among the last few events overall --
// otherwise a wild pitch or pitching change from 3 batters ago just sits
// there looking like old news forever (nothing else notable has to have
// happened since for the OLD scan-back-to-the-start version to keep
// re-showing it).
function latestNotableEvent(events) {
  const recent = events.slice(-3);
  for (let i = recent.length - 1; i >= 0; i--) {
    if (recent[i].action) return recent[i];
  }
  return null;
}

// A foul is a strike (barring the 2-strike exception) -- MLB's own feed
// agrees: called strike, swinging strike, and foul all carry the exact
// same "ballColor" in the raw pitch data, distinct only from balls and
// balls in play. Matching that instead of inventing a 4th "foul" color.
// Exactly 3 colors: blue (ball, incl. hit-by-pitch -- batter didn't swing,
// not charged as a strike), red (any kind of strike, fouls included), green
// (ball in play). Not a 4th color for the rare HBP case.
function pitchDotClass(desc) {
  if (!desc) return 'pitch-dot-other';
  if (desc.indexOf('In play') === 0) return 'pitch-dot-inplay';
  if (desc.indexOf('Ball') === 0 || desc === 'Automatic Ball' || desc.indexOf('Hit By Pitch') === 0) return 'pitch-dot-ball';
  return 'pitch-dot-strike'; // Called Strike, Swinging Strike, Foul, Foul Tip, Foul Bunt, ...
}

// MLB's live feed carries full Statcast pitch coordinates (pX/pZ, feet from
// the plate's center/ground) for every pitch of the CURRENT at-bat, plus
// this batter's own strike zone top/bottom -- exactly what MLB.com's own
// Gameday pitch tracker plots. Re-fetched (and so reset to the new
// at-bat's pitches) every poll, same as everything else in the tracker.
function renderStrikeZone(currentPlay) {
  const pitchEvents = ((currentPlay || {}).playEvents || []).filter(function (pe) {
    return pe.pitchData && pe.pitchData.coordinates && pe.pitchData.coordinates.pX != null;
  });
  if (!pitchEvents.length) return '';
  const last = pitchEvents[pitchEvents.length - 1].pitchData;
  const top = last.strikeZoneTop || 3.5;
  const bottom = last.strikeZoneBottom || 1.5;
  const halfWidth = (last.strikeZoneWidth || 17) / 12 / 2; // inches -> feet -> half-width
  // viewBox is 5ft wide (-2.5..2.5) by 5ft tall (0..5, ground to well above
  // the zone), 20px/ft; SVG y grows downward while pZ grows upward, so flip.
  const toX = function (ft) { return (ft + 2.5) * 20; };
  const toY = function (ft) { return (5 - ft) * 20; };
  const zoneX = toX(-halfWidth), zoneY = toY(top);
  const zoneW = toX(halfWidth) - zoneX, zoneH = toY(bottom) - zoneY;
  const dots = pitchEvents
    .map(function (pe, i) {
      const c = pe.pitchData.coordinates;
      const cls = pitchDotClass(pe.details && pe.details.description);
      const x = toX(c.pX), y = toY(c.pZ);
      const isLast = i === pitchEvents.length - 1;
      return (
        '<circle cx="' + x + '" cy="' + y + '" r="' + (isLast ? 8 : 7) + '" class="pitch-dot ' + cls + (isLast ? ' pitch-dot-current' : '') + '"></circle>' +
        '<text x="' + x + '" y="' + y + '" class="pitch-dot-num" text-anchor="middle" dominant-baseline="central">' + (i + 1) + '</text>'
      );
    })
    .join('');
  return (
    '<svg class="strike-zone" viewBox="0 0 100 100" width="84" height="84">' +
    '<rect x="0" y="0" width="100" height="100" class="sz-bg"></rect>' +
    '<rect x="' + zoneX + '" y="' + zoneY + '" width="' + zoneW + '" height="' + zoneH + '" class="sz-zone"></rect>' +
    dots +
    '</svg>'
  );
}

// The same per-pitch data (type + velocity from pitchData/details, the
// call/result already used to color the strike-zone dots) as a plain-
// language list, oldest first -- MLB.com's own Gameday shows exactly this
// alongside its zone plot.
function renderPitchSequence(currentPlay) {
  const pitchEvents = ((currentPlay || {}).playEvents || []).filter(function (pe) {
    return pe.pitchData && pe.details;
  });
  if (!pitchEvents.length) return '';
  const rows = pitchEvents
    .map(function (pe, i) {
      const type = (pe.details.type && pe.details.type.description) || 'Pitch';
      const speed = pe.pitchData.startSpeed;
      const speedHtml = speed != null ? '<span class="pitch-seq-speed">' + Math.round(speed) + ' mph</span>' : '';
      const cls = pitchDotClass(pe.details.description);
      return (
        '<div class="pitch-seq-row"><span class="pitch-seq-num">' + (i + 1) + '.</span>' +
        '<span class="pitch-seq-dot ' + cls + '"></span>' +
        speedHtml +
        '<span>' + escapeHtml(type) + ' &mdash; ' + escapeHtml(pe.details.description || '') + '</span></div>'
      );
    })
    .join('');
  return '<div class="pitch-seq"><div class="pitch-seq-heading">Pitch by pitch</div>' + rows + '</div>';
}

// Marks the current batter/on-deck hitter/pitcher's row so it's obvious at
// a glance where in the order the game actually is, instead of having to
// cross-reference the "Pitching / At bat / On deck" names against the
// batter table by eye. Cleared and reapplied every poll (nothing tracks
// its own previous state -- simplest to just recompute from scratch). This
// is a highlight on the row itself (tinted background + a plain colored
// text label next to the name), not another rounded .badge pill -- it
// needs to read as distinct from the HOT/COLD/matchup bubbles, not as one
// more bubble alongside them.
function clearLiveTags(el) {
  el.querySelectorAll('.live-tag').forEach(function (n) { n.remove(); });
  el.querySelectorAll('.player-row.is-batting, .player-row.is-ondeck').forEach(function (row) {
    row.classList.remove('is-batting', 'is-ondeck');
  });
  el.querySelectorAll('.pitcher-row.is-pitching').forEach(function (row) { row.classList.remove('is-pitching'); });
}
function addLiveTag(cell, label) {
  if (!cell) return;
  cell.insertAdjacentHTML('beforeend', '<span class="live-tag-text live-tag">' + label + '</span>');
}
function highlightActivePlayers(el, batterId, onDeckId, pitcherId) {
  clearLiveTags(el);
  if (batterId) {
    const row = el.querySelector('.player-row[data-player-id="' + batterId + '"]');
    if (row) {
      row.classList.add('is-batting');
      addLiveTag(row.querySelector('td.name-cell'), 'AT BAT');
    }
  }
  if (onDeckId) {
    const row = el.querySelector('.player-row[data-player-id="' + onDeckId + '"]');
    if (row) {
      row.classList.add('is-ondeck');
      addLiveTag(row.querySelector('td.name-cell'), 'ON DECK');
    }
  }
  if (pitcherId) {
    const row = el.querySelector('.pitcher-row[data-player-id="' + pitcherId + '"]');
    if (row) {
      row.classList.add('is-pitching');
      addLiveTag(row, 'PITCHING');
    }
  }
}

// Standard normal CDF via the Abramowitz & Stegun erf approximation --
// no server round-trip, so this has to be self-contained in the browser.
function normCdf(x) {
  const sign = x < 0 ? -1 : 1;
  const ax = Math.abs(x) / Math.SQRT2;
  const a1 = 0.254829592, a2 = -0.284496736, a3 = 1.421413741, a4 = -1.453152027, a5 = 1.061405429, p = 0.3275911;
  const t = 1 / (1 + p * ax);
  const y = 1 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * Math.exp(-ax * ax);
  return 0.5 * (1 + sign * y);
}

// A live in-game win-probability ESTIMATE, not MLB's own (proprietary) model
// -- built from first principles: treat each team's remaining scoring as
// normally distributed around the current lead, with variance shrinking as
// outs run out and a small fixed home-field edge (home teams win ~54% of
// season openers) that shrinks right along with it. Plus a small same-side
// bonus for the batting team's current base/out state (e.g. bases loaded,
// nobody out swings things back toward whoever's up). This is a real
// approximation, not a lookup from Statcast's actual win-expectancy table --
// good enough to be directionally right, not precise to the percentage point.
function computeWinProbability(linescore) {
  const inning = linescore.currentInning;
  if (!inning) return null;
  const isTop = linescore.isTopInning !== undefined ? linescore.isTopInning : (linescore.inningHalf || '') === 'Top';
  const outs = linescore.outs || 0;
  const home = (linescore.teams || {}).home || {};
  const away = (linescore.teams || {}).away || {};
  if (home.runs == null || away.runs == null) return null;
  const offense = linescore.offense || {};

  const outsPerSide = 3;
  const regulationOuts = 54; // 9 innings x 2 halves x 3 outs
  const outsCompleted = (inning - 1) * 6 + (isTop ? 0 : outsPerSide) + outs;
  const totalOuts = inning <= 9 ? regulationOuts : regulationOuts + (inning - 9) * 6;
  let outsRemaining = totalOuts - outsCompleted;
  const tied = home.runs === away.runs;
  if (outsRemaining <= 0 && tied) outsRemaining = 3; // heading to extras -- still very much live
  outsRemaining = Math.max(outsRemaining, 1);

  const baseBonus = (offense.first ? 0.15 : 0) + (offense.second ? 0.3 : 0) + (offense.third ? 0.35 : 0);
  const outMultiplier = outs === 0 ? 1 : outs === 1 ? 0.65 : 0.35;
  const runnerBonus = baseBonus * outMultiplier;

  const sigmaFull = 4.5; // ~typical SD of final run differential across a 9-inning game
  const sigma = Math.max(sigmaFull * Math.sqrt(outsRemaining / regulationOuts), 0.35);
  const homeEdgeFull = 0.452; // Phi(homeEdgeFull / sigmaFull) ~= 0.54, matching home teams' long-run win rate
  const homeEdge = homeEdgeFull * Math.sqrt(outsRemaining / regulationOuts);

  const lead = home.runs - away.runs + (isTop ? -runnerBonus : runnerBonus) + homeEdge;
  const homeWp = normCdf(lead / sigma);
  // Never claim near-certainty while the game's still live -- this is an
  // estimate, not an oracle.
  return Math.min(Math.max(homeWp, 0.02), 0.98);
}

function winProbHtml(linescore, gameData, realWp) {
  // realWp (from MLB's own winProbability endpoint, fetched alongside the
  // live feed in pollLiveGame) wins whenever it's available -- it's the
  // more accurate number, built from real historical game-flow outcomes
  // rather than a normal-distribution approximation. computeWinProbability()
  // is just the fallback for the handful of polls where it isn't (no
  // completed play yet, or that fetch specifically failed this cycle).
  const wp = realWp != null ? realWp : computeWinProbability(linescore);
  if (wp == null) return '';
  const homePct = Math.round(wp * 100);
  const awayPct = 100 - homePct;
  const teams = gameData.teams || {};
  const homeAbbr = (teams.home && (teams.home.abbreviation || teams.home.teamName)) || 'Home';
  const awayAbbr = (teams.away && (teams.away.abbreviation || teams.away.teamName)) || 'Away';
  const label = realWp != null ? 'Win probability' : 'Win probability (est.)';
  return (
    '<div class="wp-panel"><span class="wp-panel-label">' + escapeHtml(label) + '</span>' +
    '<div class="wp-bar"><div class="wp-bar-away" style="width:' + awayPct + '%"></div>' +
    '<div class="wp-bar-home" style="width:' + homePct + '%"></div></div>' +
    '<div class="wp-teams"><span>' + escapeHtml(awayAbbr) + ' <b>' + awayPct + '%</b></span>' +
    '<span>' + escapeHtml(homeAbbr) + ' <b>' + homePct + '%</b></span></div></div>'
  );
}

// Mirrors _game_line_html()'s own Final branch in the Python template
// (and grade_picks.py's _grade_games() grading rules) exactly, so the
// three can never disagree on what counts as a hit -- see this project's
// established pattern for keeping duplicated grading logic in lockstep.
// Needed client-side at all because that Python version only ever
// reaches the page on the NEXT full rebuild (every ~15-60 min); without
// this, a game that just went Final showed a bare score with no
// Moneyline/Run line/Total verdict for however long that gap lasted.
function gradeFinalGameLine(el, homeRuns, awayRuns) {
  if (el.dataset.mlPick === undefined) return; // no pre-game projection to grade against
  // .game-line only exists in the DOM if the game was still Scheduled (or
  // already Final) as of the last full rebuild -- _game_line_html() omits
  // it entirely once a game is seen as Live, and it only comes back,
  // freshly rendered, on the NEXT rebuild. A real game takes ~3 hours and
  // rebuilds happen every ~15-60 min, so by the time a game actually goes
  // Final, .game-line has almost always already been removed -- create it
  // fresh in that case rather than silently doing nothing.
  let line = el.querySelector('.game-line');
  if (!line) {
    const tracker = el.querySelector('.live-tracker');
    if (!tracker) return;
    line = document.createElement('div');
    line.className = 'game-line';
    tracker.parentNode.insertBefore(line, tracker);
  }

  const homeExp = parseFloat(el.dataset.homeExpRuns);
  const awayExp = parseFloat(el.dataset.awayExpRuns);
  const margin = homeRuns - awayRuns; // MLB games never end tied
  const badge = function (hit) { return '<span class="badge badge-' + (hit ? 'hit' : 'miss') + '">' + (hit ? 'HIT' : 'MISS') + '</span>'; };

  const mlPick = el.dataset.mlPick;
  const mlTeam = mlPick === 'home' ? el.dataset.homeTeam : el.dataset.awayTeam;
  const mlHit = (mlPick === 'home') === (margin > 0);
  let picksHtml = '<span>Moneyline: <b>' + escapeHtml(mlTeam) + '</b> ' + badge(mlHit) + '</span>';

  const spreadPick = el.dataset.spreadPick;
  const spreadFavorite = el.dataset.spreadFavorite;
  const spreadLine = parseFloat(el.dataset.spreadLine);
  const spreadTeam = spreadPick === 'home' ? el.dataset.homeTeam : el.dataset.awayTeam;
  const spreadSide = (spreadPick === spreadFavorite ? '-' : '+') + spreadLine;
  const favoriteMargin = spreadFavorite === 'home' ? margin : -margin;
  const favoriteCovers = favoriteMargin > spreadLine;
  const spreadHit = spreadPick === spreadFavorite ? favoriteCovers : !favoriteCovers;
  picksHtml += '<span>Run line: <b>' + escapeHtml(spreadTeam) + ' ' + spreadSide + '</b> ' + badge(spreadHit) + '</span>';

  const totalLine = parseFloat(el.dataset.totalLine);
  const totalPick = el.dataset.totalPick;
  const actualTotal = homeRuns + awayRuns;
  const totalHit = (actualTotal > totalLine) === (totalPick === 'over');
  picksHtml += '<span>Total ' + totalLine + ': <b>' + totalPick.toUpperCase() + '</b> ' + badge(totalHit) + '</span>';

  const diff = Math.round((actualTotal - (homeExp + awayExp)) * 10) / 10;
  const diffTxt = diff >= 0 ? ('+' + diff) : String(diff);

  line.innerHTML =
    '<span class="proj-score">Final score: ' + escapeHtml(el.dataset.awayTeam) + ' ' + awayRuns +
    ' &ndash; ' + escapeHtml(el.dataset.homeTeam) + ' ' + homeRuns + '</span>' +
    '<div class="proj-picks"><span>Projected: <b>' + awayExp + ' &ndash; ' + homeExp + '</b> (total off by ' + diffTxt + ')</span></div>' +
    '<div class="proj-picks">' + picksHtml + '</div>';
}

function renderLiveState(el, data, realWp) {
  const container = el.querySelector('.live-tracker'); // compact: sticky, in <summary>, visible even collapsed
  const detail = el.querySelector('.live-detail'); // heavier detail: NOT sticky, only in the expanded body
  const status = ((data.gameData || {}).status || {}).abstractGameState;
  const linescore = (data.liveData || {}).linescore || {};
  const events = collectGameEvents(data);

  if (status === 'Final') {
    el.dataset.liveDone = 'true';
    updatePlayerBoxScores(el, data, true);
    renderRecentPlays(el, events);
    highlightActivePlayers(el, null, null, null);
    if (detail) detail.innerHTML = '';
    const home = (linescore.teams || {}).home, away = (linescore.teams || {}).away;
    if (home && away && home.runs != null && away.runs != null) {
      gradeFinalGameLine(el, home.runs, away.runs);
    }
    if (!container) return;
    if (home && away && home.runs != null && away.runs != null) {
      container.innerHTML =
        '<span class="badge badge-final">FINAL</span><span class="live-score-line">' + away.runs + ' - ' + home.runs + '</span>';
    }
    return;
  }
  if (status !== 'Live') return; // still Preview (Scheduled/Pre-Game/Warmup/Delayed) -- nothing live to show yet

  updatePlayerBoxScores(el, data, false);
  renderRecentPlays(el, events);

  const home = (linescore.teams || {}).home || {};
  const away = (linescore.teams || {}).away || {};
  const outs = linescore.outs || 0;
  const offense = linescore.offense || {};
  const defense = linescore.defense || {};
  const batter = offense.batter ? offense.batter.fullName : null;
  const onDeck = offense.onDeck ? offense.onDeck.fullName : null;
  const inHole = offense.inHole ? offense.inHole.fullName : null;
  const pitcher = defense.pitcher ? defense.pitcher.fullName : null;
  highlightActivePlayers(el, offense.batter && offense.batter.id, offense.onDeck && offense.onDeck.id, defense.pitcher && defense.pitcher.id);
  const outDots = [0, 1, 2]
    .map(function (i) { return '<span class="out-dot' + (i < outs ? ' out-dot-filled' : '') + '"></span>'; })
    .join('');
  const diamond =
    '<div class="diamond">' +
    '<div class="base base-2b' + (offense.second ? ' base-occupied' : '') + '"></div>' +
    '<div class="base base-3b' + (offense.third ? ' base-occupied' : '') + '"></div>' +
    '<div class="base base-1b' + (offense.first ? ' base-occupied' : '') + '"></div>' +
    '</div>';
  const updated = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  const latest = latestNotableEvent(events);
  const currentPlay = ((data.liveData || {}).plays || {}).currentPlay;
  const count = (currentPlay || {}).count || {};
  const countText = count.balls != null && count.strikes != null ? count.balls + '-' + count.strikes : '';
  const strikeZoneHtml = renderStrikeZone(currentPlay);
  const pitchSeqHtml = renderPitchSequence(currentPlay);
  const wpHtml = winProbHtml(linescore, data.gameData || {}, realWp);

  if (container) {
    container.innerHTML =
      '<div class="live-top-row">' +
      '<span class="badge badge-live">LIVE</span>' +
      '<span class="live-score-line">' + away.runs + ' - ' + home.runs + '</span>' +
      '<span class="live-inning">' + escapeHtml(linescore.inningHalf || '') + ' ' + escapeHtml(linescore.currentInningOrdinal || '') + '</span>' +
      '<span class="live-updated">updated ' + updated + '</span>' +
      '</div>' +
      '<div class="live-field-row">' +
      '<div class="live-state-panel">' +
      diamond +
      '<div class="live-count-outs">' +
      (countText ? '<span class="live-count">' + countText + '</span>' : '') +
      '<span class="live-outs">' + outDots + '</span>' +
      '</div>' +
      '</div>' +
      wpHtml +
      '</div>';
  }

  if (detail) {
    detail.innerHTML =
      '<div class="live-field-row">' +
      (strikeZoneHtml ? '<div class="sz-panel"><span class="sz-panel-label">Pitch location</span>' + strikeZoneHtml + '</div>' : '') +
      (batter || pitcher
        ? '<div class="live-matchup">' +
          (pitcher ? '<span class="live-batter">Pitching: ' + playerPhotoHtml(defense.pitcher && defense.pitcher.id) + '<b>' + escapeHtml(pitcher) + '</b></span>' : '') +
          (batter ? '<span class="live-batter">At bat: ' + playerPhotoHtml(offense.batter && offense.batter.id) + '<b>' + escapeHtml(batter) + '</b></span>' : '') +
          (onDeck ? '<span class="live-batter sub">On deck: ' + playerPhotoHtml(offense.onDeck && offense.onDeck.id) + escapeHtml(onDeck) + '</span>' : '') +
          (inHole ? '<span class="live-batter sub">In the hole: ' + playerPhotoHtml(offense.inHole && offense.inHole.id) + escapeHtml(inHole) + '</span>' : '') +
          '</div>'
        : '') +
      '</div>' +
      pitchSeqHtml +
      (latest ? '<div class="live-notable">' + escapeHtml(latest.text) + '</div>' : '');
  }
}

document.addEventListener('DOMContentLoaded', function () {
  // Guarded as a whole, not element-by-element: this script is shared with
  // pages (like track-record.html) that have no filter toolbar at all --
  // any one of these calling .addEventListener on a missing element would
  // throw and abort the rest of this handler, silently breaking initTheme()
  // and localizeGameTimes() too even though neither depends on the toolbar.
  if (document.getElementById('dateFilter')) {
    document.getElementById('dateFilter').addEventListener('change', applyFilters);
    document.getElementById('roleFilter').addEventListener('change', applyFilters);
    document.getElementById('searchBox').addEventListener('input', applyFilters);
    document.getElementById('confirmedOnly').addEventListener('change', applyFilters);
    applyFilters();
  }
  initTheme();
  localizeGameTimes();
  initLiveTracker();
  initAutoRefresh();
  initChartTooltip();
  initGameCardAccordion();
  syncStickyOffset();
  window.addEventListener('resize', syncStickyOffset);
  syncFavoriteButtons();
  renderFavoritesPanel();
});

// The filter toolbar (dropdowns/search) is its own sticky element pinned at
// top:0 -- an open game card's summary is ALSO sticky, and without this it
// would stack at the same top:0, letting the toolbar's higher z-index paint
// over the summary's own title/score. Measured live (not hardcoded) because
// the toolbar wraps to more rows, and gets taller, on narrow/mobile widths.
// No-op (falls back to the CSS default of 0px) on pages with no toolbar.
function syncStickyOffset() {
  const toolbar = document.querySelector('.toolbar');
  const height = toolbar ? toolbar.getBoundingClientRect().height : 0;
  document.documentElement.style.setProperty('--sticky-offset', height + 'px');
}
</script>
"""

NORMAL_STATUSES = {"Scheduled", "Pre-Game", "Warmup", "In Progress", "Final", "Game Over", "Completed Early"}
FINAL_STATUSES = {"Final", "Game Over", "Completed Early"}


def _slug(label):
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def _fmt_date(d):
    if not d:
        return None
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d")
    except ValueError:
        return d


def fmt_timestamp(ts):
    """ISO timestamp -> 'Dec 2, 2026, 08:51 UTC' (falls back to the raw string)."""
    if not ts:
        return "never"
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return str(ts)
    return dt.strftime("%b %-d, %Y, %H:%M UTC")


def fmt_long_date(d):
    """'2026-09-20' -> 'Sunday, Sep 20, 2026'."""
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%A, %b %-d, %Y")
    except (TypeError, ValueError):
        return d or ""


REPO_URL = "https://github.com/joshuam0y/mlb-player-props"
FAVICON = '<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 16 16%22%3E%3Crect width=%2216%22 height=%2216%22 fill=%22%2316457a%22/%3E%3C/svg%3E">'


def masthead_html(active):
    """Shared top nav for all three pages. `active` is 'slate', 'track' or 'bets'."""
    links = [("slate", "index.html", "Slate"), ("track", "track-record.html", "Track record"), ("bets", "my-bets.html", "My bets")]
    nav = "".join(
        f'<a href="{href}"{" class=\"active\"" if key == active else ""}>{label}</a>' for key, href, label in links
    )
    return f"""
    <header class="masthead">
      <div><a class="brand-name" href="index.html">MLB Player Props</a><span class="brand-tag">Projections and grading from public MLB data</span></div>
      <nav class="masthead-nav">{nav}<a href="{REPO_URL}">Code</a><button id="themeToggle" class="theme-toggle" type="button">Dark mode</button></nav>
    </header>"""


def _status_badge(status):
    if not status or status in NORMAL_STATUSES:
        return ""
    return _badge(status.upper(), "alert")


def _badge(label, kind):
    return f'<span class="badge badge-{kind}">{html.escape(label)}</span>'


# MLB's own image CDN (mlbstatic.com, Cloudinary-backed, no auth) -- keyed by
# each player's permanent MLB person id, not by team, so a trade never makes
# a photo stale: the id doesn't change, and nothing here is cached locally --
# every page load fetches straight from MLB's CDN, so whichever team's roster
# sync already has a player under (current_team_id, unrelated to this) is
# all that determines correctness, same as it always did. w_56,h_56,c_fill,
# g_face crops square on the face specifically, at 2x a 28px display size for
# a crisp look on high-DPI screens without pulling the full ~300px original.
def _player_photo_html(player_id):
    if not player_id:
        return ""
    url = f"https://img.mlbstatic.com/mlb-photos/image/upload/w_56,h_56,c_fill,g_face,q_100/v1/people/{player_id}/headshot/67/current"
    return f'<img class="player-photo" src="{url}" loading="lazy" alt="" onerror="this.style.display=\'none\'">'


def _star_html(player_id, star_player_id):
    """best_prop_star() in build_props.py already picked the one player on this team side (batter or pitcher) with the strongest pre-game Best prop signal -- this just marks them."""
    if not star_player_id or player_id != star_player_id:
        return ""
    return '<span class="star-badge" title="Best prop on this team tonight">★</span>'


def _trend_badge(trend):
    if trend == "hot":
        return _badge("HOT", "hot")
    if trend == "cold":
        return _badge("COLD", "cold")
    return ""


def _pitcher_form_badge(trend):
    if trend == "dominant":
        return _badge("DOMINANT FORM", "hot")
    if trend == "rough":
        return _badge("ROUGH STRETCH", "cold")
    return ""


def _injury_badge(injury):
    return _badge(f"INJURED ({injury['status']})", "injury") if injury else ""


def _matchup_badge(matchup):
    if not matchup:
        return ""
    if matchup.get("favorable"):
        return _badge("GOOD MATCHUP", "matchup")
    if matchup.get("unfavorable"):
        return _badge("TOUGH MATCHUP", "cold")
    return ""


_HAND_WORD = {"L": "left-handed", "R": "right-handed", "S": "switch-hitting"}


def _matchup_text(bat_side, matchup):
    """
    Plain-language reasoning behind the GOOD/TOUGH MATCHUP badge -- what
    actually makes it good or bad, not just the label. Built from the same
    two numbers the badge itself is computed from (platoon side + this
    specific pitcher's actual average-against that hand), so the
    explanation can never disagree with the badge.
    """
    if not matchup or matchup.get("favorable") is None:
        return None
    if not matchup.get("favorable") and not matchup.get("unfavorable"):
        return None
    side_word = _HAND_WORD.get(bat_side, "This")
    platoon_txt = (
        "has the platoon advantage (opposite-handed)" if matchup.get("platoon") == "opposite-hand"
        else "is on the same-handed side (no platoon advantage)"
    )
    avg = matchup.get("pitcher_avg_against")
    avg_txt = f"{avg:.3f}" if avg is not None else None
    if matchup.get("favorable"):
        base = f"{side_word.capitalize()} batter who {platoon_txt} against tonight's pitcher"
        if avg_txt:
            base += f", who has allowed a {avg_txt} average to that side this season"
        return base + "."
    base = f"{side_word.capitalize()} batter who {platoon_txt} against tonight's pitcher"
    if avg_txt:
        base += f", who has held that side to just a {avg_txt} average this season"
    return base + "."


def _streak_badge(streak):
    return _badge(f"{streak}-GAME HIT STREAK", "streak") if streak and streak >= 3 else ""


def _workload_badge(workload_tier):
    """pitcher_workload_tier() in build_props.py -- flags a short-outing arm nominally starting tonight (an opener/bulk/bullpen-game situation), which is also why opposing batters below show no Matchup edge/Tough matchup badge against him specifically."""
    return _badge("BULLPEN GAME", "caveat") if workload_tier == "reliever" else ""


def _workload_text(workload_tier):
    if workload_tier != "reliever":
        return None
    return (
        "Averages short outings this season -- likely won't face the lineup more than once, so opposing "
        "batters' Matchup edge/Tough matchup reads don't apply the way they would against a real starter "
        "(no way to predict which relievers follow him)."
    )


def _team_form_badge(form):
    streak = (form or {}).get("streak") or 0
    if streak >= 3:
        return _badge(f"{streak}-GAME WIN STREAK", "hot")
    if streak <= -3:
        return _badge(f"{abs(streak)}-GAME LOSING STREAK", "cold")
    return ""


def _team_form_text(form):
    if not form or not form.get("record_games"):
        return ""
    diff = form["run_diff"]
    diff_txt = f"+{diff}" if diff >= 0 else str(diff)
    return f'<span class="sub">{form["wins"]}-{form["losses"]} last {form["record_games"]} ({diff_txt} run diff)</span>'


def _caveat_badge(trend_caveat):
    return _badge("LIKELY LUCK", "caveat") if trend_caveat == "babip_driven" else ""


def _best_prop_text(entry):
    prop = entry.get("best_prop")
    direction = entry.get("best_prop_direction")
    if not prop:
        return None
    verb = "OVER" if direction == "over" else "UNDER"
    pct = prop["pct"] if direction == "over" else 100 - prop["pct"]
    season_pct = prop.get("season_pct", prop["pct"])
    season_pct = season_pct if direction == "over" else 100 - season_pct
    return (
        f'Best prop: {html.escape(prop["label"])} &mdash; {verb} {prop["line"]} '
        f"({pct}% recently vs. {round(season_pct)}% this season)"
    )


def _best_prop_html(entry):
    text = _best_prop_text(entry)
    direction = entry.get("best_prop_direction")
    return f'<div class="best-prop best-prop-{direction}">{text}</div>' if text else ""


def _matchup_lean_html(entry, role):
    """
    The matchup-adjusted lean itself only needs a confirmed lineup + known
    opposing pitcher, both set well before first pitch -- no reason to
    withhold it pre-game just because "Best prop" above already headlines
    a different signal. Once the game's actually started, the box score
    sits right next to it, and this is the one thing it doesn't say for
    itself: which side of a line the model called beforehand.
    """
    lean = entry.get("matchup_lean")
    if not lean:
        return ""
    verb = "OVER" if lean["direction"] == "over" else "UNDER"
    # result (hit/miss) is computed in build_props.py's _lean_with_result(),
    # against this exact same line, the moment there's a real result to
    # check it against -- otherwise this line just restated the pre-game
    # call forever, even once the box score right next to it already
    # answered the obvious next question. That server-side result can lag
    # the box score right next to it by up to an hour or more, though --
    # confirmed on a real case: a player's live box score already showed a
    # clearing hit while this still showed no verdict at all, because
    # sync_stats.py (the only thing that populates the DB column this
    # reads from) hadn't caught up to that at-bat yet. data-category/line/
    # direction let the client-side live tracker (updateMatchupLeanLive())
    # recompute the SAME verdict itself from the live box score it's
    # already polling every 30s, closing that gap entirely -- this
    # server-rendered result is just the pre-live-JS starting point.
    result = lean.get("result")
    result_html = f" {_badge(result.upper(), result)}" if result else ""
    # data-player-id lives directly on THIS element (not just inherited from
    # some ancestor row) so updateMatchupLeanLive() can find it with a
    # single self-contained selector, the same pattern .boxscore-line
    # already uses -- confirmed real bug this fixes: a batter's row nests
    # this div inside the same <tr data-player-id=...>, so the old
    # ancestor-based selector happened to work there, but a pitcher's own
    # card puts this div as a SIBLING of (not nested inside) its
    # data-player-id div, so the live HIT/MISS badge could never attach
    # for any pitcher no matter how clearly the box score next to it had
    # already cleared the line.
    return (
        f'<div class="matchup-lean prop-lean-{lean["direction"]}" data-role="{role}" data-player-id="{entry["player_id"]}" '
        f'data-category="{html.escape(lean["label"])}" data-line="{lean["line"]}" data-direction="{lean["direction"]}">'
        f'Predicted: {html.escape(lean["label"])} {verb} {lean["line"]}{result_html}</div>'
    )


def _pitcher_matchup_text(matchup):
    if not matchup:
        return []
    tough = matchup.get("tough_matchups") or []
    exploitable = matchup.get("exploitable_matchups") or []
    lines = []
    if tough:
        lines.append(f'Tough matchup tonight for: {html.escape(", ".join(tough))}')
    if exploitable:
        lines.append(f'Watch out for: {html.escape(", ".join(exploitable))} (batter has the edge)')
    return lines


def _fatigue_text(fatigue):
    if not fatigue:
        return None
    ratio = fatigue["fatigue_ratio"]
    if ratio >= 1.2:
        return f'Opposing bullpen has thrown a lot lately: {fatigue["recent_innings"]} innings in the last 2 days'
    if ratio <= 0.7:
        return f'Opposing bullpen is well-rested: only {fatigue["recent_innings"]} innings in the last 2 days'
    return None


def _game_status_badge(status):
    """
    LIVE vs FINAL for a specific player's box-score line -- a synced game
    log row can exist mid-game (the API reports partial in-progress stats,
    not just completed-game ones), so a hardcoded "Final" label was
    actively wrong for a game that hadn't ended yet. Anything not in
    FINAL_STATUSES but with a game log row already means play is underway.
    """
    return _badge("FINAL", "final") if status in FINAL_STATUSES else _badge("LIVE", "live")


def _boxscore_grid_html(pairs):
    cells = "".join(f'<div class="bx-stat"><b>{v}</b><small>{k}</small></div>' for k, v in pairs)
    return f'<div class="bx-grid">{cells}</div>'


def _boxscore_header_html(status, volume_label=None, volume_value=None):
    volume_html = f'<span class="bx-volume">{volume_value} {volume_label}</span>' if volume_label else ""
    return f'<div class="bx-header">{_game_status_badge(status)}{volume_html}</div>'


def _batter_boxscore_html(gr, status, player_id):
    """
    A compact MLB.com-style box (badge on its own line, a fixed 3-column
    stat grid below) for this player's actual game, instead of a run-on
    sentence -- a grid lays out the same regardless of this column's
    width, where flex-wrap alone wrapped unpredictably in the narrower
    "Recent form" column.

    Main grid leads with AB (essential context -- "how many at-bats") then
    exactly BATTER_PROP_CATEGORIES, same order: these are the stats the
    props/grading actually key off, so the box score a reader checks a
    pick against should show precisely those numbers, not a generic
    AB-R-H-RBI-BB-SO line that only partly overlaps them. 2B/3B/SB aren't
    graded prop categories here; kept as a secondary row, shown only when
    they actually happened, so a 0-for-4 night isn't padded with zeroes.

    The outer div (and its data-player-id) is always emitted, even with no
    game_result yet -- our own build only refreshes every ~15 minutes, so
    live_tracker in SCRIPT below re-fetches and re-fills this same element
    every ~30s directly from MLB's live feed; it needs a container to
    target regardless of whether this player had a stat line the last time
    our own pipeline ran.
    """
    inner = ""
    if gr:
        stats = [
            ("AB", gr["at_bats"]), ("H", gr["hits"]), ("TB", gr["total_bases"]),
            ("HR", gr["home_runs"]), ("RBI", gr["rbi"]), ("R", gr["runs"]), ("BB", gr["base_on_balls"]),
        ]
        extras = [(label, gr.get(key)) for key, label in (("doubles", "2B"), ("triples", "3B"), ("stolen_bases", "SB")) if gr.get(key)]
        extra_html = _boxscore_grid_html(extras) if extras else ""
        inner = f'{_boxscore_header_html(status)}{_boxscore_grid_html(stats)}{extra_html}'
    return f'<div class="boxscore-line" data-player-id="{player_id}">{inner}</div>'


def _pitcher_boxscore_html(gr, status, player_id):
    """Main grid leads with IP then exactly PITCHER_PROP_CATEGORIES (Strikeouts, Runs Allowed -- earned_runs, Hits Allowed, Walks Allowed), same reasoning as the batter box above."""
    inner = ""
    if gr:
        stats = [
            ("IP", gr["innings_pitched"]), ("SO", gr["strike_outs"]),
            ("ER", gr["earned_runs"]), ("H", gr["hits"]), ("BB", gr["base_on_balls"]),
        ]
        # R (total runs) and HR aren't graded prop categories here (Runs
        # Allowed is keyed off earned runs specifically) -- shown only when
        # they differ from what's already in the main grid, so an all-earned,
        # no-homer outing doesn't get cluttered with redundant zeroes.
        extras = []
        if gr["runs"] != gr["earned_runs"]:
            extras.append(("R", gr["runs"]))
        if gr.get("home_runs"):
            extras.append(("HR", gr["home_runs"]))
        extra_html = _boxscore_grid_html(extras) if extras else ""
        inner = f'{_boxscore_header_html(status)}{_boxscore_grid_html(stats)}{extra_html}'
    return f'<div class="boxscore-line" data-player-id="{player_id}">{inner}</div>'


def _category_projection_html(cat):
    line = cat["primary_line"]
    today = cat.get("today_projection")
    if today is None:
        return f"Projected line: <b>{line}</b>"
    lean = cat.get("lean")
    if lean is None:
        return f"Projected line: <b>{line}</b> &middot; Today: {today} (even)"
    return f'Projected line: <b>{line}</b> &middot; Today: <span class="prop-lean-{lean}">{today} (lean {lean.upper()})</span>'


def _prop_categories_html(categories, row_id, headline_html=""):
    if not categories:
        return (
            f'<tr id="{row_id}" class="prop-detail" style="display:none">'
            f'<td colspan="5">{headline_html}<span class="sub">No recent-game data yet.</span></td></tr>'
        )
    cats_html = []
    for cat in categories:
        values = cat.get("values") or []
        dates = cat.get("dates") or [None] * len(values)
        line = cat["primary_line"]
        max_v = max([*values, line]) or 1
        baseline_pct = min(max(line / max_v * 100, 0), 100)
        bars = []
        for v, d in zip(values, dates):
            is_over = v > line
            bar_cls = "prop-bar-over" if is_over else "prop-bar-under"
            height = max(v / max_v * 100, 4)
            date_txt = _fmt_date(d)
            status_word = "over" if is_over else "under"
            # green-vs-red (like any red/green pair) is a near-total colorblind
            # collision for deuteranopia (measured CVD deltaE ~4, well below
            # even the lenient "needs a secondary encoding" floor) -- bar
            # height relative to the dashed baseline line already gives a
            # positional secondary encoding, but the word "over"/"under" is
            # spelled out here too, in both the visual tooltip (see SCRIPT's
            # showChartTooltip) and this aria-label, so meaning never depends
            # on color alone either for a colorblind sighted user or a screen
            # reader. A plain title="" attribute doesn't fire on tap on
            # mobile at all, which is why this uses a real custom tooltip
            # instead (delegated in SCRIPT, not per-bar listeners -- a
            # multi-day dashboard can have hundreds of these).
            label = f"{v} {cat['label'].lower()}" + (f" on {date_txt}" if date_txt else "") + f" — {status_word} the {line} line"
            bars.append(
                f'<div class="prop-bar {bar_cls}" data-value="{v}" data-status="{status_word}" '
                f'data-tooltip="{html.escape(label)}" style="height:{height:.0f}%" '
                f'role="img" aria-label="{html.escape(label)}"></div>'
            )
        rates = " &middot; ".join(f'{r["pct"]}% over {r["line"]}' for r in cat["hit_rates"])
        slug = _slug(cat["label"])
        cats_html.append(f"""
        <div class="prop-cat" data-category="{slug}">
          <div class="prop-cat-label">{html.escape(cat["label"])}</div>
          <div class="prop-projection">{_category_projection_html(cat)}</div>
          <div class="prop-line-input">
            <label>Line: <input type="number" step="0.5" value="{line}" data-model-line="{line}"
              oninput="updatePropLine(this)" onclick="event.stopPropagation()"></label>
            <button type="button" class="prop-line-reset" onclick="event.stopPropagation(); resetPropLine(this)"
              title="Reset to this site's own projected line">&#8635;</button>
          </div>
          <div class="prop-bars" style="--baseline:{baseline_pct:.0f}%">
            <div class="prop-baseline"></div>
            {"".join(bars)}
          </div>
          <div class="prop-rate">{rates} (last {len(values)})</div>
          <div class="prop-avg">Avg {cat["average"]}/game recently &middot; dashed line = the line above &middot;
            <span class="legend-dot legend-dot-over"></span>cleared &nbsp;<span class="legend-dot legend-dot-under"></span>missed
            &middot; tap or hover a bar for the exact game</div>
        </div>
        """)
    return (
        f'<tr id="{row_id}" class="prop-detail" style="display:none">'
        f'<td colspan="5">{headline_html}<div class="prop-grid">{"".join(cats_html)}</div></td></tr>'
    )


def _pitcher_html(p, row_id, fatigue, status, star_player_id=None):
    if not p:
        return '<div class="pitcher-line sub">No probable pitcher announced</div>'
    l5 = p["l5"]
    l5_txt = (
        f"Last 5 starts: {l5['strike_outs']} strikeouts, {l5['earned_runs']} runs allowed, {l5['era']} ERA"
        if l5
        else "No recent starts on record yet"
    )
    season = p["season"]
    # Skipped entirely for a reliever-tier pitcher (see pitcher_workload_tier()'s
    # own docstring) -- a "season" W-L/ERA/WHIP line reads as a starter's
    # record, but a bullpen-game opener/piggyback arm's own decisions and
    # rate stats over a season of short outings aren't the same kind of
    # signal and would just be misleading dressed up the same way.
    season_txt = (
        f"Season: {season['wins']}-{season['losses']}, {season['era']} ERA, {season['whip']} WHIP, "
        f"{season['strike_outs']} K in {season['innings_pitched']} IP"
        if season and p.get("workload_tier") != "reliever"
        else None
    )
    confirmed_badge = _badge("CONFIRMED", "confirmed") if p.get("lineup_confirmed") else _badge("PROJECTED", "projected")
    badges = " ".join(
        x for x in [
            confirmed_badge, _pitcher_form_badge(p.get("form_trend")), _injury_badge(p["injury"]),
            _workload_badge(p.get("workload_tier")),
        ] if x
    )
    boxscore_html = _pitcher_boxscore_html(p.get("game_result"), status, p["player_id"])
    matchup_lean_html = _matchup_lean_html(p, "pitcher")

    bullets = [l5_txt]
    if season_txt:
        bullets.insert(0, season_txt)
    workload_text = _workload_text(p.get("workload_tier"))
    if workload_text:
        bullets.append(workload_text)
    best_prop_text = _best_prop_text(p)
    if best_prop_text:
        bullets.append(best_prop_text)
    bullets.extend(_pitcher_matchup_text(p.get("opponent_matchup")))
    fatigue_text = _fatigue_text(fatigue)
    if fatigue_text:
        bullets.append(fatigue_text)
    if p.get("headlines"):
        h = p["headlines"][0]
        bullets.append(
            f'<a class="headline-link" href="{html.escape(h["link"])}" target="_blank" rel="noopener" '
            f'onclick="event.stopPropagation()">{html.escape(h["title"][:60])}</a>'
        )
    bullets_html = "".join(f"<li>{b}</li>" for b in bullets)

    return f"""
    <div class="pitcher-line pitcher-row" data-player-id="{p["player_id"]}" data-favorite-key="{p["player_id"]}" data-row-id="{row_id}" data-name="{html.escape(p["name"])}" onclick="toggleDetail('{row_id}')">
      <span class="expand-arrow"></span>{_player_photo_html(p["player_id"])}<b>{html.escape(p["name"])}</b> ({html.escape(p["pitch_hand"] or "?")}, throws) {_star_html(p["player_id"], star_player_id)}
      <button type="button" class="favorite-toggle" data-favorite-key="{p["player_id"]}" onclick="toggleFavorite(event, '{p["player_id"]}')">&#9825;</button>
      {badges}
    </div>
    {boxscore_html}
    {matchup_lean_html}
    <ul class="team-summary">{bullets_html}</ul>
    <table><tbody>{_prop_categories_html(p.get("prop_categories"), row_id)}</tbody></table>
    """


def _batter_rows(batters, id_prefix, status, star_player_id=None):
    if not batters:
        return '<tr><td colspan="5" class="sub">No batter data yet</td></tr>'
    rows = []
    for i, b in enumerate(batters):
        row_id = f"{id_prefix}-{i}"
        order = f"#{b['batting_order']}" if b["batting_order"] else "-"
        l7 = b["l7"]
        l7_avg_txt = f"{l7['avg']:.3f}" if l7 and l7["avg"] is not None else "-"
        l7_txt = (
            f"Last 7 games: {l7['hits']} hits, {l7['home_runs']} home runs, {l7['rbi']} RBIs, batting {l7_avg_txt}"
            if l7
            else "No recent games on record yet"
        )
        season = b["season"]
        season_txt = (
            f"Season: {season['avg']:.3f} AVG, {season['home_runs']} HR, {season['rbi']} RBI, {season['runs']} R"
            if season and season["avg"] is not None
            else "-"
        )
        headline = (
            f'<a class="headline-link" href="{html.escape(b["headlines"][0]["link"])}" target="_blank" rel="noopener" onclick="event.stopPropagation()">'
            f'{html.escape(b["headlines"][0]["title"][:60])}</a>'
            if b["headlines"]
            else ""
        )
        badges = " ".join(
            x
            for x in [
                _trend_badge(b["trend"]),
                _caveat_badge(b.get("trend_caveat")),
                _matchup_badge(b.get("matchup")),
                _streak_badge(b.get("hit_streak")),
                _injury_badge(b["injury"]),
            ]
            if x
        )
        boxscore_html = _batter_boxscore_html(b.get("game_result"), status, b["player_id"])
        matchup_lean_html = _matchup_lean_html(b, "batter")
        rows.append(
            f'<tr class="player-row" data-player-id="{b["player_id"]}" data-favorite-key="{b["player_id"]}" data-row-id="{row_id}" data-name="{html.escape(b["name"])}" onclick="toggleDetail(\'{row_id}\')">'
            f'<td data-label="Order">{order}</td>'
            f'<td data-label="Batter" class="name-cell"><span class="expand-arrow"></span>{_player_photo_html(b["player_id"])}{html.escape(b["name"])} '
            f'<span class="sub">({html.escape(b.get("position") or "?")}, {html.escape(b["bat_side"] or "?")} handed)</span> {_star_html(b["player_id"], star_player_id)}'
            f'<button type="button" class="favorite-toggle" data-favorite-key="{b["player_id"]}" onclick="toggleFavorite(event, \'{b["player_id"]}\')">&#9825;</button></td>'
            f'<td data-label="Flags">{badges}</td>'
            f'<td data-label="Recent form">{boxscore_html}{matchup_lean_html}{html.escape(l7_txt)}<div class="sub">{season_txt}</div>{_best_prop_html(b)}</td>'
            f'<td data-label="News" class="col-news">{headline}</td></tr>'
        )
        # The News column is hidden on narrow screens (see .col-news media
        # query) -- .headline-mobile-only is the opposite (hidden except on
        # narrow screens), so a matched headline is still reachable there
        # instead of just disappearing along with the column.
        headline_detail = f'<div class="headline-mobile-only">{headline}</div>' if headline else ""
        matchup_text = _matchup_text(b["bat_side"], b.get("matchup"))
        matchup_kind = "good" if b["matchup"].get("favorable") else "tough"
        matchup_detail = f'<div class="matchup-explain matchup-explain-{matchup_kind}">{matchup_text}</div>' if matchup_text else ""
        rows.append(_prop_categories_html(b.get("prop_categories"), row_id, headline_html=headline_detail + matchup_detail))
    return "\n".join(rows)


def _team_summary_html(side):
    # Hidden per explicit feedback that the generated summaries weren't
    # good enough to show -- sync_team_summaries.py still runs and stores
    # them, so re-enabling later is just restoring this body.
    return ""


def _team_col_html(side, id_prefix, status, side_key):
    tag_kind = "confirmed" if side["lineup_confirmed"] else "projected"
    tag_label = "CONFIRMED" if side["lineup_confirmed"] else "PROJECTED"
    form = side.get("form")
    return f"""
    <div class="team-col" data-side="{side_key}">
      <div class="team-title">{html.escape(side["team_name"] or "?")} {_badge(tag_label, tag_kind)}{_team_form_badge(form)}</div>
      <div class="team-form">{_team_form_text(form)}</div>
      {_team_summary_html(side)}
      <div class="pitcher-block">
        {_pitcher_html(side["probable_pitcher"], f"{id_prefix}-p", side.get("opponent_bullpen_fatigue"), status, side.get("star_player_id"))}
      </div>
      <div class="batter-block">
        <div class="table-scroll">
        <table>
          <thead><tr><th>Order</th><th>Batter</th><th>Flags</th><th>Recent form</th><th class="col-news">News</th></tr></thead>
          <tbody>{_batter_rows(side["batters"], f"{id_prefix}-b", status, side.get("star_player_id"))}</tbody>
        </table>
        </div>
      </div>
      <div class="subs-list" data-side="{side_key}"></div>
    </div>
    """


def _game_search_blob(g):
    names = [g["home"]["team_name"] or "", g["away"]["team_name"] or ""]
    for side in (g["home"], g["away"]):
        if side["probable_pitcher"]:
            names.append(side["probable_pitcher"]["name"])
        names.extend(b["name"] for b in side["batters"])
    return html.escape(" ".join(names).lower())


def _game_summary_flags(g):
    flags = []
    if g["home"]["lineup_confirmed"] or g["away"]["lineup_confirmed"]:
        flags.append(_badge("CONFIRMED", "confirmed"))
    hot_count = sum(1 for side in (g["home"], g["away"]) for b in side["batters"] if b["trend"] == "hot")
    if hot_count:
        flags.append(_badge(f"{hot_count} HOT", "hot"))
    matchup_count = sum(
        1 for side in (g["home"], g["away"]) for b in side["batters"] if b["matchup"] and b["matchup"].get("favorable")
    )
    if matchup_count:
        flags.append(_badge(f"{matchup_count} GOOD MATCHUPS", "matchup"))
    taxed = sum(
        1 for side in (g["home"], g["away"])
        if side.get("opponent_bullpen_fatigue") and side["opponent_bullpen_fatigue"]["fatigue_ratio"] >= 1.2
    )
    if taxed:
        flags.append(_badge("BULLPEN TAXED", "caveat"))
    return "".join(flags)


def _grading_attrs_html(g):
    """
    Moneyline/Run line/Total pick fields (same derivation _game_line_html()
    itself uses for the pre-game picks text below), embedded as data-*
    attributes on the OUTER game-card element -- not on .game-line, which
    disappears entirely once a game goes live (see _game_line_html()'s own
    comment) and only reappears, freshly rendered, on the NEXT full
    rebuild. A real game takes ~3 hours; a rebuild happens every ~15-60
    min, so .game-line is essentially always gone well before a game
    actually finishes. Embedding these on the card itself instead means
    they survive scheduled -> live -> final untouched, so the client-side
    live tracker can grade Moneyline/Run line/Total the moment a game goes
    Final (renderLiveState's own gradeFinalGameLine(), SCRIPT below)
    instead of only showing a verdict after that next rebuild -- a real
    gap otherwise, right when someone's actually looking at a game that
    just ended.
    """
    p = g.get("projection")
    if not p or p.get("home_exp_runs") is None or p.get("away_exp_runs") is None:
        return ""
    home_win_prob = p["home_win_prob"]
    ml_pick = p.get("moneyline_pick") or ("home" if home_win_prob >= 0.5 else "away")
    spread_favorite = p.get("spread_favorite") or ("home" if home_win_prob >= 0.5 else "away")
    spread_pick = p.get("spread_pick")
    if spread_pick is None:
        cover = p.get("spread_cover_prob") or 0
        spread_pick = "home" if cover >= 0.5 else "away"
    total_pick = p.get("total_pick") or ("over" if p.get("over_prob", 0.5) >= 0.5 else "under")
    return (
        f' data-home-team="{html.escape(g["home"]["team_name"] or "?")}" data-away-team="{html.escape(g["away"]["team_name"] or "?")}"'
        f' data-home-exp-runs="{p["home_exp_runs"]}" data-away-exp-runs="{p["away_exp_runs"]}"'
        f' data-ml-pick="{ml_pick}" data-spread-pick="{spread_pick}" data-spread-favorite="{spread_favorite}"'
        f' data-spread-line="{p.get("spread_line", 1.5)}" data-total-line="{p["total_line"]}" data-total-pick="{total_pick}"'
    )


def _game_line_html(g):
    if g.get("home_score") is not None:
        final_html = (
            f'<span class="proj-score">Final score: {html.escape(g["away"]["team_name"] or "?")} {g["away_score"]} '
            f'&ndash; {html.escape(g["home"]["team_name"] or "?")} {g["home_score"]}</span>'
        )
        p = g.get("projection")
        # p is this game's LAST projection before it went final -- comparing
        # it to the real score is exactly "how close was the model," so it's
        # kept alongside the final score rather than dropped once the
        # projection is no longer "live" information.
        if not p or p.get("home_exp_runs") is None or p.get("away_exp_runs") is None:
            return f'<div class="game-line">{final_html}</div>'
        proj_total = p["away_exp_runs"] + p["home_exp_runs"]
        actual_total = g["away_score"] + g["home_score"]
        diff = round(actual_total - proj_total, 1)
        diff_txt = f"+{diff}" if diff >= 0 else str(diff)

        # Same grading rules as grade_picks.py's _grade_games() (the
        # permanent Track Record verdict) -- mirrored exactly here so the
        # two can never disagree on what counts as a hit.
        margin = g["home_score"] - g["away_score"]  # MLB games never end tied
        ml_pick = p.get("moneyline_pick") or ("home" if p["home_win_prob"] >= 0.5 else "away")
        ml_team = g["home"]["team_name"] if ml_pick == "home" else g["away"]["team_name"]
        ml_hit = (ml_pick == "home") == (margin > 0)
        picks_html = f'<span>Moneyline: <b>{html.escape(ml_team or "?")}</b> {_badge("HIT" if ml_hit else "MISS", "hit" if ml_hit else "miss")}</span>'

        spread_pick = p.get("spread_pick")
        spread_favorite = p.get("spread_favorite") or ("home" if p["home_win_prob"] >= 0.5 else "away")
        if spread_pick is None:
            cover = p.get("spread_cover_prob") or 0
            spread_pick = "home" if cover >= 0.5 else "away"
        if spread_pick:
            spread_line = p.get("spread_line", 1.5)
            spread_team = g["home"]["team_name"] if spread_pick == "home" else g["away"]["team_name"]
            spread_side = f"-{spread_line}" if spread_pick == spread_favorite else f"+{spread_line}"
            favorite_margin = margin if spread_favorite == "home" else -margin
            favorite_covers = favorite_margin > spread_line
            spread_hit = favorite_covers if spread_pick == spread_favorite else not favorite_covers
            picks_html += (
                f'<span>Run line: <b>{html.escape(spread_team or "?")} {spread_side}</b> '
                f'{_badge("HIT" if spread_hit else "MISS", "hit" if spread_hit else "miss")}</span>'
            )

        total_line = p.get("total_line")
        if total_line is not None:
            total_pick = p.get("total_pick") or ("over" if p.get("over_prob", 0.5) >= 0.5 else "under")
            total_hit = (actual_total > total_line) == (total_pick == "over")
            picks_html += (
                f'<span>Total {total_line}: <b>{total_pick.upper()}</b> '
                f'{_badge("HIT" if total_hit else "MISS", "hit" if total_hit else "miss")}</span>'
            )

        return f"""
        <div class="game-line">
          {final_html}
          <div class="proj-picks"><span>Projected: <b>{p["away_exp_runs"]} &ndash; {p["home_exp_runs"]}</b> (total off by {diff_txt})</span></div>
          <div class="proj-picks">{picks_html}</div>
        </div>
        """

    # A game already in progress gets NO static score line here -- that's
    # exactly what used to bite us: this only ever reflects whatever our
    # own build last saw (every ~15-60 min), so it would sit there looking
    # frozen right next to the client-side .live-tracker below (SCRIPT's
    # initLiveTracker/renderLiveState), which actually re-fetches MLB's own
    # feed every ~30s. Two score displays, one stale and one live, reads as
    # "it's not updating" even when the real one is -- so for a game that's
    # started but isn't final yet, .live-tracker is the ONLY score shown.
    p = g.get("projection")
    if g.get("live_score"):
        return ""

    if not p:
        return ""

    # A team can't literally score half a run -- unlike the total-runs LINE
    # (always .5, so it can't push), the projected score itself is just an
    # average outcome, so it's shown as the raw decimal (e.g. "3.2 - 4.7").
    home_score, away_score = p["home_exp_runs"], p["away_exp_runs"]

    home_win_prob = p["home_win_prob"]
    ml_pick = p.get("moneyline_pick") or ("home" if home_win_prob >= 0.5 else "away")
    ml_team = g["home"]["team_name"] if ml_pick == "home" else g["away"]["team_name"]
    ml_prob = home_win_prob if ml_pick == "home" else 1 - home_win_prob

    spread_line = p.get("spread_line", 1.5)
    # spread_favorite is who's actually assigned -1.5 (the moneyline
    # favorite, matching real sportsbook convention) -- NOT always home.
    # Legacy projection snapshots predating this fix don't have it; falling
    # back to home_win_prob (always present) derives the same answer rather
    # than assuming home, which was the actual bug being fixed here.
    spread_favorite = p.get("spread_favorite") or ("home" if home_win_prob >= 0.5 else "away")
    spread_pick = p.get("spread_pick")
    spread_prob = p.get("spread_pick_prob")
    if spread_pick is None:
        cover = p.get("spread_cover_prob") or 0
        spread_pick = "home" if cover >= 0.5 else "away"
        spread_prob = cover if spread_pick == "home" else 1 - cover
    spread_team = g["home"]["team_name"] if spread_pick == "home" else g["away"]["team_name"]
    spread_side = f"-{spread_line}" if spread_pick == spread_favorite else f"+{spread_line}"

    total_pick = p.get("total_pick") or ("over" if p["over_prob"] >= 0.5 else "under")
    total_prob = p.get("total_pick_prob")
    if total_prob is None:
        total_prob = max(p["over_prob"], 1 - p["over_prob"])

    game_pk = g["game_pk"]
    matchup = f"{g['away']['team_name'] or '?'} @ {g['home']['team_name'] or '?'}"
    ml_key, ml_name = f"{game_pk}:moneyline", f"{matchup}: {ml_team or '?'} to win"
    rl_key, rl_name = f"{game_pk}:run_line", f"{matchup}: {spread_team or '?'} {spread_side}"
    tot_key, tot_name = f"{game_pk}:total", f"{matchup}: Total {p['total_line']} {total_pick.upper()}"
    # Carried as a plain data-* attribute (not rendered here) so the
    # favorites panel can show each pick's own game time -- renderFavoritesPanel()
    # reads it straight off the matching element, same as data-name.
    game_time_attr = f' data-game-time-utc="{html.escape(g["game_time_utc"] or "")}"'
    return f"""
    <div class="game-line">
      <span class="proj-score">Projected: {html.escape(g["away"]["team_name"] or "?")} {away_score} &ndash; {html.escape(g["home"]["team_name"] or "?")} {home_score}</span>
      <div class="proj-picks">
        <span data-favorite-key="{ml_key}" data-name="{html.escape(ml_name)}"{game_time_attr}>Moneyline: <b>{html.escape(ml_team or "?")}</b> <span class="pick-pct">({round(ml_prob * 100)}%)</span>
          <button type="button" class="favorite-toggle" data-favorite-key="{ml_key}" onclick="toggleFavorite(event, '{ml_key}')">&#9825;</button></span>
        <span data-favorite-key="{rl_key}" data-name="{html.escape(rl_name)}"{game_time_attr}>Run line: <b>{html.escape(spread_team or "?")} {spread_side}</b> <span class="pick-pct">({round(spread_prob * 100)}%)</span>
          <button type="button" class="favorite-toggle" data-favorite-key="{rl_key}" onclick="toggleFavorite(event, '{rl_key}')">&#9825;</button></span>
        <span data-favorite-key="{tot_key}" data-name="{html.escape(tot_name)}"{game_time_attr}>Total {p['total_line']}: <b>{total_pick.upper()}</b> <span class="pick-pct">({round(total_prob * 100)}%)</span>
          <button type="button" class="favorite-toggle" data-favorite-key="{tot_key}" onclick="toggleFavorite(event, '{tot_key}')">&#9825;</button></span>
      </div>
    </div>
    """


def _highlight_duration(duration):
    """MLB gives duration as 'HH:MM:SS' -- drop a leading '00:' hour so a
    typical ~2 minute clip reads '2:06' instead of '00:02:06'."""
    if not duration:
        return ""
    parts = duration.split(":")
    if len(parts) == 3 and parts[0] == "00":
        return f"{int(parts[1])}:{parts[2]}"
    return duration


def _highlight_card_html(h):
    dur = _highlight_duration(h.get("duration"))
    duration_html = f'<span class="highlight-duration">{html.escape(dur)}</span>' if dur else ""
    return f"""
    <div class="highlight-card" data-video-url="{html.escape(h["video_url"])}" onclick="playHighlight(this)">
      <div class="highlight-thumb-wrap">
        <img class="highlight-thumb" src="{html.escape(h["thumbnail_url"] or "")}" loading="lazy" alt="">
        <span class="highlight-play">&#9658;</span>
        {duration_html}
      </div>
      <div class="highlight-title">{html.escape(h["title"])}</div>
    </div>
    """


def _highlights_html(g):
    highlights = g.get("highlights") or []
    if not highlights:
        return ""
    cards = "".join(_highlight_card_html(h) for h in highlights)
    return f"""
    <div class="highlights-strip">
      <div class="highlights-heading">Highlights</div>
      <div class="highlights-row">{cards}</div>
    </div>
    """


def _game_card_html(g):
    is_confirmed = "true" if (g["home"]["lineup_confirmed"] or g["away"]["lineup_confirmed"]) else "false"
    id_prefix = f"g{g['game_pk']}"
    # data-final freezes the client-side tracker off entirely for a game
    # that was already Final as of this build -- no point in the browser
    # polling MLB's live feed for a decided game whose real box score
    # we've already got. Anything else (Scheduled through In Progress) gets
    # tracked; live_tracker.js itself decides, from the live feed's own
    # abstractGameState, when a Scheduled game has actually gone live.
    is_final = "true" if g.get("home_score") is not None else "false"
    return f"""
    <details class="game-card" data-date="{html.escape(g["date"])}" data-confirmed="{is_confirmed}"
              data-search="{_game_search_blob(g)}" data-game-pk="{g["game_pk"]}" data-final="{is_final}"{_grading_attrs_html(g)}>
      <summary class="game-summary">
        <span class="matchup-title">{html.escape(g["away"]["team_name"] or "?")} @ {html.escape(g["home"]["team_name"] or "?")}</span>
        <span class="summary-flags">{_game_summary_flags(g)}{_status_badge(g["status"])}
          <span class="badge badge-favorite fav-count-badge" data-game-pk="{g["game_pk"]}" style="display:none"></span>
          <button type="button" class="batting-overlay-btn" onclick="event.stopPropagation(); event.preventDefault(); openBattingOverlay({g["game_pk"]})">Lineups</button>
        </span>
        <span class="game-meta">
          <span class="game-time" data-utc="{html.escape(g["game_time_utc"] or "")}">{html.escape(g["game_time_utc"] or "")}</span>
          {f" &middot; {html.escape(g['status'])}" if g["status"] and g["status"] != "Scheduled" else ""}
          <span class="game-venue">&middot; {html.escape(g["venue"] or "")}</span>
        </span>
        {_game_line_html(g)}
        <div class="live-tracker"></div>
      </summary>
      <div class="game-body">
        <div class="live-detail"></div>
        <div class="recent-plays"></div>
        {_highlights_html(g)}
        <div class="team-tabs">
          <button type="button" class="team-tab active" onclick="switchTeamTab(this, 'away')">{html.escape(g["away"]["team_name"] or "Away")}</button>
          <button type="button" class="team-tab" onclick="switchTeamTab(this, 'home')">{html.escape(g["home"]["team_name"] or "Home")}</button>
        </div>
        <div class="teams" data-active-side="away">
          {_team_col_html(g["away"], f"{id_prefix}-a", g["status"], "away")}
          {_team_col_html(g["home"], f"{id_prefix}-h", g["status"], "home")}
        </div>
      </div>
    </details>
    """


def _stat_tiles(games):
    total_games = len(games)
    confirmed_sides = sum(1 for g in games for side in (g["home"], g["away"]) if side["lineup_confirmed"])
    hot_count = sum(1 for g in games for side in (g["home"], g["away"]) for b in side["batters"] if b["trend"] == "hot")
    matchup_count = sum(
        1
        for g in games
        for side in (g["home"], g["away"])
        for b in side["batters"]
        if b["matchup"] and b["matchup"].get("favorable")
    )
    injury_count = _count_team_injuries(games)
    tiles = [
        (str(total_games), "Games in range"),
        (str(confirmed_sides), "Confirmed lineups"),
        (str(hot_count), "Hot batters flagged"),
        (str(matchup_count), "Good platoon matchups"),
        (str(injury_count), "Injury flags"),
    ]
    return "".join(
        f'<div class="stat-tile"><div class="stat-value">{v}</div><div class="stat-label">{html.escape(l)}</div></div>'
        for v, l in tiles
    )


def _team_injuries(games):
    """Deduped (team, player) list across every side in this date range -- a team playing multiple games in range would otherwise double-count its own injured players."""
    seen = set()
    rows = []
    for g in games:
        for side in (g["home"], g["away"]):
            for inj in side.get("injuries") or []:
                key = (side["team_name"], inj["player_name"])
                if key in seen:
                    continue
                seen.add(key)
                rows.append((side["team_name"], inj))
    return rows


def _count_team_injuries(games):
    return len(_team_injuries(games))


def _injury_report_html(games):
    rows = _team_injuries(games)
    if not rows:
        return ""
    rows.sort(key=lambda r: r[1]["date"], reverse=True)
    body = "".join(
        f"<tr><td>{html.escape(team or '?')}</td><td>{html.escape(inj['player_name'])}</td>"
        f'<td>{_badge(inj["status"], "injury")}</td><td class="sub">{html.escape(inj.get("description") or "")}</td></tr>'
        for team, inj in rows
    )
    return f"""
    <details class="injury-report picks-section">
      <summary class="picks-summary">
        <span class="picks-heading">Injury report</span>
        <span class="picks-count">{len(rows)} player(s)</span>
      </summary>
      <table>
        <thead><tr><th>Team</th><th>Player</th><th>Status</th><th>Note</th></tr></thead>
        <tbody>{body}</tbody>
      </table>
    </details>
    """


def _toolbar(games):
    dates = sorted({g["date"] for g in games})
    # build_report() pulls today + 2 days ahead, so "All dates" as the
    # default landed a first-time (and every-time) visitor on ~40+ collapsed
    # game cards to scroll through -- brutal on mobile, since even a
    # collapsed card isn't free (matchup, badges, projected picks all still
    # render in the summary). Defaulting to the earliest date in range
    # (today, whenever today has games) cuts that to one day's slate;
    # "All dates" stays one click away in the dropdown for anyone who wants
    # the full window.
    default_date = dates[0] if dates else "all"
    options = ['<option value="all">All dates</option>']
    for d in dates:
        selected = ' selected' if d == default_date else ''
        options.append(f'<option value="{html.escape(d)}"{selected}>{html.escape(fmt_long_date(d))}</option>')

    return f"""
    <div class="toolbar">
      <select id="dateFilter">{"".join(options)}</select>
      <select id="roleFilter">
        <option value="all">Batters &amp; Pitchers</option>
        <option value="batters">Batters only</option>
        <option value="pitchers">Pitchers only</option>
      </select>
      <input id="searchBox" type="text" placeholder="Search team or player...">
      <label><input type="checkbox" id="confirmedOnly"> Confirmed lineups only</label>
      <span class="count" id="resultCount"></span>
    </div>
    """


def _pick_card_html(pick, rank, direction):
    reasons_html = "".join(f"<li>{html.escape(r)}</li>" for r in pick["reasons"])
    category_html = ""
    if pick["best_category"]:
        c = pick["best_category"]
        verb = "over" if direction == "over" else "under"
        pct = c["pct"] if direction == "over" else 100 - c["pct"]
        category_html = (
            f'<div class="pick-category pick-category-{direction}">{html.escape(c["label"])} {verb} {c["line"]}'
            f' <span class="sub">{verb} in {pct}% of last {c["n"]} games</span></div>'
        )
    # Batter vs pitcher is already the group heading these rows sit under,
    # so no per-row role badge.
    badges = []
    # Used to be batter-only -- back when a pitcher's own lineup_confirmed
    # was hardcoded True everywhere (see build_top_picks()'s own history),
    # showing this badge on every single pitcher pick would've been
    # meaningless noise. Now that pitchers get a real, game-status-based
    # confirmed/projected value too, hiding it here would bury genuinely
    # useful information instead.
    lineup_kind = "confirmed" if pick["lineup_confirmed"] else "projected"
    lineup_label = "CONFIRMED" if pick["lineup_confirmed"] else "PROJECTED"
    badges.append(_badge(lineup_label, lineup_kind))
    # Read straight off this player's own game_result (pick_result() in
    # build_props.py) -- once the game's actually happened, no reason to
    # make someone cross-reference this card against Track Record just to
    # see whether the pick that got them here actually hit.
    if pick.get("dnp"):
        badges.append(_badge("DNP", "dnp"))
    else:
        result = pick.get("result")
        if result:
            badges.append(_badge(result.upper(), result))
    tag = "OVER" if direction == "over" else "UNDER"
    # data-* attributes let the client-side live tracker
    # (updatePickCardLive()) recompute this same HIT/MISS badge itself
    # from the live box score it's already polling every 30s, instead of
    # waiting on the next server rebuild -- see _matchup_lean_html()'s own
    # docstring for the full story on why that gap is real (confirmed on
    # a real case: a pitcher's live line already cleared his strikeout
    # prop while this card still showed no verdict at all).
    live_attrs = ""
    if pick.get("best_category") and pick.get("game_pk"):
        c = pick["best_category"]
        # data-player-id is already on the outer div below (unconditionally) --
        # not repeated here.
        live_attrs = (
            f' data-role="{pick.get("role", "batter")}" data-category="{html.escape(c["label"])}" '
            f'data-line="{c["line"]}" data-direction="{direction}"'
        )
    # Unconditional (unlike live_attrs above) -- updateFavoriteCounts() needs
    # a game_pk off every pick card, not just ones with a live-trackable
    # best_category, since a pick card sits outside any .game-card's own
    # DOM subtree and so can't fall back to closest('.game-card').
    game_pk_attr = f' data-game-pk="{pick["game_pk"]}"' if pick.get("game_pk") else ""
    # .game-time/data-utc is the same class/attribute pair localizeGameTimes()
    # already localizes for every game card's own summary line -- reused
    # here so a pick's game time shows in the viewer's own local time
    # without a second JS helper.
    game_time_html = (
        f' &middot; <span class="game-time" data-utc="{html.escape(pick["game_time_utc"])}">{html.escape(pick["game_time_utc"])}</span>'
        if pick.get("game_time_utc")
        else ""
    )
    return f"""
    <div class="pick-card pick-card-{direction}" data-player-id="{pick.get("player_id")}" data-favorite-key="{pick.get("player_id")}" data-name="{html.escape(pick["name"])}"{game_pk_attr}{live_attrs}>
      <div class="pick-rank">#{rank} <span class="pick-dir">{tag}</span></div>
      <div class="pick-name">{_player_photo_html(pick.get("player_id"))}{html.escape(pick["name"])} <span class="sub">{html.escape(pick.get("position") or "?")}</span>
        <button type="button" class="favorite-toggle" data-favorite-key="{pick.get("player_id")}" onclick="toggleFavorite(event, '{pick.get("player_id")}')">&#9825;</button>
      </div>
      <div class="pick-matchup">{html.escape(pick["team"] or "?")} vs. {html.escape(pick["opponent"] or "?")}{game_time_html}</div>
      <div class="pick-badges">{"".join(badges)}</div>
      <ul class="pick-reasons">{reasons_html}</ul>
      {category_html}
    </div>
    """


def _pick_group_html(group_label, picks, direction):
    if not picks:
        return ""
    cards = "".join(_pick_card_html(p, i, direction) for i, p in enumerate(picks, 1))
    return f"""
    <div class="pick-group-label">{html.escape(group_label)}</div>
    <div class="picks-grid">{cards}</div>
    """


def _picks_section_html(heading, subheading, picks, direction):
    """
    `picks` is {"batters": [...], "pitchers": [...]} -- rendered as two
    separately-numbered rankings (each its own #1, #2, ...) rather than one
    merged 1-N list. Batter and pitcher scores aren't on a comparable point
    scale, so sorting them together would silently rank every pitcher below
    every batter regardless of actual confidence -- looking like "pitchers
    are always the worst picks" when it's really just a scale mismatch.
    """
    if not picks or not (picks.get("batters") or picks.get("pitchers")):
        return ""
    total = len(picks.get("batters") or []) + len(picks.get("pitchers") or [])
    return f"""
    <details class="picks-section">
      <summary class="picks-summary">
        <span class="picks-heading">{html.escape(heading)}</span>
        <span class="picks-count">{total} picks</span>
      </summary>
      <div class="picks-subheading">{html.escape(subheading)}</div>
      {_pick_group_html("Batters", picks.get("batters"), direction)}
      {_pick_group_html("Pitchers", picks.get("pitchers"), direction)}
    </details>
    """


def _top_picks_html(top_overs, top_unders):
    common = (
        "Batters and pitchers are ranked separately because their scores are on different scales. "
        "Injured players are excluded; PROJECTED means the lineup was not posted yet at build time. "
        "Graded results are on the Track record page."
    )
    return _picks_section_html(
        "Top overs", f"Players whose recent form and matchup point above their usual line. {common}", top_overs, "over"
    ) + _picks_section_html(
        "Top unders", f"Cold bats, tough matchups, or a pitcher projected to limit runs and hits. {common}", top_unders, "under"
    )


TRACK_RECORD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output", "track_record.json")


def _season_recap_html():
    """
    Shown in place of the slate when there are no games in range (offseason,
    All-Star break): what the model did over the graded days so far, read
    from track_record.json. Read-only; returns "" if the file is missing.
    """
    import json

    try:
        with open(TRACK_RECORD_PATH) as f:
            record = json.load(f)
    except (OSError, ValueError):
        return ""
    cum = record.get("cumulative") or {}
    games = cum.get("games") or {}

    def graded(b):
        return (b.get("hits") or 0) + (b.get("misses") or 0)

    rows = []
    for label, b in [
        ("Top overs", cum.get("top_overs")),
        ("Top unders", cum.get("top_unders")),
        ("Best-prop star", cum.get("best_prop_stars")),
        ("Predicted lean, every player", cum.get("matchup_leans")),
        ("Moneyline", games.get("moneyline")),
        ("Run line", games.get("run_line")),
        ("Game total (O/U)", games.get("total")),
    ]:
        b = b or {}
        n = graded(b)
        if not n:
            continue
        rows.append(
            f'<tr><td>{label}</td><td class="num">{b.get("hits", 0):,}-{b.get("misses", 0):,}</td>'
            f'<td class="num">{n:,}</td><td class="num"><b>{b["hit_rate"]:.1%}</b></td></tr>'
        )
    if not rows:
        return ""
    days = record.get("days") or {}
    active = sorted(
        d for d, v in days.items()
        if graded(v.get("top_overs") or {}) or graded(v.get("matchup_leans") or {})
        or ((v.get("games") or {}).get("moneyline") or {}).get("n")
        or any((x or {}).get("n") for x in (v.get("projection_accuracy") or {}).values())
    )
    span = f"{_fmt_date(active[0])} to {_fmt_date(active[-1])}, {active[-1][:4]}" if active else ""
    return f"""
    <div class="section-label">Season to date{f' &middot; {span}' if span else ''}</div>
    <table class="data" style="max-width:640px">
      <thead><tr><th>Pick type</th><th class="num">W-L</th><th class="num">Graded</th><th class="num">Hit rate</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
    <div class="table-note">Graded against final box scores; DNP excluded. {len(active)} slates. Full breakdown on the <a href="track-record.html">Track record</a> page.</div>
    """


def _empty_slate_html(report):
    generated = report.get("generated_at") or ""
    month = None
    try:
        month = datetime.fromisoformat(str(generated)).month
    except ValueError:
        pass
    if month in (11, 12, 1, 2):
        title = "Offseason: no MLB games scheduled"
        text = (
            "The pipeline only builds projections for games in the next three days, and there are none until "
            "spring training. The hourly data sync is paused until then."
        )
    else:
        title = "No games scheduled in the next three days"
        text = "Projections appear here once the MLB schedule has games in range."
    return f"""
    <div class="empty-state">
      <h2>{title}</h2>
      <p>{text}</p>
    </div>
    {_season_recap_html()}
    """


def _range_text(games):
    dates = sorted({g["date"] for g in games})
    if not dates:
        return ""
    span = _fmt_date(dates[0]) if len(dates) == 1 else f"{_fmt_date(dates[0])} to {_fmt_date(dates[-1])}"
    return f" &middot; {len(games)} games, {span}"


def render_html(report):
    notes_html = ""
    if os.path.exists(NOTES_PATH):
        with open(NOTES_PATH) as f:
            notes = f.read().strip()
        if notes:
            notes_html = f'<div class="notes"><b>Notes</b>\n{html.escape(notes)}</div>'

    games = report["games"]

    if not games:
        body = _empty_slate_html(report)
    else:
        sections = []
        for date, group in groupby(games, key=lambda g: g["date"]):
            group_games = list(group)
            # All game cards collapsed by default now, today included -- with
            # a full slate of games each expanding to a two-team batter/pitcher
            # breakdown, leaving today's games auto-expanded made the page
            # enormous on first load instead of a scannable list to click into.
            cards = "".join(_game_card_html(g) for g in group_games)
            sections.append(
                f'<div data-date-group><div class="date-heading">{html.escape(fmt_long_date(date))}'
                f' <span class="date-count">{len(group_games)} games</span></div>{cards}</div>'
            )
        body = _toolbar(games) + "".join(sections)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- This page regenerates every 15 min; without these, browsers (and some
     intermediate caches) can hold onto a stale copy well past that, which
     looks exactly like "the site isn't updating" even when it is. GitHub
     Pages' own CDN edge cache is a separate layer this can't reach -- a
     fresh deploy can still take several minutes to propagate there -- so
     if this page looks stale, check the "Generated" timestamp below the
     title before assuming something's broken. -->
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>MLB Player Props: projections</title>
{FAVICON}
{STYLE}
</head>
<body>
  <div class="page">
    {masthead_html("slate")}
    <div class="page-head">
      <h1>Player prop projections</h1>
      <div class="meta">Data updated {html.escape(fmt_timestamp(report["generated_at"]))}{_range_text(games)}</div>
      <p class="lede">Batter and pitcher projections built from MLB Stats API game logs, platoon splits, probable starters and posted lineups. Every pick is graded against the box score the next day.</p>
    </div>
    {f'<div class="stat-row">{_stat_tiles(games)}</div>' if games else ''}
    {_injury_report_html(games)}
    {_top_picks_html(report.get("top_overs"), report.get("top_unders"))}
    {notes_html}
    {body}
    <p class="site-link" style="text-align:center;font-size:13px;color:var(--text-muted);margin:28px 0 8px">Made by <a href="https://joshuamoy.com/" target="_blank" rel="noopener">Joshua Moy</a></p>
  </div>
  <button type="button" id="favorites-btn" onclick="toggleFavoritesPanel()">Favorites (<span id="favorites-count">0</span>)</button>
  <div id="favorites-panel">
    <div class="picks-heading">Favorited props</div>
    <div id="favorites-list"></div>
  </div>
{SCRIPT}
</body>
</html>"""

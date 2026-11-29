# Week 13 ATS — finalized November 29

The frozen Week 13 production snapshot supplies the predictions; the newly fitted Week 14 ratings are not used. Add 3 points to non-neutral home predictions and round to the displayed half-point line, with halfway values rounded away from zero. Pick the side on which the model and market disagree; equal model and market spreads are passes.

All 69 completed FBS-involving games from November 23–29 were collected, including weekday games. Their teams, final scores, venues and game IDs were checked against the supplied `data/raw/2026/week-14.csv`. ESPN's explicit DraftKings home closing-spread field supplies the comparison. These are retrospective closing quotes downloaded after the games, not a pregame line lock. Raw scoreboards and per-game odds responses are retained here.

Result: **37 wins, 28 losses, 2 pushes, 2 passes**. Win rate excluding pushes and passes: **56.92%**. At an assumed $110 risk to win $100 on every selection: **+$620 net**, with **$7,370 total staked** across 67 bets, including the two refunded pushes. Prices were assumed uniformly -110 rather than taken from actual bet tickets.

`summary.json` records input hashes and totals. `forecast.json` is the unchanged pre-week snapshot. `results.json` contains the grading and lines; `final-week13-results.json` records the independent final-score check.

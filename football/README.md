# Tanner Ratings

Modified Massey college football ratings powering the standalone `/tanner-ratings/` section of `tanner49.github.io`.

## Weekly update

From `PublicCode/football`, install the dependency once:

```powershell
python -m pip install -r requirements.txt
```

Download the season's games from https://collegefootballdata.com/exporter/games (include future fixtures to generate next week's predictions). This link is documented here for the update workflow and is not displayed on the website.

Save each downloaded CSV in `data/raw/2026/` with its publication week. Then run:

```powershell
python ratings.py --input data/raw/2026/week-04.csv --season 2026 --week 4 --rebuild-2025-priors --prior-weight 1 --margin-model cap28
```

For Week 5, save a cumulative export as `week-05.csv` and run:

```powershell
python ratings.py --input data/raw/2026/week-05.csv --season 2026 --week 5 --prior-weight 0.75
```

Week 4 means **completed regular-season games through Week 3**. Future fixtures and missing scores never enter the fit. Completed games with missing scores are excluded and their IDs recorded in the snapshot and printed by the command. The export must contain the full season to date, not just the most recent week. `Completed` accepts true/false or 1/0. Invalid nonempty scores and duplicate completed game IDs stop the build.

The command writes JSON and CSV snapshots locally and copies them to the sibling website repo, updating its snapshot index. Override the website data directory with `--site PATH`. Commit/review both repositories and publish the website through its existing GitHub Pages process. No server, API keys, or additional Jekyll plugins are needed. Published snapshots cannot be silently overwritten with changed data; intentional corrections require archiving/removing the affected JSON in both repos first.

## Method

Ordinary games supply `rating(home) - rating(away) = sign(margin) * (min(abs(margin), 28) + 2.75)`. Ties encode as zero. The production halftime rule described below can increase margin credit beyond 28 when early dominance justifies it; the bonus remains 2.75. The old asymmetric cap is fixed for both current ratings and regenerated 2025 priors.

Equations are weighted by `sqrt(2 / (home games + away games + 2 * prior_weight))`. Prior-season ratings act as pseudo-games against zero, with `prior_weight = 1.0` (the original notebook's approximate one-game setting) and the same signed encoding, capped at 100. Their row weight is `sqrt(2 * prior_weight / (team games + prior_weight))`. This normalization treats the zero-rated baseline as having zero games, so the prior is not exactly equal in influence to any particular real game. A sum-to-zero constraint anchors the least-squares solution. The Week 4 prior weight was 1.0; Week 5 reduces it to 0.75 without changing Week 4. Rebuilding the 2025 prior CSV still uses the archived final notebook's 0.00005 weight on 2024 ratings, so this change does not retroactively alter the 2025 baseline. No home-field adjustment is applied.

All supplied opponents participate in the fit. The site defaults to FBS; division ranks are calculated within each classification and conference filters retain those ranks. Schedule strength is the mean current rating of played opponents. Per the model owner's choice, rating differences are treated as predicted point margins: excess blowout points are assumed to have no additional predictive value. The website displays the favorite minus the absolute margin, rounded to the nearest half-point (halfway values away from zero), with no home-field adjustment. A zero margin is a pick'em. These are model predictions, not sportsbook prices; no moneyline or win probability is inferred.

Early-season ratings can be volatile. Separate schedule networks are only weakly anchored by priors, so cross-division comparisons deserve caution. Teams without completed games have no rating. No earlier 2026 snapshots are fabricated; movement and history begin with Week 4 and appear as future snapshots are added.

## Files

- `backtests/`: [published historical experiments and results](backtests/README.md), including weekly walk-forward tests, parameter search, game-state variants, and spread/week breakdowns. These research scripts are separate from website publishing.

- `ratings.py`: reusable calculation and publishing command.
- `data/raw/2026/week-04.csv`: exact copy of the supplied Desktop download.
- `data/generated/priors-2025.csv`: corrected ratings from the available 2025 export (regular season through Week 16), using the archived 2024 priors. This is the available export, not a claim of a complete final-season dataset.
- `data/generated/2026/`: immutable weekly ratings in JSON and CSV, including input and prior SHA-256 hashes in JSON.
- `archive/2025/`: original football notebooks and CSVs, moved intact, including pre-existing local edits. To run historical notebooks, open them with this folder as the working directory. Their original model remains for reference.

Run verification with `python -m unittest discover -s tests`.

## Prior implementation history

The archived `cbd.ipynb` calls these "Week 0" pseudo-games against a zero-rated baseline and comments `1.0 ~ one game`. Git commit `32c71d8` used weight 2; `c25e1c0` used 0.5; the preserved local notebook used 0.00005. Week 4 used 1.0; Week 5 uses 0.75. Set `--prior-weight` explicitly for each new publication; the CLI default is now 0.75. This is an extra least-squares equation per team, not just an initial solver guess. Its relative influence diminishes as actual games accumulate. The prior target retains the original signed encoding (including the winner bonus), rather than inserting the previous rating completely unchanged.

The superseded local Week 4 snapshot with weight 0.00005 is preserved in `archive/model-revisions/2026-week04-prior-0.00005/`. It was replaced before deployment and is not presented as a different week on the site.

## Social graphics

Rank movement, sparklines, and team trajectories use hypothetical historical ranks recalculated with the selected week's scoring rule. Each comparison retains that historical week's original game set and prior weight. `comparison_history.py` writes separate `data/comparisons/` files when publishing; original weekly snapshots remain immutable and are still displayed when selected. These comparisons do not use later game results.

Weekly updates generate the latest 1200x630 PNG graphics while retaining older published graphics (FBS Top 10, highest-combined-rating upcoming FBS matchups, and toughest schedules played) in the website's `tanner-ratings/share/SEASON/week-NN/` directory. The page offers PNG downloads and embeds the latest Top 10 in static Open Graph/Twitter metadata for link previews. Week selection changes the on-page graphics; link previews always represent the latest published week. Platforms may cache previews.

To regenerate graphics without recalculating ratings, run `python share_cards.py`. Use `--site PATH` for an alternative website data directory. The bundled Barlow Condensed fonts are distributed under their included SIL Open Font License.

### Team logos

Run `python team_logos.py` to cache logos for all FBS teams in the published snapshots, then `python share_cards.py` to update the graphics. Logos are stored in the sibling website's `tanner-ratings/logos/` folder, so the page and regular graphics build need no external image requests. The index records each ESPN team ID and original image URL. Matching uses school names, with explicit IDs for the ambiguous Charlotte and Troy names. Missing logos fall back to initials on the page. Official school marks retain their respective owners' rights; they are not covered by an open-source code license.

## Resume-style graphics

`profile_metrics.py` calculates two exploratory indices without changing ratings. `share_cards.py` generates their PNGs and a public `profile-metrics.json` audit file. Identical inputs reuse cached calculations; the cache fingerprints the snapshot, priors, solver, and metric source.

- **Brawlers:** candidates are the current FBS Top 50. Consider games with absolute margins below 28 against FBS opponents above the FBS median rating. Refit the entire production model after removing each game, including recomputing game-count weights while preserving priors. Positive rating lifts are multiplied by `(opponent rating - FBS median) / (highest FBS rating - FBS median)` and summed. Negative lifts contribute zero. This is a strength-weighted index, not additive rating points or a change over time.
- **Cupcake Annihilators:** all FBS candidates. For every game, calculate `max(team rating - opponent rating, 0) * max(encoded_margin, 0) / 30.75`, then average across all games. Winning margins saturate at 28 plus the 2.75 bonus; losses and wins against stronger opponents contribute zero. Opponents from every division are included.

The indices are not opposites, not calibrated predictions, and not evidence of overrating. Definitions were explored on the current snapshot, not established via an out-of-sample test. No team-name exceptions are used. Cards include scope, raw index values, records, and game evidence. Exact reconstruction of the published fit is checked before performing leave-one-game-out fits; a changed prior file fails rather than silently using a different baseline.

The graphics publisher also versions the ratings page CSS, JavaScript, and graphic URLs using a content hash. Run `python share_cards.py` after changing those assets and before publishing, so returning visitors fetch a consistent release. JSON requests revalidate cached data.

## Week 5 and historical preservation

Week 5 uses the cumulative `data/raw/2026/week-05.csv` and `--prior-weight 0.75`. Each JSON snapshot records its own model parameters, source hash, prior hash, game results, ratings, ranks, and upcoming predicted lines. Published JSON cannot be replaced with different contents. Earlier CSVs, graphics, and graphic audit files are left untouched during new-week publishing; the week selector reads the original snapshots. Weekly movement compares the actual published rankings, including changes in prior weight. The selected week's method text displays its own prior weight.

## Seen in a New Light

Starting with Week 5, `new_light.py` isolates the revaluation of each FBS team's existing resume. Both comparison fits use the current week's prior weight and corrected historical scores. The second fit adds new results from the rest of the schedule but excludes that team's own new games. The audit retains absolute-change ordering; the graphic separately shows the five biggest positive changes (Under Rated) and five biggest negative changes (Over Rated), ordered within each column. An idle team can qualify. Historical-score corrections and the prior reduction are reported separately and do not contribute to this graphic.

The audit `share/SEASON/week-NN/new-light.json` includes every FBS team's prior effect, historical correction effect, elsewhere-results effect, own-game effect, and past-opponent rating changes. These components sum to the published rating change (within rounding); the own-game effect is applied last, so this is an explicit order-dependent decomposition, not a unique causal allocation. Game-count weights and the entire network are refitted. The past opponent shown on each card is the one with the largest absolute change in the counterfactual fit, as context rather than an additive attribution. No Week 3 snapshot is invented to backfill this graphic for Week 4.

## Home advantage for predictions

`prediction-policy.json` adds 3 points to the home margin for non-neutral fixtures starting with 2026 Week 5. The publisher copies this policy to the website; the upcoming list and share graphic apply the same adjustment. The interactive builder uses home and away inputs and always applies the current 3-point policy, including when exploring historical ratings. The rating fit and immutable snapshot `homeEdge` remain unadjusted, preserving the original model output. Week 4 scheduled predictions are unchanged. The original Week 5 matchup graphic is archived under `archive/prediction-revisions/2026-week05-no-home-advantage/`.

Games to Watch selects the five highest-combined-rating FBS-involving fixtures with a displayed predicted margin of 10 points or less, including the active home adjustment. The full upcoming-game list remains available.

The halftime-blowout experiment is documented in `analysis/results/halftime-2025/README.md`. Its 1.25x variant is now the production default after explicit approval; historical models remain preserved.

## Production halftime rule (Week 5 revision onward)

The CLI defaults to `--margin-model halftime1.25 --prior-weight 0.75`. For the eventual winner, start with min(final margin, 28). If halftime lead is at least 21 and final winning margin at least 10, increase that credit to max(existing credit, min(56, 1.25 * halftime lead)). Then add the unchanged 2.75 winner bonus. Apply signs symmetrically. Missing or invalid quarters fall back to cap28. Validate period totals against final scores, including overtime. Priors retain their original transformation. The 3-point prediction-only home adjustment remains separate.

New snapshots record the margin-model name, parameters, and per-game signed halftime margin (or null), allowing the fit to be reconstructed exactly. Historical snapshots without those fields use cap28. Brawlers refits use each snapshot's model; the descriptive Cupcake index retains its existing capped-final-margin definition. Seen in a New Light compares both sides at the same current model and prior, and records model-change effects separately from results elsewhere. Weekly rank movement still compares actual published rankings, so Week 5 movement includes the model update.

The previous published Week 5 JSON, CSV, graphics, and audits are preserved in `archive/model-revisions/2026-week05-cap28-prior-0.75/`. Published Week 4 is unchanged. To reproduce an older model explicitly, pass `--margin-model cap28` and its saved prior weight. Neither the 2025 prior file nor retrospective experimental results were regenerated with the new rule.

## Conference charts

`conference_charts.py` renders all-team FBS conference distributions, 1,000-game neutral-field conference matchup simulations, and conference depth charts. `share_cards.py` automatically builds and fingerprints these for each new publication; older conference assets are retained. The page shows only charts belonging to the selected snapshot. Simulations uniformly sample teams and add symmetrized historical forecast errors from the frozen 2023-2025 backtest. Full methodology and data are saved beside the charts. These simulations do not change team ratings.

## Week 7: prior retired early

From 2026 Week 7 onward, use `--prior-weight 0` (also the CLI default). The initially published Week 7 with a 0.25-game prior is preserved in `archive/model-revisions/2026-week07-prior-0.25/`. Weeks 4-6 retain their original priors. The scoring rule and prediction-only home advantage are unchanged.

## Home-adjusted training revision (October 11)

Production subtracts 3 from non-neutral home-team performance credit AFTER the capped/halftime margin and 2.75 win bonus; priors are unchanged. Forecasts add 3 back for home fixtures. Weeks 4-7 were rebuilt with halftime1.25 and this adjustment using each original input and prior weight (1, 0.75, 0.5, 0). Earlier published versions are archived under `archive/model-revisions/2026-weeks04-07-before-training-home-adjustment/`. Historical ATS ledgers retain the actual original forecasts; revised website histories are retrospective model comparisons. Snapshot `model.homeAdvantage` describes training adjustment. CLI default is 3; use `--home-advantage 0` for legacy reconstruction.

## Week 7 prior correction: 0.4

Week 7 uses `--prior-weight 0.4`, down from Week 6 at 0.5. This supersedes the earlier zero-prior decision; the CLI default is 0.4. Set the prior explicitly for subsequent publications to continue the chosen decay. The superseded home-adjusted zero-prior Week 7 is archived under `archive/model-revisions/2026-week07-home-adjusted-prior-0/`. Home-adjusted training remains enabled.

## Week 8 publication

Week 8 includes completed games through Week 7 from data/raw/2026/week-08.csv, copied unchanged from the October 18 export. Use --prior-weight 0.3, continuing the 0.5 / 0.4 / 0.3 decay across Weeks 6 / 7 / 8. The halftime1.25 scoring rule, 2.75 win bonus, and 3-point training and prediction home advantage remain unchanged. Previous snapshots are retained.


## Week 9 publication

Week 9 uses the October 25 cumulative export, prior weight 0.2, halftime1.25, and home advantage 3. Run with --allow-removed-game 401874036: West Florida vs. Northeastern State was previously exported as a completed 0-0 game but has been removed; ESPN confirms cancellation. The verification is in data/corrections/2026-week09-canceled-401874036.json. Earlier published snapshots remain intact. The explicit removal option accepts only IDs actually removed from the prior snapshot; all other omissions still stop publishing.

## Projected playoff bracket

The weekly publisher now creates `playoff.png` and `playoff.json` instead of a new Seen in a New Light graphic. Existing New Light historical assets remain archived. The gallery offers the bracket for each 2026 snapshot.

`playoff.py` freezes current ratings, projects remaining conference games with +3 home advantage (neutral zero), preserves completed results, and chooses each Power Four title matchup by projected conference winning percentage. Two-team standings ties use head-to-head when available; other ties use rating. This is a model simplification, not an implementation of all official league tiebreakers. Higher-rated finalists win neutral-field championship games.

Selection implements the [2026 CFP format](https://collegefootballplayoff.com/sports/2024/5/29/12-team-format): ACC, Big Ten, Big 12 and SEC champions plus the top-rated team from the American, C-USA, MAC, Mountain West, Pac-12 or Sun Belt (no conference title requirement for that bid). Notre Dame is protected when model top 12. Fill remaining spots by current rating; seed by rating, top four byes; 8/9 feeds 1, 5/12 feeds 4, 7/10 feeds 2, 6/11 feeds 3. First round uses home advantage; later rounds are neutral. The model substitutes for committee rankings; no attempt to predict committee judgment. JSON includes projected standings, tiebreaks, game winners, qualifiers and all playoff rounds. Raw schedule hashes must match each historical snapshot, so archived brackets never borrow later results or schedule updates. Other seasons require an explicit rules review before enabling the graphic.

## Week 10 publication

Week 10 uses the unchanged November 1 cumulative export in data/raw/2026/week-10.csv, results through Week 9. Prior weight is 0.1, continuing the gradual 0.4 / 0.3 / 0.2 / 0.1 decay. Halftime1.25, winner bonus 2.75, and home advantage 3 remain unchanged; no recency weighting was adopted. The publisher refreshes ratings, predictions, conference graphics, and the rules-aware playoff bracket while retaining earlier snapshots.

## Week 11 publication

Week 11 uses the unchanged November 10 cumulative export in data/raw/2026/week-11.csv, results through Week 10. Prior weight is zero, completing the gradual 0.4 / 0.3 / 0.2 / 0.1 / 0 decay. Halftime1.25, winner bonus 2.75, and home advantage 3 remain unchanged; no recency weighting was adopted. Weekly snapshots, comparisons, conference graphics, and the playoff bracket retain their previous publications.

## Week 12 publication

Week 12 uses the unchanged November 16 cumulative export in data/raw/2026/week-12.csv, with results through Week 11. Prior remains zero; halftime1.25, winner bonus 2.75, and home advantage 3 are unchanged. Five lower-division games previously exported as completed 0-0 ties were removed; ESPN independently confirms each was canceled. Pass the five IDs in data/corrections/2026-week12-removed-game-ids.json using --allow-removed-game; raw verification headers are retained in data/corrections/2026-week12-removed-games.json. Earlier snapshots remain intact.

## Week 13 publication

Week 13 uses the unchanged November 22 cumulative export in data/raw/2026/week-13.csv, with completed results through Week 12. Prior remains zero, with halftime1.25, win bonus 2.75, and home advantage 3 unchanged. Ratings, predictions, graphics and playoff projections are refreshed; previous snapshots remain intact.

The local home/away analysis in analysis/home_away_2026.py applies this one current rating vector to all earlier final margins, including the standard 3-point venue adjustment. It compares average actual-minus-predicted final margin at home versus away, excludes neutral sites, and requires at least three games at each venue. Main graphics use FBS opponents; an all-opponent sensitivity table is also saved. These are descriptive in-sample splits, not chronological prediction accuracy or causal venue-effect estimates.

## Week 14 publication

Week 14 uses the unchanged November 29 export in `data/raw/2026/week-14.csv`, including all 69 completed Week 13 FBS-involving games and 3,746 completed games overall. No previously published games were removed or had their final scores changed. Prior remains zero, with halftime1.25, win bonus 2.75 and home advantage 3 unchanged. Ratings, championship-week predictions, social graphics and the playoff bracket are refreshed. Historical snapshots and graphics remain intact.

From championship week, playoff projections honor the scheduled Power Four title-game participants rather than choosing a new pair from simplified standings. In the 2026 export, these are Week 14 neutral-site conference games; they are excluded from regular-season standings. Completed title games supply the actual champion in later publications. Earlier published bracket assets remain unchanged.

## Week 15 publication — conference championships

Week 15 uses the unchanged December 6 export in `data/raw/2026/week-15.csv`, with completed results through Week 14 and all ten FBS conference championships. The fit includes 3,778 games and 714 teams, including 138 FBS teams. Prior remains zero, with halftime1.25, win bonus 2.75 and home advantage 3 unchanged. Previous weekly outputs and graphics are preserved. The bracket uses the actual Power Four champions: Georgia, Indiana, Utah and Wake Forest. Army–Navy is the next FBS fixture supplied by the export.

The export removed Week 1 King's–Wilkes (`401908201`), previously listed as a 0–7 result. ESPN independently marks it canceled; verification is saved in `data/corrections/2026-week15-removed-game-401908201.json`. Reproduce with `--allow-removed-game 401908201`. No earlier snapshot is rewritten.

## Week 16 publication — CFP first round and early bowls

The Week 16 input extends the Week 15 export with ESPN's final Army–Navy result, the Celebration Bowl, seven FBS bowls, and all four CFP first-round games. The source audit in `data/corrections/2026-week16-postseason-source.json` records the scores, period scores, venue flags and status at capture. The completed additions use publication week 15, and the scheduled CFP quarterfinals use week 16. Bowl and playoff rows retain their postseason type.

From the football directory, reproduce with `python ratings.py --input data/raw/2026/week-16.csv --season 2026 --week 16 --prior-weight 0 --margin-model halftime1.25 --home-advantage 3 --include-postseason`. The official first-round finals advance BYU, Iowa, Texas and Miami, and Games to Watch shows all four quarterfinals.

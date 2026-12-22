"""Reproducible Tanner Ratings snapshots. Run --help for the weekly workflow."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
PRIOR_WEIGHT = 1.0
HISTORICAL_2025_PRIOR_WEIGHT = 0.00005
BONUS = 2.75


def encode_margin(margin, cap=28):
    return math.copysign(min(abs(margin), cap) + BONUS, margin) if margin else 0.0


def halftime_margin(game):
    if 'HalftimeMargin' in game:
        return game['HalftimeMargin']
    halves = []
    for side in ('Home', 'Away'):
        try:
            periods = [int(x.strip()) for x in game.get(side+'LineScores', '').split(',')]
        except (ValueError, TypeError):
            return None
        if len(periods) < 4 or min(periods) < 0 or sum(periods) != game[side+'Points']:
            return None
        halves.append(sum(periods[:2]))
    return halves[0] - halves[1]


def game_target(game, margin_model='cap28'):
    if margin_model not in ('cap28', 'halftime1.25'):
        raise ValueError(f'Unknown margin model: {margin_model}')
    final = game['HomePoints'] - game['AwayPoints']
    if not final:
        return 0.0
    credit = min(abs(final), 28)
    half = halftime_margin(game) if margin_model == 'halftime1.25' else None
    if half is not None and half*final > 0 and abs(half) >= 21 and abs(final) >= 10:
        credit = max(credit, min(56, 1.25*abs(half)))
    return math.copysign(credit + BONUS, final)


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def truth(value):
    return str(value).strip().lower() in {"true", "1"}


def select_games(rows, season, through_week, *, include_postseason=False):
    games, seen = [], set()
    season_types = {"regular", "postseason"} if include_postseason else {"regular"}
    required = {"Id", "Season", "Week", "Completed", "SeasonType", "HomeTeam", "AwayTeam", "HomePoints", "AwayPoints"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("CSV is empty or missing required columns: " + ", ".join(sorted(required)))
    for row in rows:
        if int(row["Season"]) != season or int(row["Week"]) > through_week or row["SeasonType"] not in season_types or not truth(row["Completed"]):
            continue
        if not row["HomePoints"].strip() or not row["AwayPoints"].strip():
            continue  # Preserve the notebook's exclusion of unscored completed games.
        if row["Id"] in seen:
            raise ValueError(f"Duplicate completed game: {row['Id']}")
        seen.add(row["Id"])
        game = dict(row)
        for field in ("HomePoints", "AwayPoints"):
            score = float(row[field])
            if not math.isfinite(score) or score < 0 or not score.is_integer():
                raise ValueError(f"Invalid score in game {row['Id']}: {field}")
            game[field] = int(score)
        if not row["HomeTeam"] or not row["AwayTeam"] or row["HomeTeam"] == row["AwayTeam"]:
            raise ValueError(f"Invalid teams in game {row['Id']}")
        games.append(game)
    if not games:
        raise ValueError("No completed regular-season games in the requested season/week range")
    return games


def solve(games, priors, prior_weight=PRIOR_WEIGHT, margin_model='cap28', home_advantage=0):
    teams = sorted({g[side + "Team"] for g in games for side in ("Home", "Away")})
    indices = {team: i for i, team in enumerate(teams)}
    counts = {team: 0 for team in teams}
    for game in games:
        for side in ("Home", "Away"):
            counts[game[side + "Team"]] += 1
    rows, targets = [], []
    for game in games:
        home, away = game["HomeTeam"], game["AwayTeam"]
        weight = math.sqrt(2 / (counts[home] + counts[away] + 2 * prior_weight))
        row = np.zeros(len(teams))
        row[indices[home]], row[indices[away]] = weight, -weight
        rows.append(row)
        targets.append((game_target(game, margin_model) - (0 if truth(game.get("NeutralSite")) else home_advantage)) * weight)
    for team, prior in priors.items():
        if team not in indices:
            continue
        weight = math.sqrt(prior_weight * 2 / (counts[team] + prior_weight))
        row = np.zeros(len(teams))
        row[indices[team]] = weight
        rows.append(row)
        targets.append(encode_margin(prior, cap=100) * weight)
    rows.append(np.ones(len(teams)))
    targets.append(0)
    ratings = np.linalg.lstsq(np.vstack(rows), np.array(targets), rcond=None)[0]
    return dict(zip(teams, map(float, ratings)))


def build_snapshot(rows, season, week, priors, source_hash, prior_weight=PRIOR_WEIGHT, margin_model='cap28', home_advantage=0, *, include_postseason=False):
    games = select_games(rows, season, week - 1, include_postseason=include_postseason)
    season_types = {"regular", "postseason"} if include_postseason else {"regular"}
    ratings = solve(games, priors, prior_weight=prior_weight, margin_model=margin_model, home_advantage=home_advantage)
    teams = {name: {"team": name, "rating": round(rating, 6), "classification": "unknown", "conference": "Independent", "wins": 0, "losses": 0, "ties": 0, "games": []} for name, rating in ratings.items()}
    for game in sorted(games, key=lambda g: (g["StartDate"], g["Id"])):
        for side, opponent in (("Home", "Away"), ("Away", "Home")):
            team = teams[game[side + "Team"]]
            team["classification"] = game.get(side + "Classification") or "unknown"
            team["conference"] = game.get(side + "Conference") or "Independent"
            scored, allowed = game[side + "Points"], game[opponent + "Points"]
            result = "W" if scored > allowed else "L" if scored < allowed else "T"
            team[{"W": "wins", "L": "losses", "T": "ties"}[result]] += 1
            team["games"].append({"id": game["Id"], "week": int(game["Week"]), "date": game["StartDate"], "opponent": game[opponent + "Team"], "venue": "N" if truth(game.get("NeutralSite")) else "H" if side == "Home" else "A", "scored": scored, "allowed": allowed, "result": result})
            if margin_model == 'halftime1.25':
                half = halftime_margin(game)
                team['games'][-1]['halftimeMargin'] = None if half is None else half * (1 if side == 'Home' else -1)
    ordered = sorted(teams.values(), key=lambda t: (-t["rating"], t["team"]))
    ranks = {}
    for rank, team in enumerate(ordered, 1):
        division = team["classification"]
        ranks[division] = ranks.get(division, 0) + 1
        team["rank"] = rank
        team["divisionRank"] = ranks[division]
        team["scheduleStrength"] = round(sum(ratings[g["opponent"]] for g in team["games"]) / len(team["games"]), 6)
    fixtures = []
    for row in rows:
        if int(row["Season"]) == season and int(row["Week"]) == week and row["SeasonType"] in season_types and not truth(row["Completed"]):
            home, away = row["HomeTeam"], row["AwayTeam"]
            fixtures.append({"id": row["Id"], "home": home, "away": away, "date": row["StartDate"], "neutral": truth(row.get("NeutralSite")), "classification": row.get("HomeClassification", "unknown"), "awayClassification": row.get("AwayClassification", "unknown"), "homeEdge": round(ratings[home] - ratings[away], 2) if home in ratings and away in ratings else None})
    excluded = [r["Id"] for r in rows if int(r["Season"]) == season and int(r["Week"]) < week and r["SeasonType"] in season_types and truth(r["Completed"]) and (not r["HomePoints"].strip() or not r["AwayPoints"].strip())]
    return {"season": season, "week": week, "throughWeek": week - 1, "gameCount": len(games), "excludedMissingScores": excluded, "latestGameDate": max(g["StartDate"] for g in games), "sourceSha256": source_hash, "model": {"marginCap": 28, **({"includePostseason": True} if include_postseason else {}), **({"marginModel": margin_model, "halftimeMultiplier": 1.25, "halftimeLeadMinimum": 21, "finalWinMinimum": 10, "halftimeCreditCap": 56} if margin_model != "cap28" else {}), "winnerBonus": BONUS, "priorWeight": prior_weight, "priorSeason": season - 1, "homeAdvantage": home_advantage}, "teams": ordered, "fixtures": sorted(fixtures, key=lambda g: (g["date"], g["id"]))}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--week", type=int, required=True, help="Publication week; includes completed games through week minus one")
    parser.add_argument("--prior-weight", type=float, default=0.4, help="Prior-game weight for this snapshot only; set explicitly for each publication")
    parser.add_argument("--margin-model", choices=["cap28", "halftime1.25"], default="halftime1.25")
    parser.add_argument("--include-postseason", action="store_true", help="Include postseason games in the publication week numbering used by the input")
    parser.add_argument("--home-advantage", type=float, default=3.0, help="Home advantage removed from training targets")
    parser.add_argument("--allow-removed-game", action="append", default=[], help="Verified canceled/invalid game ID removed from the export; repeat per ID")
    parser.add_argument("--priors", type=Path, help="Prior-season CSV with Team and MasseyRating")
    parser.add_argument("--rebuild-2025-priors", action="store_true", help="Regenerate 2025 priors from archived data with symmetric margin caps")
    parser.add_argument("--site", type=Path, default=ROOT.parents[1] / "tanner49.github.io" / "tanner-ratings" / "data")
    args = parser.parse_args()
    if not math.isfinite(args.prior_weight) or args.prior_weight < 0:
        parser.error("Prior weight must be finite and nonnegative")
    if args.week < 2:
        parser.error("Publication week must be at least 2")
    if args.rebuild_2025_priors:
        archive = ROOT / "archive" / "2025"
        old_priors = {r["Team"]: float(r["MasseyRating"]) for r in read_csv(archive / "MasseyRatings_2024.csv")}
        corrected = solve(select_games(read_csv(archive / "cfbweek15.csv"), 2025, 16), old_priors, prior_weight=HISTORICAL_2025_PRIOR_WEIGHT)
        prior_path = ROOT / "data" / "generated" / "priors-2025.csv"
        prior_path.parent.mkdir(parents=True, exist_ok=True)
        with prior_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Team", "MasseyRating"])
            writer.writerows(sorted(corrected.items(), key=lambda pair: -pair[1]))
    prior_path = args.priors or ROOT / "data" / "generated" / f"priors-{args.season - 1}.csv"
    priors = {r["Team"]: float(r["MasseyRating"]) for r in read_csv(prior_path)}
    if not all(math.isfinite(value) for value in priors.values()):
        raise ValueError("Prior ratings must be finite")
    snapshot = build_snapshot(read_csv(args.input), args.season, args.week, priors, hashlib.sha256(args.input.read_bytes()).hexdigest(), prior_weight=args.prior_weight, margin_model=args.margin_model, home_advantage=args.home_advantage, include_postseason=args.include_postseason)
    previous_path = args.site / f"{args.season}/week-{args.week-1:02}.json"
    if previous_path.exists():
        previous = json.loads(previous_path.read_text(encoding="utf-8"))
        old_ids = {g["id"] for t in previous["teams"] for g in t["games"]}
        new_ids = {g["id"] for t in snapshot["teams"] for g in t["games"]}
        removed = old_ids - new_ids
        allowed = set(args.allow_removed_game)
        if allowed - removed:
            raise ValueError("Removal exceptions must match games actually removed from the previous snapshot")
        if allowed:
            snapshot["removedHistoricalGameIds"] = sorted(allowed)
        if missing := removed - allowed:
            raise ValueError(f"Export omits {len(missing)} previously published games; supply the full season export before publishing.")
    snapshot["priorSha256"] = hashlib.sha256(prior_path.read_bytes()).hexdigest()
    filename = f"{args.season}/week-{args.week:02}.json"
    # An existing published week is immutable unless the content is identical.
    destinations = [ROOT / "data" / "generated" / filename, args.site / filename]
    for path in destinations:
        if path.exists() and json.loads(path.read_text(encoding="utf-8")) != snapshot:
            raise ValueError(f"Snapshot already exists with different content: {path}. Archive/remove it explicitly before correcting a published week.")
    for path in destinations:
        write_json(path, snapshot)
    csv_path = destinations[0].with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["rank", "divisionRank", "team", "classification", "conference", "rating", "wins", "losses", "ties", "scheduleStrength"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(snapshot["teams"])
    args.site.mkdir(parents=True, exist_ok=True)
    (args.site / filename).with_suffix(".csv").write_bytes(csv_path.read_bytes())
    index_path = args.site / "index.json"
    old_entries = {
        entry["path"]: entry
        for entry in (json.loads(index_path.read_text(encoding="utf-8"))["snapshots"] if index_path.exists() else [])
    }
    manifest = []
    for path in args.site.glob("*/week-*.json"):
        saved = json.loads(path.read_text(encoding="utf-8"))
        relative_path = path.relative_to(args.site).as_posix()
        manifest.append({**old_entries.get(relative_path, {}), "season": saved["season"], "week": saved["week"], "path": relative_path})
    write_json(args.site / "index.json", {"snapshots": sorted(manifest, key=lambda s: (s["season"], s["week"]))})
    from share_cards import publish_share_cards
    publish_share_cards(args.site)
    print(f"Published {args.season} Week {args.week}: {snapshot['gameCount']} games, {len(snapshot['teams'])} teams")
    if snapshot["excludedMissingScores"]:
        print("Excluded completed games without scores: " + ", ".join(snapshot["excludedMissingScores"]))
    for team in [t for t in snapshot["teams"] if t["classification"] == "fbs"][:10]:
        print(f"{team['divisionRank']:2}. {team['team']:25} {team['rating']:8.3f}")


if __name__ == "__main__":
    main()

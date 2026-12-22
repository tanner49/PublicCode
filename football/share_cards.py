"""Render accurate, reusable social graphics directly from published snapshots."""
import hashlib
import html
import json
import math
from pathlib import Path
import re
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parent / 'fonts'
INK, PAPER, LIME, ORANGE, MUTED = '#172d25', '#f5f4ed', '#d9f18b', '#f08055', '#b6c6ba'


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ('BarlowCondensed-Bold.ttf' if bold else 'BarlowCondensed-Regular.ttf')), size)


def text(draw, xy, label, size=26, color=PAPER, bold=False, width=None, anchor='lt'):
    label = str(label)
    face = font(size, bold)
    while width and draw.textlength(label, font=face) > width and size > 14:
        size -= 1
        face = font(size, bold)
    draw.text(xy, label, font=face, fill=color, anchor=anchor)


def canvas(snapshot, title, subtitle):
    image = Image.new('RGB', (1200, 630), INK)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1200, 9), fill=LIME)
    text(draw, (42, 29), 'THE “PROVE IT” RANKINGS', 23, LIME, True)
    text(draw, (1158, 29), f"{snapshot['season']}  ·  WEEK {snapshot['week']}", 25, LIME, True, anchor='rt')
    text(draw, (40, 66), title, 87, bold=True, width=1100)
    text(draw, (43, 163), subtitle, 25, MUTED)
    draw.line((42, 570, 1158, 570), fill='#47604e', width=1)
    text(draw, (42, 591), 'COLLEGE FOOTBALL', 22, LIME, True)
    text(draw, (1158, 591), 'tanner49.github.io/tanner-ratings', 23, PAPER, anchor='rt')
    return image, draw


def record(team):
    return f"{team['wins']}–{team['losses']}" + (f"–{team['ties']}" if team['ties'] else '')


def logo_badge(image, site, logos, name, x, y, size=48):
    """Use an opaque off-white plate to keep official team marks legible."""
    entry = logos.get(name)
    if not entry:
        return
    path = site / entry['path']
    if not path.exists():
        return
    draw = ImageDraw.Draw(image, 'RGBA')
    draw.rounded_rectangle((x, y, x + size, y + size), radius=8, fill=(248, 248, 242, 255))
    with Image.open(path) as source:
        mark = source.convert('RGBA')
    mark.thumbnail((size - 8, size - 8), Image.Resampling.LANCZOS)
    image.paste(mark, (x + (size - mark.width) // 2, y + (size - mark.height) // 2), mark)


def render_cards(snapshot, site):
    logo_index = site / 'logos/index.json'
    logos = json.loads(logo_index.read_text(encoding='utf-8')) if logo_index.exists() else {}
    folder = site / 'share' / str(snapshot['season']) / f"week-{snapshot['week']:02}"
    folder.mkdir(parents=True, exist_ok=True)
    teams = sorted((t for t in snapshot['teams'] if t['classification'] == 'fbs'), key=lambda t: (-t['rating'], t['team']))
    image, draw = canvas(snapshot, 'THE TOP 10.', f"FBS | Results through Week {snapshot['throughWeek']}")
    for i, team in enumerate(teams[:10]):
        x, y = 42 + (i // 5) * 578, 215 + (i % 5) * 67
        draw.rectangle((x, y - 5, x + 538, y + 55), fill='#243c2e')
        text(draw, (x + 12, y + 3), f'{i+1:02}', 40, LIME if i < 3 else MUTED, True)
        logo_badge(image, site, logos, team['team'], x + 66, y)
        text(draw, (x + 127, y + 1), team['team'], 35, bold=True, width=275)
        text(draw, (x + 127, y + 37), record(team), 20, MUTED)
        text(draw, (x + 522, y + 5), f"{team['rating']:.2f}", 33, LIME, True, anchor='rt')
    image.save(folder / 'top10.png', optimize=True)

    ratings = {t['team']: t['rating'] for t in snapshot['teams']}
    fixtures = [g for g in snapshot['fixtures'] if g['home'] in ratings and g['away'] in ratings and (g['classification'] == 'fbs' or g['awayClassification'] == 'fbs')]
    policy = json.loads((Path(__file__).parent / 'prediction-policy.json').read_text())
    active = (snapshot['season'], snapshot['week']) >= (policy['effectiveSeason'], policy['effectiveWeek'])
    def forecast(g):
        return g['homeEdge'] + (policy['homeAdvantage'] if active and not g['neutral'] else 0)
    fixtures = [g for g in fixtures if g['homeEdge'] is not None and math.floor(abs(forecast(g)) * 2 + .5) / 2 <= 10]
    fixtures.sort(key=lambda g: (-(ratings[g['home']] + ratings[g['away']]), g['date'], g['id']))
    from playoff import official_first_round, official_quarterfinals
    quarterfinals = official_quarterfinals(snapshot)
    playoff_fixtures = quarterfinals or [g for g in official_first_round(snapshot) if 'winner' not in g]
    if playoff_fixtures:
        fixtures = playoff_fixtures
    subtitle = ('CFP Quarterfinals | December 30–January 1 | Prove It predictions' if quarterfinals
                else 'CFP First Round | December 18–19 | Prove It predictions' if playoff_fixtures
                else 'Top FBS matchups | Predicted margins of 10 points or less')
    image, draw = canvas(snapshot, 'THE GAMES TO WATCH.', subtitle)
    for i, game in enumerate(fixtures[:5]):
        y = 218 + i * 66
        draw.line((42, y + 54, 1158, y + 54), fill='#334c3b')
        text(draw, (45, y), f'{i+1:02}', 40, LIME, True)
        matchup = f"{game['away']} {'vs.' if game['neutral'] else 'at'} {game['home']}"
        if playoff_fixtures:
            venue = 'vs.' if game['neutral'] else 'at'
            matchup = f"#{game['awaySeed']} {game['away']} {venue} #{game['homeSeed']} {game['home']}"
        logo_badge(image, site, logos, game['away'], 108, y, 42)
        logo_badge(image, site, logos, game['home'], 157, y, 42)
        text(draw, (214, y), matchup, 35, bold=True, width=590)
        if playoff_fixtures:
            kickoff = datetime.fromisoformat(game['date'].replace('Z', '+00:00'))
            kickoff = kickoff.astimezone(timezone(timedelta(hours=-5)))
            text(draw, (214, y + 34), kickoff.strftime('%a, %b %d · %I:%M %p ET').replace(' 0', ' '), 19, MUTED)
        margin = forecast(game)
        points = math.floor(abs(margin) * 2 + .5) / 2
        line = "Pick’em" if not points else f"{game['home'] if margin > 0 else game['away']} −{points:.1f}"
        text(draw, (1158, y + 10), line, 29, LIME, True, width=330, anchor='rt')
    if not fixtures:
        text(draw, (42, 270), 'No matchups within 10 points available this week.', 38)
    image.save(folder / 'matchups.png', optimize=True)

    image, draw = canvas(snapshot, 'THE HARDEST ROADS.', f"FBS | Average opponent rating through Week {snapshot['throughWeek']}")
    schedules = sorted(teams, key=lambda t: (-t['scheduleStrength'], t['team']))[:5]
    for i, team in enumerate(schedules):
        y = 216 + i * 66
        draw.line((42, y + 55, 1158, y + 55), fill='#334c3b')
        text(draw, (45, y), f'{i+1:02}', 40, ORANGE, True)
        logo_badge(image, site, logos, team['team'], 110, y)
        text(draw, (174, y), team['team'], 36, bold=True, width=510)
        text(draw, (174, y + 38), f"{record(team)} record", 20, MUTED)
        strength = team['scheduleStrength']
        text(draw, (1158, y + 2), f'{strength:.2f}', 38, PAPER, True, anchor='rt')
    image.save(folder / 'schedules.png', optimize=True)
    render_profile_cards(snapshot, folder, site, logos)
    return folder


def render_profile_cards(snapshot, folder, site, logos):
    from profile_metrics import calculate_profiles
    profiles = calculate_profiles(snapshot, folder / 'profile-metrics.json')
    teams = {t['team']: t for t in snapshot['teams']}
    for kind, title, subtitle, color in [
        ('brawlers', 'THE BRAWLERS.', 'Teams whose rankings get a boost from holding their own against tough competition.', LIME),
        ('cupcakes', 'CUPCAKE ANNIHILATORS.', 'Teams building their rankings with big wins over easier opponents.', ORANGE),
    ]:
        rows = [r for r in profiles[kind] if r['score'] > 0]
        image, draw = canvas(snapshot, title, subtitle)
        for i, row in enumerate(rows[:5]):
            t = teams[row['team']]
            y = 211 + i * 64
            draw.line((42, y + 55, 1158, y + 55), fill='#334c3b')
            text(draw, (45, y), f'{i+1:02}', 40, color, True)
            logo_badge(image, site, logos, row['team'], 110, y)
            text(draw, (174, y), row['team'], 35, bold=True, width=630)
            if kind == 'brawlers':
                g = row['games'][0]
                result = 'W' if g['margin'] > 0 else 'L' if g['margin'] < 0 else 'T'
                detail = f"{record(t)} | {result} by {abs(g['margin'])} vs {g['opponent']}"
            else:
                max_wins = sum(g['margin'] >= 28 and g['ratingGap'] > 0 for g in row['games'])
                detail = f"{record(t)} | {max_wins} wins by 28+ over weaker opponents"
            text(draw, (174, y + 38), detail, 23, MUTED, width=780)
            text(draw, (1158, y + 2), f"{row['score']:.1f}", 38, color, True, anchor='rt')
            text(draw, (1158, y + 41), 'SCORE', 15, MUTED, anchor='rt')
        image.save(folder / f'{kind}.png', optimize=True)


def publish_share_cards(data_directory):
    from comparison_history import publish_comparison_histories
    publish_comparison_histories(data_directory)
    site = data_directory.parent
    (data_directory / 'prediction-policy.json').write_bytes((Path(__file__).parent / 'prediction-policy.json').read_bytes())
    manifest = json.loads((data_directory / 'index.json').read_text(encoding='utf-8'))
    entries = sorted(manifest['snapshots'], key=lambda s: (s['season'], s['week']))
    build_hash = hashlib.sha256()
    for entry in entries:
        snapshot = json.loads((data_directory / entry['path']).read_text(encoding='utf-8'))
        folder = site / 'share' / str(snapshot['season']) / f"week-{snapshot['week']:02}"
        # Older published graphics and audit files are part of the historical record.
        if entry == entries[-1] or not folder.exists():
            folder = render_cards(snapshot, site)
        if snapshot['season'] == 2026:
            from playoff import render_playoff
            raw_path = Path(__file__).parent / 'data/raw' / str(snapshot['season']) / f"week-{snapshot['week']:02}.csv"
            playoff_version = hashlib.sha256((data_directory / entry['path']).read_bytes()
                + (Path(__file__).parent / 'playoff.py').read_bytes()
                + raw_path.read_bytes() + (site / 'logos/index.json').read_bytes()).hexdigest()[:12]
            saved_playoff = entry.get('playoff', {})
            missing_playoff = not (folder / 'playoff.png').exists() or not (folder / 'playoff.json').exists()
            if missing_playoff or (entry == entries[-1] and saved_playoff.get('version') != playoff_version):
                render_playoff(snapshot, site, folder)
                entry['playoff'] = {'path': (folder / 'playoff.json').relative_to(site).as_posix(), 'version': playoff_version}
                if snapshot['week'] >= 15:
                    entry['playoff']['official'] = True
            elif not saved_playoff:
                entry['playoff'] = {'path': (folder / 'playoff.json').relative_to(site).as_posix(),
                    'version': hashlib.sha256((folder / 'playoff.json').read_bytes()
                        + (folder / 'playoff.png').read_bytes()).hexdigest()[:12]}
        if entry == entries[-1]:
            from conference_charts import main as render_conferences
            conference_folder = folder / 'conferences'
            research = Path(__file__).parent / 'backtests/results/game-by-game.csv'
            conference_version = hashlib.sha256((data_directory / entry['path']).read_bytes()
                + (Path(__file__).parent / 'conference_charts.py').read_bytes()
                + research.read_bytes() + (site / 'logos/index.json').read_bytes()).hexdigest()[:12]
            stamp = conference_folder / 'build-version.txt'
            images = ['01-conference-distributions', '02-conference-matchups', '03-conference-depth']
            if not stamp.exists() or stamp.read_text().strip() != conference_version or any(not (conference_folder/(name+'.png')).exists() for name in images):
                render_conferences(data_directory / entry['path'], conference_folder)
                stamp.write_text(conference_version + '\n')
            entry['conferenceCharts'] = {'path': conference_folder.relative_to(site).as_posix(), 'version': conference_version}
        for graphic in sorted(folder.rglob('*.png')):
            build_hash.update(graphic.read_bytes())
    (data_directory / 'index.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    if not entries:
        return
    assets = {'app.js': site / 'app.js', 'styles.css': site / 'styles.css',
              '/assets/site.css': site.parent / 'assets/site.css'}
    for asset in assets.values():
        build_hash.update(asset.read_bytes())
    build_hash.update((data_directory / 'prediction-policy.json').read_bytes())
    build_version = build_hash.hexdigest()[:12]
    relative = (folder / 'top10.png').relative_to(site).as_posix()
    version = hashlib.sha256((folder / 'top10.png').read_bytes()).hexdigest()[:12]
    image_url = f'https://tanner49.github.io/tanner-ratings/{relative}?v={version}'
    title = f"The “Prove It” Rankings | {snapshot['season']} Week {snapshot['week']}"
    description = f"FBS Top 10, Week {snapshot['week']} predictions, and toughest schedules. Results through Week {snapshot['throughWeek']}."
    tags = {'og:type': 'website', 'og:site_name': 'The “Prove It” Rankings', 'og:title': title, 'og:description': description, 'og:url': 'https://tanner49.github.io/tanner-ratings/', 'og:image': image_url, 'og:image:secure_url': image_url, 'og:image:type': 'image/png', 'og:image:width': '1200', 'og:image:height': '630', 'og:image:alt': f"{snapshot['season']} Week {snapshot['week']} FBS Top 10 Prove It Rankings", 'twitter:card': 'summary_large_image', 'twitter:title': title, 'twitter:description': description, 'twitter:image': image_url, 'twitter:image:alt': f"{snapshot['season']} Week {snapshot['week']} FBS Top 10 Prove It Rankings"}
    block = '<!-- social-preview:start -->\n' + '\n'.join(f'  <meta {"name" if key.startswith("twitter:") else "property"}="{key}" content="{html.escape(value, quote=True)}">' for key, value in tags.items()) + '\n  <!-- social-preview:end -->'
    path = site / 'index.html'
    if path.exists():
        source = path.read_text(encoding='utf-8')
        if '<!-- social-preview:start -->' in source:
            source = re.sub(r'<!-- social-preview:start -->.*?<!-- social-preview:end -->', lambda _: block, source, flags=re.S)
        else:
            source = source.replace('</head>', '  ' + block + '\n</head>')
        for url in assets:
            source = re.sub(r'((?:src|href)=")' + re.escape(url) + r'(?:\?[^"\s]*)?"',
                            lambda m: m[1] + url + '?v=' + build_version + '"', source)
        source = re.sub(r'(<img id="share-image"[^>]*?) data-version="[^"]*"', r'\1', source)
        source = source.replace('<img id="share-image"', f'<img id="share-image" data-version="{build_version}"')
        source = re.sub(r'(<img id="share-image"[^>]*src=")[^"]+', lambda m: m[1] + relative + '?v=' + build_version, source)
        source = re.sub(r'(<img id="share-image"[^>]*alt=")[^"]*', lambda m: m[1] + html.escape(tags['og:image:alt'], quote=True), source)
        source = re.sub(r'(id="share-download" href=")[^"]+', lambda m: m[1] + relative + '?v=' + build_version, source)
        path.write_text(source, encoding='utf-8')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=Path(__file__).resolve().parents[2] / 'tanner49.github.io/tanner-ratings/data')
    publish_share_cards(parser.parse_args().site)

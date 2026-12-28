"""Actualiza web/data/players.json sumando partido por partido los datos de ESPN (temporada 26/27).

Uso: python src/live_data/build_players_espn.py
Guarda cada partido ya descargado en data/artifacts/players_espn/ para no volver a pedirlo.
ESPN no publica xG; los minutos se calculan con los cambios y las expulsiones (90 como máximo).
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd
import requests

from build_players import LEAGUES, NAMES, OUT, per90
from data_store import canonical_team, load_match_stats
from paths import ARTIFACT_DIR

API = 'https://site.api.espn.com/apis/site/v2/sports/soccer'
CACHE = ARTIFACT_DIR / 'players_espn'
STATS = {'goals': 'totalGoals', 'assists': 'goalAssists', 'shots': 'totalShots', 'sot': 'shotsOnTarget',
         'yc': 'yellowCards', 'rc': 'redCards', 'fouls': 'foulsCommitted'}
ESPN_NAMES = {'Alavés': 'Alaves', 'Deportivo': 'La Coruna', 'Málaga': 'Malaga', 'Racing Santander': 'Santander',
              'Internazionale': 'Inter', 'Bayer Leverkusen': 'Leverkusen', 'FC Cologne': 'FC Koln', 'Hamburg SV': 'Hamburg',
              'SV Elversberg': 'Elversberg', 'Slavia Prague': 'Slavia Praha', 'Fenerbahce': 'Fenerbahçe'}
session = requests.Session()
session.headers['User-Agent'] = 'FOOTDATA/1.0'


def get(url):
    for attempt in range(3):
        try:
            response = session.get(url, timeout=25)
            if response.status_code == 200:
                return response.json()
        except requests.RequestException:
            pass
    raise RuntimeError(f'ESPN no respondió: {url}')


def events(code, day):
    """Partidos terminados de una fecha (UTC en ESPN: se piden también los días vecinos)."""
    return [e['id'] for e in get(f'{API}/{code}/scoreboard?dates={day:%Y%m%d}').get('events', [])
            if e['status']['type'].get('completed') and e['date'] >= '2026-08-01']


def minute(play):
    return min(90, int(str(play['clock']['displayValue']).split("'")[0].split('+')[0] or 0))


def match(code, event_id):
    path = CACHE / f'{code}_{event_id}.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    data = get(f'{API}/{code}/summary?event={event_id}')
    players = []
    for side in data.get('rosters', []):
        for p in side.get('roster', []):
            values = {s['name']: s['value'] for s in p.get('stats', [])}
            if not values.get('appearances'):
                continue
            plays = p.get('plays', [])
            subs = [minute(x) for x in plays if x.get('substitution')]
            reds = [minute(x) for x in plays if x.get('redCard')]
            start = 0 if p.get('starter') else (subs[0] if subs else 90)
            end = 90
            if p.get('subbedOut') and subs:
                end = subs[-1]
            if reds:
                end = min(end, reds[0])
            players.append({'id': int(p['athlete']['id']), 'name': p['athlete']['displayName'],
                            'team': side['team']['displayName'], 'jersey': p.get('jersey'),
                            'pos': (p.get('position') or {}).get('abbreviation'), 'starts': int(bool(p.get('starter'))),
                            'min': max(1, end - start), **{k: int(values.get(v, 0)) for k, v in STATS.items()}})
    if players:
        path.write_text(json.dumps(players, ensure_ascii=False), encoding='utf-8')
    return players


def position(code):
    if not code or code == 'SUB':
        return None
    if code == 'G':
        return 'Portero'
    if code == 'F' or code.startswith(('CF', 'ST', 'LF', 'RF')):
        return 'Delantero'
    if 'M' in code:
        return 'Mediocampista'
    return 'Defensa'


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    old = json.loads(OUT.read_text(encoding='utf-8'))
    before = {(c, p['name']): p for c, d in old['competitions'].items() for squad in d['teams'].values() for p in squad}
    stats = load_match_stats()
    stats = stats[stats.date >= '2026-08-01']
    out = {'generated_at': datetime.now(timezone.utc).isoformat(), 'source': 'ESPN (datos públicos por partido)',
           'competitions': {}}
    with ThreadPoolExecutor(4) as pool:
        for code, comp in LEAGUES.items():
            league = stats[stats.league == comp]
            days = sorted({d + pd.Timedelta(days=k) for d in league.date.dt.normalize() for k in (0, 1)})
            ids = sorted({i for found in pool.map(lambda d: events(code, d), days) for i in found})
            ours = set(league.team)
            totals, unknown = {}, set()
            for players in pool.map(lambda i: match(code, i), ids):
                for p in players:
                    team = canonical_team(p['team'])
                    if team not in ours:
                        team = ESPN_NAMES.get(p['team'], NAMES.get(p['team'], p['team']))
                    if team not in ours:
                        unknown.add(p['team'])
                        continue
                    row = totals.setdefault((team, p['id']), {'id': p['id'], 'name': p['name'], 'pos': None,
                                                              'jersey': p['jersey'], 'apps': 0, 'starts': 0, 'min': 0,
                                                              **{k: 0 for k in STATS}, 'where': []})
                    row['apps'] += 1
                    for k in ('starts', 'min', *STATS):
                        row[k] += p[k]
                    if position(p['pos']):
                        row['where'].append(position(p['pos']))
            teams = {}
            for (team, _), row in totals.items():
                where = row.pop('where')
                previous = before.get((comp, row['name']), {})
                row['pos'] = max(set(where), key=where.count) if where else previous.get('pos')
                row.update(age=previous.get('age'), country=previous.get('country'), pen=None, xg=None)
                row['cards'] = row['yc'] + row['rc']
                row['p90'] = {k: per90(row[k], row['min']) for k in ('goals', 'shots', 'sot', 'cards', 'fouls', 'assists', 'xg')}
                row['sot_rate'] = round(row['sot'] / row['shots'], 2) if row['shots'] else None
                teams.setdefault(team, []).append(row)
            for squad in teams.values():
                squad.sort(key=lambda r: (-r['min'], r['name']))
            count = sum(map(len, teams.values()))
            print(f'{comp}: {len(ids)} partidos ({len(league) // 2} en el CSV), {count} jugadores, '
                  f'{len(teams)} equipos, sin mapear: {sorted(unknown)}', flush=True)
            out['competitions'][comp] = {'season': '26/27', 'observed_at': out['generated_at'], 'players': count,
                                         'matches': len(ids), 'teams': teams, 'unmapped_teams': sorted(unknown)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


if __name__ == '__main__':
    main()

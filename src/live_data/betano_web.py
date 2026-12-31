"""Turns a capture of every Betano market into the files the model and the web read.

Input: JSON {observed_at, source, events:[{lg,id,home,away,t,markets:[[title, [[name,handicap,price,label?]]]]}]}.
Writes data/artifacts/betano_visible/<date>/betano_full.json (lines used to price the picks) and
web/data/cuotas/<fixture_id>.json (every market of each published match).
"""
import json, sys
from pathlib import Path
from data_store import canonical_team
from market_odds import BETANO_LEAGUES, BETANO_NAMES
from paths import ARTIFACT_DIR

ROOT = Path(__file__).resolve().parents[2]
MATCH_TITLES = {'Resultado del partido', 'Goles totales Más/Menos', 'Doble oportunidad', 'Ambos equipos anotan',
                'Más/Menos Córners', 'Tarjetas Totales Más/Menos', 'Remates totales', 'Total de Faltas Cometidas',
                'Tiros al Arco', 'Total de Tiros al Arco', 'Hándicap Resultado del Partido'}
COMBINED = ('Resultado del partido con Más/Menos (', 'Doble Oportunidad con Más/Menos (')
TEAM_TITLES = [' - Goles totales Más/Menos', ' Más/Menos Córners', ' Tiros al Arco', ' Remates totales',
               ' Total de Faltas Cometidas']


def model_markets(event):
    """The subset of markets, keyed 'T|…', 'H|…', 'A|…', that the pick pricing understands."""
    result = {}
    for title, rows in event['markets']:
        key = None
        if title in MATCH_TITLES or title.startswith(COMBINED):
            key = 'T|' + ('Tiros al Arco' if title == 'Total de Tiros al Arco' else title)
        for scope, team in (('H', event['home']), ('A', event['away'])):
            for suffix in TEAM_TITLES:
                if title == team + suffix:key = scope + '|' + suffix.lstrip(' -')
        if key:
            table = result.setdefault(key, [])
            table += [row[:3] for row in rows if row[:3] not in table]
    return result


def web_files(capture, matches):
    """{fixture_id: payload} for every published match that the capture contains."""
    index = {}
    for event in capture['events']:
        home, away = BETANO_NAMES.get(event['home']), BETANO_NAMES.get(event['away'])
        league = BETANO_LEAGUES.get({'FL1': 'FL', 'BL1': 'BL'}.get(event['lg'], event['lg']))
        if home and away and league:index[(league, canonical_team(home), canonical_team(away))] = event
    files = {}
    for match in matches:
        event = index.get((match['competition'], canonical_team(match['home']), canonical_team(match['away'])))
        if event:
            files[str(match['fixture_id'])] = {
                'observed_at': capture['observed_at'], 'home': event['home'], 'away': event['away'],
                'markets': [[title, [[row[3] if len(row) > 3 else row[0], row[2]] for row in rows]]
                            for title, rows in event['markets']]}
    return files


def main(path):
    capture = json.loads(Path(path).read_text(encoding='utf-8'))
    compact = {'observed_at': capture['observed_at'], 'source': capture['source'], 'events': [
        {**{k: e[k] for k in ('lg', 'id', 'home', 'away', 't')}, 'm': model_markets(e)} for e in capture['events']]}
    target = ARTIFACT_DIR / 'betano_visible' / capture['observed_at'][:10]
    target.mkdir(parents=True, exist_ok=True)
    (target / 'betano_full.json').write_text(json.dumps(compact, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    matches = json.loads((ROOT / 'web/data/predictions.json').read_text(encoding='utf-8'))['matches']
    matches = [{'fixture_id': m['fixture_id'], 'competition': m['competition'], 'home': m.get('home') or m.get('local'),
                'away': m.get('away') or m.get('visitante')} for m in matches]
    files = web_files(capture, matches)
    out = ROOT / 'web/data/cuotas'
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('*.json'):old.unlink()
    for fixture_id, payload in files.items():
        (out / f'{fixture_id}.json').write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'Cuotas: {len(files)} de {len(matches)} partidos publicados, {len(capture["events"])} capturados.')


if __name__ == '__main__':
    main(sys.argv[1])

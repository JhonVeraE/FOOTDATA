"""Single project entry point. Data acquisition and evaluation are explicit.

  --daily   unattended results update (ESPN finals, verification, settlement, web)
  --weekly  calendar refresh + daily update + new forecasts and fijas
"""
import argparse,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src/live_data'))

def daily(days=3):
    from daily_update import main as update
    report=update(days=days)
    if not report.get('healthy',True):sys.exit('ESPN inaccesible: actualización diaria abortada sin cambios.')
    sync_private()
    return report

def forecast(only_new=False):
    """Forecast the rounds to show; with only_new, just when a round not yet published appears."""
    import json
    from generate_jornada_predictions import main as predict,shown_fixture_ids
    from paths import WEB_DIR
    wanted=shown_fixture_ids()
    if only_new:
        published=json.loads((WEB_DIR/'data/predictions.json').read_text(encoding='utf-8'))['matches']
        wanted-={str(m['fixture_id']) for m in published}
    if not wanted:
        print('No hay jornada nueva que pronosticar.');return False
    try:
        # Public bookmaker prices (football-data.co.uk fixtures.csv); optional, returns None offline.
        from market_odds import fetch_market_odds
        fetch_market_odds()
    except Exception as exc:
        print(f'Cuotas de mercado no actualizadas ({type(exc).__name__}); se continúa sin ellas.')
    predict()  # archives predictions and the matching fijas (same dataset_id/run)
    from content_brief import main as content
    content()
    return True

def sync_private():
    """Results and statistics go to the admin-only Supabase tables; never blocks the update."""
    try:
        from sync_supabase import main as sync
        sync(since=None)
    except Exception as exc:
        print(f'Sincronización con Supabase no realizada ({type(exc).__name__}: {exc}); se continúa.')

def weekly(excel=False,days=3):
    from settings import secret
    if secret('FOOTBALL_DATA_KEY'):
        from refresh_calendar import main as refresh
        refresh()
        time.sleep(61)  # football-data free tier: 10 requests/minute
    daily(days)
    forecast()
    from score_archive import main as score
    score()
    if excel:
        from build_excel_avanzado import main as build_excel
        build_excel()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--refresh-calendar',action='store_true')
    parser.add_argument('--evaluate',action='store_true')
    parser.add_argument('--excel',action='store_true')
    parser.add_argument('--daily',action='store_true')
    parser.add_argument('--weekly',action='store_true')
    parser.add_argument('--days',type=int,default=3)
    args=parser.parse_args()
    if args.daily:
        report=daily(args.days)
        forecast(only_new=True)  # the next round appears once the current one is over
        return report
    if args.weekly:return weekly(args.excel,args.days)
    if args.refresh_calendar:
        from refresh_calendar import main as refresh
        refresh()
    from build_team_dashboard import main as teams
    teams(refresh=args.refresh_calendar)
    if args.evaluate:
        from evaluate_models import main as evaluate
        evaluate()
    from generate_jornada_predictions import main as predict
    predict()
    from content_brief import main as content
    content()
    from score_archive import main as score
    score()
    if args.excel:
        from build_excel_avanzado import main as excel
        excel()

if __name__=='__main__':main()

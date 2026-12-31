import sys,unittest
from pathlib import Path
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/live_data'))
from generate_jornada_predictions import shown_round

def calendar(*rows):
    return pd.DataFrame([dict(match_id=i,competition='Premier League',matchday=r,date=d,kickoff_time_utc='15:00',status=s) for i,(r,d,s) in enumerate(rows)])

class ShownRoundTest(unittest.TestCase):
    cal=calendar((17,'2026-12-26','TIMED'),(17,'2026-12-27','TIMED'),(18,'2026-12-29','TIMED'),(19,'2027-03-20','TIMED'))

    def ids(self,as_of,cal=None):
        return list(shown_round(self.cal if cal is None else cal,'Premier League',as_of)[0].match_id)

    def test_only_the_next_round(self):
        self.assertEqual(self.ids('2026-12-25T00:00Z'),[0,1])

    def test_round_in_progress_hides_the_following_one(self):
        self.assertEqual(self.ids('2026-12-26T20:00Z'),[1])

    def test_following_round_appears_when_current_is_over(self):
        self.assertEqual(self.ids('2026-12-28T00:00Z'),[2])

    def test_round_waits_until_its_clubs_have_no_earlier_matches(self):
        cup=calendar((7,'2027-01-19','TIMED'),(19,'2027-01-10','TIMED')).assign(
            competition=['UEFA Champions League','La Liga'],home_team=['Barcelona','Barcelona'],away_team=['Sporting','Sevilla'])
        self.assertEqual(list(shown_round(cup,'UEFA Champions League','2026-12-31T00:00Z')[0].match_id),[])
        self.assertEqual(list(shown_round(cup,'UEFA Champions League','2027-01-11T00:00Z')[0].match_id),[0])

    def test_distant_round_is_hidden(self):
        self.assertEqual(self.ids('2027-01-02T00:00Z'),[])

if __name__=='__main__':unittest.main()

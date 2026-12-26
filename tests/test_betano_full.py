import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/live_data'))
from market_odds import _full_record,betano_quote
from paths import ARTIFACT_DIR

EVENT={'id':'1','home':'Hull City','away':'Liverpool FC','t':'2026-12-26T17:30:00.000Z','m':{
    'H|Goles totales Más/Menos':[['Más de 1.5',1.5,2.8],['Menos 1.5',1.5,1.4]],
    'T|Hándicap Resultado del Partido':[['Hull City +2',2,1.6],['Empate +2',2,4.5],['Liverpool FC -2',-2,3.9]]}}

class FullCaptureTest(unittest.TestCase):
    rec=_full_record(EVENT,ARTIFACT_DIR/'betano_visible/x/betano_full.json','2026-12-26T00:00:00Z')

    def price(self,kind,side,line,scope):
        return betano_quote({'kind':kind,'side':side,'line':line,'scope':scope},self.rec)[1]

    def test_team_goals(self):
        self.assertEqual(self.price('goals','under',1.5,'home'),1.4)

    def test_half_line_handicap_uses_the_european_row(self):
        self.assertEqual(self.price('handicap','home',1.5,'total'),1.6)

if __name__=='__main__':unittest.main()

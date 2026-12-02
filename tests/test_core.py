import tempfile
import unittest
from datetime import date, datetime
from core import Store, DEFAULT, LOCAL, level, period_bounds, demo_rows

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Store(self.tmp.name + '/test.db')
        self.t = datetime(2026, 11, 26, 12, tzinfo=LOCAL).timestamp()
    def tearDown(self): self.tmp.cleanup()
    def send(self, seq, distance, seconds=0, boot='A', revision=1):
        return self.db.ingest(dict(boot=boot, seq=seq, distance=distance, revision=revision), self.t+seconds)
    def total(self):
        a,b=period_bounds('Ano', date(2026,11,26))
        return sum(r['consumption'] for r in self.db.rows(a,b))
    def test_limits(self):
        self.assertEqual(level(25,DEFAULT)[:2],(100,1000))
        self.assertEqual(level(125,DEFAULT)[:2],(0,0))
        for d in (24,126,None): self.assertIsNone(level(d,DEFAULT)[0])
        with self.assertRaises(ValueError): level(float('nan'),DEFAULT)
    def test_withdrawal_and_refill(self):
        for i,d in enumerate([25,35,25,45]): self.send(i,d,i*5)
        self.assertAlmostEqual(self.total(),300)
    def test_error_resets_reference(self):
        for i,d in enumerate([25,35,150,115,125]): self.send(i,d,i*5)
        self.assertAlmostEqual(self.total(),200)
    def test_duplicate_out_of_order(self):
        self.send(0,25);self.send(2,35,5)
        self.assertFalse(self.send(2,100,10))
        self.assertFalse(self.send(1,110,15))
        self.assertAlmostEqual(self.total(),100)
    def test_gap_and_restart(self):
        self.send(0,25);self.send(1,35,60);self.send(0,100,65,boot='B')
        self.assertEqual(self.total(),0)
    def test_capacity_change(self):
        self.send(0,25);self.send(1,35,5)
        self.db.set_config(500,25,125)
        self.send(2,45,10,revision=1)
        self.assertEqual(self.db.latest()['status'],'CONFIG_PENDENTE')
        self.send(3,50,15,revision=2);self.send(4,60,20,revision=2)
        self.assertAlmostEqual(self.total(),150)
    def test_noise(self):
        for i,d in enumerate([25,25.3,25.6,25.8]): self.send(i,d,i*5)
        self.assertEqual(self.total(),0)
        self.send(4,26,20);self.assertAlmostEqual(self.total(),10)
    def test_period_boundaries(self):
        a,b=period_bounds('Mes', date(2024,2,29))
        self.assertEqual((b-a).days,29)
        a,b=period_bounds('Semana',date(2026,1,1))
        self.assertEqual(a.date(),date(2025,12,29))
        a,b=period_bounds('Ano',date(2026,11,26))
        self.assertEqual(b.date(),date(2027,1,1))
    def test_history_filters(self):
        for i,dt in enumerate([datetime(2026,1,10,12,tzinfo=LOCAL),datetime(2026,11,20,12,tzinfo=LOCAL),datetime(2026,11,26,12,tzinfo=LOCAL)]):
            t=dt.timestamp()
            self.db.ingest(dict(boot=str(i),seq=0,distance=25,revision=1),t)
            self.db.ingest(dict(boot=str(i),seq=1,distance=35,revision=1),t+5)
        totals=[]
        for kind in ('Dia','Mes','Ano'):
            a,b=period_bounds(kind,date(2026,11,26));totals.append(sum(r['consumption'] for r in self.db.rows(a,b)))
        self.assertEqual(totals,[100,200,300])
    def test_demo_isolation_and_persistence(self):
        a,b=period_bounds('Mes',date(2026,11,26))
        self.assertEqual(len(demo_rows(a,b,DEFAULT)),30)
        self.assertIsNone(self.db.latest())
        self.send(0,25);self.send(1,35,5)
        reopened=Store(self.db.path)
        self.assertEqual(reopened.latest()['consumption'],100)
    def test_bad_config(self):
        for args in ((0,25,125),(500,125,25),(500,1,125),(500,25,401)):
            with self.assertRaises(ValueError):self.db.set_config(*args)

    def test_configurable_low_alert_and_over_capacity(self):
        c = self.db.set_config(500, 25, 125, 40)
        self.assertEqual(level(85, c)[2], 'BAIXO')
        self.assertEqual(level(110, c)[2], 'CRITICO')
        self.assertIsNone(level(24, c)[1])
        with self.assertRaises(ValueError):
            self.db.set_config(500, 25, 125, 100)

if __name__=='__main__':unittest.main()

import copy
import unittest
from aici import source as src


def load(base,n=1,fault='none'):
    p=src.plan(base,n)
    return [src.parse(p,name,src.acquire(p,name,1,fault)) for name in p['parts']]


class SourceTests(unittest.TestCase):
    def test_hist(self):
        state,rows,_=src.reconcile(load('HIST'))
        self.assertEqual((state,len(rows),len(set(x['id'] for x in rows))),('OK',11,11))
        self.assertEqual(len({r['fingerprint'] for r in rows}),11)
        self.assertEqual(src.reconcile(load('HIST',fault='hash'))[0],'FALHA')

    def test_replay_return_and_spacing(self):
        a,b,c=[src.reconcile(load('SIM',i))[1] for i in (1,2,3)]
        self.assertEqual(a[0]['fingerprint'],c[0]['fingerprint'])
        self.assertNotEqual(b[0]['fingerprint'],a[0]['fingerprint'])
        self.assertEqual(b[1]['fingerprint'],c[1]['fingerprint'])
        self.assertEqual(a[0]['fingerprint'],src.reconcile(load('EQ',2))[1][0]['fingerprint'])

    def test_priority(self):
        bad=load('BAD',2)
        missing=dict(state='UNAVAILABLE',rows=[])
        self.assertEqual(src.reconcile([bad[1],missing])[0],'FALHA')
        self.assertEqual(src.reconcile([bad[0],missing])[0],'PARCIAL')
        self.assertEqual(src.reconcile([missing,missing])[0],'FALHA')
        self.assertEqual(src.reconcile(load('CLASH',2))[0],'FALHA')

    def test_identity(self):
        state,rows,_=src.reconcile(load('DUP',2))
        self.assertEqual((state,len(rows),len(rows[1]['duplicates'])),('OK',2,1))
        self.assertNotEqual(rows[0]['id'],rows[1]['id'])
        self.assertEqual(rows[0]['jobTitle'],rows[1]['jobTitle'])

    def test_n1(self):
        raw=dict(id='S1',url='https://example.invalid/S1',jobTitle='Analista',jobGeo='USA, Brazil',
                 pubDate='2026-12-01T00:00:00Z',jobLevel='',evidence='análise')
        fp=src.normalize(raw,'SIM','test',1)['fingerprint']
        eq=dict(raw,jobGeo='Brazil,  USA, USA',pubDate='2026-11-30T21:00:00-03:00')
        self.assertEqual(src.normalize(eq,'SIM','other',2)['fingerprint'],fp)
        for delta in (dict(id=''),dict(pubDate='2026-12-01'),dict(url='https://example.invalid/S2')):
            with self.assertRaises(ValueError):
                src.normalize(dict(raw,**delta),'SIM','test',1)

    def test_bounded(self):
        for s in ['../SIM','BAD/X','HIST-../','OTHER']:
            with self.assertRaises(ValueError):
                src.plan(s,1)
        p=src.plan('RETRY',2)
        with self.assertRaises(TimeoutError):
            src.acquire(p,sorted(p['parts'])[0],1,'transient')
        self.assertIsInstance(src.acquire(p,sorted(p['parts'])[0],2,'transient'),bytes)

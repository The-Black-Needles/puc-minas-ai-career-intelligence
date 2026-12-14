"""Gera fixtures isoladas. Usar somente ao mudar formalmente a especificação."""
import csv
import io
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).parent / 'data'
SIM = DATA / 'sim'
SIM.mkdir(exist_ok=True)
spec = json.loads((DATA/'Perfis_e_Cenarios_041.json').read_text())
defs = {}
for item in spec['incremental']['positions']:
    key = str(item['seq'])+'/'+item['key']
    if 'same_payload_as' in item:
        defs[key] = defs[item['same_payload_as']]
        continue
    defs[key] = [item['key'],'https://example.invalid/'+item['key'],item['title'],
                 '2026-12-01T00:00:00Z','Brazil','Any',item['body']]
a,b,c = [defs[k] for k in ['1/S1','2/S1','2/S2']]
parts = {
    'A':[a], 'B':[b], 'C':[c], 'AA':[a[:2]+['  Integração   ']+a[3:]],
    'CC':[c,c], 'XX':[c,c[:-1]+['Outro requisito']], 'ERR':[['']+c[1:]],
    'MIX':[b,c], 'RET':[a,c], 'ONE':[a],
}
manifest = {'J1-AC.csv':dict(rows=11,sha256='9f1ff12351b4032b5e87e9e5fa8fdbc84537550b3b837aa662e0819bd76225ea')}
for key,rows in parts.items():
    buf = io.StringIO(newline='')
    writer = csv.writer(buf,quoting=csv.QUOTE_ALL,lineterminator='\n')
    writer.writerow('id url jobTitle pubDate jobGeo jobLevel evidence'.split())
    writer.writerows(rows)
    raw = buf.getvalue().encode()
    name = 'sim/'+key+'.csv'
    (DATA/name).write_bytes(raw)
    manifest[name] = dict(rows=len(rows),sha256=hashlib.sha256(raw).hexdigest())
index = (json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
(DATA/'plans.json').write_bytes(index)
print(hashlib.sha256(index).hexdigest())

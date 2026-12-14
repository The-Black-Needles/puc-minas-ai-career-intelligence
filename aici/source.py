"""Lotes fechados. Não resolve nem acessa links de anúncios."""
import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from aici.evaluate import EX_HASH, profiles, validate_ex1

DATA = Path(__file__).resolve().parent.parent / 'data'
INDEX = '239e1edadb4367fc2f9c95dc3343c9faa8819738006735f8b8234c66d4f4b3e4'
FIELDS = 'id url jobTitle pubDate jobGeo jobLevel evidence'.split()
# Cada tupla contém a lista de partes da posição, ou CONFIG.
SCENARIOS = {
    'HIST':['J1'], 'SUP':['J1','CONFIG'],
    'SIM':['A','B C','RET'], 'CFG':['A','B C','CONFIG','CONFIG'],
    'EQ':['A','AA'], 'ABS':['A','B C','ONE'],
    'DUP':['A','B CC'], 'BAD':['A','B ERR'], 'CLASH':['A','B XX'],
    **{s:['A','B C','RET'] for s in
       ('FAIL','SLOW','RETRY','RACE','CUT','HASH','SCOPE','ORDER','TX','LOST','C2','C3','SWAP')},
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(',',':'),
                          ensure_ascii=False, allow_nan=False).encode())


def plan(series, step):
    base = series.split('-')[0]
    if (not re.fullmatch(r'[A-Z0-9]+(?:-[A-Za-z0-9]{1,32})?', series)
            or base not in SCENARIOS or not 1 <= step <= len(SCENARIOS[base])):
        raise ValueError('Série ou passo fora do plano')
    index = (DATA/'plans.json').read_bytes()
    if sha(index) != INDEX:
        raise ValueError('Plano de capturas alterado')
    manifests = json.loads(index)
    route = SCENARIOS[base]
    seq = sum(v!='CONFIG' for v in route[:step])
    names = route[seq-1].split()
    hist = names == ['J1']
    parts = {f:manifests[f] for f in
             (['J1-AC.csv'] if hist else [f'sim/{n}.csv' for n in names])}
    captured = '2026-12-13T17:54:03Z' if hist else f'2026-12-0{seq}T14:00:00Z'
    module = Path(__file__).parent
    versions = dict(G='G2' if base=='CFG' and step==4 else 'G1', E='E1',
                    U='P2-161528-v1' if base=='SUP' and step==2 else 'SEM',
                    X='EX1' if hist else 'SIM1')
    specs = {k:dict(version=v) for k,v in versions.items()}
    specs['E']['implementation'] = sha((module/'evaluate.py').read_bytes())
    specs['G']['concepts'] = sha((module/'concepts.py').read_bytes())
    specs['X']['content'] = EX_HASH if hist else INDEX
    return dict(series=series, source='Jobicy' if hist else 'SIM', step=step, parent=step-1,
                kind='CONFIG' if route[step-1]=='CONFIG' else 'DADOS', seq=seq,
                captured_at=captured, parts=parts, normalizer='N1', specs=specs,
                profiles=profiles(3 if base=='CFG' and step>=3 else 2), **versions)


def clean(s):
    return ' '.join(unicodedata.normalize('NFC', s).split())


def normalize(row, source, part, line):
    if set(row)!=set(FIELDS) or None in row.values() or any('\x00' in v for v in row.values()):
        raise ValueError('Campos inválidos')
    k, url = row['id'], row['url']
    if source=='Jobicy':
        ok = re.fullmatch('[1-9][0-9]*',k) and re.fullmatch(
            'https://jobicy.com/jobs/'+k+'-[a-zA-Z0-9_-]+', url)
    else:
        ok = source=='SIM' and re.fullmatch('S[1-9][0-9]*', k) and url=='https://example.invalid/'+k
    if not ok or (source=='Jobicy' and not url.startswith('https://jobicy.com/jobs/')):
        raise ValueError('ID ou link não corresponde à origem')
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)',row['pubDate']):
        raise ValueError('Data sem fuso ou com precisão inválida')
    dt = datetime.fromisoformat(row['pubDate']).astimezone(timezone.utc)
    material = dict(normalizer='N1', jobTitle=clean(row['jobTitle']),
                    pubDate=dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                    jobGeo=sorted({clean(x) for x in row['jobGeo'].split(',') if clean(x)}) or None,
                    jobLevel=clean(row['jobLevel']) or None, evidence=clean(row['evidence']))
    if not material['jobTitle'] or not material['evidence']:
        raise ValueError('Título ou evidência vazios')
    return dict(**material, id=k, url=url, part=part, line=line, line_hash=digest(row),
                fingerprint=digest(material), duplicates=[])


def acquire(p, part, attempt=1, fault='none'):
    slot = sorted(p['parts']).index(part)
    if (fault=='all' or (fault=='partial' and slot==1)
            or (fault=='transient' and slot==0 and attempt==1)):
        raise TimeoutError('Falha sintética de origem')
    raw = (DATA/part).read_bytes()
    if fault=='hash' and slot==0:
        raw += b' '
    return raw


def parse(p, part, raw):
    info = dict(rows=0, invalid=0, conflicts=0, sha256=sha(raw), errors=[])
    rows = []
    try:
        expected = p['parts'][part]
        if sha(raw)!=expected['sha256']:
            raise ValueError('SHA-256 divergente')
        if p['source']=='Jobicy':
            validate_ex1(raw)
        reader = csv.DictReader(io.StringIO(raw.decode(),newline=''),strict=True)
        if reader.fieldnames!=FIELDS:
            raise ValueError('Cabeçalho divergente')
        for n,row in enumerate(reader,1):
            info['rows']+=1
            try:
                rows.append(normalize(row,p['source'],part,n))
            except ValueError as exc:
                info['invalid']+=1
                info['errors'].append([n,str(exc)])
        if info['rows']!=expected['rows']:
            raise ValueError('Contagem divergente')
        groups = defaultdict(set)
        for r in rows:
            groups[r['id']].add(r['fingerprint'])
        info['conflicts']=sum(len(groups[r['id']])>1 for r in rows)
    except (ValueError, csv.Error, KeyError) as exc:
        info['errors'].append([0,type(exc).__name__ if isinstance(exc,UnicodeError) else str(exc)])
    info["links"] = [[r["url"],r["line_hash"]] for r in rows]
    info["keys"] = [[r["id"],r["fingerprint"]] for r in rows]
    state = 'INVALID' if info['errors'] or info['conflicts'] else 'OK'
    return dict(state=state, rows=rows, meta=info)


def reconcile(parts):
    groups = defaultdict(list)
    for item in parts:
        for row in item['rows']:
            groups[row['id']].append(row)
    rows = []
    for k, group in sorted(groups.items()):
        if len({r['fingerprint'] for r in group})>1:
            return 'FALHA', [], 'CONFLITO '+k
        first,*rest = sorted(group,key=lambda r:(r['part'],r['line']))
        rows.append({**first,'duplicates':[[r['part'],r['line']] for r in rest]})
    states = {r['state'] for r in parts}
    if 'INVALID' in states:
        return 'FALHA', [], 'INTEGRIDADE'
    if 'OK' not in states or not rows:
        return 'FALHA', [], 'SEM_DADOS'
    if states != {'OK'}:
        return 'PARCIAL', [], 'INDISPONIVEL'
    return 'OK',rows,None

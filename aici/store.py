"""Persistência 042. O chamador autentica o plano e configura codecs JSON no asyncpg."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from uuid import UUID

Q = "s,k,n,p,v,g,e,x,u"
KEYS = Q.split(",")
STATES = ("PRIORIZAR", "REVISAR", "INCOMPATIVEL")


def _digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


async def migrate(conn):
    raw = (Path(__file__).resolve().parents[1] / "db" / "001.sql").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(42041001)")
        await conn.execute("""CREATE TABLE IF NOT EXISTS aici_migration (
            version integer PRIMARY KEY, digest text NOT NULL,
            installed_at timestamptz NOT NULL DEFAULT clock_timestamp())""")
        old = await conn.fetchval("SELECT digest FROM aici_migration WHERE version=1")
        if old is None:
            await conn.execute(raw.decode())
            await conn.execute("INSERT INTO aici_migration(version,digest) VALUES(1,$1)", digest)
        else:
            _check(old == digest, "A migração 001 instalada tem outro SHA-256")
    return digest


async def _lock(conn, s):
    return await conn.fetchrow("SELECT * FROM serie WHERE s=$1 FOR UPDATE", s)


async def _app(conn, s, step):
    return await conn.fetchrow("""SELECT *, expires_at>clock_timestamp() AS live
        FROM aplicacao WHERE s=$1 AND step=$2 FOR UPDATE""", s, step)


async def _run(conn, run):
    entry = await conn.fetchrow("SELECT * FROM execucao WHERE run=$1", run)
    _check(entry, "Execução inexistente")
    return entry


async def _finish(conn, run, status, reason=None, snapshot=None):
    await conn.execute("""UPDATE execucao r SET status=$2,reason=$3,finished_at=clock_timestamp(),
            snapshot=$4,applied=a.applied,complete=a.complete
        FROM serie a WHERE a.s=r.s AND run=$1 AND finished_at IS NULL""",
        run, status, reason, snapshot)
    return status


async def _guard(conn, head, plan, digest, capture):
    """Sob trava, distingue plano desconhecido, divergência e avanço prematuro."""
    s, step, seq = plan["series"], plan["step"], plan["seq"]
    if (head["source"] != plan["source"] or plan.get("parent", step-1) != step-1
            or step < 1 or seq < 1 or step > head["applied"] + 1):
        return "BLOQUEADA"
    old = await conn.fetchval("SELECT digest FROM plano WHERE s=$1 AND step=$2", s, step)
    if old is not None and old != digest:
        return "CONFLITO"
    if step <= head["complete"]:
        return "REPLAY" if old else "BLOQUEADA"
    if head["applied"] > head["complete"]:
        if step != head["applied"]:
            return "BLOQUEADA"
        app = await _app(conn, s, step)
        return "OCUPADA" if app["live"] else "RESUME"
    prev = await conn.fetchval("SELECT capture_hash FROM plano WHERE s=$1 AND seq=$2 LIMIT 1", s, seq)
    if prev is not None and prev != capture:
        return "CONFLITO"
    if plan["kind"] == "CONFIG":
        if not prev or seq != head["seq"]:
            return "BLOQUEADA"
        return "CONFIG"
    if plan["kind"] != "DADOS" or seq != head["seq"] + 1:
        return "BLOQUEADA"
    return "READ"


async def _register(conn, plan, digest, capture):
    s, step = plan["series"], plan["step"]
    for profile in plan["profiles"]:
        p, v = profile["id"], profile["version"]
        h = _digest(profile)
        await conn.execute("""INSERT INTO perfil(s,p,v,body,digest,fact_hash)
            VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING""",
            s, p, v, profile, h, _digest(profile["facts"]))
        if await conn.fetchval("SELECT digest FROM perfil WHERE s=$1 AND p=$2 AND v=$3", s,p,v) != h:
            return False
    for family in "GEXU":
        version = plan[family]
        body = plan.get("specs", {}).get(family, {"family": family, "version": version})
        h = _digest(body)
        await conn.execute("""INSERT INTO especificacao VALUES($1,$2,$3,$4,$5)
            ON CONFLICT DO NOTHING""", s, family, version, body, h)
        if await conn.fetchval("""SELECT digest FROM especificacao
                WHERE s=$1 AND family=$2 AND version=$3""", s, family, version) != h:
            return False
    await conn.execute("""INSERT INTO plano VALUES($1,$2,$2::bigint-1,$3,$4,$5::text::timestamptz,$6,$7,$8)
        ON CONFLICT DO NOTHING""", s, step, plan["seq"], plan["kind"],
        plan["captured_at"], digest, capture, plan)
    for profile in plan["profiles"]:
        await conn.execute("INSERT INTO plano_perfil VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING",
                           s, step, profile["id"], profile["version"])
    return True


def _capture(plan):
    return _digest({k: plan[k] for k in ("source", "seq", "captured_at", "parts")})


async def _take(conn, run, s, step):
    app = await _app(conn, s, step)
    if app["owner"]:
        await _finish(conn, app["owner"], "INTERROMPIDA", "Posse expirada")
    await conn.execute("""UPDATE aplicacao SET owner=$3, generation=generation+1,
        expires_at=clock_timestamp()+interval '60 seconds' WHERE s=$1 AND step=$2""", s, step, run)
    await conn.execute("UPDATE execucao SET status='RESUME',generation=$2 WHERE run=$1",
                       run, app["generation"]+1)
    return "RESUME"


async def reject(conn, run, reason, context):
    """Rejeição anterior à abertura de um plano. Nunca persiste parâmetros livres."""
    run = UUID(str(run))
    if reason not in ("PLANO_INVALIDO", "SIMULACAO_INVALIDA", "PARAMETROS_INVALIDOS",
                      "ValueError", "INTEGRIDADE"):
        reason = "PLANO_INVALIDO"
    context = context if isinstance(context, dict) else {}
    safe = {k: context[k] for k, valid in (
        ("trigger", ("AUTO", "MANUAL")), ("code", ("042",)), ("cwd", ("/opt/aici",))
    ) if context.get(k) in valid}
    try:
        safe["deployment"] = str(UUID(str(context.get("deployment"))))
    except ValueError:
        pass
    digest = _digest(dict(reason=reason, context=safe))
    async with conn.transaction():
        await conn.execute("""INSERT INTO execucao
            (run,s,step,accepted_step,requested,status,context,reason,finished_at)
            VALUES($1,'INVALID',0,NULL,$2,'BLOQUEADA',$3,$4,clock_timestamp())
            ON CONFLICT(run) DO NOTHING""", run, digest, safe, reason)
        recorded = await _run(conn, run)
        _check(recorded["requested"]==digest and recorded["s"]=="INVALID",
               "UUID já vinculado a outro recibo")
    return "BLOQUEADA"


async def begin(conn, run, plan, context=None):
    run = UUID(str(run))
    s, step = plan["series"], plan["step"]
    digest, capture = _digest(plan), _capture(plan)
    async with conn.transaction():
        await conn.execute("INSERT INTO serie(s,source) VALUES($1,$2) ON CONFLICT DO NOTHING",
                           s, plan["source"])
        head = await _lock(conn, s)
        old = await conn.fetchrow("SELECT * FROM execucao WHERE run=$1", run)
        if old:
            _check(old["requested"] == digest, "UUID reutilizado em outro plano")
            return old["status"]
        action = await _guard(conn, head, plan, digest, capture)
        if action in ("READ","CONFIG"):
            try:
                async with conn.transaction():
                    _check(await _register(conn, plan, digest, capture), "CONFLITO")
            except ValueError:
                action = "CONFLITO"
        accepted = step if action not in ("BLOQUEADA","CONFLITO") else None
        await conn.execute("""INSERT INTO execucao(run,s,step,accepted_step,requested,status,expected,context)
            VALUES($1,$2,$3,$4,$5,$6,$7,$8)""", run, s, step, accepted, digest, action,
            len(plan["parts"]) if action == "READ" else 0, context or {})
        if action == "RESUME":
            return await _take(conn, run, s, step)
        if action in ("READ","CONFIG"):
            return action
        return await _finish(conn, run, action, action, step if action=="REPLAY" else None)


async def bronze(conn, run, part, attempt, payload, state, meta):
    run = UUID(str(run))
    h = hashlib.sha256(payload).hexdigest() if payload is not None else None
    async with conn.transaction():
        await _lock(conn, (await _run(conn, run))["s"])
        r = await _run(conn, run)
        plan = await conn.fetchval("SELECT body FROM plano WHERE s=$1 AND step=$2", r["s"], r["step"])
        expected = plan["parts"].get(part, {}).get("sha256")
        if payload is not None:
            await conn.execute("""INSERT INTO bronze.objeto(sha256,payload) VALUES($1,$2)
                ON CONFLICT DO NOTHING""", h, payload)
            existing = await conn.fetchval("SELECT payload FROM bronze.objeto WHERE sha256=$1", h)
            _check(existing == payload, "Colisão de bytes em Bronze")
        if state == "OK" and (h is None or h != expected):
            state = "INVALID"
        saved = await conn.fetchrow("""SELECT sha256,state,meta FROM bronze.parte
            WHERE run=$1 AND part=$2 AND attempt=$3""", run, part, attempt)
        if saved:
            _check(tuple(saved) == (h, state, meta), "Tentativa divergente")
            return
        _check(r["status"]=="READ" and not r["finished_at"], "Aquisição encerrada")
        await conn.execute("""INSERT INTO bronze.parte
            (run,part,attempt,source,captured_at,expected,sha256,state,meta)
            VALUES($1,$2,$3,$4,$5::text::timestamptz,$6,$7,$8,$9)""",
            run, part, attempt, plan["source"], plan["captured_at"], expected, h, state, meta)


async def fail(conn, run, status, reason):
    run = UUID(str(run))
    async with conn.transaction():
        await _lock(conn, (await _run(conn, run))["s"])
        r = await _run(conn, run)
        if r["finished_at"]:
            return r["status"]
        if r["generation"] is not None:
            app = await _app(conn, r["s"], r["step"])
            if str(app["owner"]) != str(run) or r["generation"] != app["generation"] or not app["live"]:
                return await _finish(conn, run, "INTERROMPIDA", "Posse perdida")
            await conn.execute("""UPDATE aplicacao SET owner=NULL,expires_at=NULL
                WHERE s=$1 AND step=$2""", r["s"], r["step"])
        return await _finish(conn, run, status, reason)


async def _owner(conn, run):
    head = await _lock(conn, (await _run(conn, run))["s"])
    r = await _run(conn, run)
    app = await _app(conn, r["s"], r["step"])
    _check(app and not r["finished_at"] and app["live"] and app["owner"] == r["run"]
           and app["generation"] == r["generation"] and head["applied"] == r["step"],
           "Posse perdida ou geração inválida")
    return app


async def _extend(conn, app):
    ok = await conn.fetchval("""UPDATE aplicacao SET expires_at=clock_timestamp()+interval '60 seconds'
        WHERE s=$1 AND step=$2 AND expires_at>clock_timestamp() RETURNING true""", app["s"], app["step"])
    _check(ok, "Posse expirada")


async def renew(conn, run):
    run = UUID(str(run))
    async with conn.transaction():
        await _extend(conn, await _owner(conn, run))


async def _acquired(conn, run, plan, rows):
    parts = {r["part"]: r for r in await conn.fetch(
        "SELECT * FROM bronze.efetiva WHERE run=$1", run)}
    if plan["kind"] == "CONFIG":
        _check(not rows and not parts, "CONFIG não recebe entradas")
        return {}
    _check(parts and set(parts)==set(plan["parts"]), "Barreira de aquisição incompleta")
    _check(len({r["id"] for r in rows}) == len(rows), "Grupo não consolidado")
    read = 0
    for name, part in parts.items():
        expected, meta = plan["parts"][name], part["meta"]
        _check(part["state"]=="OK" and part["sha256"]==expected["sha256"]
               and meta["rows"]==expected["rows"] and not meta.get("invalid")
               and not meta.get("conflicts"), "Integridade da partição")
        _check(all(isinstance(meta.get(key), list) and len(meta[key])==meta["rows"]
                   for key in ("keys","links")), "Referências de Bronze incompletas")
        read += meta["rows"]
    positions = set()
    for row in rows:
        first = row["part"], row["line"]
        for part, line in [first, *row.get("duplicates", [])]:
            pos = part, line
            _check(part in parts and first <= pos and pos not in positions
                   and 1 <= line <= parts[part]["meta"]["rows"], "Posição inválida ou duplicada")
            meta = parts[part]["meta"]
            _check(meta["keys"][line-1]==[row["id"], row["fingerprint"]],
                   "Linha divergente de Bronze")
            if pos==first:
                _check(row.get("url") and row.get("line_hash")
                       and meta["links"][line-1]==[row["url"],row["line_hash"]],
                       "Link ou hash da linha divergente de Bronze")
            positions.add(pos)
    _check(len(positions)==read, "Linhas não conciliadas")
    return parts


async def _observe(conn, run, plan, parts, rows):
    s, step, seq = plan["series"], plan["step"], plan["seq"]
    effects = dict.fromkeys(("INCLUSAO","MUDANCA","RETORNO","IGUAL"), 0)
    for row in sorted(rows, key=lambda r: r["id"]):
        k, fp, part = row["id"], row["fingerprint"], row["part"]
        prev = await conn.fetchrow("""SELECT n,fingerprint FROM oportunidade
            JOIN revisao USING(s,k,n) WHERE s=$1 AND k=$2""", s, k)
        n = prev["n"] if prev else 0
        change = "IGUAL"
        material = {key: row[key] for key in ("jobTitle","pubDate","jobGeo","jobLevel","evidence")}
        material["normalizer"] = "N1"
        _check(fp==_digest(material), "Fingerprint N1 divergente")
        if not prev or prev["fingerprint"]!=fp:
            seen = await conn.fetchval("""SELECT 1 FROM revisao WHERE s=$1 AND k=$2 AND fingerprint=$3
                LIMIT 1""", s, k, fp)
            change = "RETORNO" if seen else ("MUDANCA" if n else "INCLUSAO")
            await conn.execute("""INSERT INTO revisao(s,k,n,first_seq,step,previous,fingerprint,material,change)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9)""", s,k,n+1,seq,step,n or None,fp,material,change)
            n += 1
        effects[change] += 1
        await conn.execute("""INSERT INTO observacao
            (s,k,seq,n,step,run,part,attempt,line,url,line_hash,data,change)
            VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)""",
            s,k,seq,n,step,run,part,parts[part]["attempt"],row["line"],row["url"],
            row["line_hash"],row,change)
        await conn.execute("""INSERT INTO oportunidade VALUES($1,$2,$3,$4)
            ON CONFLICT(s,k) DO UPDATE SET n=excluded.n,last_seen_seq=excluded.last_seen_seq""",
            s,k,n,seq)
    return effects


async def c1(conn, run, plan, rows):
    run = UUID(str(run))
    s, step = plan["series"], plan["step"]
    digest = _digest(plan)
    async with conn.transaction():
        head = await _lock(conn, s)
        r = await _run(conn, run)
        _check(r["requested"]==digest, "Plano diverge da abertura")
        if r["finished_at"] or r["generation"] is not None:
            return r["status"]
        action = await _guard(conn, head, plan, digest, _capture(plan))
        if action=="RESUME":
            return await _take(conn, run, s, step)
        if action not in ("READ","CONFIG"):
            return await _finish(conn, run, action, action, step if action=="REPLAY" else None)
        _check(r["status"]==action, "Passo não autorizado")
        parts = await _acquired(conn, run, plan, rows)
        await conn.execute("""INSERT INTO aplicacao(s,step,kind,seq,creator,owner,generation,expires_at,effects)
            VALUES($1,$2,$3,$4,$5,$5,1,clock_timestamp()+interval '60 seconds','{}')""",
            s, step, plan["kind"], plan["seq"], run)
        effects = await _observe(conn, run, plan, parts, rows or [])
        await conn.execute("UPDATE aplicacao SET effects=$3 WHERE s=$1 AND step=$2",s,step,effects)
        await conn.execute(f"""INSERT INTO alvo(s,step,k,n,p,v,g,e,x,u,state,eval_n)
            SELECT d.s,d.step,d.k,d.n,d.p,d.v,d.g,d.e,d.x,d.u,
                CASE WHEN a.n IS NULL THEN 'PENDENTE' ELSE 'REUSADO' END,a.n
            FROM desejado d LEFT JOIN gold.avaliacao a USING({Q})
            WHERE d.s=$1 AND d.step=$2""",s,step)
        await conn.execute("UPDATE serie SET applied=$2,seq=$3 WHERE s=$1",s,step,plan["seq"])
        await conn.execute("UPDATE execucao SET generation=1,status='APPLIED' WHERE run=$1",run)
        return "APPLIED"


def _q(row):
    return {key:row[key] for key in KEYS}


async def pendings(conn, run):
    run = UUID(str(run))
    rows = await conn.fetch("""SELECT t.*,o.data,f.body FROM execucao r
        JOIN aplicacao a ON a.s=r.s AND a.step=r.step AND a.owner=r.run AND a.generation=r.generation
        JOIN alvo t ON t.s=a.s AND t.step=a.step
        JOIN ultima_observacao o ON (o.s,o.step,o.k,o.n)=(t.s,t.step,t.k,t.n)
        JOIN perfil f ON (f.s,f.p,f.v)=(t.s,t.p,t.v)
        WHERE r.run=$1 AND t.state='PENDENTE' AND a.expires_at>clock_timestamp()
        ORDER BY t.k COLLATE "C",t.n,t.p COLLATE "C",t.v""",run)
    return [{"q":_q(t),"row":t["data"],"profile":t["body"]} for t in rows]


async def c2(conn, run, q, result):
    run = UUID(str(run))
    digest = _digest(result)
    async with conn.transaction():
        app = await _owner(conn, run)
        _check(q["s"]==app["s"] and set(q)==set(KEYS), "Q inválida")
        args = [q[k] for k in KEYS]
        where = f"({Q})=($1,$2,$3,$4,$5,$6,$7,$8,$9)"
        state = await conn.fetchval(f"SELECT state FROM alvo WHERE {where} AND step=$10 FOR UPDATE",
                                    *args, app["step"])
        _check(state, "Q fora do corte")
        if state=="PENDENTE":
            await conn.execute(f"""INSERT INTO gold.avaliacao({Q},result,digest,producer,step)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13) ON CONFLICT DO NOTHING""",
                *args,result,digest,run,app["step"])
        saved = await conn.fetchrow(f"SELECT result,digest FROM gold.avaliacao WHERE {where}", *args)
        _check(saved and saved["digest"]==digest and saved["result"]==result,
               "Determinismo violado para a mesma Q")
        if state=="PENDENTE":
            await conn.execute(f"UPDATE alvo SET state='FEITO',eval_n=n WHERE {where} AND step=$10",
                               *args,app["step"])
            await _extend(conn, app)


async def stats(conn, series):
    row = await conn.fetchrow("""SELECT applied,complete,
        (SELECT count(*) FROM oportunidade WHERE s=$1) opportunities,
        (SELECT count(*) FROM revisao WHERE s=$1) revisions,
        (SELECT count(*) FROM observacao WHERE s=$1) observations,
        (SELECT count(*) FROM gold.avaliacao WHERE s=$1) evaluations,
        (SELECT count(*) FROM alvo WHERE s=$1 AND state='PENDENTE') pending
        FROM serie WHERE s=$1""",series)
    return dict(row) if row else dict.fromkeys(
        ("applied","complete","opportunities","revisions","observations","evaluations","pending"),0)


def _p1(receipt):
    """Contagem terminal de linhas sem reabrir as partições de uma run."""
    parts = [item for item in receipt["attempts"] if item["effective"]]
    states = Counter(item["state"] for item in parts)
    invalid = sum(item["meta"].get("invalid", 0) for item in parts)
    keys = {}
    for item in parts:
        for k, fp in item["meta"].get("keys", []):
            keys.setdefault(k, Counter())[fp] += 1
    good = [sum(group.values()) for group in keys.values() if len(group)==1]
    conflicts = sum(sum(group.values()) for group in keys.values() if len(group)>1)
    classified = invalid + conflicts + sum(good)
    return dict(expected=receipt["expected"], valid=states["OK"], invalid=states["INVALID"],
                unavailable=states["UNAVAILABLE"], missing=receipt["expected"]-len(parts),
                lines=receipt["lines"], invalid_lines=invalid, conflicting_lines=conflicts,
                duplicates=sum(good)-len(good), keys=len(good),
                unclassified=receipt["lines"]-classified)


async def receipt(conn, run):
    run = UUID(str(run))
    row = await conn.fetchrow("""WITH effective AS (SELECT * FROM bronze.efetiva WHERE run=$1)
        SELECT to_jsonb(r) AS base,
            (SELECT count(*) FROM gold.avaliacao WHERE producer=r.run) AS new,
            (SELECT count(*) FROM observacao WHERE run=r.run) AS observations,
            (SELECT count(*) FROM effective) AS parts,
            (SELECT coalesce(sum((meta->>'rows')::bigint),0)::bigint FROM effective) AS lines,
            (SELECT coalesce(jsonb_agg(to_jsonb(b) || jsonb_build_object(
                'bytes',coalesce(o.size_bytes,0),'effective',f.run IS NOT NULL)
                ORDER BY b.part,b.attempt),'[]') FROM bronze.parte b
                LEFT JOIN bronze.objeto o USING(sha256)
                LEFT JOIN effective f USING(run,part,attempt) WHERE b.run=r.run) AS attempts,
            extract(epoch FROM (r.finished_at-r.started_at))::float8 AS duration_s,
            extract(epoch FROM (r.started_at-d.captured_at))::float8 AS delay_s
        FROM execucao r LEFT JOIN plano d ON d.s=r.s AND d.step=r.accepted_step
        WHERE r.run=$1""",run)
    _check(row, "Recibo inexistente")
    info = dict(row)
    result = {**info.pop("base"), **info}
    result["p1"] = _p1(result)
    return result


def _verify(t, plan):
    from .evaluate import evaluate, verify_evidence

    profile, result = t["profile"], t["result"]
    _check(result and t["state"]!="PENDENTE" and _digest(result)==t["digest"],
           "Avaliação ausente ou divergente")
    _check((result["profile_id"],result["profile_version"])==(t["p"],t["v"])
           and profile["id"]==t["p"] and profile["version"]==t["v"]
           and result["fact_hash"]==_digest(profile["facts"])==t["fact_hash"]
           and result["decision"] in STATES and result["criteria"]
           and result["versions"]=={f:plan[f] for f in "GEXU"}, "Identidade de avaliação inválida")
    if t["state"]=="REUSADO":
        # O relatório do passo produtor é imutável. A junção exige o finalizador
        # daquele corte e o escopo exato, inclusive se o perfil foi reativado.
        frozen = t["approved"]
        _check(frozen and frozen["series"]==t["s"] and frozen["scope"]==f'{t["p"]}:{t["v"]}'
               and frozen["step"]==t["origin_step"] < t["step"]
               and _digest(frozen)==t["approved_hash"], "Corte produtor não confirmado")
        matches = [item for item in frozen["items"] if item["q"]==_q(t)]
        _check(len(matches)==1 and matches[0]["state"]=="FEITO"
               and matches[0]["producer"]==str(t["producer"]) and matches[0]["hash"]==t["digest"]
               and all(matches[0].get(k)==value for k,value in result.items()),
               "Q reutilizada diverge do relatório produtor")
        return
    _check(t["state"]=="FEITO", "Estado de alvo desconhecido")
    for criterion in result["criteria"]:
        _check(criterion["rule"]==t["g"] and criterion["version"]==t["x"], "Versão divergente")
        for fact in criterion["facts"]:
            text = profile["facts"].get(fact["id"])
            _check(text is not None and fact==dict(
                id=fact["id"], text=text, hash=hashlib.sha256(text.encode()).hexdigest(),
                origin="SYNTHETIC", profile_id=t["p"], profile_version=t["v"]),
                "Fato fora do perfil ou conteúdo divergente")
        for evidence in criterion["evidence"]:
            _check(verify_evidence(t["data"], evidence, plan), "Referência à fonte inválida")
    # Prova integral do vínculo critério/trecho/fato, incluindo campos livres.
    canonical = evaluate(t["data"], profile, plan)
    _check(canonical==result and _digest(canonical)==t["digest"],
           "Saída divergente da avaliação canônica")


def _key(t):
    return tuple(t[k] for k in KEYS)


async def _snapshot(conn, s, step):
    return await conn.fetch(f"""SELECT t.*,a.digest,a.result,a.producer,
            a.step AS origin_step,z.body AS approved,z.digest AS approved_hash,
            f.body AS profile,f.fact_hash,o.data,o.seq,o.url,o.part,o.attempt,o.run,
            o.sha256,o.line,o.line_hash,o.captured_at,o.cut_seq
        FROM alvo t JOIN perfil f USING(s,p,v)
        JOIN ultima_observacao o USING(s,step,k,n)
        LEFT JOIN gold.avaliacao a USING({Q})
        LEFT JOIN aplicacao prior_cut ON prior_cut.s=a.s AND prior_cut.step=a.step
            AND t.state='REUSADO' AND prior_cut.step<t.step AND prior_cut.finalizer IS NOT NULL
        LEFT JOIN gold.relatorio z ON z.s=prior_cut.s AND z.step=prior_cut.step
            AND z.finalizer=prior_cut.finalizer AND z.scope=(t.p || ':' || t.v::text)
        WHERE t.s=$1 AND t.step=$2 ORDER BY t.k COLLATE "C",t.n,t.p COLLATE "C",t.v""",
        s,step)


def _observation(t):
    return dict(seq=t["seq"], observed=t["seq"]==t["cut_seq"], url=t["url"],
                part=t["part"], attempt=t["attempt"], run=str(t["run"]), sha256=t["sha256"],
                line=t["line"], line_hash=t["line_hash"],
                captured_at=t["captured_at"].isoformat().replace("+00:00","Z"))


def _reports(rows, plan, app, run):
    common = dict(series=app["s"], step=app["step"], seq=app["seq"], source=plan["source"],
                  captured_at=plan["captured_at"], presentation="R1",
                  mode="SIM" if plan["source"]=="SIM" else "HIST")
    reports = {}
    for profile in plan["profiles"]:
        scope = f'{profile["id"]}:{profile["version"]}'
        reports[scope] = dict(**common, scope=scope, items=[], counts=dict.fromkeys(STATES,0))
    catalog = {}
    for t in rows:
        _verify(t, plan)
        obs = _observation(t)
        catalog[t["k"]] = obs
        report = reports[f'{t["p"]}:{t["v"]}']
        report["items"].append(dict(**t["result"], q=_q(t), revision=t["n"],
            title=t["data"]["jobTitle"], observation=obs, producer=str(t["producer"]),
            state=t["state"], hash=t["digest"]))
        report["counts"][t["result"]["decision"]] += 1
    totals = dict.fromkeys(STATES,0)
    profiles = {}
    for scope, body in reports.items():
        expected = {_key(t) for t in rows if f'{t["p"]}:{t["v"]}'==scope}
        actual = {_key(item["q"]) for item in body["items"]}
        _check(actual==expected and len(expected)==len(catalog)==sum(body["counts"].values()),
               "Relatório de perfil não conciliado")
        profiles[scope] = body["counts"]
        for decision, count in body["counts"].items():
            totals[decision] += count
    states = Counter(t["state"] for t in rows)
    seen = sum(obs["observed"] for obs in catalog.values())
    _check(len(rows)==sum(totals.values())==states["FEITO"]+states["REUSADO"], "Totais divergentes")
    reports["OP"] = dict(**common, scope="OP", kind=app["kind"], creator=str(app["creator"]),
        finalizer=str(run), versions={f:plan[f] for f in "GEXU"}, effects=app["effects"],
        new=states["FEITO"], reused=states["REUSADO"], profiles=profiles, counts=totals,
        catalog=len(catalog), seen=seen, stale=len(catalog)-seen,
        parts=plan["parts"], plan_hash=_digest(plan), capture_hash=_capture(plan),
        coverage=catalog)
    return reports


async def _reconcile(conn, app, rows, reports):
    s, step = app["s"], app["step"]
    expected = await conn.fetch("SELECT * FROM desejado WHERE s=$1 AND step=$2",s,step)
    targets = await conn.fetch(f"""SELECT t.*,a.digest FROM alvo t
        LEFT JOIN gold.avaliacao a USING({Q}) WHERE t.s=$1 AND t.step=$2""",s,step)
    _check({_key(t) for t in targets}=={_key(t) for t in expected}
           and all(t["state"]!="PENDENTE" and t["digest"] for t in targets)
           and {(_key(t),t["state"],t["digest"]) for t in targets}
               =={(_key(t),t["state"],t["digest"]) for t in rows},
           "D, alvos e avaliações divergentes")
    effects = app["effects"]
    counts = await conn.fetchrow("""SELECT
        (SELECT count(*) FROM observacao WHERE s=$1 AND step=$2) AS observations,
        (SELECT count(*) FROM revisao WHERE s=$1 AND step=$2) AS revisions,
        (SELECT count(*) FROM oportunidade WHERE s=$1) AS catalog,
        (SELECT count(*) FROM ultima_observacao WHERE s=$1 AND step=$2::bigint-1) AS previous,
        (SELECT count(*) FROM gold.avaliacao WHERE s=$1 AND step=$2) AS created""",s,step)
    _check(counts["observations"]==sum(effects.values())
           and counts["revisions"]==counts["observations"]-effects["IGUAL"]
           and counts["catalog"]==counts["previous"]+effects["INCLUSAO"]==reports["OP"]["catalog"]
           and counts["created"]==reports["OP"]["new"], "Efeitos do passo não conciliados")


async def c3(conn, run):
    run = UUID(str(run))
    # A preparação pode consultar a curadoria. Nenhuma trava é mantida nessa fase.
    r = await _run(conn, run)
    if r["status"]=="COMPLETA":
        return "COMPLETA"
    s, step = r["s"], r["step"]
    app = await conn.fetchrow("SELECT * FROM aplicacao WHERE s=$1 AND step=$2",s,step)
    _check(app and app["owner"]==r["run"], "Sem posse da aplicação")
    plan = await conn.fetchval("SELECT body FROM plano WHERE s=$1 AND step=$2",s,step)
    rows = await _snapshot(conn,s,step)
    reports = _reports(rows,plan,app,run)
    async with conn.transaction():
        app = await _owner(conn, run)
        await _reconcile(conn,app,rows,reports)
        for scope, body in reports.items():
            await conn.execute("""INSERT INTO gold.relatorio(s,step,scope,body,digest,finalizer)
                VALUES($1,$2,$3,$4,$5,$6)""",s,step,scope,body,_digest(body),run)
        confirmed = await conn.fetchval("""UPDATE aplicacao SET owner=NULL,expires_at=NULL,finalizer=$3
            WHERE s=$1 AND step=$2 AND expires_at>clock_timestamp() RETURNING true""",s,step,run)
        _check(confirmed,"Posse expirada em C3")
        await conn.execute("UPDATE serie SET complete=$2 WHERE s=$1",s,step)
        return await _finish(conn,run,"COMPLETA",snapshot=step)


async def report(conn, series, step=None, scope=None, allowed=None):
    _check(scope and scope==allowed, "Escopo não autorizado")
    row = await conn.fetchrow("""SELECT r.body,r.digest
        FROM serie a JOIN gold.relatorio r ON r.s=a.s AND r.step=coalesce($2,a.complete)
        WHERE a.s=$1 AND r.step<=a.complete AND r.scope=$3""",series,step,scope)
    _check(row, "Sem corte completo para o escopo")
    _check(row["digest"]==_digest(row["body"]) and row["body"]["scope"]==scope,
           "Integridade do relatório")
    return {**row["body"],"hash":row["digest"]}

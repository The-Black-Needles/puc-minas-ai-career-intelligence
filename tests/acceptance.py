"""Provas via deployment + dois clientes independentes no banco. Entrar pelo validar.py."""
import asyncio
import sys
from uuid import uuid4, UUID
from datetime import datetime
from prefect.client.orchestration import get_client

from aici import demo, store, source
from aici.connection import database
from aici.evaluate import evaluate

emit = demo.emit


async def expect_error(coro):
    try:
        await coro
    except ValueError as e:
        emit({'rejected':str(e)})
        return
    raise AssertionError('esperava recusa')


async def snapshot(db):
    op=await store.report(db,'HIST',None,'OP','OP')
    bodies=[await store.report(db,'HIST',None,s,s) for s in ['T:2','F:2']]
    assert all(len(b['items'])==11 for b in bodies)
    raw=await db.fetchval('SELECT payload FROM bronze.objeto WHERE sha256=$1',source.plan('HIST',1)['parts']['J1-AC.csv']['sha256'])
    assert raw==(source.DATA/'J1-AC.csv').read_bytes()
    return dict(hash=op['hash'],profiles=[b['hash'] for b in bodies],
                stats=await store.stats(db,'HIST'),bronze=source.sha(raw))


async def open_parts(db,p,uid):
    assert await store.begin(db,uid,p)=='READ'
    parts=[]
    for name in p['parts']:
        buf=source.acquire(p,name)
        r=source.parse(p,name,buf)
        await store.bronze(db,uid,name,1,buf,r['state'],r['meta'])
        parts.append(r)
    return source.reconcile(parts)[1]


async def race(db,p):
    s=p['series']
    x,y,z,late=[str(uuid4()) for _ in range(4)]
    async with database() as other:
        a,b=await asyncio.gather(open_parts(db,p,x),open_parts(other,p,y))
        actions=await asyncio.gather(store.c1(db,x,p,a),store.c1(other,y,p,b))
        assert sorted(actions)==['APPLIED','OCUPADA']
        winner,loser=(x,y) if actions[0]=='APPLIED' else (y,x)
        lost=await store.receipt(db,loser)
        assert (lost['parts'],lost['observations'],lost['new'])==(2,0,0)
        assert await store.begin(other,late,p)=='OCUPADA'
        assert (await store.receipt(other,late))['parts']==0
        assert await store.begin(db,str(uuid4()),source.plan(s,3))=='BLOQUEADA'
        await db.execute("UPDATE aplicacao SET expires_at=clock_timestamp()-interval '1 second' WHERE s=$1 AND step=2",s)
        assert await store.begin(other,z,p)=='RESUME'
        todo=await store.pendings(other,z)
        assert len(todo)==4
        first=todo[0]
        args=(first['q'],evaluate(first['row'],first['profile'],p))
        await expect_error(store.c2(db,winner,*args))
        tx=other.transaction()
        await tx.start()
        try:
            await store.c2(other,z,*args)
            assert len(await store.pendings(other,z))==3
        finally:
            await tx.rollback()
        assert len(await store.pendings(other,z))==4
        for obj in todo:
            await store.c2(other,z,obj['q'],evaluate(obj['row'],obj['profile'],p))
        await store.c2(other,z,*args)
        assert await store.c3(other,z)=='COMPLETA'
        assert await store.c3(other,z)=='COMPLETA'
        st=await store.stats(other,s)
        assert st['evaluations']==6 and not st['pending']
        emit({'T12':'race','winner':winner,'loser':loser,'resumed':z,'stats':st,
              'loser_parts':lost['parts'],'generation':(await store.receipt(other,z))['generation']})


async def swap(db,p):
    uid=str(uuid4())
    tx=db.transaction()
    await tx.start()
    try:
        rows=await open_parts(db,p,uid)
        assert await store.c1(db,uid,p,rows)=='APPLIED'
        todo=await store.pendings(db,uid)
        outputs=[evaluate(t['row'],t['profile'],p) for t in todo]
        dst=next(c for c in outputs[0]['criteria'] if c['facts'])
        other=next(c for c in outputs[1]['criteria'] if c['facts'])
        dst['facts'][0]=other['facts'][0]
        for t,o in zip(todo,outputs):
            await store.c2(db,uid,t['q'],o)
        await expect_error(store.c3(db,uid))
        assert (await store.stats(db,p['series']))['complete']==0
    finally:
        await tx.rollback()


async def main(mode):
    if not __debug__:
        raise RuntimeError('Não usar modo otimizado na validação')
    async with get_client() as c, database() as db:
        d=await c.read_deployment_by_name(demo.DEPLOYMENT)
        if mode=='snapshot':
            emit(await snapshot(db))
            return
        async def call(s,j,new,fault='none',status='COMPLETA',numbers=None):
            r=await demo.invoke(c,d,s,j,fault)
            assert not r.auto_scheduled and r.deployment_id==d.id
            rec=await store.receipt(db,str(r.id))
            st=await store.stats(db,s)
            emit({'series':s,'step':j,'receipt':rec,'stats':st})
            assert rec['status']==status and rec['new']==new and rec['context']['cwd']=='/opt/aici'
            assert (r.state.is_completed() if status in ('COMPLETA','REPLAY') else r.state.is_failed())
            if numbers:
                assert tuple(st[k] for k in ('opportunities','revisions','evaluations','pending'))==numbers
            return rec
        if mode=='initial':
            assert d.paused and len(d.schedules)==1
            a=await call('HIST',1,22,numbers=(11,11,22,0))
            assert a['observations']==11 and a['p1']['keys']==11
            before=await snapshot(db)
            b=await call('HIST',1,0,status='REPLAY',numbers=(11,11,22,0))
            assert not b['observations'] and a['run']!=b['run'] and await snapshot(db)==before
            op=await store.report(db,'HIST',1,'OP','OP')
            assert op['creator']==a['run']==op['finalizer']
            for scope in ['T:2','F:2']:
                body=await store.report(db,'HIST',1,scope,scope)
                item=body['items'][0]
                assert item['observation']['run']==item['producer']==a['run']
                emit({'trace':item,'report':body['hash']})
            emit({'passed':['T01','T02','T09-db'],'baseline':before})
            return
        suffix=uuid4().hex[:8]
        def variant(x):
            return x+'-'+suffix
        async def prep(x):
            s=variant(x)
            await call(s,1,2,numbers=(1,1,2,0))
            return s
        async def op(s):
            return await store.report(db,s,None,'OP','OP')
        sim=await prep('SIM')
        await call(sim,2,4,numbers=(2,3,6,0))
        await call(sim,3,2,numbers=(2,4,8,0))
        back=await op(sim)
        assert back['effects']['RETORNO']==1
        await call(sim,1,0,status='REPLAY',numbers=(2,4,8,0))
        assert await op(sim)==back
        eq=await prep('EQ')
        await call(eq,2,0,numbers=(1,1,2,0))
        assert (await op(eq))['effects']['IGUAL']==1
        emit({'passed':['T03']})
        cfg=await prep('CFG')
        await call(cfg,2,4,numbers=(2,3,6,0))
        for j,new,total in [(3,2,8),(4,4,12)]:
            result=await call(cfg,j,new,numbers=(2,3,total,0))
            assert not result['parts'] and not result['observations']
            f=await store.report(db,cfg,j,'F:2','F:2')
            assert all(x['state']==('REUSADO' if j==3 else 'FEITO') for x in f['items'])
            await call(cfg,j,0,status='REPLAY')
        altered=source.plan(cfg,4)
        altered['profiles'][0]['facts']['T1']='troca inválida'
        assert await store.begin(db,str(uuid4()),altered)=='CONFLITO'
        emit({'passed':['T13']})
        retry=await prep('RETRY')
        rr=await call(retry,2,4,'transient',numbers=(2,3,6,0))
        assert sorted(x['attempt'] for x in rr['attempts'])==[1,1,2]
        emit({'passed':['T04']})
        s=await prep('FAIL')
        base=await op(s)
        for f,status,count in [('partial','PARCIAL',4),('all','FALHA',6),('hash','FALHA',2)]:
            rr=await call(s,2,0,f,status,(1,1,2,0))
            assert len(rr['attempts'])==count and await op(s)==base
        await call(s,2,4)
        emit({'passed':['T05']})
        s=await prep('SLOW')
        rr=await call(s,2,4,'slow')
        ev=await db.fetchrow("""SELECT max(received_at) AS last_read,
            bool_and(meta->>'task_run_id' IS NOT NULL) AS tasks FROM bronze.parte WHERE run=$1""",UUID(rr['run']))
        assert ev['tasks'] and len(rr['attempts'])==2
        assert max(t['meta']['elapsed_ms'] for t in rr['attempts'])>=2950
        assert (await op(s))['creator']==rr['run']
        emit({'passed':['T07'],'barrier':dict(ev),'run':rr['run']})
        for v,f,m in [('CUT','after_c1',0),('C2','after_c2',1),('C3','before_c3',4)]:
            s=await prep(v)
            await call(s,2,m,f,'FALHA',(2,3,2+m,4-m))
            assert (await op(s))['step']==1
            rr=await call(s,2,4-m,'all',numbers=(2,3,6,0))
            assert not rr['attempts'] and not rr['lines']
        await race(db,source.plan(await prep('RACE'),2))
        emit({'passed':['T12']})
        for v in ('CLASH','BAD'):
            rr=await call(await prep(v),2,0,status='FALHA',numbers=(1,1,2,0))
            assert rr['reason'] and len(rr['attempts'])==2
        du=await call(await prep('DUP'),2,4,numbers=(2,3,6,0))
        assert du['p1']['duplicates']==1
        s=await prep('ABS')
        await call(s,2,4)
        await call(s,3,2,numbers=(2,4,8,0))
        assert (await op(s))['stale']==1
        for req,allowed in [('T:2','F:2'),('F:2','T:2'),('F:3','F:3'),('T:2',None)]:
            await expect_error(store.report(db,sim,None,req,allowed))
        await swap(db,source.plan(variant('SWAP'),1))
        assert await store.begin(db,str(uuid4()),source.plan(variant('ORDER'),2))=='BLOQUEADA'
        sup=variant('SUP')
        await call(sup,1,22)
        await call(sup,2,22,numbers=(11,11,44,0))
        emit({'passed':['T14'],'suite':'complete'})

asyncio.run(main(sys.argv[1]))

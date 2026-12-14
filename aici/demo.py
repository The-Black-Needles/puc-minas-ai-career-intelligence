"""Cliente do deployment e consulta de relatórios. Nunca chama o flow diretamente."""
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from prefect.client.orchestration import get_client
from prefect.client.schemas.filters import DeploymentFilter, DeploymentFilterId
from aici import store
from aici.connection import database
from aici.register import DEPLOYMENT
from aici.source import plan


def emit(value):
    print(json.dumps(value, ensure_ascii=False, default=str, sort_keys=True),flush=True)


def summary(r):
    return dict(id=str(r.id),deployment=str(r.deployment_id),state=r.state.name,
                auto=r.auto_scheduled,expected=r.expected_start_time,start=r.start_time,end=r.end_time)


async def wait(c,run,seconds=240):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        r=await c.read_flow_run(run)
        if r.state.is_final():
            emit(summary(r))
            return r
        await asyncio.sleep(2)
    raise TimeoutError(str(run))


async def recent(c,did):
    return await c.read_flow_runs(deployment_filter=DeploymentFilter(
        id=DeploymentFilterId(any_=[did])),limit=100)


async def invoke(c,d,series,step,fault='none'):
    plan(series,step)
    r=await c.create_flow_run_from_deployment(d.id, parameters=dict(
        series=series,step=step,fault=fault),idempotency_key=str(uuid4()))
    emit(summary(r))
    return await wait(c,r.id)


async def query(series,scope,step=None):
    allowed=os.environ.get('AICI_SCOPE')
    async with database() as db:
        return await store.report(db,series,step,scope,allowed)


def _utc():
    return datetime.now(timezone.utc)


async def pause(c,d):
    try:
        await c.set_deployment_paused_state(d.id, True)
        current=await c.read_deployment(d.id)
        pending=[r for r in await recent(c,d.id)
                 if r.deployment_id==d.id and r.auto_scheduled and not r.state.is_final()]
        future=[str(r.id) for r in pending if r.state.is_scheduled()]
        active=[str(r.id) for r in pending if not r.state.is_scheduled()]
    except Exception as exc:
        emit(dict(deployment=str(d.id),paused=None,future=None,active=None,error=type(exc).__name__))
        raise
    emit(dict(paused=current.paused, future=future, active=active, deployment=str(d.id)))
    if not current.paused or future or active:
        raise RuntimeError('Conferir fila automática')


async def natural(c,d):
    if not d.paused or len(d.schedules)!=1 or not d.schedules[0].active:
        raise ValueError('Agenda fora do estado inicial')
    sched=d.schedules[0]
    prior=await recent(c,d.id)
    if any(r.auto_scheduled and not r.state.is_final() for r in prior):
        raise ValueError('Execução automática anterior ainda aberta')
    before={r.id for r in prior}
    opened=_utc()
    # Uma janela de cinco minutos mais folga para o ciclo do agendador.
    horizon=opened+timedelta(seconds=395)
    deadline=time.monotonic()+395
    emit(dict(slug=sched.slug, schedule=sched.schedule.model_dump(mode='json'),
              schedule_id=str(sched.id),deployment=str(d.id),opened=opened,horizon=horizon))
    try:
        await c.set_deployment_paused_state(d.id,False)
        while time.monotonic()<deadline:
            candidates=(r for r in await recent(c,d.id)
                        if r.id not in before and r.auto_scheduled and r.deployment_id==d.id
                        and r.expected_start_time is not None
                        and opened <= r.expected_start_time <= horizon)
            target=min(candidates,key=lambda r:(r.expected_start_time,str(r.id)),default=None)
            # Não fixar uma ocorrência distante se uma mais próxima ainda puder aparecer.
            if target is not None and target.expected_start_time <= _utc():
                emit(summary(target))
                # 180 s para o fluxo e 90 s para a fila, antes do próximo cron.
                remaining=(target.expected_start_time-_utc()).total_seconds()+270
                final=await wait(c,target.id,max(2,remaining))
                if (final.id!=target.id or final.deployment_id!=d.id or not final.auto_scheduled
                        or final.expected_start_time!=target.expected_start_time
                        or not final.state.is_completed()):
                    raise RuntimeError('Execução automática sem conclusão verificável')
                return final
            await asyncio.sleep(2)
        raise TimeoutError('Origem automática não observada na janela')
    except Exception as exc:
        emit(dict(event='monitor_error',deployment=str(d.id),error=type(exc).__name__))
        raise
    finally:
        await pause(c,d)


async def main(args):
    cmd,*a=args
    if cmd=='relatorio':
        emit(await query(a[0],a[1],int(a[2]) if len(a)>2 else None))
        return
    async with get_client() as c:
        d=await c.read_deployment_by_name(DEPLOYMENT)
        if cmd=='executar':
            r=await invoke(c,d,a[0],int(a[1]),*a[2:])
            async with database() as db:
                emit(await store.receipt(db,str(r.id)))
                emit(await store.stats(db,a[0]))
            if not r.state.is_completed():
                raise SystemExit(1)
        elif cmd=='agenda':
            final=await natural(c,d)
            emit(dict(event="monitor_complete",monitor="043",**summary(final)))
        elif cmd=='pausar':
            await pause(c,d)
        elif cmd=='estado':
            emit(dict(id=str(d.id),paused=d.paused,schedules=len(d.schedules),
                      pool=d.work_pool_name,queue=d.work_queue_name,cwd=d.job_variables.get('working_dir')))
        else:
            raise ValueError('executar, relatorio, estado, agenda ou pausar')


if __name__=='__main__':
    asyncio.run(main(sys.argv[1:]))

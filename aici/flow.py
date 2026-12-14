"""Orquestração: efeitos persistentes sem cache, sempre vinculados ao flow run."""
import asyncio
import os
import time

import asyncpg
from contextlib import suppress
from prefect import flow, task, get_run_logger
from prefect.cache_policies import NO_CACHE
from prefect.runtime import flow_run, task_run
from prefect.context import get_run_context

from aici import source, store
from aici.connection import database
from aici.evaluate import evaluate


async def retry_if_temporary(task, task_run, state):
    error = await state.aresult(raise_on_failure=False)
    return isinstance(error, (TimeoutError, ConnectionError, asyncpg.DeadlockDetectedError,
                              asyncpg.SerializationError, asyncpg.PostgresConnectionError))


POLICY = dict(cache_policy=NO_CACHE, persist_result=False, retries=2,
              retry_delay_seconds=[5,15], retry_condition_fn=retry_if_temporary)


@task(**POLICY, name='Bronze • aquisição', timeout_seconds=20)
async def read_part(run, p, name, fault):
    t0 = time.monotonic()
    attempt = task_run.run_count
    if fault=='slow' and name==sorted(p['parts'])[0]:
        await asyncio.sleep(3)
    payload = None
    retry = None
    try:
        payload = source.acquire(p,name,attempt,fault)
        item = source.parse(p,name,payload)
    except (TimeoutError, ConnectionError) as exc:
        item = dict(state='UNAVAILABLE',rows=[],meta=dict(rows=0,error=type(exc).__name__))
        retry = exc
    except OSError as exc:
        item = dict(state='UNAVAILABLE',rows=[],meta=dict(rows=0,error=type(exc).__name__))
    item['meta'].update(task_run_id=str(task_run.id), elapsed_ms=round((time.monotonic()-t0)*1000))
    async with database() as db:
        await store.bronze(db,run,name,attempt,payload,item['state'],item['meta'])
    get_run_logger().info('run=%s part=%s attempt=%s state=%s rows=%s',
                          run,name,attempt,item['state'],item['meta']['rows'])
    if retry and attempt<3:
        raise retry
    return item


@task(**POLICY, name='Silver • C1')
async def apply(run,p,rows):
    async with database() as db:
        return await store.c1(db,run,p,rows)


@task(**POLICY, name='Gold • C2')
async def assess(run,p,fault):
    async with database() as db:
        pending = await store.pendings(db,run)
        for i,obj in enumerate(pending):
            result = evaluate(obj['row'],obj['profile'],p)
            await store.c2(db,run,obj['q'],result)
            if i==0 and fault=='after_c2':
                raise ValueError('simulação após o primeiro C2')
    get_run_logger().info('run=%s avaliadas nesta tentativa=%s',run,len(pending))


@task(**POLICY, name='Gold • C3')
async def close_cut(run):
    async with database() as db:
        return await store.c3(db,run)


@task(**POLICY, name='Abrir plano')
async def start(run,p,context):
    async with database() as db:
        return await store.begin(db,run,p,context)


async def heartbeat(run):
    while True:
        await asyncio.sleep(15)
        async with database() as db:
            await store.renew(db,run)


@flow(name='catalogo', timeout_seconds=180, retries=0, persist_result=False)
async def catalogo(series: str='HIST',step: int=1,fault: str='none'):
    run = str(flow_run.id)
    fr = get_run_context().flow_run
    context = dict(deployment=str(fr.deployment_id), trigger='AUTO' if fr.auto_scheduled else 'MANUAL',
                   code='042', cwd=os.getcwd())
    try:
        p = source.plan(series,step)
        if fault!='none' and (p['source']!='SIM' or fault not in
                ('all','partial','transient','slow','hash','after_c1','after_c2','before_c3')):
            raise ValueError('simulação não permitida')
    except (ValueError, KeyError, TypeError) as exc:
        async with database() as db:
            await store.reject(db,run,'PLANO_INVALIDO',context)
        raise ValueError('Plano não autorizado') from exc
    context['fault']=fault
    logger = get_run_logger()
    logger.info('run=%s series=%s step=%s cwd=%s trigger=%s',run,series,step,os.getcwd(),context['trigger'])
    if os.getcwd()!='/opt/aici' or not fr.deployment_id:
        raise RuntimeError('Use o deployment no worker em /opt/aici')
    action = await start(run,p,context)
    try:
        rows = []
        if action=='READ':
            parts = await asyncio.gather(*(read_part(run,p,n,fault) for n in p['parts']),
                                         return_exceptions=True)
            for r in parts:
                if isinstance(r, BaseException):
                    raise r
            state,rows,reason = source.reconcile(parts)
            if state!='OK':
                async with database() as db:
                    await store.fail(db,run,state,reason)
                raise ValueError(f'{state}: {reason}')
        if action in ('READ','CONFIG'):
            action = await apply(run,p,rows)
        logger.info('run=%s action=%s',run,action)
        if action in ('REPLAY','COMPLETA'):
            return action
        if action not in ('APPLIED','RESUME'):
            raise ValueError(action)
        if fault=='after_c1':
            raise ValueError('simulação após C1')
        pulse=asyncio.create_task(heartbeat(run))
        try:
            await assess(run,p,fault)
        finally:
            pulse.cancel()
            with suppress(asyncio.CancelledError):
                await pulse
        if fault=='before_c3':
            raise ValueError('simulação antes de C3')
        result = await close_cut(run)
        logger.info('run=%s corte=%s', run, result)
        return result
    except Exception as exc:
        async with database() as db:
            await store.fail(db,run,'FALHA',type(exc).__name__)
        raise

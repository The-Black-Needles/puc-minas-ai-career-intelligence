"""One-shot registration. All services are inside this Compose namespace."""
import asyncio

from prefect.client.orchestration import get_client
from prefect.client.schemas.actions import WorkPoolCreate, DeploymentScheduleCreate
from prefect.client.schemas.schedules import CronSchedule
from prefect.client.schemas.objects import ConcurrencyOptions
from prefect.exceptions import ObjectNotFound
from prefect.workers.process import ProcessWorker

from aici.connection import database
from aici.store import migrate

POOL = 'aici-local'
DEPLOYMENT = 'catalogo/demo'


async def main():
    async with database() as con:
        await migrate(con)
    async with get_client() as c:
        try:
            pool = await c.read_work_pool(POOL)
        except ObjectNotFound:
            pool = await c.create_work_pool(WorkPoolCreate(
                name=POOL, type='process',
                base_job_template=ProcessWorker.get_default_base_job_template()))
        if (pool.type != 'process' or
                'working_dir' not in pool.base_job_template['variables']['properties']):
            raise RuntimeError('pool incompatível')
        fid = await c.create_flow_from_name('catalogo')
        did = await c.create_deployment(
            flow_id=fid, name='demo', path='/opt/aici', entrypoint='aici/flow.py:catalogo',
            work_pool_name=POOL, work_queue_name='default', paused=True,
            job_variables={'working_dir': '/opt/aici'}, version='042',
            parameters={'series':'HIST','step':1,'fault':'none'},
            enforce_parameter_schema=False,
            concurrency_limit=1, concurrency_options=ConcurrencyOptions(collision_strategy='ENQUEUE'),
            schedules=[DeploymentScheduleCreate(
                schedule=CronSchedule(cron='*/5 * * * *', timezone='America/Sao_Paulo'),
                slug='demo-5m', active=True, max_scheduled_runs=1)])
        d = await c.read_deployment_by_name(DEPLOYMENT)
        if not (d.id == did and d.paused and len(d.schedules)==1
                and d.schedules[0].slug=='demo-5m' and d.work_pool_name==POOL
                and d.job_variables.get('working_dir')=='/opt/aici'):
            raise RuntimeError('registro não reconciliado')
        print('REGISTRO OK', did, d.entrypoint, d.job_variables.get('working_dir'), 'PAUSED')


if __name__ == '__main__':
    asyncio.run(main())

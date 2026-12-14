import json
import os
from contextlib import asynccontextmanager

import asyncpg


@asynccontextmanager
async def database():
    con = await asyncpg.connect(host='db', database='aici_data', user='aici_data',
                                password=os.environ['DATA_PASSWORD'], timeout=8,
                                command_timeout=25)
    try:
        for kind in ('json', 'jsonb'):
            await con.set_type_codec(kind, schema='pg_catalog', encoder=json.dumps,
                                     decoder=json.loads, format='text')
        yield con
    finally:
        await con.close(timeout=5)

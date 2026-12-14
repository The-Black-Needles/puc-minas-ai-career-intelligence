"""Executor local explicitamente invocado. Não altera projetos ou volumes anteriores."""
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
DOCKER = shutil.which('docker') or str(Path.home()/'.docker/bin/docker')
NOW = lambda: dt.datetime.now(dt.timezone.utc).isoformat()
ID = 'aici042'+secrets.token_hex(5)
LOCAL_ENV={k:v for k,v in os.environ.items() if not k.startswith(('COMPOSE_', 'DOCKER_'))
           and k not in {'ADMIN_PASSWORD','DATA_PASSWORD','META_PASSWORD','UI_PORT'}}
OUT = ROOT/'evidence'/ID


def run(cmd, *, work=ROOT, raw=None, limit=90, check=True, log='commands.log'):
    started=NOW()
    print(started, *cmd[1:], flush=True)
    result=subprocess.run(cmd,cwd=work,env=LOCAL_ENV,input=raw,capture_output=True,timeout=limit)
    body=(result.stdout+result.stderr).decode(errors='replace')
    env=work/'.env'
    if env.is_file():
        for line in env.read_text().splitlines():
            if 'PASSWORD=' in line:
                value=line.split('=',1)[1]
                if value:
                    body=body.replace(value,'[omitido]')
    with (OUT/log).open('a') as f:
        f.write(json.dumps(dict(start=started,end=NOW(),args=cmd[1:],exit=result.returncode))+'\n')
        f.write(body+'\n')
    if check and result.returncode:
        raise RuntimeError(f'{log} • saída {result.returncode}\n'+body[-1800:])
    return body


def prepare(folder):
    if (folder/'.env').exists():
        raise RuntimeError('Use um diretório limpo. Não sobrescreva credenciais.')
    port=4200
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1',port))
        except OSError:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
    path=folder/'.env'
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:
        for k in ('ADMIN','META','DATA'):
            f.write(k+'_PASSWORD='+secrets.token_hex(24)+'\n')
        f.write(f'UI_PORT={port}\n')
    print('UI local',port)


def trial(folder,namespace,clean=False,*,resume=False):
    prefix='clean-' if clean else ''
    def dc(*args,log='commands.log',**kw):
        return run([DOCKER,'compose','-p',namespace,*args],work=folder,log=prefix+log,**kw)
    def worker(*args,**kw):
        return dc('exec','-T','worker','python',*args,**kw)
    def cli(cmd,**kw):
        return worker('-m','aici.demo',cmd,**kw)
    def suite(mode):
        return worker('-',mode,raw=(folder/'tests/acceptance.py').read_bytes(),
                      limit=2100,log=mode+'.log')
    def status():
        dc('ps','-a')
        raw=cli('estado')
        data=next(json.loads(l) for l in raw.splitlines() if l.startswith('{"cwd"'))
        assert data['paused'] and data['schedules']==1 and data['cwd']=='/opt/aici'
        return data['id']
    if resume:
        if not (folder/'.env').is_file() or folder.name!='integracao' or folder.parent.name!=namespace:
            raise RuntimeError('Retomada incompatível')
        if run([DOCKER,'ps','-q','--filter','label=com.docker.compose.project='+namespace]).strip():
            raise RuntimeError('Ensaio ainda ativo')
        if not run([DOCKER,'volume','ls','-q','--filter','name=^'+namespace+'_pg$']).strip():
            raise RuntimeError('Volume de origem não encontrado')
    else:
        if run([DOCKER,'ps','-aq','--filter','label=com.docker.compose.project='+namespace]).strip():
            raise RuntimeError('Namespace já usado')
        if run([DOCKER,'volume','ls','-q','--filter','name=^'+namespace+'_']).strip():
            raise RuntimeError('Volume anterior')
        prepare(folder)
    dc('config','--quiet')
    def up():
        dc('up','--build','-d',limit=1000,log='build.log')
        return status()
    try:
        marker=up()
        dc('images')
        worker('-c','import platform,prefect,asyncpg,os;print(os.getcwd(),platform.machine(),platform.python_version(),prefect.__version__,asyncpg.__version__)')
        dc('exec','-T','db','postgres','--version')
        suite('initial')
        if clean:
            print('T10: nova cópia e namespace, T01 e T02 conferidos.')
            return
        before=suite('snapshot')
        dc('stop',limit=150)
        assert up()==marker
        after=suite('snapshot')
        def parse(buf):
            return next(json.loads(line) for line in buf.splitlines() if line.startswith('{"bronze"'))
        assert parse(before)==parse(after)
        (OUT/'T06.json').write_text(json.dumps(parse(after),indent=2))
        dc('run','--no-deps','--rm','register',limit=100)
        assert status()==marker
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            agenda=pool.submit(cli,'agenda',limit=970,log='agenda.log')
            try:
                suite('acceptance')
            finally:
                output=agenda.result()
                result=monitor_result(output,marker)
    except Exception:
        dc('logs','--no-color','--tail','200','worker','register','prefect-server',log='diagnostico.log',check=False)
        raise
    else:
        dc('logs','--no-color','--tail','1200','worker','register',log='worker.log')
    finally:
        try:
            cli('pausar',log='stop.log')
            dc('ps','-a',log='stop.log',check=False)
        finally:
            dc('stop',limit=180,log='stop.log')
            dc('ps','-a',log='stop.log')

    return result


def monitor_result(output,deployment):
    items=[json.loads(line) for line in output.splitlines() if line.startswith('{')]
    finals=[x for x in items if x.get('event')=='monitor_complete']
    pauses=[x for x in items if x.get('paused') is True and x.get('future')==[] and x.get('active')==[]
            and x.get('deployment')==deployment]
    if len(finals)!=1 or not pauses:
        raise RuntimeError('Falta comprovação de término ou pausa da agenda')
    row=finals[0]
    if (row.get('monitor')!='043' or not row.get('auto') or row.get('deployment')!=deployment or not row.get('id')
            or row.get('state')!='Completed' or not all(row.get(k) for k in ('expected','start','end'))):
        raise RuntimeError('Recibo da agenda incompatível')
    return row


def main():
    if not __debug__:
        raise RuntimeError('Otimização desabilita verificações')
    if sys.argv[1:]==['preparar']:
        prepare(ROOT)
        return
    if sys.argv[1:]!=['ensaio']:
        raise SystemExit('Uso: python3 validar.py preparar | ensaio')
    OUT.mkdir(exist_ok=False,parents=True)
    print('Recibos em',OUT)
    endpoint=run([DOCKER,'context','inspect','--format','{{.Endpoints.docker.Host}}']).strip()
    if endpoint not in {'unix:///var/run/docker.sock',
                        'unix://'+str(Path.home()/'.docker/run/docker.sock')}:
        raise RuntimeError('O contexto ativo deve apontar para o Docker local')
    LOCAL_ENV['DOCKER_HOST']=endpoint
    run([DOCKER,'version'])
    run([DOCKER,'compose','version'])
    clean=OUT/'clean'
    clean.mkdir()
    names=['aici','data','db','tests','Dockerfile','requirements.lock','.dockerignore',
           'compose.yaml','README.md','validar.py','tools_data.py']
    for name in names:
        f=ROOT/name
        if f.is_dir():
            shutil.copytree(f,clean/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))
        else:
            shutil.copyfile(f,clean/name)
    hashes={str(f.relative_to(clean)):hashlib.sha256(f.read_bytes()).hexdigest()
            for f in clean.rglob('*') if f.is_file()}
    (OUT/'inputs.json').write_text(json.dumps(hashes,indent=2))
    first=OUT/'integracao'
    shutil.copytree(clean,first)
    # Entregas ficam intocadas. As duas réplicas preservam chaves distintas e volumes.
    monitor=trial(first,ID)
    trial(clean,ID+'clean',True)
    (OUT/'finished.json').write_text(json.dumps(dict(end=NOW(),namespace=ID,
        deployment_checks='complete',monitor=monitor,T11='pendente',services='stopped')))
    print('Fim. Confira os recibos. T11 ainda depende de vídeo, acesso e entrega.')


if __name__=='__main__':
    main()

"""Business and HR verification of prepared copies, without migration or installation."""
import argparse
import json
import os
import sqlite3
import subprocess
from pathlib import Path

import deploy
import update_center as u
import update_store as s
import update_preparation as p

# Run only code from the trusted installed release, never from a staged update.
# No row details or exception messages are emitted to the operator.
PROGRAM = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from integrity_report import inspect
from hr_recovery import verify
path = Path(sys.argv[2])
schema = int(sys.argv[3])
report = inspect(path)
if report.get('ok') is not True or report.get('schema') != schema:
    raise SystemExit(2)
result = verify(path)
if result.get('ok') is not True or result.get('schema') != schema:
    raise SystemExit(3)
"""

def verify_copy(release,path,schema):
    """Use installed version's verifiers, suppress potentially sensitive diagnostics."""
    s.directory(release)
    for name in ('integrity_report.py','hr_recovery.py'):
        u.regular(release/name)
    python=deploy.py(release)
    if not python.is_file():
        raise u.UpdateError('Intérprete instalado no disponible')
    env={**os.environ,'ERP_DB':str(path)}
    try:
        proc=subprocess.run([str(python),'-I','-c',PROGRAM,str(release),str(path),str(schema)],
                            cwd=release,env=env,stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                            timeout=180,check=False)
    except (OSError,subprocess.SubprocessError) as exc:
        raise u.UpdateError('No se pudo completar la validación empresarial') from exc
    if proc.returncode!=0:
        raise u.UpdateError('Validación empresarial o recuperación RRHH no superada; revisar copia y clave externa en entorno autorizado')

def validate(root,preparation_id,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de validación de datos')
    with s.maintenance(root) as root:
        now=s.current_date(today)
        before=p.recheck_locked(root,preparation_id,now,today=today)
        release,active=deploy.active(root)
        work=p.area(root)/preparation_id
        paths=(work/p.BACKUP,work/p.REHEARSAL)
        live=deploy.database(root)
        live_digest=p.fingerprint(live)
        expected={'sha256':before['backup_sha256'],'bytes':before['backup_bytes']}
        for path in paths:
            p.distinct_files(live,*paths)
            if p.fingerprint(path)!=expected:
                raise u.UpdateError('Copia alterada antes de validar')
            verify_copy(release,path,before['installed_schema'])
            if p.fingerprint(path)!=expected:
                raise u.UpdateError('Copia alterada durante validación')
        final_now=s.current_date(today)
        if final_now<now:
            raise u.UpdateError('Reloj anterior al inicio de validación')
        after=p.recheck_locked(root,preparation_id,final_now,today=today)
        if before!=after or p.fingerprint(live)!=live_digest or deploy.active(root)!=(release,active):
            raise u.UpdateError('La instalación, la base o las copias han cambiado')
        return {**after,'business_integrity_verified':True,'hr_recovery_verified':True,
                'validated_copies':2,'validation_persisted':False,
                'installation_authorized':False,'migration_executed':False,'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--preparation-id',required=True)
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        result=validate(a.target,a.preparation_id,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error):
        parser.exit(1,'Validación rechazada; revisar preparación, integridad y clave externa en entorno autorizado.\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())

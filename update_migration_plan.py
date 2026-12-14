"""Signed declarative additive migration rehearsal; never executes a downloaded program."""
import argparse
import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from cryptography.exceptions import InvalidSignature
import deploy
import update_center as u
import update_store as s
import update_staging as g
import update_preparation as p
import update_business_validation as v
import update_migration_lab as lab
from update_rotation import signature

DOMAIN=b'ERP360-LOCAL-MIGRATION-PLAN-V1\x00'
FIELDS={'format','product','channel','sequence','manifest_sha256','package_sha256',
        'source_version','target_version','source_schema','target_schema','operations'}
TYPES={'INTEGER','TEXT','BLOB','REAL'}

def canonical(payload):
    return DOMAIN+json.dumps(payload,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def identifier(value):
    if not u.matches(value,r'[a-z][a-z0-9_]{0,62}') or value.startswith('sqlite_'):
        raise u.UpdateError('Identificador de migración inválido')
    return value

def verify_plan(raw,key,binding):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=u.MAX_MANIFEST:
        raise u.UpdateError('Plan de migración inválido')
    envelope=s.decode(raw)
    if not isinstance(envelope,dict) or set(envelope)!={'payload','signature'}:
        raise u.UpdateError('Sobre de migración inválido')
    plan=envelope['payload']
    if not isinstance(plan,dict) or set(plan)!=FIELDS or type(plan['format']) is not int or plan['format']!=1 or plan['product']!='ERP360 Local' or plan['channel']!='stable':
        raise u.UpdateError('Campos de migración inválidos')
    for field in ('sequence','source_schema','target_schema'):
        u.integer(plan[field])
    mapping={'sequence':'sequence','manifest_sha256':'manifest_sha256','package_sha256':'package_sha256',
             'source_version':'installed_version','target_version':'target_version',
             'source_schema':'installed_schema','target_schema':'target_schema'}
    if any(plan[field]!=binding[other] for field,other in mapping.items()):
        raise u.UpdateError('Plan no vinculado a esta preparación')
    if plan['target_schema']<=plan['source_schema']:
        raise u.UpdateError('El plan exige avance de esquema')
    try:
        key.verify(signature(envelope['signature']),canonical(plan))
    except InvalidSignature as exc:
        raise u.UpdateError('Firma de plan no válida') from exc
    operations=plan['operations']
    if not isinstance(operations,list) or not 1<=len(operations)<=32:
        raise u.UpdateError('Número de operaciones no admitido')
    seen=set()
    for op in operations:
        if not isinstance(op,dict) or set(op)!={'op','table','columns'} or op['op'] not in ('create_table','add_nullable_columns'):
            raise u.UpdateError('Operación no admitida')
        table=identifier(op['table'])
        if table in seen:
            raise u.UpdateError('Operaciones repetidas sobre tabla')
        seen.add(table)
        columns=op['columns']
        if not isinstance(columns,list) or not 1<=len(columns)<=32:
            raise u.UpdateError('Columnas no admitidas')
        names=set()
        for column in columns:
            if not isinstance(column,dict) or set(column)!={'name','type'}:
                raise u.UpdateError('Columna inválida')
            name=identifier(column['name'])
            if name in names or not isinstance(column['type'],str) or column['type'] not in TYPES:
                raise u.UpdateError('Columna duplicada o tipo no admitido')
            if op['op']=='create_table' and name=='id':
                raise u.UpdateError('La nueva tabla reserva id')
            names.add(name)
    return plan

def columns(c,table):
    return [tuple(x) for x in c.execute('PRAGMA table_xinfo('+lab.quote(table)+')')]

def execute(path,plan):
    """Fixed SQL templates only. No raw SQL supplied by a manifest."""
    with closing(sqlite3.connect(path)) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA trusted_schema=OFF')
        c.execute('BEGIN IMMEDIATE')
        if c.execute('PRAGMA user_version').fetchone()[0]!=plan['source_schema']:
            raise u.UpdateError('Esquema de origen distinto')
        for op in plan['operations']:
            table=lab.quote(op['table'])
            defs=[lab.quote(x['name'])+' '+x['type'] for x in op['columns']]
            if op['op']=='create_table':
                c.execute('CREATE TABLE '+table+' (id INTEGER PRIMARY KEY, '+', '.join(defs)+')')
            else:
                for definition in defs:
                    c.execute('ALTER TABLE '+table+' ADD COLUMN '+definition)
        c.execute('PRAGMA user_version='+str(plan['target_schema']))
        c.commit()

def projection(c,table,names):
    rows=[]
    for row in c.execute('SELECT '+','.join(lab.quote(n) for n in names)+' FROM '+lab.quote(table)):
        if len(rows)>=lab.MAX_ROWS:
            raise u.UpdateError('Límite de filas superado')
        raw=json.dumps([lab.cell(x) for x in row],ensure_ascii=True,separators=(',',':')).encode('ascii')
        rows.append(hashlib.sha256(raw).digest())
    digest=hashlib.sha256()
    for item in sorted(rows):
        digest.update(item)
    return len(rows),digest.hexdigest()

def compare(baseline,candidate,plan,before,after):
    old_objects,old_tables=before
    new_objects,new_tables=after
    additions={op['table']:op for op in plan['operations'] if op['op']=='create_table'}
    changes={op['table']:op for op in plan['operations'] if op['op']=='add_nullable_columns'}
    if set(additions)&set(old_tables) or not set(changes)<=set(old_tables):
        raise u.UpdateError('Tablas de origen o destino no admitidas')
    if set(new_objects)!=set(old_objects)|{('table',name) for name in additions} or set(new_tables)!=set(old_tables)|set(additions):
        raise u.UpdateError('Objetos fuera del plan')
    for key,value in old_objects.items():
        if key not in {('table',name) for name in changes} and new_objects[key]!=value:
            raise u.UpdateError('Definición no autorizada')
    for name,value in old_tables.items():
        if name not in changes and new_tables[name]!=value:
            raise u.UpdateError('Registros fuera del plan')
    with closing(p.readonly(baseline)) as src, closing(p.readonly(candidate)) as dst:
        for name,op in changes.items():
            previous=columns(src,name)
            current=columns(dst,name)
            if any(col[6]!=0 for col in previous):
                raise u.UpdateError('Columnas generadas u ocultas no admitidas')
            expected=[(len(previous)+i,x['name'],x['type'],0,None,0,0) for i,x in enumerate(op['columns'])]
            if current!=previous+expected:
                raise u.UpdateError('Columnas modificadas fuera del plan')
            # Independently derive exact expected DDL from the trusted original schema.
            # No plan-supplied SQL. A schema requiring unavailable extensions fails closed.
            with closing(sqlite3.connect(':memory:')) as reference:
                reference.execute('PRAGMA trusted_schema=OFF')
                reference.execute(old_objects[('table',name)][1])
                for x in op['columns']:
                    reference.execute('ALTER TABLE '+lab.quote(name)+' ADD COLUMN '+lab.quote(x['name'])+' '+x['type'])
                expected_sql=reference.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone()[0]
            if new_objects[('table',name)]!=(name,expected_sql):
                raise u.UpdateError('DDL de tabla ampliada distinto del plan')
            names=[col[1] for col in previous]
            if projection(dst,name,names)!=old_tables[name]:
                raise u.UpdateError('Registros previos modificados')
            predicate=' OR '.join(lab.quote(x['name'])+' IS NOT NULL' for x in op['columns'])
            if dst.execute('SELECT 1 FROM '+lab.quote(name)+' WHERE '+predicate+' LIMIT 1').fetchone():
                raise u.UpdateError('Nuevas columnas no vacías')
        for name,op in additions.items():
            expected=[(0,'id','INTEGER',0,None,1,0)]+[(i+1,x['name'],x['type'],0,None,0,0) for i,x in enumerate(op['columns'])]
            definitions=', '.join(lab.quote(x['name'])+' '+x['type'] for x in op['columns'])
            expected_sql='CREATE TABLE '+lab.quote(name)+' (id INTEGER PRIMARY KEY, '+definitions+')'
            if new_objects[('table',name)]!=(name,expected_sql) or columns(dst,name)!=expected or new_tables[name][0]!=0:
                raise u.UpdateError('Nueva tabla distinta del plan')
    return {'preserved_tables':len(old_tables),'preserved_rows':sum(x[0] for x in old_tables.values()),
            'added_tables':len(additions),'extended_tables':len(changes)}

def rehearse(root,preparation_id,document,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de ensayo firmado')
    with s.maintenance(root) as root:
        now=s.current_date(today)
        binding=p.recheck_locked(root,preparation_id,now,today=today)
        state,key=s.load(root)
        raw=u.read_small(g.checked_source(document))
        plan=verify_plan(raw,key,binding)
        release,active=deploy.active(root)
        work=p.area(root)/preparation_id
        baseline=work/p.REHEARSAL
        backup=work/p.BACKUP
        live=deploy.database(root)
        expected=p.fingerprint(baseline)
        original=p.fingerprint(live)
        for path in (backup,baseline):
            v.verify_copy(release,path,plan['source_schema'])
            if p.fingerprint(path)!=expected:
                raise u.UpdateError('Copia alterada durante validación')
        old=lab.inventory(baseline)
        with tempfile.TemporaryDirectory(prefix='signed-rehearse-',dir=p.area(root)) as tmp:
            candidate=Path(tmp)/'migration.sqlite3'
            g.copy_package(baseline,candidate,expected)
            p.distinct_files(live,backup,baseline,candidate)
            if p.fingerprint(candidate)!=expected:
                raise u.UpdateError('Copia de migración distinta')
            execute(candidate,plan)
            p.check_database(candidate,plan['target_schema'])
            result=compare(baseline,candidate,plan,old,lab.inventory(candidate))
            migrated=p.fingerprint(candidate)
            v.verify_copy(release,candidate,plan['target_schema'])
            if p.fingerprint(candidate)!=migrated:
                raise u.UpdateError('Copia migrada alterada')
            final_now=s.current_date(today)
            if final_now<now or p.recheck_locked(root,preparation_id,final_now,today=today)!=binding:
                raise u.UpdateError('Preparación alterada o caducada')
            if p.fingerprint(live)!=original or deploy.active(root)!=(release,active) or s.load(root)[0]!=state:
                raise u.UpdateError('Instalación o confianza modificadas')
        return {**binding,**result,'signed_plan_sha256':hashlib.sha256(canonical(plan)).hexdigest(),
                'signed_plan_verified':True,'declarative_rehearsal_executed':True,
                'business_integrity_verified':True,'hr_recovery_verified':True,
                'old_release_checks_only':True,'production_migration_verified':False,
                'migration_executed':False,'installation_authorized':False,'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--preparation-id',required=True)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--confirm-rehearsal',action='store_true')
    a=parser.parse_args()
    try:
        result=rehearse(a.target,a.preparation_id,a.plan,confirm=a.confirm_rehearsal)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error):
        parser.exit(1,'Ensayo de plan rechazado; revisar autorización y compatibilidad.\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())

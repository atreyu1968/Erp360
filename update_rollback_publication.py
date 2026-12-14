"""Laboratory rollback publication with a resumable journal and retained later data.

Not a commercial recovery command. Use only a disposable synthetic installation.
"""
import json
import os
import shutil
import tempfile
from pathlib import Path

import deploy
import update_center as u
import update_store as s
import update_staging as g
import update_preparation as p
import update_rollback as r
import update_business_validation as v
import update_migration_lab as lab

LAB_FLAG='rollback-lab.json'
LAB_BYTES=b'{"synthetic_only":true}'
LATER_DB='later.sqlite3'
LATER_ACTIVE='later-active.json'
RESTORED='restored.sqlite3'
OLD_ACTIVE='restored-active.json'
JOURNAL='publication.json'

def require_lab(root):
    if u.read_small(root/LAB_FLAG)!=LAB_BYTES:
        raise u.UpdateError('Solo instalación sintética de laboratorio')

def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode('ascii')

def identity(path):
    raw=u.read_small(path)
    if len(raw)>u.MAX_MANIFEST:
        raise u.UpdateError('Metadatos demasiado grandes')
    return r.digest(raw)

def copy_db(source,target,expected):
    g.copy_package(source,target,expected)
    if p.fingerprint(target)!=expected:
        raise u.UpdateError('Copia de publicación alterada')

def review(root,checkpoint_id):
    """Report exact current database/metadata fingerprints for explicit consent."""
    with s.maintenance(root) as root:
        require_lab(root)
        version,schema=s.installation(root)
        _,_,receipt=r.load(root,checkpoint_id)
        if u.version_key(version)<=u.version_key(receipt['previous_version']) or schema<receipt['previous_schema']:
            raise u.UpdateError('Se requiere una instalación posterior al punto de retorno')
        state,_=s.load(root)
        if state['sequence']<receipt['sequence']:
            raise u.UpdateError('Suelo de confianza anterior al punto de retorno')
        return {'checkpoint_id':checkpoint_id,'current_version':version,'current_schema':schema,
                'current_db_sha256':p.fingerprint(deploy.database(root))['sha256'],
                'current_active_sha256':identity(root/'active.json'),
                'later_transactions_may_be_lost_from_active':True,
                'installation_authorized':False}

def begin(root,checkpoint_id,expected_db_sha256,expected_active_sha256,*,confirm=False):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de pérdida de cambios posteriores en la base activa')
    with s.maintenance(root) as root:
        require_lab(root)
        version,schema=s.installation(root)
        work,release,receipt=r.load(root,checkpoint_id)
        state,_=s.load(root)
        if state['sequence']<receipt['sequence'] or u.version_key(version)<=u.version_key(receipt['previous_version']) or schema<receipt['previous_schema']:
            raise u.UpdateError('Versión o confianza incompatible con retorno')
        live=deploy.database(root)
        later=p.fingerprint(live)
        current_raw=u.read_small(root/'active.json')
        trust_hash=identity(root/s.STATE)
        if later['sha256']!=expected_db_sha256 or r.digest(current_raw)!=expected_active_sha256:
            raise u.UpdateError('El estado posterior ha cambiado desde la revisión')
        old_raw=u.read_small(work/r.ACTIVE)
        source=work/r.BACKUP
        folder=Path(tempfile.mkdtemp(prefix='publish-',dir=r.area(root)))
        pending=root/deploy.INSTALL_PENDING
        try:
            copy_db(live,folder/LATER_DB,later)
            g.exclusive_bytes(folder/LATER_ACTIVE,current_raw)
            copy_db(source,folder/RESTORED,receipt['backup'])
            p.distinct_files(live,source,folder/LATER_DB,folder/RESTORED)
            old=lab.inventory(source)
            r.invalidate_sessions(folder/RESTORED)
            p.check_database(folder/RESTORED,receipt['previous_schema'])
            r.compare(old,lab.inventory(folder/RESTORED))
            restored=p.fingerprint(folder/RESTORED)
            v.verify_copy(release,folder/RESTORED,receipt['previous_schema'])
            if p.fingerprint(folder/RESTORED)!=restored or r.load(root,checkpoint_id)!=(work,release,receipt):
                raise u.UpdateError('Punto de retorno alterado')
            g.exclusive_bytes(folder/OLD_ACTIVE,old_raw)
            journal={'format':1,'publication_id':folder.name,'checkpoint_id':checkpoint_id,
                     'later_db':later,'later_active':r.digest(current_raw),
                     'restored_db':restored,'restored_active':r.digest(old_raw),
                     'trust_sha256':trust_hash}
            g.exclusive_bytes(folder/JOURNAL,encode(journal))
            if p.fingerprint(live)!=later or identity(root/'active.json')!=journal['later_active'] or identity(root/s.STATE)!=trust_hash:
                raise u.UpdateError('Estado posterior modificado')
            # The launcher already refuses startup while this marker exists.
            # Exclusive publication avoids overwriting a different operation.
            marker={'format':1,'operation':'rollback-lab','publication_id':folder.name,
                    'journal_sha256':r.digest(encode(journal))}
            marker_stage=folder/'guard.pending'
            g.exclusive_bytes(marker_stage,encode(marker))
            deploy.publish_backup(marker_stage,pending)
        except BaseException:
            # Never discard journal/archive after a marker may have been published.
            if not os.path.lexists(pending):
                shutil.rmtree(folder)
            raise
        return finish_locked(root,folder.name)

def load_journal(root,publication_id):
    if not u.matches(publication_id,r'publish-[a-z0-9_]{8}'):
        raise u.UpdateError('Identificador de publicación inválido')
    folder=r.area(root)/publication_id
    s.directory(folder)
    marker=s.decode(u.read_small(root/deploy.INSTALL_PENDING))
    raw=u.read_small(folder/JOURNAL)
    journal=s.decode(raw)
    if not isinstance(marker,dict) or marker!={'format':1,'operation':'rollback-lab','publication_id':publication_id,'journal_sha256':r.digest(raw)}:
        raise u.UpdateError('Marcador de otra operación o diario alterado')
    if not isinstance(journal,dict) or set(journal)!={'format','publication_id','checkpoint_id','later_db','later_active','restored_db','restored_active','trust_sha256'} or type(journal['format']) is not int or journal['format']!=1 or journal['publication_id']!=publication_id:
        raise u.UpdateError('Diario inválido')
    for field in ('later_db','restored_db'):
        item=journal[field]
        if not isinstance(item,dict) or set(item)!={'bytes','sha256'} or type(item['bytes']) is not int or item['bytes']<=0 or not u.matches(item['sha256'],r'[0-9a-f]{64}'):
            raise u.UpdateError('Huella de diario inválida')
    for field in ('later_active','restored_active','trust_sha256'):
        if not u.matches(journal[field],r'[0-9a-f]{64}'):
            raise u.UpdateError('Huella de diario inválida')
    work,release,receipt=r.load(root,journal['checkpoint_id'])
    if (p.fingerprint(folder/LATER_DB)!=journal['later_db'] or
            p.fingerprint(folder/RESTORED)!=journal['restored_db'] or
            identity(folder/LATER_ACTIVE)!=journal['later_active'] or
            identity(folder/OLD_ACTIVE)!=journal['restored_active'] or
            journal['restored_active']!=receipt['active_sha256'] or
            identity(root/s.STATE)!=journal['trust_sha256']):
        raise u.UpdateError('Archivo de retorno o confianza alterado')
    return folder,journal,release,receipt

def replace_from(source,target,expected):
    # Stage beside destination; keep the archive and restored candidate intact.
    fd,name=tempfile.mkstemp(prefix='.rollback-publish-',dir=target.parent)
    os.close(fd)
    temp=Path(name)
    try:
        temp.unlink()
        if isinstance(expected,dict):
            copy_db(source,temp,expected)
        else:
            raw=u.read_small(source)
            if r.digest(raw)!=expected:
                raise u.UpdateError('Metadatos alterados')
            g.exclusive_bytes(temp,raw)
        os.replace(temp,target)
    finally:
        temp.unlink(missing_ok=True)

def finish_locked(root,publication_id):
    folder,journal,release,receipt=load_journal(root,publication_id)
    live=deploy.database(root)
    s.directory(live.parent)
    current=p.fingerprint(live)
    current_active=identity(root/'active.json')
    if current not in (journal['later_db'],journal['restored_db']) or current_active not in (journal['later_active'],journal['restored_active']):
        raise u.UpdateError('Estado no reconocido; conservar marcador y solicitar revisión')
    if current==journal['later_db'] and current_active==journal['restored_active']:
        raise u.UpdateError('Orden de publicación incoherente')
    p.distinct_files(live,folder/LATER_DB,folder/RESTORED)
    p.check_database(folder/RESTORED,receipt['previous_schema'])
    source=r.area(root)/receipt['checkpoint_id']/r.BACKUP
    r.compare(lab.inventory(source),lab.inventory(folder/RESTORED))
    v.verify_copy(release,folder/RESTORED,receipt['previous_schema'])
    if p.fingerprint(folder/RESTORED)!=journal['restored_db']:
        raise u.UpdateError('Candidato de retorno alterado')
    if current!=journal['restored_db']:
        replace_from(folder/RESTORED,live,journal['restored_db'])
    if current_active!=journal['restored_active']:
        replace_from(folder/OLD_ACTIVE,root/'active.json',journal['restored_active'])
    # Do not clear the guard until both active files, recovery checks and archive agree.
    if p.fingerprint(live)!=journal['restored_db'] or identity(root/'active.json')!=journal['restored_active']:
        raise u.UpdateError('Publicación no verificada')
    p.check_database(live,receipt['previous_schema'])
    # Verify a copy, not the live database, using installed-release code.
    load_journal(root,publication_id)
    (root/deploy.INSTALL_PENDING).unlink()
    return {'publication_id':publication_id,'rollback_executed_in_lab':True,
            'previous_version':receipt['previous_version'],'previous_schema':receipt['previous_schema'],
            'later_state_archived':True,'trust_state_restored':False,
            'service_started':False,'commercial_rollback_authorized':False}

def resume(root,publication_id,*,confirm=False):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de reanudación')
    with s.maintenance(root) as root:
        require_lab(root)
        return finish_locked(root,publication_id)

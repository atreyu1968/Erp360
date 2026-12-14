"""LAB: scalable snapshot diagnosis, not an authorization to accelerate searches."""
import sqlite3
import time

def content_scan(c, join, body, block=2048):
    """Stream exact normalized bytes once per source row in a fixed read snapshot."""
    if not c.in_transaction or not 1<=block<=8192:
        raise ValueError('invalid snapshot or block size')
    counts=dict(products_checked=0,missing_or_stale=0,orphan=0,nul_missing=0,nul_extra=0)
    sql=('SELECT p.id,CAST('+body+' AS BLOB),idx.rowid,CAST(idx.body AS BLOB),n.id '+join+
         ' LEFT JOIN lab_search_fts idx ON idx.rowid=p.id'
         ' LEFT JOIN lab_search_nul n ON n.id=p.id'
         ' WHERE NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=p.id)')
    cursor=c.execute(sql)
    while True:
        rows=cursor.fetchmany(block)
        if not rows:break
        for pid,expected,found,actual,nul_id in rows:
            counts['products_checked']+=1
            if found is None or expected!=actual:counts['missing_or_stale']+=1
            has_nul=b'\x00' in expected if expected is not None else False
            if has_nul and nul_id is None:counts['nul_missing']+=1
            if not has_nul and nul_id is not None:counts['nul_extra']+=1
    counts['orphan']=c.execute(
        'SELECT COUNT(*) FROM lab_search_fts idx WHERE NOT EXISTS (SELECT 1 FROM products p WHERE p.id=idx.rowid)'
        ' AND NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=idx.rowid)').fetchone()[0]
    counts['nul_extra']+=c.execute(
        'SELECT COUNT(*) FROM lab_search_nul n WHERE NOT EXISTS (SELECT 1 FROM products p WHERE p.id=n.id)'
        ' AND NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=n.id)').fetchone()[0]
    return counts

def scan_snapshot(c,worker,result,block):
    """Populate result in the caller's single consistent read transaction."""
    import lab_catalogue_search as lab
    begin=time.monotonic()
    state=c.execute('SELECT rebuild,version FROM lab_search_state WHERE id=1').fetchone()
    if c.execute('PRAGMA user_version').fetchone()[0]!=112 or state is None or state[1]!=lab._VERSION or not lab.intact_triggers(c):
        result['status']='metadata_error'
    elif state[0]:
        result['status']='rebuild_required'
    else:
        result['dirty']=c.execute('SELECT COUNT(*) FROM lab_search_dirty').fetchone()[0]
        result['stages']['metadata']=round(time.monotonic()-begin,6)
        begin=time.monotonic()
        structural=c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
        fk_ok=c.execute('PRAGMA foreign_key_check').fetchone() is None
        result['stages']['structural_and_fk']=round(time.monotonic()-begin,6)
        if not structural or not fk_ok:
            result['status']='structural_error'
        else:
            begin=time.monotonic()
            result.update(content_scan(c,worker.join,worker.body,block))
            result['stages']['content']=round(time.monotonic()-begin,6)
            result['status']='inconsistent' if any(result[k] for k in ('missing_or_stale','orphan','nul_missing','nul_extra')) else 'verified_snapshot'

def inspect_snapshot(worker,max_seconds=90,block=2048):
    """Fresh read-only connection; no writer reservation, no repair or activation.

    An unchanged data_version on this connection brackets the read snapshot.
    This is conservative: any other committed write invalidates the report.
    It cannot prove the database stays unchanged after the final observation.
    """
    import lab_catalogue_search as lab
    if not 0.01<=max_seconds<=120 or not 1<=block<=8192:
        raise ValueError('invalid audit limits')
    started=time.monotonic();deadline=started+max_seconds
    result=dict(status='audit_error',activation_authorized=False,fts_command_executed=False,
                writer_reserved=False,stages={})
    try:
        with worker.connection(readonly=True) as c:
            c.set_progress_handler(lambda:int(worker.stopping.is_set() or time.monotonic()>=deadline),1000)
            before=c.execute('PRAGMA data_version').fetchone()[0]
            c.execute('BEGIN')
            try:
                scan_snapshot(c,worker,result,block)
            finally:
                c.set_progress_handler(None,0)
                c.rollback()
            after=c.execute('PRAGMA data_version').fetchone()[0]
            result['concurrent_commit_observed']=before!=after
            if result['status']=='verified_snapshot' and before!=after:
                result['status']='stale_snapshot'
    except sqlite3.Error:
        result['status']='stopped' if worker.stopping.is_set() else ('audit_timeout' if time.monotonic()>=deadline else 'audit_error')
    if worker.stopping.is_set():result['status']='stopped'
    elif time.monotonic()>=deadline:result['status']='audit_timeout'
    result['seconds']=round(time.monotonic()-started,6)
    return result

def final_gate(worker, read_budget=90, write_budget=2, block=2048):
    """Measure a two-phase gate; no activation or reusable authorization token.

    The same connection brackets the read snapshot and obtains a short writer
    reservation. Any observed intervening commit invalidates the result.
    The special FTS check runs only after that final recheck, with a separate
    budget. This does not protect later requests after releasing the lock.
    """
    import lab_catalogue_search as lab
    if not .01<=read_budget<=120 or not .01<=write_budget<=5 or not 1<=block<=8192:
        raise ValueError('invalid gate limits')
    result=dict(status='audit_error',activation_authorized=False,
                fts_command_executed=False,writer_reserved=False,stages={})
    started=time.monotonic()
    read_deadline=started+read_budget
    phase='read'
    lock_start=None
    lock_deadline=None
    try:
        if worker.stopping.is_set():
            result['status']='stopped'
            return result
        with worker.connection() as c:
            try:
                c.set_progress_handler(lambda:int(worker.stopping.is_set() or time.monotonic()>=read_deadline),1000)
                before=c.execute('PRAGMA data_version').fetchone()[0]
                c.execute('BEGIN')
                scan_snapshot(c,worker,result,block)
                c.set_progress_handler(None,0)
                c.rollback()
                result['stages']['read_total']=round(time.monotonic()-started,6)
                if worker.stopping.is_set():
                    result['status']='stopped'
                elif time.monotonic()>=read_deadline:
                    result['status']='audit_timeout'
                elif result['status']=='verified_snapshot':
                    after=c.execute('PRAGMA data_version').fetchone()[0]
                    if before!=after:
                        result['status']='stale_snapshot'
                    else:
                        phase='reserve'
                        c.execute('BEGIN IMMEDIATE')
                        lock_start=time.monotonic()
                        lock_deadline=lock_start+write_budget
                        result['writer_reserved']=True
                        c.set_progress_handler(lambda:int(worker.stopping.is_set() or time.monotonic()>=lock_deadline),1000)
                        # data_version is compared only on this very connection.
                        current=c.execute('PRAGMA data_version').fetchone()[0]
                        if current!=before:
                            result['status']='stale_snapshot'
                        elif worker.stopping.is_set():
                            result['status']='stopped'
                        else:
                            phase='fts'
                            c.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")
                            result['fts_command_executed']=True
                            result['status']='eligible_under_lock' if time.monotonic()<lock_deadline and not worker.stopping.is_set() else ('stopped' if worker.stopping.is_set() else 'final_timeout')
            finally:
                c.set_progress_handler(None,0)
                c.rollback()
                if lock_start is not None:
                    result['writer_seconds']=round(time.monotonic()-lock_start,6)
    except sqlite3.Error as exc:
        code=getattr(exc,'sqlite_errorcode',0)
        if worker.stopping.is_set():result['status']='stopped'
        elif phase=='reserve' and (code & 255) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):result['status']='writer_busy'
        elif phase=='fts' and lock_deadline is not None and time.monotonic()>=lock_deadline:result['status']='final_timeout'
        elif phase=='read' and time.monotonic()>=read_deadline:result['status']='audit_timeout'
        else:result['status']='audit_error'
    finally:
        result['seconds']=round(time.monotonic()-started,6)
    return result

def copy_gate(worker, scratch, budget=90, block=2048):
    """Check a private disposable copy; revalidate live revision under short lock.

    No activation token, no publication, no persistent changes to source.
    Caller must provide a private local scratch directory with sufficient space.
    Snapshot files contain business data; this is a laboratory operation.
    """
    from contextlib import closing
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import lab_catalogue_search as lab
    if not .01<=budget<=120 or not 1<=block<=8192:
        raise ValueError('invalid gate limits')
    started=time.monotonic();deadline=started+budget
    result=dict(status='audit_error',activation_authorized=False,
                fts_command_executed=False,writer_reserved=False,stages={})
    phase='copy';lock_start=None
    def check_deadline():
        if worker.stopping.is_set() or time.monotonic()>=deadline:
            raise TimeoutError('copy audit interrupted')
    try:
        check_deadline()
        with worker.connection() as source:
            before=source.execute('PRAGMA data_version').fetchone()[0]
            with TemporaryDirectory(prefix='fts-audit-',dir=Path(scratch)) as td:
                clone=Path(td)/'snapshot.sqlite3'
                with closing(sqlite3.connect(clone)) as dest:
                    source.backup(dest,pages=256,progress=lambda *_:check_deadline(),sleep=.05)
                result['stages']['copy']=round(time.monotonic()-started,6)
                result['snapshot_bytes']=clone.stat().st_size
                check_deadline()
                phase='audit'
                copy_worker=lab.SyncWorker(clone,worker.join,worker.body,worker.fold)
                with copy_worker.connection() as c:
                    c.set_progress_handler(lambda:int(worker.stopping.is_set() or time.monotonic()>=deadline),1000)
                    c.execute('BEGIN IMMEDIATE')
                    try:
                        scan_snapshot(c,copy_worker,result,block)
                        if result['status']=='verified_snapshot':
                            c.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")
                            result['fts_command_executed']=True
                    finally:
                        c.set_progress_handler(None,0)
                        c.rollback()
                result['stages']['copy_and_audit']=round(time.monotonic()-started,6)
                check_deadline()
                if result['status']=='verified_snapshot':
                    if source.execute('PRAGMA data_version').fetchone()[0]!=before:
                        result['status']='stale_snapshot'
                    else:
                        phase='reserve'
                        source.execute('BEGIN IMMEDIATE')
                        lock_start=time.monotonic()
                        result['writer_reserved']=True
                        try:
                            check_deadline()
                            current=source.execute('PRAGMA data_version').fetchone()[0]
                            result['status']='eligible_under_lock' if current==before else 'stale_snapshot'
                        finally:
                            source.rollback()
                            result['writer_seconds']=round(time.monotonic()-lock_start,6)
    except TimeoutError:
        result['status']='stopped' if worker.stopping.is_set() else 'audit_timeout'
    except sqlite3.Error as exc:
        code=getattr(exc,'sqlite_errorcode',0)
        if worker.stopping.is_set():result['status']='stopped'
        elif time.monotonic()>=deadline:result['status']='audit_timeout'
        elif phase=='reserve' and (code & 255) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):result['status']='writer_busy'
        else:result['status']='audit_error'
    except OSError:
        result['status']='scratch_error'
    finally:
        result['seconds']=round(time.monotonic()-started,6)
    return result

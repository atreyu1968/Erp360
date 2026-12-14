"""Opt-in FTS5 API laboratory. No automatic migration or production installation."""
import logging
from contextlib import closing
from pathlib import Path
import sqlite3
import threading
import time
import unicodedata

_DISABLED = threading.Event()
_VERSION = '1:' + unicodedata.unidata_version
_TABLES = ('products', 'product_classifications', 'product_trace_policy', 'product_families')

def trigger_sql():
    result = {}
    for table in _TABLES:
        key = 'id' if table == 'products' else 'product_id'
        for event, refs in [('INSERT', ('NEW',)), ('UPDATE', ('OLD','NEW')), ('DELETE', ('OLD',))]:
            name = 'lab_search_' + table + '_' + event.lower()
            if table == 'product_families':
                sql = 'UPDATE lab_search_state SET rebuild=1 WHERE id=1;'
            else:
                sql = ''.join('INSERT INTO lab_search_dirty(id) VALUES('+ref+'.'+key+') ON CONFLICT(id) DO NOTHING;' for ref in refs)
            result[name] = 'CREATE TRIGGER '+name+' AFTER '+event+' ON '+table+' BEGIN '+sql+' END'
    return result

def install(c, join, body):
    """Explicit test fixture only, inside caller's fresh transaction."""
    c.execute("CREATE VIRTUAL TABLE lab_search_fts USING fts5(body, tokenize='trigram case_sensitive 1')")
    c.execute('CREATE TABLE lab_search_nul(id INTEGER PRIMARY KEY)')
    c.execute('CREATE TABLE lab_search_dirty(id INTEGER PRIMARY KEY)')
    c.execute('CREATE TABLE lab_search_state(id INTEGER PRIMARY KEY CHECK(id=1), rebuild INTEGER NOT NULL CHECK(rebuild IN (0,1)), version TEXT NOT NULL)')
    c.execute('INSERT INTO lab_search_state VALUES(1,1,?)',(_VERSION,))
    for sql in trigger_sql().values():
        c.execute(sql)
    synchronize(c, join, body, full=True)

def synchronize(c, join, body, full=False, limit=32):
    """Caller owns BEGIN IMMEDIATE and commit/rollback. No implicit full rebuild."""
    if type(limit) is not int or not 1<=limit<=512:
        raise ValueError('invalid batch')
    state=c.execute('SELECT rebuild,version FROM lab_search_state WHERE id=1').fetchone()
    if state is None or state[1]!=_VERSION or not intact_triggers(c):
        raise RuntimeError('invalid lab index metadata')
    if full:
        c.execute('DELETE FROM lab_search_fts')
        c.execute('DELETE FROM lab_search_nul')
        where='';args=[]
    else:
        if state[0]:
            return 0
        args=[r[0] for r in c.execute('SELECT id FROM lab_search_dirty ORDER BY id LIMIT ?', (limit,))]
        if not args:
            return 0
        slots=','.join('?' for _ in args)
        c.execute('DELETE FROM lab_search_fts WHERE rowid IN ('+slots+')',args)
        c.execute('DELETE FROM lab_search_nul WHERE id IN ('+slots+')',args)
        where=' WHERE p.id IN ('+slots+')'
    c.execute('INSERT INTO lab_search_fts(rowid,body) SELECT p.id,'+body+' '+join+where,args)
    c.execute('INSERT INTO lab_search_nul SELECT p.id '+join+where+(' AND ' if where else ' WHERE ')+'instr('+body+',char(0))>0',args)
    if full:
        c.execute('DELETE FROM lab_search_dirty')
        c.execute('UPDATE lab_search_state SET rebuild=0 WHERE id=1')
    else:
        c.execute('DELETE FROM lab_search_dirty WHERE id IN ('+slots+')',args)
    return len(args)

def intact_triggers(c):
    expected=trigger_sql()
    actual={r[0]:r[1] for r in c.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name GLOB 'lab_search_*'")}
    return actual==expected

def candidates(c, terms):
    """Return bounded candidate IDs, or None for exact conventional search.
    Caller has already authorized the company and begun a fresh read snapshot.
    Final query must ALWAYS retain company and exact substring predicates.
    """
    if _DISABLED.is_set():
        return None
    usable=[t for t in terms if len(t)>=3 and chr(0) not in t]
    if not usable:
        return None
    try:
        # Missing installation is normal. Once installed, missing metadata is an error.
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lab_search_state'").fetchone():
            return None
        state=c.execute('SELECT rebuild,version FROM lab_search_state WHERE id=1').fetchone()
        if state is None or state[1]!=_VERSION or not intact_triggers(c):
            raise sqlite3.DatabaseError('invalid lab index metadata')
        if state[0]:
            return None
        phrase='"'+max(usable,key=len).replace('"','""')+'"'
        ids=[r[0] for r in c.execute('SELECT rowid FROM lab_search_fts WHERE lab_search_fts MATCH ? UNION ALL SELECT id FROM lab_search_nul UNION ALL SELECT id FROM lab_search_dirty LIMIT 513',(phrase,))]
        return sorted(set(ids)) if len(ids)<=512 else None
    except sqlite3.DatabaseError:
        # Process latch: no automatic re-enable after an index error.
        _DISABLED.set()
        logging.getLogger(__name__).warning('FTS5 lab acceleration disabled; conventional catalogue search retained')
        return None

class SyncWorker:
    """Disposable lab service. Fresh connection per batch; never installs or rebuilds."""
    def __init__(self, path, join, body, fold, interval=0.1, limit=32, audit_interval=300, audit_budget=15):
        if not 0.02<=interval<=10 or type(limit) is not int or not 1<=limit<=32:
            raise ValueError('invalid lab worker configuration')
        if not 0.05<=audit_interval<=86400 or not 0.01<=audit_budget<=60:
            raise ValueError('invalid lab audit configuration')
        self.audit_interval,self.audit_budget=audit_interval,audit_budget
        self.last_audit=None
        self.audits=0
        self.path=Path(path).resolve()
        self.join,self.body,self.fold=join,body,fold
        self.interval,self.limit=interval,limit
        self.stopping=threading.Event()
        self.thread=None
        self.processed=0
        self.busy=0
        self.error=False

    def connection(self, readonly=False):
        uri=self.path.as_uri()+('?mode=ro' if readonly else '?mode=rw')
        c=sqlite3.connect(uri,uri=True,timeout=0.05,isolation_level=None)
        try:
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('PRAGMA busy_timeout=50')
            c.create_function('erp_fold',1,self.fold,deterministic=True)
        except BaseException:
            c.close()
            raise
        return closing(c)

    def step(self):
        # Avoid acquiring a writer lock when idle or when a full rebuild is pending.
        with self.connection(readonly=True) as c:
            c.execute('BEGIN')
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lab_search_state'").fetchone():
                return 0
            state=c.execute('SELECT rebuild,version FROM lab_search_state WHERE id=1').fetchone()
            if state is None or state[1]!=_VERSION or not intact_triggers(c):
                raise RuntimeError('invalid lab metadata')
            if state[0] or not c.execute('SELECT 1 FROM lab_search_dirty LIMIT 1').fetchone():
                return 0
        if self.stopping.is_set() or _DISABLED.is_set():
            return 0
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            try:
                count=synchronize(c,self.join,self.body,limit=self.limit)
                c.commit()
            except BaseException:
                c.rollback()
                raise
        return count

    def periodic_check(self):
        """Read-only logical audit. No writer reservation or FTS maintenance command."""
        started=time.monotonic()
        deadline=started+self.audit_budget
        if _DISABLED.is_set():
            return dict(status='latched')
        try:
            with self.connection(readonly=True) as c:
                c.set_progress_handler(lambda: int(self.stopping.is_set() or time.monotonic()>=deadline),1000)
                c.execute('BEGIN')
                result=audit_catalogue(c,self.join,self.body)
                if self.stopping.is_set():
                    result=dict(status='stopped')
                elif time.monotonic()>=deadline:
                    result=dict(status='audit_timeout')
        except Exception:
            result=dict(status='stopped' if self.stopping.is_set() else 'audit_error')
        result['seconds']=round(time.monotonic()-started,6)
        self.last_audit=result
        self.audits+=1
        # A family change is an expected rebuild condition, already forcing fallback.
        # All other incomplete or failed audits latch the conventional search.
        if result['status'] not in ('ok','rebuild_required','stopped'):
            self.fail()
        return result

    def run(self):
        next_audit=time.monotonic()+self.audit_interval
        while not self.stopping.is_set() and not _DISABLED.is_set():
            try:
                if time.monotonic()>=next_audit:
                    self.periodic_check()
                    next_audit=time.monotonic()+self.audit_interval
                if not self.stopping.is_set() and not _DISABLED.is_set():
                    self.processed+=self.step()
            except sqlite3.Error as exc:
                code=getattr(exc,'sqlite_errorcode',None)
                if isinstance(code,int) and (code & 255) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                    self.busy+=1
                else:
                    self.fail()
            except Exception:
                self.fail()
            self.stopping.wait(self.interval)

    def fail(self):
        self.error=True
        _DISABLED.set()
        logging.getLogger(__name__).warning('FTS5 lab worker stopped; conventional catalogue search retained')
        self.stopping.set()

    def start(self):
        if self.thread is not None:
            raise RuntimeError('worker already started')
        self.thread=threading.Thread(target=self.run,name='erp360-fts-lab',daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=10)
            if self.thread.is_alive():
                self.fail()
                raise RuntimeError('lab worker failed to stop')

def audit_catalogue(c, join, body):
    """Explicit read-snapshot audit of derived content against source tables.
    Requires a fresh connection, caller-owned read transaction, erp_fold registered.
    Dirty IDs are deliberately excluded: they are handled by exact query fallback.
    This is not a replacement for FTS5's own structural integrity check.
    """
    if not c.in_transaction:
        raise ValueError('audit requires explicit read transaction')
    try:
        state=c.execute('SELECT rebuild,version FROM lab_search_state WHERE id=1').fetchone()
        if state is None or state[1]!=_VERSION or not intact_triggers(c):
            raise sqlite3.DatabaseError('invalid lab index metadata')
        dirty=c.execute('SELECT COUNT(*) FROM lab_search_dirty').fetchone()[0]
        if state[0]:
            return dict(status='rebuild_required',dirty=dirty,checked=False)
        # Exact byte comparison also handles NUL-containing normalized strings.
        missing_or_stale=c.execute(
            'SELECT COUNT(*) '+join+
            ' LEFT JOIN lab_search_fts idx ON idx.rowid=p.id'
            ' WHERE NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=p.id)'
            ' AND (idx.rowid IS NULL OR CAST(idx.body AS BLOB) IS NOT CAST('+body+' AS BLOB))'
        ).fetchone()[0]
        orphan=c.execute(
            'SELECT COUNT(*) FROM lab_search_fts idx'
            ' WHERE NOT EXISTS (SELECT 1 FROM products p WHERE p.id=idx.rowid)'
            ' AND NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=idx.rowid)'
        ).fetchone()[0]
        nul_missing=c.execute(
            'SELECT COUNT(*) '+join+
            ' WHERE instr('+body+',char(0))>0'
            ' AND NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=p.id)'
            ' AND NOT EXISTS (SELECT 1 FROM lab_search_nul n WHERE n.id=p.id)'
        ).fetchone()[0]
        nul_extra=c.execute(
            'SELECT COUNT(*) FROM lab_search_nul n'
            ' WHERE NOT EXISTS (SELECT 1 FROM lab_search_dirty d WHERE d.id=n.id)'
            ' AND NOT EXISTS (SELECT 1 '+join+' WHERE p.id=n.id AND instr('+body+',char(0))>0)'
        ).fetchone()[0]
        result=dict(status='ok',checked=True,dirty=dirty,missing_or_stale=missing_or_stale,
                    orphan=orphan,nul_missing=nul_missing,nul_extra=nul_extra)
        if any((missing_or_stale,orphan,nul_missing,nul_extra)):
            result['status']='inconsistent'
            _DISABLED.set()
            logging.getLogger(__name__).warning('FTS5 lab content mismatch; acceleration disabled')
        return result
    except sqlite3.DatabaseError:
        _DISABLED.set()
        logging.getLogger(__name__).warning('FTS5 lab content audit failed; acceleration disabled')
        return dict(status='audit_error',checked=False)

def startup_check(worker, max_seconds=15):
    """Lab-only bounded startup gate; no rebuild, repair or automatic re-enable.
    A single fresh transaction holds the writer lock for a consistent audit.
    On a busy database, timeout or mismatch, the conventional search remains active.
    """
    if _DISABLED.is_set():
        return dict(status='latched')
    deadline=time.monotonic()+max_seconds
    try:
        with worker.connection() as c:
            c.set_progress_handler(lambda: int(time.monotonic()>=deadline),1000)
            try:
                c.execute('BEGIN IMMEDIATE')
                if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lab_search_state'").fetchone():
                    result=dict(status='not_installed')
                elif c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                    result=dict(status='structural_error')
                elif c.execute('PRAGMA foreign_key_check').fetchone() is not None:
                    result=dict(status='foreign_key_error')
                else:
                    result=audit_catalogue(c,worker.join,worker.body)
                    if result['status']=='ok':
                        c.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")
                        result['fts_integrity']=True
                if time.monotonic()>=deadline:
                    result=dict(status='audit_timeout')
            finally:
                c.set_progress_handler(None,0)
                c.rollback()
    except Exception:
        result=dict(status='audit_error')
    if result['status']!='ok':
        _DISABLED.set()
        logging.getLogger(__name__).warning('FTS5 lab startup check failed or unavailable; conventional catalogue search retained')
    return result

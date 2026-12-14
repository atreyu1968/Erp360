"""Opt-in FTS5 API laboratory. No automatic migration or production installation."""
import logging
import sqlite3
import threading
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

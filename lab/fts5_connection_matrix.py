"""Disposable FTS5 diagnostics; never accepts a path to an existing database."""
import argparse
import contextlib
import json
from pathlib import Path
import platform
import sqlite3
import tempfile


def connect(path, readonly=False):
    target = path.as_uri() + '?mode=ro' if readonly else str(path)
    return contextlib.closing(sqlite3.connect(target, uri=readonly, isolation_level=None, timeout=5))


def integrity(c):
    return [r[0] for r in c.execute('PRAGMA integrity_check')]


def special_check(c):
    try:
        c.execute("INSERT INTO f(f) VALUES('integrity-check')")
        return True
    except sqlite3.DatabaseError:
        return False


def run():
    report = dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                  platform=platform.system(), long_lived=[], fresh=[], production_ready=False)
    with tempfile.TemporaryDirectory(prefix='erp360-fts-matrix-') as td:
        root = Path(td).resolve()
        for i in range(5):
            path = root / ('old-%d.db' % i)
            with connect(path) as a, connect(path) as b:
                assert a.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
                a.execute("CREATE VIRTUAL TABLE f USING fts5(body, tokenize='trigram case_sensitive 1')")
                a.execute("INSERT INTO f VALUES('abc def')")
                assert integrity(a) == ['ok']
                b.execute("INSERT INTO f VALUES('ghi jkl')")
                before = integrity(a)
                with connect(path) as c:
                    fresh = integrity(c)
                    valid = special_check(c)
                match = a.execute("SELECT rowid FROM f WHERE f MATCH 'ghi'").fetchall()
                after = integrity(a)
                report['long_lived'].append(dict(before=before, fresh=fresh, special=valid,
                                                  match_ok=match == [(2,)], after=after))
        path = root / 'fresh.db'
        with connect(path) as c:
            assert c.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
            c.execute("CREATE VIRTUAL TABLE f USING fts5(body, tokenize='trigram case_sensitive 1')")
        for i in range(1, 41):
            with connect(path) as writer:
                writer.execute('BEGIN IMMEDIATE')
                writer.execute('INSERT INTO f(rowid,body) VALUES(?,?)', (i, 'item-%05d' % i))
                if i > 1:
                    writer.execute('DELETE FROM f WHERE rowid=?', (i-1,))
                writer.commit()
            with connect(path, readonly=True) as reader:
                checked = integrity(reader)
                actual = reader.execute('SELECT rowid FROM f WHERE f MATCH ?', ('"item-%05d"' % i,)).fetchall()
            with connect(path) as auditor:
                valid = special_check(auditor)
            report['fresh'].append(dict(iteration=i, integrity=checked, special=valid, match_ok=actual == [(i,)]))
        copy = root / 'copy.db'
        with connect(path, readonly=True) as src, connect(copy) as dest:
            src.backup(dest)
        with connect(copy, readonly=True) as c:
            report['backup_ok'] = integrity(c) == ['ok'] and c.execute("SELECT rowid FROM f WHERE f MATCH 'item'").fetchall() == [(40,)]
        # Negative control: deliberately damage ONLY a separate disposable FTS shadow table.
        damaged = root / 'negative.db'
        with connect(damaged) as c:
            c.execute("CREATE VIRTUAL TABLE f USING fts5(body, tokenize='trigram case_sensitive 1')")
            c.execute("INSERT INTO f VALUES('abc def ghi')")
            assert integrity(c) == ['ok']
            assert c.execute('DELETE FROM f_data WHERE id>10').rowcount > 0
        with connect(damaged) as c:
            try:
                structural = integrity(c) != ['ok']
            except sqlite3.DatabaseError:
                structural = True
            report['negative_control_detected'] = structural and not special_check(c)
    report['long_lived_anomalies'] = sum(r['before'] != ['ok'] for r in report['long_lived'])
    report['fresh_pass'] = sum(r['integrity'] == ['ok'] and r['special'] and r['match_ok'] for r in report['fresh'])
    report['diagnostic_pass'] = (report['fresh_pass'] == 40 and report['backup_ok'] and report['negative_control_detected']
        and all(r['fresh'] == ['ok'] and r['special'] and r['match_ok'] and r['after'] == ['ok'] for r in report['long_lived']))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run()
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('fresh','long_lived')}, indent=2))
    raise SystemExit(0 if result['diagnostic_pass'] else 1)

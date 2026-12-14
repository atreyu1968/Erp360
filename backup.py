"""Standalone consistent SQLite backup; publishes only completed copies."""
from datetime import datetime
from pathlib import Path
from contextlib import closing
import sqlite3
import os
import sys
import tempfile

src = Path(sys.argv[1]) if len(sys.argv)>1 else Path('data/erp.sqlite3')
if not src.is_file():
    raise SystemExit(f'Base no encontrada: {src}')
folder = Path('backups'); folder.mkdir(mode=0o700, exist_ok=True)
if folder.is_symlink():raise SystemExit('La carpeta de copias no puede ser un enlace simbólico')
dest = folder / ('erp-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.sqlite3')
with tempfile.TemporaryDirectory(prefix='erp360-backup-',dir=folder) as tmp:
    stage=Path(tmp)/'copy.pending'
    fd=os.open(stage,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True)) as a, closing(sqlite3.connect(stage)) as b:
        a.backup(b)
        if b.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or b.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('La copia no supera la comprobación de integridad')
    with stage.open('r+b') as f:os.fsync(f.fileno())
    if os.name=='nt':os.rename(stage,dest)
    else:
        os.link(stage,dest)
        stage.unlink()
print(f'Copia verificada: {dest}')

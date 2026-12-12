"""Copia consistente de SQLite usando la API de backup."""
from datetime import datetime
from pathlib import Path
import sqlite3
import os
import sys

src = Path(sys.argv[1]) if len(sys.argv)>1 else Path('data/erp.sqlite3')
if not src.is_file():
    raise SystemExit(f'Base no encontrada: {src}')
folder = Path('backups'); folder.mkdir(mode=0o700, exist_ok=True)
dest = folder / ('erp-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.sqlite3')
fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600); os.close(fd)
try:
    with sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True) as a, sqlite3.connect(dest) as b:
        a.backup(b)
        if b.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('La copia no supera la comprobación de integridad')
except BaseException:
    dest.unlink(missing_ok=True); raise
print(f'Copia verificada: {dest}')

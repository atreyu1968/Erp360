"""GUI render smoke under a disposable virtual display; no real keys or customers."""
import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tkinter as tk
from licensing_issuer import registry
from licensing_issuer.gui import Console
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'registry.sqlite3'
    registry.initialize(path)
    c=registry.add_customer(path,'Cliente de prueba')
    ident=registry.register_license(path,Ed25519PrivateKey.generate(),c,'professional','2026-01-01',None)
    root=tk.Tk()
    try:
        ui=Console(root,path);root.update()
        assert c in ui.cust_table.get_children()
        assert ident in ui.lic_table.get_children()
        assert len(ui.events.get_children())==2
        ui.refresh();root.update()
        assert ident in ui.lic_table.get_children()
        print('Licensing Center: desktop rendered, customer, license and events listed')
    finally:root.destroy()

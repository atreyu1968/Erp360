#!/usr/bin/env python3
"""Pilot graphical controller; never opens an unverified HTTP endpoint."""
import subprocess
import tkinter as tk
from tkinter import messagebox
import os
UNIT = "erp360-local.service"
def control(action):
    if action not in ("start","stop","show"):
        raise ValueError(action)
    args=["systemctl","--user",action,UNIT]
    if action=="show":
        args += ["--property=ActiveState","--value"]
    return subprocess.run(args,capture_output=True,text=True,timeout=35)
def main():
    if os.getuid()==0:
        raise SystemExit("Ejecutar como usuario normal")
    root=tk.Tk()
    root.title("ERP360 | Control local")
    root.configure(bg="#062B50")
    status=tk.StringVar(value="Consultando estado...")
    tk.Label(root,text="ERP360 Business Suite",bg="#062B50",fg="white",font=("Sans",18,"bold")).pack(padx=24,pady=16)
    tk.Label(root,textvariable=status,bg="#062B50",fg="white").pack(pady=8)
    def refresh():
        try:
            r=control("show")
            status.set({"active":"Servicio activo","inactive":"Servicio detenido","failed":"Servicio con errores"}.get(r.stdout.strip(),"Estado no disponible") if r.returncode==0 else "Estado no disponible")
        except (OSError,subprocess.TimeoutExpired):
            status.set("Estado no disponible")
    def act(action):
        try:
            r=control(action)
            if r.returncode: messagebox.showerror("ERP360","No se pudo completar la operación.")
        except (OSError,subprocess.TimeoutExpired):
            messagebox.showerror("ERP360","Servicio no disponible.")
        refresh()
    for label,action in [("Iniciar servidor","start"),("Detener servidor","stop")]:
        tk.Button(root,text=label,command=lambda a=action:act(a),width=28).pack(pady=5)
    tk.Button(root,text="Actualizar estado",command=refresh,width=28).pack(pady=5)
    tk.Label(root,text="Piloto: acceso web pendiente de verificar",bg="#062B50",fg="white").pack(padx=20,pady=15)
    refresh()
    root.mainloop()
if __name__=="__main__":
    main()

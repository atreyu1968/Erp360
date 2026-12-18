#!/usr/bin/env python3
"""Pilot graphical controller; never opens an unverified HTTP endpoint."""
import subprocess
import tkinter as tk
from tkinter import messagebox
import os
import threading
import queue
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
    results=queue.Queue()
    buttons=[]
    busy=False
    def worker(action):
        try:
            error=False
            if action!="show":
                error=control(action).returncode!=0
            r=control("show")
            state={"active":"Servicio activo","inactive":"Servicio detenido","failed":"Servicio con errores"}.get(r.stdout.strip(),"Estado no disponible") if r.returncode==0 else "Estado no disponible"
            results.put((state,error))
        except (OSError,subprocess.TimeoutExpired):
            results.put(("Estado no disponible",True))
    def poll():
        nonlocal busy
        try:
            state,error=results.get_nowait()
        except queue.Empty:
            root.after(100,poll)
            return
        busy=False
        status.set(state)
        for button in buttons: button.config(state="normal")
        if error: messagebox.showerror("ERP360","No se pudo completar la operación.")
    def act(action):
        nonlocal busy
        if busy: return
        busy=True
        status.set("Operación en curso...")
        for button in buttons: button.config(state="disabled")
        threading.Thread(target=worker,args=(action,),daemon=True).start()
        root.after(100,poll)
    for label,action in [("Iniciar servidor","start"),("Detener servidor","stop"),("Actualizar estado","show")]:
        button=tk.Button(root,text=label,command=lambda a=action:act(a),width=28)
        button.pack(pady=5)
        buttons.append(button)
    tk.Label(root,text="Piloto: acceso web pendiente de verificar",bg="#062B50",fg="white").pack(padx=20,pady=15)
    act("show")
    root.mainloop()
if __name__=="__main__":
    main()

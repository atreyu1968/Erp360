"""Local graphical Update Center laboratory. No installation or rollback publication."""
import argparse
import os
import queue
import threading
from pathlib import Path

import deploy
import update_center as u
import update_store as s
import update_staging as g
import update_download as d
import update_authenticode as a
import update_preparation as p
import update_business_validation as v
import update_migration_plan as m
import update_rollback as r

FLAG='update-ui-lab.json'
FLAG_BYTES=b'{"synthetic_only":true}'
# Explicit action and argument allowlist; no generic command runner.
FIELDS={
    'status':set(),
    'stage':{'manifest','folder','edition'},
    'download':{'origin','edition'},
    'recheck':{'stage_id'},
    'publisher':{'stage_id','publisher_sha256'},
    'prepare':{'stage_id'},
    'validate':{'preparation_id'},
    'plan':{'preparation_id','plan'},
    'checkpoint':{'preparation_id'},
    'rehearse':{'checkpoint_id'},
}
LABELS={
    'status':'Consultar estado',
    'stage':'Preparar paquete local',
    'download':'Descargar mediante HTTPS',
    'recheck':'Revalidar paquete',
    'publisher':'Comprobar editor Windows',
    'prepare':'Crear copias preventivas',
    'validate':'Validar empresa y RRHH',
    'plan':'Ensayar plan firmado',
    'checkpoint':'Crear punto de retorno',
    'rehearse':'Ensayar recuperación',
}
# Intentionally exclude paths, keys, business record details and arbitrary output.
REPORT_FIELDS={
    'installed_version':'Versión instalada','installed_schema':'Esquema instalado',
    'target_version':'Versión destino','target_schema':'Esquema destino',
    'version':'Versión de paquete','sequence':'Secuencia',
    'observed_sequence':'Secuencia observada','stage_id':'Preparación del paquete',
    'preparation_id':'Preparación de datos','checkpoint_id':'Punto de retorno',
    'manifest_verified':'Manifiesto verificado','package_hash_verified':'Integridad del paquete',
    'authenticode_verified':'Authenticode','timestamp_certificate_present':'Certificado de sello presente',
    'sqlite_integrity_verified':'Integridad SQLite','business_integrity_verified':'Integridad empresarial',
    'hr_recovery_verified':'Recuperación RRHH','signed_plan_verified':'Plan firmado',
    'declarative_rehearsal_executed':'Ensayo declarativo','checkpoint_verified':'Punto verificado',
    'rollback_rehearsed':'Retorno ensayado','preserved_tables':'Tablas conservadas',
    'preserved_rows':'Filas conservadas','pending':'Instalación interrumpida',
    'trust_initialized':'Confianza configurada','installation_authorized':'Instalación autorizada',
    'production_migration_verified':'Migración comercial verificada',
}
def require_lab(root):
    root=s.root_path(root)
    if u.read_small(root/FLAG)!=FLAG_BYTES:
        raise u.UpdateError('Interfaz reservada a instalaciones sintéticas')
    return root

def status(root):
    with s.maintenance(root) as root:
        pending=os.path.lexists(root/deploy.INSTALL_PENDING)
        result={'pending':pending,'installation_authorized':False}
        if pending:
            return result
        version,schema=s.installation(root)
        result.update(installed_version=version,installed_schema=schema)
        if os.path.lexists(root/s.STATE):
            state,_=s.load(root)
            result.update(trust_initialized=True,observed_sequence=state['sequence'])
        else:
            result['trust_initialized']=False
        return result

def run_action(root,action,args,*,confirmed=False,today=None):
    if action not in FIELDS or not isinstance(args,dict) or set(args)!=FIELDS[action]:
        raise u.UpdateError('Acción o argumentos no admitidos')
    root=require_lab(root)
    if action=='status':
        return status(root)
    if confirmed is not True:
        raise u.UpdateError('Confirmación requerida')
    if not all(isinstance(value,str) and value.strip() for value in args.values()):
        raise u.UpdateError('Completa los campos')
    if action=='stage':
        result=g.stage(root,Path(args['manifest']),Path(args['folder']),args['edition'],confirm=True,today=today)
    elif action=='download':
        result=d.download(root,args['origin'],args['edition'],confirm=True,today=today)
    elif action=='recheck':
        result=g.recheck(root,args['stage_id'],today=today)
    elif action=='publisher':
        result=a.verify(root,args['stage_id'],args['publisher_sha256'],confirm=True,today=today)
    elif action=='prepare':
        result=p.prepare(root,args['stage_id'],confirm=True,today=today)
    elif action=='validate':
        result=v.validate(root,args['preparation_id'],confirm=True,today=today)
    elif action=='plan':
        result=m.rehearse(root,args['preparation_id'],Path(args['plan']),confirm=True,today=today)
    elif action=='checkpoint':
        result=r.create(root,args['preparation_id'],confirm=True,today=today)
    elif action=='rehearse':
        result=r.rehearse(root,args['checkpoint_id'],confirm=True)
    else:
        raise u.UpdateError('Acción no admitida')
    if result.get('installation_authorized') is not False:
        raise u.UpdateError('Resultado de laboratorio no admitido')
    return result

def report_lines(result):
    lines=[]
    for field,label in REPORT_FIELDS.items():
        value=result.get(field)
        if type(value) is bool:
            value='Sí' if value else 'No'
        elif type(value) is int:
            value=str(value)
        elif not isinstance(value,str) or len(value)>160 or '\n' in value or '\r' in value:
            continue
        lines.append(label+': '+value)
    return lines

def build_window(window,root,*,runner=run_action):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    window.title('ERP360 Local · Update Center')
    window.geometry('920x740')
    window.minsize(800,660)
    window.configure(background='#f3f5fa')
    style=ttk.Style(window)
    style.configure('TButton',padding=7)
    style.configure('UpdateTitle.TLabel',font=('Segoe UI',22,'bold'),foreground='#6259e8')
    content=ttk.Frame(window,padding=18)
    content.pack(fill='both',expand=True)
    ttk.Label(content,text='ERP360  /  Update Center',style='UpdateTitle.TLabel').pack(anchor='w')
    ttk.Label(content,text='LABORATORIO · SOLO DATOS FICTICIOS · ERP360 DETENIDO',
              font=('Segoe UI',10,'bold')).pack(anchor='w',pady=(4,4))
    ttk.Label(content,text='No instala, no inicia servicios y no publica retornos. La confianza inicial se configura fuera de esta interfaz.',
              wraplength=800).pack(anchor='w',pady=(0,12))
    summary=tk.StringVar(value='Consulta el estado antes de comenzar.')
    ttk.Label(content,textvariable=summary,wraplength=800).pack(anchor='w',pady=(0,8))
    tabs=ttk.Notebook(content)
    tabs.pack(fill='x')
    variables={key:tk.StringVar(value='offline' if key=='edition' else '') for key in
               ('manifest','folder','edition','origin','stage_id','publisher_sha256','preparation_id','plan','checkpoint_id')}
    controls=[]
    buttons={}
    jobs=queue.Queue()
    busy=False
    def tab(title):
        frame=ttk.Frame(tabs,padding=12)
        tabs.add(frame,text=title)
        frame.columnconfigure(1,weight=1)
        return frame
    def field(frame,row,key,label,browse=None):
        ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w',padx=(0,8),pady=4)
        if key=='edition':
            widget=ttk.Combobox(frame,textvariable=variables[key],values=sorted(u.EDITIONS),state='readonly')
        else:
            widget=ttk.Entry(frame,textvariable=variables[key])
        widget.grid(row=row,column=1,sticky='ew',pady=4)
        if browse:
            def choose():
                value=filedialog.askdirectory(parent=window) if browse=='folder' else filedialog.askopenfilename(parent=window,filetypes=[('JSON','*.json'),('Todos','*')])
                if value:
                    variables[key].set(value)
            b=ttk.Button(frame,text='Examinar…',command=choose)
            b.grid(row=row,column=2,padx=(8,0));controls.append((b,'normal'))
        controls.append((widget,'readonly' if key=='edition' else 'normal'))
    def action(frame,row,key):
        b=ttk.Button(frame,text=LABELS[key],command=lambda:launch(key))
        b.grid(row=row,column=0,columnspan=3,sticky='ew',pady=4)
        buttons[key]=b
        controls.append((b,'normal'))
    local=tab('1 · Paquetes')
    field(local,0,'manifest','Manifiesto firmado','file')
    field(local,1,'folder','Carpeta de paquetes','folder')
    field(local,2,'edition','Edición')
    action(local,3,'stage')
    field(local,4,'origin','Origen HTTPS autorizado')
    action(local,5,'download')
    verify=tab('2 · Verificación')
    field(verify,0,'stage_id','Identificador del paquete')
    action(verify,1,'recheck')
    field(verify,2,'publisher_sha256','Huella externa del editor')
    action(verify,3,'publisher')
    backups=tab('3 · Copias y migración')
    field(backups,0,'stage_id','Identificador del paquete')
    action(backups,1,'prepare')
    field(backups,2,'preparation_id','Identificador de las copias')
    action(backups,3,'validate')
    field(backups,4,'plan','Plan de migración firmado','file')
    action(backups,5,'plan')
    recovery=tab('4 · Recuperación')
    field(recovery,0,'preparation_id','Identificador de las copias')
    action(recovery,1,'checkpoint')
    field(recovery,2,'checkpoint_id','Identificador de retorno')
    action(recovery,3,'rehearse')
    disabled=ttk.Frame(content);disabled.pack(fill='x',pady=8)
    for label in ('Instalar actualización','Publicar rollback'):
        ttk.Button(disabled,text=label,state='disabled').pack(side='left',expand=True,fill='x',padx=3)
    ttk.Label(content,text='Registro de comprobaciones · sin datos de negocio').pack(anchor='w')
    log=tk.Text(content,height=9,wrap='word',state='disabled',background='#17243d',foreground='#edf1fa')
    log.pack(fill='both',expand=True)
    footer=ttk.Frame(content);footer.pack(fill='x',pady=(8,0))
    action(footer,0,'status')
    footer.columnconfigure(0,weight=1)
    def append(text):
        log.configure(state='normal')
        log.insert('end',text+'\n');log.see('end')
        log.configure(state='disabled')
    def set_busy(value):
        nonlocal busy
        busy=value
        for widget,normal in controls:
            widget.configure(state='disabled' if value else normal)
    def launch(key):
        if busy:
            return
        args={k:variables[k].get().strip() for k in FIELDS[key]}
        if any(not value for value in args.values()):
            messagebox.showwarning('ERP360','Completa los campos requeridos.',parent=window);return
        if key!='status':
            prompt='Solo datos ficticios. Confirma que el servidor está detenido y que autorizas esta comprobación.'
            if key=='download':
                prompt+=' Origen: '+args['origin']
            if not messagebox.askyesno('ERP360 · Confirmar',prompt,parent=window,default='no'):
                return
        set_busy(True);summary.set('En curso: '+LABELS[key])
        append(LABELS[key])
        def worker():
            try:
                result=runner(root,key,args,confirmed=True)
                jobs.put(('ok',result))
            except Exception:
                jobs.put(('error',None))
        threading.Thread(target=worker,daemon=True).start()
    def poll():
        try:
            kind,result=jobs.get_nowait()
        except queue.Empty:
            pass
        else:
            set_busy(False)
            if kind=='ok':
                for key in ('stage_id','preparation_id','checkpoint_id'):
                    if isinstance(result.get(key),str):
                        variables[key].set(result[key])
                append('\n'.join(report_lines(result)))
                summary.set('Comprobación finalizada. No se autoriza instalar.')
            else:
                append('Operación rechazada. Revisa instalación, bloqueo, confianza, campos y clave externa en entorno autorizado.')
                summary.set('Comprobación no superada.')
        window.after(100,poll)
    def close():
        if busy:
            messagebox.showwarning('ERP360','Espera a que termine la comprobación.',parent=window)
        else:
            window.destroy()
    window.protocol('WM_DELETE_WINDOW',close)
    window.after(100,poll)
    return {'buttons':buttons,'variables':variables,'log':log,'summary':summary}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    args=parser.parse_args()
    try:
        root=require_lab(args.target)
    except (OSError,ValueError,RuntimeError):
        parser.exit(1,'Update Center solo está disponible en instalaciones sintéticas autorizadas.\n')
    import tkinter as tk
    window=tk.Tk()
    build_window(window,root)
    window.mainloop()
    return 0

if __name__=='__main__':
    raise SystemExit(main())

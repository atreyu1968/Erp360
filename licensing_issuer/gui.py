"""Publisher-only desktop console. The OS account controls access."""
import argparse
import datetime as dt
import sqlite3
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from license_verify import EDITIONS,date_value
from licensing_issuer import registry,issuer

LABELS={'trial':'Evaluación','desktop':'Local Desktop','professional':'Local Professional','server':'Local Server'}

def license_state(item,today=None):
    today=today or dt.datetime.now(dt.timezone.utc).date()
    if date_value(item['not_before'])>today:return 'Futura'
    if item['expires_on'] and date_value(item['expires_on'])<today:return 'Caducada'
    return 'Vigente en fecha'

class Console:
    def __init__(self,window,path=None):
        self.window=window;self.path=None;self.customers={};self.licenses={}
        window.title('ERP360 Licensing Center · experimental')
        window.geometry('1120x730');window.minsize(820,590)
        style=ttk.Style(window)
        style.configure('Title.TLabel',font=('Segoe UI',22,'bold'))
        style.configure('Treeview',rowheight=27)
        header=ttk.Frame(window,padding=16);header.pack(fill='x')
        ttk.Label(header,text='ERP360  /  LICENSING CENTER',style='Title.TLabel').pack(anchor='w')
        ttk.Label(header,text='Emisor exclusivo · Registro local · Sin restricciones en los clientes').pack(anchor='w')
        top=ttk.Frame(window,padding=(16,0));top.pack(fill='x')
        ttk.Button(top,text='Abrir registro',command=self.open_db).pack(side='left')
        ttk.Button(top,text='Crear registro',command=self.new_db).pack(side='left',padx=5)
        ttk.Button(top,text='Generar claves',command=self.keys).pack(side='left')
        self.location=tk.StringVar(value='Ningún registro abierto')
        ttk.Label(top,textvariable=self.location,wraplength=550).pack(side='left',padx=10)
        tabs=ttk.Notebook(window);tabs.pack(fill='both',expand=True,padx=16,pady=12)
        cust=ttk.Frame(tabs,padding=12);lic=ttk.Frame(tabs,padding=12);hist=ttk.Frame(tabs,padding=12)
        tabs.add(cust,text='Clientes');tabs.add(lic,text='Licencias');tabs.add(hist,text='Historial')
        self.cust_table=self.table(cust,[('name','Cliente',260),('id','Identificador',250),('created','Alta UTC',190)])
        ttk.Button(cust,text='Nuevo cliente',command=self.add).pack(anchor='w',pady=8)
        self.lic_table=self.table(lic,[('customer','Cliente',150),('edition','Edición',125),('start','Desde',90),('end','Hasta',90),('state','Estado temporal',115),('id','Identificador',210)])
        actions=ttk.Frame(lic);actions.pack(fill='x',pady=8)
        for label,fn in [('Emitir licencia',self.issue),('Renovar seleccionada',lambda:self.issue(True)),('Exportar seleccionada',self.export),('Actualizar',self.refresh)]:
            ttk.Button(actions,text=label,command=fn).pack(side='left',padx=(0,6))
        self.events=self.table(hist,[('kind','Operación',150),('subject','Identificador',300),('date','Fecha UTC',230)])
        self.status=tk.StringVar(value='Seleccione o cree un registro en un directorio protegido.')
        ttk.Label(window,textvariable=self.status,wraplength=1000,padding=(16,0,16,12)).pack(fill='x')
        if path:self.use_db(path)

    def table(self,parent,columns):
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True)
        tree=ttk.Treeview(frame,columns=[c[0] for c in columns],show='headings',selectmode='browse')
        for key,label,width in columns:
            tree.heading(key,text=label);tree.column(key,width=width,minwidth=60)
        v=ttk.Scrollbar(frame,orient='vertical',command=tree.yview)
        h=ttk.Scrollbar(frame,orient='horizontal',command=tree.xview)
        tree.configure(yscrollcommand=v.set,xscrollcommand=h.set)
        tree.grid(row=0,column=0,sticky='nsew');v.grid(row=0,column=1,sticky='ns');h.grid(row=1,column=0,sticky='ew')
        frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        return tree

    def error(self,exc):
        messagebox.showerror('ERP360 Licensing',str(exc),parent=self.window)

    def use_db(self,path):
        try:
            candidate=Path(path).resolve()
            registry.list_customers(candidate)
            self.path=candidate;self.location.set(str(candidate));self.refresh()
        except (OSError,ValueError,sqlite3.Error) as exc:self.error(exc)

    def open_db(self):
        path=filedialog.askopenfilename(parent=self.window,title='Abrir registro comercial',filetypes=[('SQLite','*.sqlite3'),('Todos','*')])
        if path:self.use_db(path)

    def new_db(self):
        path=filedialog.asksaveasfilename(parent=self.window,title='Nuevo registro (no sobrescribe)',defaultextension='.sqlite3')
        if not path:return
        try:registry.initialize(path);self.use_db(path)
        except (OSError,ValueError,sqlite3.Error) as exc:self.error(exc)

    def require_db(self):
        if self.path is None:
            messagebox.showinfo('ERP360','Abra primero un registro comercial.',parent=self.window)
            return False
        return True

    def refresh(self):
        if not self.require_db():return
        try:
            self.customers={row['id']:row for row in registry.list_customers(self.path)}
            self.licenses={row['id']:row for row in registry.list_licenses(self.path)}
            with registry.connect(self.path) as c:
                events=list(c.execute('SELECT kind,subject,created_at FROM events ORDER BY id DESC'))
            for tree in (self.cust_table,self.lic_table,self.events):
                for i in tree.get_children():tree.delete(i)
            for i,c in self.customers.items():
                self.cust_table.insert('','end',iid=i,values=(c['name'],i,c['created_at']))
            for i,l in self.licenses.items():
                self.lic_table.insert('','end',iid=i,values=(self.customers[l['customer_id']]['name'],LABELS.get(l['edition'],l['edition']),l['not_before'],l['expires_on'] or 'Sin vencimiento',license_state(l),i))
            for e in events:self.events.insert('','end',values=tuple(e))
            self.status.set(f'{len(self.customers)} clientes · {len(self.licenses)} licencias. Estado por fechas; no implica activación o revocación.')
        except (OSError,ValueError,KeyError,sqlite3.Error) as exc:self.error(exc)

    def add(self):
        if not self.require_db():return
        name=simpledialog.askstring('Nuevo cliente','Nombre comercial (máximo 150 caracteres)',parent=self.window)
        if name is None:return
        try:registry.add_customer(self.path,name);self.refresh()
        except (OSError,ValueError,sqlite3.Error) as exc:self.error(exc)

    def keys(self):
        if not messagebox.askyesno('Custodia de claves','Genere las claves en una carpeta privada fuera del repositorio y de la distribución. ¿Continuar?',parent=self.window):return
        private=filedialog.asksaveasfilename(parent=self.window,title='Clave privada cifrada (no sobrescribe)',defaultextension='.pem')
        if not private:return
        public=filedialog.asksaveasfilename(parent=self.window,title='Clave pública (no sobrescribe)',defaultextension='.pem')
        if not public:return
        phrase=simpledialog.askstring('Protección','Frase de protección (mínimo 16 bytes)',show='*',parent=self.window)
        if phrase is None:return
        repeat=simpledialog.askstring('Protección','Repita la frase',show='*',parent=self.window)
        if repeat is None:return
        try:
            if phrase!=repeat:raise ValueError('Las frases no coinciden')
            issuer.generate_key(private,public,phrase.encode('utf-8'))
            messagebox.showinfo('ERP360','Claves generadas. Conserve la privada cifrada; distribuya únicamente la pública.',parent=self.window)
        except (OSError,ValueError,TypeError) as exc:self.error(exc)

    def issue(self,renew=False):
        if not self.require_db():return
        if not self.customers:
            messagebox.showinfo('ERP360','Cree primero un cliente.',parent=self.window);return
        previous=None
        if renew:
            selected=self.lic_table.selection()
            if not selected:
                messagebox.showinfo('Renovar','Seleccione una licencia.',parent=self.window);return
            previous=self.licenses[selected[0]]
            if previous['expires_on'] is None:
                self.error(ValueError('Una licencia perpetua no requiere renovación'));return
        dialog=tk.Toplevel(self.window);dialog.title('Renovar licencia' if renew else 'Emitir licencia')
        dialog.transient(self.window);dialog.grab_set()
        body=ttk.Frame(dialog,padding=20);body.pack(fill='both',expand=True)
        choices=[f"{c['name']} [{i}]" for i,c in self.customers.items()]
        mapping=dict(zip(choices,self.customers))
        customer=tk.StringVar(value=next((x for x in choices if previous and mapping[x]==previous['customer_id']),choices[0]))
        edition=tk.StringVar(value=previous['edition'] if previous else 'professional')
        today=dt.datetime.now(dt.timezone.utc).date()
        start=tk.StringVar(value=(date_value(previous['expires_on'])+dt.timedelta(days=1)).isoformat() if previous else today.isoformat())
        end=tk.StringVar();keyfile=tk.StringVar()
        def field(label,var,row):
            ttk.Label(body,text=label).grid(row=row,column=0,sticky='w',pady=5)
            ttk.Entry(body,textvariable=var,width=50).grid(row=row,column=1,sticky='ew',pady=5)
        ttk.Label(body,text='Cliente').grid(row=0,column=0,sticky='w')
        ttk.Combobox(body,textvariable=customer,values=choices,state='disabled' if renew else 'readonly',width=52).grid(row=0,column=1,sticky='ew')
        ttk.Label(body,text='Edición').grid(row=1,column=0,sticky='w')
        ttk.Combobox(body,textvariable=edition,values=sorted(EDITIONS),state='readonly').grid(row=1,column=1,sticky='ew')
        field('Válida desde (AAAA-MM-DD)',start,2);field('Vence (vacío = perpetua)',end,3)
        field('Clave privada cifrada',keyfile,4)
        def select_key():
            selected=filedialog.askopenfilename(parent=dialog,title='Seleccionar clave privada',filetypes=[('PEM','*.pem'),('Todos','*')])
            if selected:keyfile.set(selected)
        ttk.Button(body,text='Seleccionar clave…',command=select_key).grid(row=5,column=1,sticky='w',pady=5)
        ttk.Label(body,text='Se guardará la licencia firmada antes de exportarla.',wraplength=450).grid(row=6,column=0,columnspan=2,sticky='w',pady=8)
        def confirm():
            phrase=None
            try:
                if not keyfile.get():raise ValueError('Seleccione la clave privada')
                date_value(start.get())
                if end.get():date_value(end.get())
                if not messagebox.askyesno('Confirmar emisión','¿Registrar una nueva licencia firmada para este cliente?',parent=dialog):return
                phrase=simpledialog.askstring('Clave privada','Frase de protección',show='*',parent=dialog)
                if phrase is None:return
                key=issuer.load_private(keyfile.get(),phrase.encode('utf-8'))
                ident=registry.register_license(self.path,key,mapping[customer.get()],edition.get(),start.get(),end.get() or None,previous['id'] if previous else None)
                dialog.destroy();self.refresh()
                if ident in self.licenses:self.lic_table.selection_set(ident)
                messagebox.showinfo('ERP360','Licencia registrada. Puede exportarla cuando lo necesite.',parent=self.window)
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:messagebox.showerror('ERP360',str(exc),parent=dialog)
            finally:phrase=None
        ttk.Button(body,text='Confirmar emisión',command=confirm).grid(row=7,column=1,sticky='e',pady=8)
        ttk.Button(body,text='Cancelar',command=dialog.destroy).grid(row=7,column=0,sticky='w',pady=8)
        body.columnconfigure(1,weight=1)

    def export(self):
        if not self.require_db():return
        selected=self.lic_table.selection()
        if not selected:
            messagebox.showinfo('Exportar','Seleccione una licencia.',parent=self.window);return
        ident=selected[0]
        dest=filedialog.asksaveasfilename(parent=self.window,title='Exportar licencia (no sobrescribe)',initialfile=ident+'.json',defaultextension='.json')
        if not dest:return
        try:registry.export_license(self.path,ident,dest);messagebox.showinfo('ERP360','Licencia exportada.',parent=self.window)
        except (OSError,ValueError,sqlite3.Error) as exc:self.error(exc)

def main():
    parser=argparse.ArgumentParser(description='ERP360 Licensing Center')
    parser.add_argument('--db',type=Path)
    a=parser.parse_args()
    window=tk.Tk();Console(window,a.db);window.mainloop()
    return 0

if __name__=='__main__':raise SystemExit(main())

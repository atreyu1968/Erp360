"""Company-scoped accounting catalog. Starter PGC template; no journal posting."""
import re
from fastapi import Request,HTTPException

GROUPS={
 '1':'Financiación básica','2':'Activo no corriente','3':'Existencias',
 '4':'Acreedores y deudores por operaciones comerciales','5':'Cuentas financieras',
 '6':'Compras y gastos','7':'Ventas e ingresos','8':'Gastos imputados al patrimonio neto',
 '9':'Ingresos imputados al patrimonio neto'
}
TEMPLATE_VERSION='pgc-general-starter-1'
# Selected common accounts. Not an exhaustive transcription of the PGC.
TEMPLATE_TEXT="""100|Capital social
101|Fondo social
102|Capital
103|Socios por desembolsos no exigidos
110|Prima de emisión o asunción
112|Reserva legal
113|Reservas voluntarias
114|Reservas especiales
118|Aportaciones de socios o propietarios
120|Remanente
121|Resultados negativos de ejercicios anteriores
129|Resultado del ejercicio
130|Subvenciones oficiales de capital
133|Ajustes por valoración en activos financieros a valor razonable con cambios en el patrimonio neto
141|Provisión para impuestos
142|Provisión para otras responsabilidades
143|Provisión por desmantelamiento, retiro o rehabilitación del inmovilizado
170|Deudas a largo plazo con entidades de crédito
171|Deudas a largo plazo
173|Proveedores de inmovilizado a largo plazo
174|Acreedores por arrendamiento financiero a largo plazo
180|Fianzas recibidas a largo plazo
185|Depósitos recibidos a largo plazo
200|Investigación
201|Desarrollo
202|Concesiones administrativas
203|Propiedad industrial
204|Fondo de comercio
205|Derechos de traspaso
206|Aplicaciones informáticas
209|Anticipos para inmovilizaciones intangibles
210|Terrenos y bienes naturales
211|Construcciones
212|Instalaciones técnicas
213|Maquinaria
214|Utillaje
215|Otras instalaciones
216|Mobiliario
217|Equipos para procesos de información
218|Elementos de transporte
219|Otro inmovilizado material
220|Inversiones en terrenos y bienes naturales
221|Inversiones en construcciones
231|Construcciones en curso
233|Maquinaria en montaje
239|Anticipos para inmovilizaciones materiales
250|Inversiones financieras a largo plazo en instrumentos de patrimonio
252|Créditos a largo plazo
260|Fianzas constituidas a largo plazo
280|Amortización acumulada del inmovilizado intangible
281|Amortización acumulada del inmovilizado material
282|Amortización acumulada de las inversiones inmobiliarias
290|Deterioro de valor del inmovilizado intangible
291|Deterioro de valor del inmovilizado material
292|Deterioro de valor de las inversiones inmobiliarias
300|Mercaderías A
301|Mercaderías B
310|Materias primas A
320|Elementos y conjuntos incorporables
321|Combustibles
322|Repuestos
325|Materiales diversos
326|Embalajes
327|Envases
328|Material de oficina
330|Productos en curso A
340|Productos semiterminados A
350|Productos terminados A
360|Subproductos A
390|Deterioro de valor de las mercaderías
391|Deterioro de valor de las materias primas
400|Proveedores
401|Proveedores, efectos comerciales a pagar
403|Proveedores, empresas del grupo
406|Envases y embalajes a devolver a proveedores
407|Anticipos a proveedores
410|Acreedores por prestaciones de servicios
411|Acreedores, efectos comerciales a pagar
430|Clientes
431|Clientes, efectos comerciales a cobrar
433|Clientes, empresas del grupo
436|Clientes de dudoso cobro
437|Envases y embalajes a devolver por clientes
438|Anticipos de clientes
440|Deudores
441|Deudores, efectos comerciales a cobrar
446|Deudores de dudoso cobro
460|Anticipos de remuneraciones
465|Remuneraciones pendientes de pago
470|Hacienda Pública, deudora por diversos conceptos
471|Organismos de la Seguridad Social, deudores
472|Hacienda Pública, IVA soportado
473|Hacienda Pública, retenciones y pagos a cuenta
474|Activos por impuesto diferido
475|Hacienda Pública, acreedora por conceptos fiscales
476|Organismos de la Seguridad Social, acreedores
477|Hacienda Pública, IVA repercutido
479|Pasivos por diferencias temporarias imponibles
480|Gastos anticipados
485|Ingresos anticipados
490|Deterioro de valor de créditos por operaciones comerciales
500|Obligaciones y bonos a corto plazo
520|Deudas a corto plazo con entidades de crédito
521|Deudas a corto plazo
523|Proveedores de inmovilizado a corto plazo
524|Acreedores por arrendamiento financiero a corto plazo
525|Efectos a pagar a corto plazo
526|Dividendo activo a pagar
527|Intereses a corto plazo de deudas con entidades de crédito
528|Intereses a corto plazo de deudas
540|Inversiones financieras a corto plazo en instrumentos de patrimonio
542|Créditos a corto plazo
543|Créditos a corto plazo por enajenación de inmovilizado
551|Cuenta corriente con socios y administradores
555|Partidas pendientes de aplicación
565|Fianzas constituidas a corto plazo
566|Depósitos constituidos a corto plazo
570|Caja, euros
571|Caja, moneda extranjera
572|Bancos e instituciones de crédito c/c vista, euros
573|Bancos e instituciones de crédito c/c vista, moneda extranjera
574|Bancos e instituciones de crédito, cuentas de ahorro, euros
576|Inversiones a corto plazo de gran liquidez
600|Compras de mercaderías
601|Compras de materias primas
602|Compras de otros aprovisionamientos
606|Descuentos sobre compras por pronto pago
607|Trabajos realizados por otras empresas
608|Devoluciones de compras y operaciones similares
609|Rappels por compras
610|Variación de existencias de mercaderías
611|Variación de existencias de materias primas
612|Variación de existencias de otros aprovisionamientos
620|Gastos en investigación y desarrollo del ejercicio
621|Arrendamientos y cánones
622|Reparaciones y conservación
623|Servicios de profesionales independientes
624|Transportes
625|Primas de seguros
626|Servicios bancarios y similares
627|Publicidad, propaganda y relaciones públicas
628|Suministros
629|Otros servicios
630|Impuesto sobre beneficios
631|Otros tributos
640|Sueldos y salarios
641|Indemnizaciones
642|Seguridad Social a cargo de la empresa
649|Otros gastos sociales
650|Pérdidas de créditos comerciales incobrables
659|Otras pérdidas en gestión corriente
662|Intereses de deudas
665|Intereses por descuento de efectos y operaciones de factoring
669|Otros gastos financieros
670|Pérdidas procedentes del inmovilizado intangible
671|Pérdidas procedentes del inmovilizado material
678|Gastos excepcionales
680|Amortización del inmovilizado intangible
681|Amortización del inmovilizado material
682|Amortización de las inversiones inmobiliarias
693|Pérdidas por deterioro de existencias
694|Pérdidas por deterioro de créditos por operaciones comerciales
700|Ventas de mercaderías
701|Ventas de productos terminados
702|Ventas de productos semiterminados
703|Ventas de subproductos y residuos
704|Ventas de envases y embalajes
705|Prestaciones de servicios
706|Descuentos sobre ventas por pronto pago
708|Devoluciones de ventas y operaciones similares
709|Rappels sobre ventas
710|Variación de existencias de productos en curso
711|Variación de existencias de productos semiterminados
712|Variación de existencias de productos terminados
730|Trabajos realizados para el inmovilizado intangible
731|Trabajos realizados para el inmovilizado material
740|Subvenciones, donaciones y legados a la explotación
746|Subvenciones, donaciones y legados de capital transferidos al resultado del ejercicio
752|Ingresos por arrendamientos
753|Ingresos de propiedad industrial cedida en explotación
754|Ingresos por comisiones
755|Ingresos por servicios al personal
759|Ingresos por servicios diversos
760|Ingresos de participaciones en instrumentos de patrimonio
762|Ingresos de créditos
769|Otros ingresos financieros
770|Beneficios procedentes del inmovilizado intangible
771|Beneficios procedentes del inmovilizado material
778|Ingresos excepcionales
793|Reversión del deterioro de existencias
794|Reversión del deterioro de créditos por operaciones comerciales
800|Pérdidas en activos financieros a valor razonable con cambios en el patrimonio neto
810|Pérdidas por coberturas de flujos de efectivo
830|Impuesto sobre beneficios
840|Transferencia de subvenciones oficiales de capital
900|Beneficios en activos financieros a valor razonable con cambios en el patrimonio neto
910|Beneficios por coberturas de flujos de efectivo
940|Ingresos de subvenciones oficiales de capital"""
TEMPLATE=tuple(tuple(line.split('|',1)) for line in TEMPLATE_TEXT.splitlines())
# ERP360 examples compatible with the earlier accounting bridge; not official PGC numbers.
LOCAL=(('472000','IVA soportado'),('472100','IGIC soportado'),('477000','IVA repercutido'),('477100','IGIC repercutido'),('477200','Recargo de equivalencia repercutido'),('475000','Hacienda Pública, acreedora por IVA'),('475100','Hacienda Pública, acreedora por retenciones practicadas'),('475200','Hacienda Pública, acreedora por impuesto sobre sociedades'),('475300','Hacienda Pública, acreedora por IGIC'))

def register_chart(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_accounts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          code TEXT NOT NULL,name TEXT NOT NULL,parent_id INTEGER REFERENCES accounting_accounts(id),
          origin TEXT NOT NULL CHECK(origin IN ('pgc','erp360','custom')),
          active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
          revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
          UNIQUE(company_id,code))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_account_parent BEFORE INSERT ON accounting_accounts
          WHEN (length(NEW.code)=3 AND NEW.parent_id IS NOT NULL) OR
          (length(NEW.code)>3 AND NOT EXISTS(SELECT 1 FROM accounting_accounts p WHERE p.id=NEW.parent_id AND p.company_id=NEW.company_id AND p.code=substr(NEW.code,1,3) AND p.parent_id IS NULL AND p.active=1))
          BEGIN SELECT RAISE(ABORT,'Cuenta superior inválida'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_account_identity BEFORE UPDATE OF company_id,code,parent_id,origin ON accounting_accounts
          BEGIN SELECT RAISE(ABORT,'Identidad contable inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_account_no_delete BEFORE DELETE ON accounting_accounts
          BEGIN SELECT RAISE(ABORT,'Desactivar en lugar de eliminar'); END""")
        c.execute('PRAGMA user_version=36')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/accounts',listing),('POST','accounting/accounts',create),('POST','accounting/accounts/seed',seed),('PUT','accounting/accounts/{i}',update)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write);return u

def get_code(d):
    code=d.get('code')
    if not isinstance(code,str) or not re.fullmatch(r'[1-9][0-9]{2,11}',code):raise HTTPException(422,'Código de 3 a 12 dígitos, grupo 1 a 9')
    return code

def parent(c,co,code):
    if len(code)==3:return None
    return one(c,'SELECT id FROM accounting_accounts WHERE company_id=? AND code=? AND parent_id IS NULL AND active=1',(co,code[:3]))['id']

def listing(co:int,r:Request):
    with db() as c:
        access(c,r,co)
        return {'groups':GROUPS,'template_version':TEMPLATE_VERSION,'template_complete':False,'posting_enabled':True,
                'accounts':rows(c,'SELECT * FROM accounting_accounts WHERE company_id=? ORDER BY code',(co,))}

def seed(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);added=0;skipped=0
        for code,name in TEMPLATE+LOCAL:
            if c.execute('SELECT 1 FROM accounting_accounts WHERE company_id=? AND code=?',(co,code)).fetchone():
                skipped+=1;continue
            pid=None
            if len(code)>3:
                p=c.execute('SELECT id FROM accounting_accounts WHERE company_id=? AND code=? AND active=1',(co,code[:3])).fetchone()
                if not p:skipped+=1;continue
                pid=p['id']
            c.execute('INSERT INTO accounting_accounts(company_id,code,name,parent_id,origin) VALUES(?,?,?,?,?)',(co,code,name,pid,'pgc' if len(code)==3 else 'erp360'))
            added+=1
        audit(c,u,co,'accounting.chart.seed',f'{added}/{skipped}')
        return {'added':added,'skipped':skipped,'template_version':TEMPLATE_VERSION}

def create(co:int,r:Request,d:dict):
    code=get_code(d);name=value(d,'name',180)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        if c.execute('SELECT 1 FROM accounting_accounts WHERE company_id=? AND code=?',(co,code)).fetchone():raise HTTPException(409,'Código contable duplicado')
        pid=parent(c,co,code)
        i=c.execute("INSERT INTO accounting_accounts(company_id,code,name,parent_id,origin) VALUES(?,?,?,?,'custom')",(co,code,name,pid)).lastrowid
        audit(c,u,co,'accounting.account.create',i);return {'id':i,'revision':0}

def update(co:int,i:int,r:Request,d:dict):
    name=value(d,'name',180);active=d.get('active');rev=d.get('revision')
    if type(active) is not bool or type(rev) is not int:raise HTTPException(422,'Estado o revisión inválida')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM accounting_accounts WHERE company_id=? AND id=?',(co,i))
        if rev!=x['revision']:raise HTTPException(409,'Cuenta modificada; vuelve a abrirla')
        if 'code' in d and d['code']!=x['code']:raise HTTPException(422,'El código es inmutable')
        if active and x['parent_id'] is not None:parent(c,co,x['code'])
        if not active and c.execute('SELECT 1 FROM accounting_accounts WHERE company_id=? AND parent_id=? AND active=1',(co,i)).fetchone():raise HTTPException(409,'Desactiva primero las subcuentas activas')
        if not active and c.execute('SELECT 1 FROM treasury_accounts WHERE company_id=? AND account_id=? AND active=1',(co,i)).fetchone():raise HTTPException(409,'Desactiva primero la ficha de tesorería asociada')
        c.execute('UPDATE accounting_accounts SET name=?,active=?,revision=revision+1 WHERE company_id=? AND id=?',(name,int(active),co,i))
        audit(c,u,co,'accounting.account.update',i);return {'id':i,'revision':rev+1}

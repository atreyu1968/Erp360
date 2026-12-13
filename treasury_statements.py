"""Bank statement import, separate from the accounting journal."""
import base64,binascii,csv,hashlib,io,json,re,zipfile
from datetime import date,datetime,timedelta
from xml.etree import ElementTree as ET
from decimal import Decimal,InvalidOperation
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of
from treasury import access,iban_of

MAX_BYTES=2_000_000
MAX_ROWS=5000
MAX_AMOUNT=10**14
FORMATS=('%Y-%m-%d','%d/%m/%Y','%d-%m-%Y')

def register_statements(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_bank_statements(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          treasury_id INTEGER NOT NULL REFERENCES treasury_accounts(id),
          start_date TEXT NOT NULL,end_date TEXT NOT NULL,opening INTEGER NOT NULL,closing INTEGER NOT NULL,
          file_hash TEXT NOT NULL,data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          CHECK(start_date<=end_date),UNIQUE(company_id,treasury_id,file_hash),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_bank_movements(
          id INTEGER PRIMARY KEY,statement_id INTEGER NOT NULL REFERENCES treasury_bank_statements(id),
          ordinal INTEGER NOT NULL CHECK(ordinal>0),booking_date TEXT NOT NULL,value_date TEXT,
          amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount<>0),
          description TEXT NOT NULL,reference TEXT NOT NULL,row_hash TEXT NOT NULL,
          UNIQUE(statement_id,ordinal))""")
        c.execute('CREATE INDEX IF NOT EXISTS bank_statement_dates ON treasury_bank_statements(company_id,treasury_id,start_date,end_date)')
        c.execute("""CREATE TRIGGER IF NOT EXISTS bank_statement_scope BEFORE INSERT ON treasury_bank_statements
          WHEN NOT EXISTS(SELECT 1 FROM treasury_accounts t WHERE t.id=NEW.treasury_id AND t.company_id=NEW.company_id AND t.kind='banco')
          OR EXISTS(SELECT 1 FROM treasury_bank_statements s WHERE s.company_id=NEW.company_id AND s.treasury_id=NEW.treasury_id AND s.start_date<=NEW.end_date AND s.end_date>=NEW.start_date)
          BEGIN SELECT RAISE(ABORT,'Cuenta de banco inválida o periodo solapado'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS bank_movement_scope BEFORE INSERT ON treasury_bank_movements
          WHEN NOT EXISTS(SELECT 1 FROM treasury_bank_statements s WHERE s.id=NEW.statement_id AND NEW.booking_date BETWEEN s.start_date AND s.end_date)
          OR NEW.ordinal<>(SELECT COALESCE(MAX(ordinal),0)+1 FROM treasury_bank_movements WHERE statement_id=NEW.statement_id)
          BEGIN SELECT RAISE(ABORT,'Movimiento fuera de periodo o secuencia'); END""")
        for table in ('treasury_bank_statements','treasury_bank_movements'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Extracto inmutable'); END""")
        c.execute('PRAGMA user_version=54')
    g['migrate']=migrate
    for method,path,fn in [('POST','treasury/statements/inspect',inspect_file),('POST','treasury/statements/preview',preview),('POST','treasury/statements',create),
      ('GET','treasury/statements',listing),('GET','treasury/statements/{i}',detail)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def file_bytes(d):
    v=d.get('file')
    if not isinstance(v,str) or len(v)>MAX_BYTES*4//3+8:raise HTTPException(422,'Fichero de hasta 2 MB obligatorio')
    try:b=base64.b64decode(v,validate=True)
    except (ValueError,binascii.Error):raise HTTPException(422,'Fichero base64 inválido')
    if not b or len(b)>MAX_BYTES:raise HTTPException(422,'Fichero vacío o demasiado grande')
    return b

def clean(v,maxlen):
    if v is None:return ''
    s=str(v).strip()
    if len(s)>maxlen or any(ord(x)<32 and x not in '\t\n\r' for x in s):raise HTTPException(422,'Texto de extracto inválido o demasiado largo')
    return s

def table(d,b):
    kind=d.get('format')
    if kind=='csv':
        sep=d.get('separator',';');enc=d.get('encoding','utf-8-sig')
        if sep not in (';',',','\t') or enc not in ('utf-8-sig','cp1252'):raise HTTPException(422,'Separador o codificación inválidos')
        try:it=csv.reader(io.StringIO(b.decode(enc),newline=''),delimiter=sep,strict=True)
        except UnicodeError:raise HTTPException(422,'Codificación CSV incorrecta')
    elif kind=='xlsx':
        from openpyxl import load_workbook
        try:
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if len(z.infolist())>300 or sum(x.file_size for x in z.infolist())>16_000_000 or len(set(z.namelist()))!=len(z.namelist()) or any('vbaproject' in x.filename.lower() or 'externallinks/' in x.filename.lower() or x.flag_bits&1 for x in z.infolist()):raise ValueError()
                for name in z.namelist():
                    if name.lower().endswith(('.xml','.rels')):
                        raw=z.read(name)
                        if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper() or b'\x00' in raw:raise ValueError()
                        if name.lower().endswith('.rels') and any(v.attrib.get('TargetMode','').lower()=='external' for v in ET.fromstring(raw)):raise ValueError()
                        if re.fullmatch(r'xl/worksheets/[^/]+\.xml',name):
                            for e in ET.fromstring(raw).iter():
                                tag=e.tag.rsplit('}',1)[-1]
                                if tag=='row' and not 1<=int(e.attrib.get('r','0'))<=MAX_ROWS+1:raise ValueError()
                                if tag=='c':
                                    m=re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]*)',e.attrib.get('r',''))
                                    if not m:raise ValueError()
                                    col=0
                                    for ch in m[1]:col=col*26+ord(ch)-64
                                    if col>64 or int(m[2])>MAX_ROWS+1:raise ValueError()
                                if tag=='f':raise ValueError()
            wb=load_workbook(io.BytesIO(b),read_only=True,data_only=False,keep_links=False)
        except Exception:raise HTTPException(422,'Excel inválido, demasiado grande o con contenido externo')
        names=wb.sheetnames
        sheet=d.get('sheet') or names[0]
        if sheet not in names:wb.close();raise HTTPException(422,'Hoja inexistente')
        ws=wb[sheet]
        if ws.max_column is None or ws.max_row is None or ws.max_column>64 or ws.max_row>MAX_ROWS+1:wb.close();raise HTTPException(422,'Hoja demasiado grande')
        # Do not let an understated dimension conceal rows or cells.
        ws.reset_dimensions()
        ws.calculate_dimension(force=True)
        if ws.max_column>64 or ws.max_row>MAX_ROWS+1:wb.close();raise HTTPException(422,'Hoja demasiado grande')
        def iterator():
            try:
                for row in ws.iter_rows(max_col=min(ws.max_column or 64,64),max_row=MAX_ROWS+2):
                    if any(c.data_type in ('f','e') for c in row):raise HTTPException(422,'No se admiten fórmulas ni errores de Excel')
                    yield [c.value for c in row]
            finally:wb.close()
        it=iterator()
    else:raise HTTPException(422,'Formato admitido: CSV o XLSX')
    try:
        h=[clean(v,100) for v in next(it)]
        if not h or len(h)>64 or any(not v for v in h) or len(set(h))!=len(h):raise HTTPException(422,'Cabeceras únicas y no vacías en primera fila')
        out=[]
        for row in it:
            if all(v is None or v=='' for v in row):continue
            if len(out)>=MAX_ROWS or len(row)!=len(h):raise HTTPException(422,'Número de filas o columnas inválido')
            out.append(row)
        if not out:raise HTTPException(422,'No hay movimientos')
        return h,out
    except (StopIteration,csv.Error,UnicodeError,ValueError):raise HTTPException(422,'Extracto tabular inválido')

def day_of(v,fmt):
    if isinstance(v,datetime):
        if v.time()!=datetime.min.time():raise HTTPException(422,'Fecha con hora no admitida')
        return parse_date(v.date().isoformat()).isoformat()
    if isinstance(v,date):return parse_date(v.isoformat()).isoformat()
    try:
        x=datetime.strptime(str(v).strip(),fmt).date()
        if x.strftime(fmt)!=str(v).strip():raise ValueError()
        return parse_date(x.isoformat()).isoformat()
    except (ValueError,TypeError):raise HTTPException(422,'Fecha de movimiento inválida')

def cents(v,decimal):
    if isinstance(v,bool) or v is None:raise HTTPException(422,'Importe inválido')
    s=str(v).strip()
    if isinstance(v,(int,float)):s=str(v)
    elif decimal==',':s=s.replace(',','.')
    if not re.fullmatch(r'[+-]?\d{1,14}(\.\d{1,2})?',s):raise HTTPException(422,'Importes sin separador de miles, hasta dos decimales')
    try:n=int(Decimal(s)*100)
    except InvalidOperation:raise HTTPException(422,'Importe inválido')
    if abs(n)>MAX_AMOUNT:raise HTTPException(422,'Importe fuera de rango')
    return n

def bank(c,co,i):
    if type(i) is not int:raise HTTPException(422,'Cuenta bancaria obligatoria')
    return one(c,"SELECT * FROM treasury_accounts WHERE company_id=? AND id=? AND kind='banco'",(co,i))

def inspect_file(co:int,r:Request,d:dict):
    with db() as c:access(c,r,co,True)
    h,ls=table(d,file_bytes(d))
    return {'headers':h,'row_count':len(ls),'sample':[[clean(v,1000) for v in row] for row in ls[:5]]}

def proposal(c,co,d):
    t=bank(c,co,d.get('treasury_id'))
    if iban_of(d.get('iban'))!=t['iban']:raise HTTPException(422,'IBAN de extracto no coincide con la cuenta')
    start=parse_date(d.get('start_date')).isoformat();end=parse_date(d.get('end_date')).isoformat()
    if start>end or (parse_date(end)-parse_date(start)).days>366:raise HTTPException(422,'Periodo de hasta 367 días')
    if end>date.today().isoformat():raise HTTPException(422,'Extracto futuro no admitido')
    opening=d.get('opening');closing=d.get('closing')
    if any(type(n) is not int or abs(n)>MAX_AMOUNT for n in (opening,closing)):raise HTTPException(422,'Saldos en céntimos obligatorios')
    b=file_bytes(d);fh=hashlib.sha256(b).hexdigest()
    if c.execute('SELECT 1 FROM treasury_bank_statements WHERE company_id=? AND treasury_id=? AND (file_hash=? OR (start_date<=? AND end_date>=?))',(co,t['id'],fh,end,start)).fetchone():raise HTTPException(409,'Fichero repetido o periodo solapado')
    h,raw=table(d,b);m=d.get('mapping')
    if not isinstance(m,dict):raise HTTPException(422,'Correspondencia de columnas obligatoria')
    required=('booking_date','amount','description')
    optional=('value_date','reference')
    if any(k not in required+optional for k in m) or any(not isinstance(v,str) for v in m.values()) or any(m.get(k) not in h for k in required) or any(v not in h for v in m.values()) or len(set(m.values()))!=len(m):raise HTTPException(422,'Correspondencia de columnas inválida')
    fmt=d.get('date_format','%Y-%m-%d');dec=d.get('decimal','.')
    if fmt not in FORMATS or dec not in ('.',','):raise HTTPException(422,'Formato de fecha o decimal inválido')
    movements=[]
    for n,row in enumerate(raw,1):
        get=lambda k:row[h.index(m[k])] if k in m else None
        try:
            day=day_of(get('booking_date'),fmt);v=day_of(get('value_date'),fmt) if get('value_date') not in (None,'') else None
            amount=cents(get('amount'),dec)
            if not start<=day<=end or not amount:raise HTTPException(422,'Fecha fuera de periodo o importe cero')
            movements.append({'ordinal':n,'booking_date':day,'value_date':v,'amount':amount,'description':clean(get('description'),500),'reference':clean(get('reference'),200)})
        except HTTPException as e:raise HTTPException(422,'Movimiento '+str(n)+': '+str(e.detail))
    if opening+sum(x['amount'] for x in movements)!=closing:raise HTTPException(422,'Saldo inicial + movimientos no coincide con saldo final')
    for day,col,n in [((parse_date(start)-timedelta(days=1)).isoformat(),'end_date',opening),((parse_date(end)+timedelta(days=1)).isoformat(),'start_date',closing)]:
        other=c.execute(f'SELECT opening,closing FROM treasury_bank_statements WHERE company_id=? AND treasury_id=? AND {col}=?',(co,t['id'],day)).fetchone()
        if other and other['closing' if col=='end_date' else 'opening']!=n:raise HTTPException(409,'Saldo incoherente con extracto contiguo')
    return {'company_id':co,'treasury_id':t['id'],'iban':t['iban'],'currency':'EUR','start_date':start,'end_date':end,'opening':opening,'closing':closing,
        'format':d['format'],'file_hash':fh,'filename':clean(d.get('filename'),200),'mapping':m,'date_format':fmt,'decimal':dec,
        'movements':movements,'credits':sum(x['amount'] for x in movements if x['amount']>0),'debits':-sum(x['amount'] for x in movements if x['amount']<0)}

def saved(c,co,i):
    s=c.execute('SELECT * FROM treasury_bank_statements WHERE company_id=? AND id=?',(co,i)).fetchone()
    if not s:raise HTTPException(404,'Extracto no encontrado')
    try:
        p=json.loads(s['data'])
        ms=[]
        for n,r in enumerate(c.execute('SELECT * FROM treasury_bank_movements WHERE statement_id=? ORDER BY ordinal',(i,)),1):
            v={k:r[k] for k in ('ordinal','booking_date','value_date','amount','description','reference')}
            if v['ordinal']!=n or digest(canonical(v))!=r['row_hash'] or not s['start_date']<=v['booking_date']<=s['end_date']:raise ValueError()
            ms.append(v)
        if digest(s['data'])!=s['data_hash'] or any(p[k]!=s[k] for k in ('company_id','treasury_id','start_date','end_date','opening','closing','file_hash')) or ms!=p['movements'] or s['opening']+sum(x['amount'] for x in ms)!=s['closing']:raise ValueError()
        t=c.execute('SELECT iban FROM treasury_accounts WHERE id=? AND company_id=? AND kind=?',(s['treasury_id'],co,'banco')).fetchone()
        if not t or t['iban']!=p['iban']:raise ValueError()
    except (ValueError,TypeError,KeyError):raise HTTPException(409,'Extracto no íntegro')
    return {'id':i,'data_hash':s['data_hash'],'created':s['created'],'data':p}

def preview(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=proposal(c,co,d);return {'proposal':p,'preview_hash':digest(canonical(p))}

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        request=canonical({**{k:v for k,v in d.items() if k not in ('request_key','file')},'file_hash':hashlib.sha256(file_bytes(d)).hexdigest()})
        old=c.execute('SELECT id,request_data FROM treasury_bank_statements WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'id':saved(c,co,old['id'])['id'],'replayed':True}
        p=proposal(c,co,d);raw=canonical(p);h=digest(raw)
        if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'Confirma extracto completo y propuesta vigente')
        i=c.execute("""INSERT INTO treasury_bank_statements(company_id,treasury_id,start_date,end_date,opening,closing,file_hash,data,data_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(co,p['treasury_id'],p['start_date'],p['end_date'],p['opening'],p['closing'],p['file_hash'],raw,h,key,request,u['id'])).lastrowid
        c.executemany('INSERT INTO treasury_bank_movements(statement_id,ordinal,booking_date,value_date,amount,description,reference,row_hash) VALUES(?,?,?,?,?,?,?,?)',
          [(i,m['ordinal'],m['booking_date'],m['value_date'],m['amount'],m['description'],m['reference'],digest(canonical(m))) for m in p['movements']])
        audit(c,u,co,'treasury.statement.import',i);return {'id':i,'replayed':False}

def listing(co:int,r:Request,treasury_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        if treasury_id is not None:bank(c,co,treasury_id)
        return rows(c,"""SELECT s.id,s.treasury_id,t.name account_name,s.start_date,s.end_date,s.opening,s.closing,s.created,s.file_hash,
         (SELECT COUNT(*) FROM treasury_bank_movements m WHERE m.statement_id=s.id) movement_count
         FROM treasury_bank_statements s JOIN treasury_accounts t ON t.id=s.treasury_id AND t.company_id=s.company_id
         WHERE s.company_id=? AND (? IS NULL OR s.treasury_id=?) ORDER BY s.end_date DESC,s.id DESC LIMIT 200""",(co,treasury_id,treasury_id))

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return saved(c,co,i)

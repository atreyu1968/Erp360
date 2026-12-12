"""Bank reconciliation: immutable match groups and cancellation events; no journal writes."""
import json
from datetime import timedelta
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from accounting_journal import fingerprint
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of
from treasury_statements import saved as statement
from treasury import access

def register_reconciliation(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_reconciliations(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          statement_id INTEGER NOT NULL REFERENCES treasury_bank_statements(id),
          data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_reconciliation_cancellations(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          reconciliation_id INTEGER NOT NULL UNIQUE REFERENCES treasury_reconciliations(id),
          reason TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,request_key))""")
        for table,column,target in [('treasury_reconciliation_bank','movement_id','treasury_bank_movements'),('treasury_reconciliation_ledger','line_id','journal_lines')]:
            c.execute(f"""CREATE TABLE IF NOT EXISTS {table}(
              reconciliation_id INTEGER NOT NULL REFERENCES treasury_reconciliations(id),
              {column} INTEGER NOT NULL REFERENCES {target}(id),PRIMARY KEY(reconciliation_id,{column}))""")
            c.execute(f'CREATE INDEX IF NOT EXISTS {table}_lookup ON {table}({column},reconciliation_id)')
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_unique_active BEFORE INSERT ON {table}
              WHEN EXISTS(SELECT 1 FROM {table} a WHERE a.{column}=NEW.{column}
                AND NOT EXISTS(SELECT 1 FROM treasury_reconciliation_cancellations x WHERE x.reconciliation_id=a.reconciliation_id))
              OR EXISTS(SELECT 1 FROM treasury_reconciliation_cancellations x WHERE x.reconciliation_id=NEW.reconciliation_id)
              BEGIN SELECT RAISE(ABORT,'Partida ya conciliada o grupo cancelado'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS reconciliation_scope BEFORE INSERT ON treasury_reconciliations
          WHEN NOT EXISTS(SELECT 1 FROM treasury_bank_statements s WHERE s.id=NEW.statement_id AND s.company_id=NEW.company_id)
          BEGIN SELECT RAISE(ABORT,'Extracto incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS reconciliation_bank_scope BEFORE INSERT ON treasury_reconciliation_bank
          WHEN NOT EXISTS(SELECT 1 FROM treasury_reconciliations r JOIN treasury_bank_movements m ON m.statement_id=r.statement_id
            WHERE r.id=NEW.reconciliation_id AND m.id=NEW.movement_id)
          BEGIN SELECT RAISE(ABORT,'Movimiento de otro extracto'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS reconciliation_ledger_scope BEFORE INSERT ON treasury_reconciliation_ledger
          WHEN NOT EXISTS(SELECT 1 FROM treasury_reconciliations r JOIN treasury_bank_statements s ON s.id=r.statement_id AND s.company_id=r.company_id
            JOIN treasury_accounts t ON t.id=s.treasury_id AND t.company_id=r.company_id
            JOIN journal_lines l ON l.account_id=t.account_id JOIN journal_entries j ON j.id=l.entry_id AND j.company_id=r.company_id
            WHERE r.id=NEW.reconciliation_id AND l.id=NEW.line_id AND j.status='contabilizado'
              AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id))
          BEGIN SELECT RAISE(ABORT,'Partida contable incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS reconciliation_cancel_scope BEFORE INSERT ON treasury_reconciliation_cancellations
          WHEN NOT EXISTS(SELECT 1 FROM treasury_reconciliations r WHERE r.id=NEW.reconciliation_id AND r.company_id=NEW.company_id)
          BEGIN SELECT RAISE(ABORT,'Conciliación de otra empresa'); END""")
        for table in ('treasury_reconciliations','treasury_reconciliation_bank','treasury_reconciliation_ledger','treasury_reconciliation_cancellations'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Historial de conciliación inmutable'); END""")
        c.execute('PRAGMA user_version=55')
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/statements/{i}/reconciliation',detail),('POST','treasury/statements/{i}/reconciliation/preview',preview),
      ('POST','treasury/statements/{i}/reconciliation',match),('POST','treasury/reconciliations/{i}/cancel',cancel),
      ('GET','treasury/statements/{i}/reconciliation/export',export)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def read(c,sql,args):
    x=c.execute(sql,args).fetchone()
    if not x:raise HTTPException(404,'Registro no encontrado')
    return x

def row_list(c,sql,args):return [dict(x) for x in c.execute(sql,args)]

def active(c,table,column,i):
    return c.execute(f"""SELECT a.reconciliation_id FROM {table} a WHERE a.{column}=? AND NOT EXISTS(
      SELECT 1 FROM treasury_reconciliation_cancellations x WHERE x.reconciliation_id=a.reconciliation_id)""",(i,)).fetchone()

def journal_line(c,co,account,i):
    l=read(c,"""SELECT l.id,l.entry_id,l.account_id,l.concept,l.debit-l.credit amount,j.entry_date,j.number,j.reference,j.posted_hash,j.year_id
      FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id
      WHERE l.id=? AND l.account_id=? AND j.company_id=? AND j.status='contabilizado'
      AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)""",(i,account,co))
    j=read(c,'SELECT * FROM journal_entries WHERE id=? AND company_id=?',(l['entry_id'],co))
    ls=row_list(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
    if fingerprint(j,ls,j['number'])!=j['posted_hash']:raise HTTPException(409,'Huella contable incoherente')
    return dict(l)

def bank_line(c,i,mid):
    return dict(read(c,"""SELECT id,ordinal,booking_date,value_date,amount,description,reference,row_hash
      FROM treasury_bank_movements WHERE statement_id=? AND id=?""",(i,mid)))

def ids(d,k):
    a=d.get(k)
    if not isinstance(a,list) or not 1<=len(a)<=50 or any(type(i) is not int or i<=0 for i in a) or len(set(a))!=len(a):raise HTTPException(422,'Selecciona entre 1 y 50 partidas distintas por lado')
    return sorted(a)

def window(s):
    return (parse_date(s['start_date'])-timedelta(days=30)).isoformat(),(parse_date(s['end_date'])+timedelta(days=30)).isoformat()

def plan(c,co,i,d,check_active=True):
    s=statement(c,co,i);p=s['data'];t=read(c,'SELECT account_id FROM treasury_accounts WHERE company_id=? AND id=?',(co,p['treasury_id']))
    b=[bank_line(c,i,m) for m in ids(d,'movement_ids')]
    ls=[journal_line(c,co,t['account_id'],l) for l in ids(d,'line_ids')]
    lo,hi=window(p)
    if any(not lo<=l['entry_date']<=hi for l in ls):raise HTTPException(422,'Partida fuera de margen de 30 días del extracto')
    n=sum(v['amount'] for v in b)
    if not n or n!=sum(v['amount'] for v in ls) or any(v['amount']*n<=0 for v in b+ls):raise HTTPException(422,'Los importes deben coincidir exactamente y tener el mismo signo')
    if check_active and (any(active(c,'treasury_reconciliation_bank','movement_id',v['id']) for v in b) or any(active(c,'treasury_reconciliation_ledger','line_id',v['id']) for v in ls)):
        raise HTTPException(409,'Alguna partida ya está conciliada')
    reason=d.get('reason')
    if not isinstance(reason,str) or not reason.strip() or len(reason.strip())>250:raise HTTPException(422,'Motivo de conciliación obligatorio')
    return {'statement_id':i,'statement_hash':s['data_hash'],'treasury_id':p['treasury_id'],'amount':n,'bank':b,'ledger':ls,'reason':reason.strip()}

def saved(c,co,i):
    r=read(c,'SELECT * FROM treasury_reconciliations WHERE company_id=? AND id=?',(co,i))
    try:
        p=json.loads(r['data'])
        b=[a['movement_id'] for a in c.execute('SELECT movement_id FROM treasury_reconciliation_bank WHERE reconciliation_id=? ORDER BY movement_id',(i,))]
        ls=[a['line_id'] for a in c.execute('SELECT line_id FROM treasury_reconciliation_ledger WHERE reconciliation_id=? ORDER BY line_id',(i,))]
        if digest(r['data'])!=r['data_hash'] or plan(c,co,r['statement_id'],{'movement_ids':b,'line_ids':ls,'reason':p['reason']},False)!=p:raise ValueError()
    except (ValueError,TypeError,KeyError):raise HTTPException(409,'Conciliación no íntegra')
    x=c.execute('SELECT * FROM treasury_reconciliation_cancellations WHERE reconciliation_id=?',(i,)).fetchone()
    if x:
        try:
            q=json.loads(x['request_data'])
            if x['company_id']!=co or q['id']!=i or q['payload']['confirm'] is not True or q['payload']['data_hash']!=r['data_hash'] or q['payload']['reason'].strip()!=x['reason']:raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError):raise HTTPException(409,'Cancelación no íntegra')
    return {'id':i,'data':p,'hash':r['data_hash'],'created':r['created'],'cancellation':dict(x) if x else None}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=plan(c,co,i,d)
        return {'proposal':p,'preview_hash':digest(canonical(p))}

def match(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        req=canonical({'statement_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=c.execute('SELECT id,request_data FROM treasury_reconciliations WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=req:raise HTTPException(409,'Identificador reutilizado')
            return {'id':saved(c,co,old['id'])['id'],'replayed':True}
        p=plan(c,co,i,d);raw=canonical(p);h=digest(raw)
        if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'Confirma propuesta vigente')
        j=c.execute('INSERT INTO treasury_reconciliations(company_id,statement_id,data,data_hash,request_key,request_data,created_by) VALUES(?,?,?,?,?,?,?)',(co,i,raw,h,key,req,u['id'])).lastrowid
        c.executemany('INSERT INTO treasury_reconciliation_bank(reconciliation_id,movement_id) VALUES(?,?)',[(j,v['id']) for v in p['bank']])
        c.executemany('INSERT INTO treasury_reconciliation_ledger(reconciliation_id,line_id) VALUES(?,?)',[(j,v['id']) for v in p['ledger']])
        audit(c,u,co,'treasury.reconciliation.match',j);return {'id':j,'replayed':False}

def cancel(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        req=canonical({'id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=c.execute('SELECT * FROM treasury_reconciliation_cancellations WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=req:raise HTTPException(409,'Identificador reutilizado')
            return {'id':old['id'],'replayed':True}
        x=saved(c,co,i)
        if x['cancellation'] or d.get('confirm') is not True or d.get('data_hash')!=x['hash']:raise HTTPException(409,'Conciliación cancelada o confirmación inválida')
        reason=value(d,'reason',250)
        j=c.execute('INSERT INTO treasury_reconciliation_cancellations(company_id,reconciliation_id,reason,request_key,request_data,created_by) VALUES(?,?,?,?,?,?)',(co,i,reason,key,req,u['id'])).lastrowid
        audit(c,u,co,'treasury.reconciliation.cancel',i);return {'id':j,'replayed':False}

def report(c,co,i):
    s=statement(c,co,i);p=s['data'];t=read(c,'SELECT account_id,code,name FROM treasury_accounts WHERE company_id=? AND id=?',(co,p['treasury_id']))
    lo,hi=window(p)
    b=row_list(c,'SELECT id,ordinal,booking_date,value_date,amount,description,reference,row_hash FROM treasury_bank_movements WHERE statement_id=? ORDER BY ordinal',(i,))
    ls=row_list(c,"""SELECT l.id,l.entry_id,l.account_id,l.concept,l.debit-l.credit amount,j.entry_date,j.number,j.reference,j.posted_hash,j.year_id
      FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE j.company_id=? AND l.account_id=? AND j.status='contabilizado'
      AND j.entry_date BETWEEN ? AND ? AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)
      ORDER BY j.entry_date,j.number,l.ordinal LIMIT 10001""",(co,t['account_id'],lo,hi))
    if len(ls)>10000:raise HTTPException(422,'Demasiadas partidas contables para conciliar este extracto')
    for items,table,col in [(b,'treasury_reconciliation_bank','movement_id'),(ls,'treasury_reconciliation_ledger','line_id')]:
        for x in items:
            a=active(c,table,col,x['id']);x['reconciliation_id']=a['reconciliation_id'] if a else None
    h=[saved(c,co,r['id']) for r in c.execute('SELECT id FROM treasury_reconciliations WHERE company_id=? AND statement_id=? ORDER BY id',(co,i))]
    # Suggest only reciprocal unique matches with identical signed amount and date within 3 days.
    buckets={}
    for l in ls:
        if l['reconciliation_id'] is None:
            k=(l['amount'],l['entry_date'])
            buckets.setdefault(k,[]).append(l['id'])
    # Only singleton buckets can produce a unique match. Cap counters at two.
    candidates={};reverse={}
    for m in b:
        if m['reconciliation_id'] is not None:continue
        day=parse_date(m['booking_date'])
        matches=[];count=0
        for delta in range(-3,4):
            group=buckets.get((m['amount'],(day+timedelta(days=delta)).isoformat()),[])
            count+=len(group)
            if len(group)==1:matches.append(group[0])
        if count==1:candidates[m['id']]=matches[0]
        # All potentially ambiguous bank rows count against each singleton ledger row.
        for lid in matches:reverse[lid]=min(2,reverse.get(lid,0)+1)
    suggestions=[{'movement_id':m,'line_id':lid} for m,lid in candidates.items() if reverse[lid]==1]
    period=[l for l in ls if p['start_date']<=l['entry_date']<=p['end_date']]
    return {'statement_id':i,'account':dict(t),'start':p['start_date'],'end':p['end_date'],'opening':p['opening'],'closing':p['closing'],
      'bank':b,'ledger':ls,'history':h,'suggestions':suggestions,
      'summary':{'bank_unmatched_count':sum(x['reconciliation_id'] is None for x in b),'bank_unmatched_net':sum(x['amount'] for x in b if x['reconciliation_id'] is None),
        'ledger_unmatched_count':sum(x['reconciliation_id'] is None for x in period),'ledger_unmatched_net':sum(x['amount'] for x in period if x['reconciliation_id'] is None),
        'bank_net':p['closing']-p['opening'],'ledger_period_net':sum(x['amount'] for x in period),
        'movement_difference':p['closing']-p['opening']-sum(x['amount'] for x in period)},
      'warnings':['Coincidencias sugeridas, no confirmadas automáticamente.','Partidas contables hasta 30 días antes o después del extracto. Cierre y apertura excluidos.','Comparación de movimientos, no certificación del saldo bancario frente al saldo contable. No genera asientos.']}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return report(c,co,i)

def export(co:int,i:int,r:Request,format:str='xlsx'):
    from accounting_reports import sheet,xlsx,pdf
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=report(c,co,i)
        company=read(c,'SELECT name,tax_id FROM companies WHERE id=?',(co,))
        meta={'informe':'Conciliación bancaria interna','empresa':company['name'],'NIF':company['tax_id'],'ejercicio':d['start']+' / '+d['end'],'cuenta':d['account']['code'],'estado':'Comparación de movimientos; no certificación de saldos'}
    sheets=[sheet('Resumen',['Concepto','Importe'],[[k,v] for k,v in d['summary'].items() if not k.endswith('_count')]),
      sheet('Banco',['Fecha','Concepto','Importe','Conciliación'],[[x['booking_date'],x['description'],x['amount'],x['reconciliation_id']] for x in d['bank']]),
      sheet('Diario',['Fecha','Asiento','Concepto','Importe','Conciliación'],[[x['entry_date'],x['number'],x['concept'],x['amount'],x['reconciliation_id']] for x in d['ledger']]),
      sheet('Historial',['Grupo','Estado','Motivo','Importe'],[[x['id'],'Cancelado' if x['cancellation'] else 'Activo',x['data']['reason'],x['data']['amount']] for x in d['history']])]
    body=xlsx(meta,sheets) if format=='xlsx' else pdf(meta,sheets)
    return Response(body,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',headers={'Content-Disposition':f'attachment; filename="ERP360-conciliacion-{i}.{format}"','Cache-Control':'private, no-store'})

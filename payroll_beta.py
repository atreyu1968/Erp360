"""Company-scoped payroll laboratory diagnostics, not a production certificate."""
from collections import Counter
from fastapi import Request
from payroll import access
from payroll_reports import historical
from payroll_remittances import verify_batch
from payroll_exchange import verified as exchange_verified

LIMIT=1000
BLOCKERS=[
    'Reglas salariales y de cotización oficiales, convenios y cálculo fiscal sin validar.',
    'Rectificación controlada de nóminas cerradas y conciliación con pagos reales pendientes.',
    'Formatos oficiales y bancarios, identificación protegida y canales de presentación pendientes.',
    'Política de conservación, protección de datos, auditoría independiente y pruebas de carga pendientes.',
    'Distribución histórica por identificadores de centro y departamento y coste laboral integral pendientes.'
]

def register_payroll_beta(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','permit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute('CREATE INDEX IF NOT EXISTS payroll_drafts_company_month ON payroll_drafts(company_id,month,id)')
        c.execute('CREATE INDEX IF NOT EXISTS payroll_remittance_reservation ON payroll_remittance_items(company_id,draft_id,batch_id)')
        c.execute('CREATE INDEX IF NOT EXISTS payroll_exchange_company_id ON payroll_exchange_packages(company_id,id)')
        c.execute('PRAGMA user_version=89')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll-readiness',detail,methods=['GET'])

def inspect_company(c,co):
    counts={}
    for key,table in [('drafts','payroll_drafts'),('calculations','payroll_calculations'),('proposals','payroll_accounting_proposals'),
                      ('approval_events','payroll_approval_events'),('remittances','payroll_remittances'),('exchange_packages','payroll_exchange_packages')]:
        counts[key]=c.execute(f'SELECT COUNT(*) FROM {table} WHERE company_id=?',(co,)).fetchone()[0]
    states=rows(c,"""SELECT COALESCE((SELECT e.state FROM payroll_approval_events e WHERE e.company_id=d.company_id
      AND e.draft_id=d.id ORDER BY e.revision DESC LIMIT 1),d.state) state,COUNT(*) count
      FROM payroll_drafts d WHERE d.company_id=? GROUP BY 1""",(co,))
    issues=Counter();sampled={};truncated=[]
    closed=rows(c,"""SELECT d.id,e.revision FROM payroll_drafts d JOIN payroll_approval_events e ON e.company_id=d.company_id AND e.draft_id=d.id
      WHERE d.company_id=? AND e.state='closed' AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q
      WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id) ORDER BY d.id DESC LIMIT ?""",(co,LIMIT+1))
    if len(closed)>LIMIT:truncated.append('closed')
    sampled['closed']=min(len(closed),LIMIT)
    for v in closed[:LIMIT]:
        try:
            h=one(c,'SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,v['id']))
            e=one(c,'SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(co,v['id'],v['revision']))
            historical(c,co,h,e)
        except Exception:issues['closed_integrity']+=1
    for name,table,verify in [('remittances','payroll_remittances',lambda b:verify_batch(c,b)),('exchange_packages','payroll_exchange_packages',exchange_verified)]:
        records=c.execute(f'SELECT * FROM {table} WHERE company_id=? ORDER BY id DESC LIMIT ?',(co,LIMIT+1)).fetchall()
        if len(records)>LIMIT:truncated.append(name)
        sampled[name]=min(len(records),LIMIT)
        for b in records[:LIMIT]:
            try:
                d=verify(b)
                for v in d['items']:
                    e=one(c,'SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(co,v['draft_id'],v['approval_revision']))
                    if e['state']!='closed' or e['digest']!=v['approval_digest']:raise ValueError()
            except Exception:issues[name+'_integrity']+=1
    issues['duplicate_reservations']=c.execute("""SELECT COUNT(*) FROM (SELECT i.draft_id FROM payroll_remittance_items i WHERE i.company_id=?
      AND NOT EXISTS(SELECT 1 FROM payroll_remittance_events e WHERE e.batch_id=i.batch_id AND e.state='cancelled')
      GROUP BY i.draft_id HAVING COUNT(*)>1)""",(co,)).fetchone()[0]
    return {'schema':c.execute('PRAGMA user_version').fetchone()[0],'production_ready':False,'laboratory':True,
            'bank_execution_enabled':False,'official_submission_enabled':False,'counts':counts,'states':states,'sampled':sampled,
            'truncated':truncated,'issues':dict(issues),'sample_ok':not any(issues.values()),'blockers':BLOCKERS,
            'note':'Diagnóstico limitado a la empresa y hasta 1000 registros recientes por grupo. No certifica cumplimiento ni integridad global.'}

def detail(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);permit(c,u,co,'contabilidad');permit(c,u,co,'tesoreria');permit(c,u,co,'nominas_intercambio')
        return inspect_company(c,co)

"""Manual campaign execution log; no delivery, messaging or call automation."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from crm_opportunities import access
from crm_acl import require_global
from crm_teams import admin
from crm_campaigns import get as campaign
from crm_campaign_recipients import compatible
from crm_communications import recipient,status,latest

OUTCOMES={'saliente':('contactado','sin_respuesta','error','reunion'),
          'entrante':('interesado','no_interesado','reunion','oposicion','otra')}
FIELDS={'recipient_row_id','campaign_revision','request_key','date','direction','outcome','note','reviewed'}
PAGE=100
LIMIT=50000

def register_campaign_actions(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_actions(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,campaign_id INTEGER NOT NULL,
          recipient_row_id INTEGER NOT NULL,campaign_revision INTEGER NOT NULL,
          request_key TEXT NOT NULL,action_date TEXT NOT NULL,
          direction TEXT NOT NULL CHECK(direction IN ('saliente','entrante')),
          outcome TEXT NOT NULL,note TEXT NOT NULL CHECK(length(trim(note)) BETWEEN 1 AND 1000),
          evidence_revision INTEGER,reviewed INTEGER NOT NULL CHECK(reviewed IN (0,1)),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,campaign_id,request_key),
          FOREIGN KEY(company_id,campaign_id,recipient_row_id) REFERENCES crm_campaign_recipients(company_id,campaign_id,id),
          FOREIGN KEY(company_id,campaign_id,campaign_revision) REFERENCES crm_campaign_events(company_id,campaign_id,revision),
          CHECK((direction='saliente' AND reviewed=1 AND evidence_revision>0 AND outcome IN ('contactado','sin_respuesta','error','reunion'))
            OR (direction='entrante' AND reviewed=0 AND evidence_revision IS NULL AND outcome IN ('interesado','no_interesado','reunion','oposicion','otra'))))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_campaign_actions_no_{op.lower()} BEFORE {op} ON crm_campaign_actions
              BEGIN SELECT RAISE(ABORT,'Historial de acciones protegido'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS crm_campaign_actions_recipient ON crm_campaign_actions(company_id,campaign_id,recipient_row_id,id)')
        c.execute('PRAGMA user_version=107')
    g['migrate']=migrate
    root='/api/c/{co}/crm/campaigns/{i}/actions'
    app.add_api_route(root,listing,methods=['GET'])
    app.add_api_route(root,create,methods=['POST'])

def normalize(d):
    if set(d)!=FIELDS or any(type(d[k]) is not int or d[k]<=0 for k in ('recipient_row_id','campaign_revision')):
        raise HTTPException(422,'Ficha incompatible')
    if not isinstance(d['request_key'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',d['request_key']):
        raise HTTPException(422,'Clave de operación inválida')
    if d['direction'] not in OUTCOMES or d['outcome'] not in OUTCOMES[d['direction']]:
        raise HTTPException(422,'Resultado incompatible')
    if not isinstance(d['note'],str) or not 1<=len(d['note'].strip())<=1000 or type(d['reviewed']) is not bool:
        raise HTTPException(422,'Nota o revisión inválida')
    if d['reviewed']!=(d['direction']=='saliente'):
        raise HTTPException(422,'Las acciones salientes requieren revisión manual expresa')
    if not isinstance(d['date'],str):raise HTTPException(422,'Fecha inválida')
    x={**d,'note':d['note'].strip(),'date':parse_date(d['date']).isoformat()}
    if x['date']>datetime.now(ZoneInfo('Atlantic/Canary')).date().isoformat():
        raise HTTPException(422,'No se registran acciones futuras')
    return x

def row(c,co,i,j):
    return dict(one(c,'SELECT * FROM crm_campaign_recipients WHERE company_id=? AND campaign_id=? AND id=?',(co,i,j)))

def create(co:int,i:int,r:Request,d:dict):
    x=normalize(d)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);camp=campaign(c,co,i)
        old=c.execute('SELECT * FROM crm_campaign_actions WHERE company_id=? AND campaign_id=? AND request_key=?',(co,i,x['request_key'])).fetchone()
        if old:
            same=all(old[k]==x[k] for k in ('recipient_row_id','campaign_revision','direction','outcome','note','reviewed')) and old['action_date']==x['date']
            if not same:raise HTTPException(409,'Clave de operación ya utilizada con otros datos')
            return {'id':old['id'],'repeated':True}
        if camp['revision']!=x['campaign_revision']:raise HTTPException(409,'Revisión de campaña modificada')
        if x['direction']=='saliente' and camp['state']!='activa':raise HTTPException(409,'La campaña debe estar activa')
        if x['direction']=='entrante' and camp['state'] not in ('activa','pausada','finalizada','cancelada'):
            raise HTTPException(409,'La campaña no se ha iniciado')
        if x['date']<camp['start_date'] or (x['direction']=='saliente' and x['date']>camp['end_date']):
            raise HTTPException(422,'Fecha fuera del periodo aplicable')
        v=row(c,co,i,x['recipient_row_id'])
        excluded=c.execute('SELECT 1 FROM crm_campaign_recipient_exclusions WHERE company_id=? AND campaign_id=? AND recipient_row_id=?',(co,i,v['id'])).fetchone()
        evidence=None
        if x['direction']=='saliente':
            s=status(c,co,v['kind'],v['recipient_id'],v['channel'])
            if excluded or not compatible(camp,v['channel']) or s['effective_state']!='documented' or s['current_destination']!=v['destination']:
                raise HTTPException(409,'Destinatario excluido o evidencia/destino no vigente')
            evidence=s['revision']
        if c.execute('SELECT COUNT(*) FROM crm_campaign_actions WHERE company_id=? AND campaign_id=?',(co,i)).fetchone()[0]>=LIMIT:
            raise HTTPException(409,'Límite de acciones de campaña')
        j=c.execute("""INSERT INTO crm_campaign_actions(company_id,campaign_id,recipient_row_id,campaign_revision,request_key,action_date,
          direction,outcome,note,evidence_revision,reviewed,actor) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
          (co,i,v['id'],camp['revision'],x['request_key'],x['date'],x['direction'],x['outcome'],x['note'],evidence,int(x['reviewed']),u['id'])).lastrowid
        if x['outcome']=='oposicion':
            if not excluded:
                c.execute('INSERT INTO crm_campaign_recipient_exclusions(company_id,campaign_id,recipient_row_id,reason,actor) VALUES(?,?,?,?,?)',
                  (co,i,v['id'],'Oposición registrada en acción '+str(j),u['id']))
            # Conservative identity block, even if its destination has since changed.
            prior=latest(c,co,v['kind'],v['recipient_id'],v['channel'])
            if prior['state']!='blocked':
                c.execute("""INSERT INTO crm_communication_events(company_id,kind,recipient_id,channel,revision,state,destination,evidence,reason,actor)
                  VALUES(?,?,?,?,?,'blocked',?,'',?,?)""",
                  (co,v['kind'],v['recipient_id'],v['channel'],prior['revision']+1,v['destination'],'Oposición en acción '+str(j),u['id']))
                audit(c,u,co,'crm.communication.revision',f"{v['kind']}/{v['recipient_id']}/{v['channel']}/{prior['revision']+1}/blocked")
        audit(c,u,co,'crm.campaign.action',f"{i}/{j}/{x['direction']}/{x['outcome']}")
        return {'id':j,'repeated':False}

def listing(co:int,i:int,r:Request,offset:int=0,direction:str|None=None,recipient_row_id:int|None=None):
    if not 0<=offset<=LIMIT or (direction is not None and direction not in OUTCOMES):
        raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);campaign(c,co,i)
        if recipient_row_id is not None:row(c,co,i,recipient_row_id)
        sql=' FROM crm_campaign_actions a JOIN crm_campaign_recipients t ON t.company_id=a.company_id AND t.campaign_id=a.campaign_id AND t.id=a.recipient_row_id WHERE a.company_id=? AND a.campaign_id=?'
        args=[co,i]
        if recipient_row_id is not None:sql+=' AND a.recipient_row_id=?';args.append(recipient_row_id)
        counts={k:0 for k in set(sum((list(v) for v in OUTCOMES.values()),[]))}
        for v in c.execute('SELECT a.outcome,COUNT(*) n'+sql+' GROUP BY a.outcome',args):counts[v['outcome']]=v['n']
        totals=dict(c.execute('SELECT COUNT(*) actions,COUNT(DISTINCT CASE WHEN a.direction=\'saliente\' THEN a.recipient_row_id END) contacted_rows,COUNT(DISTINCT CASE WHEN a.direction=\'entrante\' THEN a.recipient_row_id END) responding_rows'+sql,args).fetchone())
        if direction is not None:sql+=' AND a.direction=?';args.append(direction)
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        items=rows(c,'SELECT a.*,t.kind,t.recipient_id,t.channel'+sql+' ORDER BY a.action_date DESC,a.id DESC LIMIT ? OFFSET ?',args+[PAGE,offset])
        return {'items':items,'counts':counts,'totals':totals,'count':n,'offset':offset,'page_size':PAGE,
            'note':'Registro manual de acciones y respuestas. Los recuentos de destinatarios son por fila/canal; no equivalen a personas únicas ni a mensajes enviados por ERP360.'}

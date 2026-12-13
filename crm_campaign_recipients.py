"""Campaign recipient preparation. Immutable candidate snapshots; no message delivery."""
from fastapi import Request,HTTPException
from crm_opportunities import access
from crm_acl import require_global
from crm_teams import admin
from crm_campaigns import get as campaign
from crm_segments import get as segment,candidate_query
from crm_communications import recipient,status,CHANNELS

LIMIT=5000
PAGE=100

def register_recipients(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_recipients(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,campaign_id INTEGER NOT NULL,
          segment_id INTEGER NOT NULL,segment_revision INTEGER NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('cliente','prospecto')),recipient_id INTEGER NOT NULL,
          channel TEXT NOT NULL CHECK(channel IN ('email','phone')),destination TEXT NOT NULL CHECK(length(trim(destination))>0),
          evidence_revision INTEGER NOT NULL CHECK(evidence_revision>0),actor INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,campaign_id,id),UNIQUE(company_id,campaign_id,channel,destination),
          UNIQUE(company_id,campaign_id,kind,recipient_id,channel),
          FOREIGN KEY(company_id,campaign_id) REFERENCES crm_campaigns(company_id,id),
          FOREIGN KEY(company_id,segment_id,segment_revision) REFERENCES crm_segment_events(company_id,segment_id,revision),
          FOREIGN KEY(company_id,kind,recipient_id,channel,evidence_revision) REFERENCES crm_communication_events(company_id,kind,recipient_id,channel,revision))""")
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_recipient_exclusions(
          company_id INTEGER NOT NULL,campaign_id INTEGER NOT NULL,recipient_row_id INTEGER NOT NULL,
          reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,campaign_id,recipient_row_id),
          FOREIGN KEY(company_id,campaign_id,recipient_row_id) REFERENCES crm_campaign_recipients(company_id,campaign_id,id))""")
        for t in ('crm_campaign_recipients','crm_campaign_recipient_exclusions'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
                    BEGIN SELECT RAISE(ABORT,'Historial de destinatarios protegido'); END""")
        c.execute('PRAGMA user_version=106')
    g['migrate']=migrate
    root='/api/c/{co}/crm/campaigns/{i}/recipients'
    for method,suffix,fn in [('GET','',listing),('POST','/preview',preview),('POST','/import',add),('POST','/{j}/exclude',exclude)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def compatible(camp,channel):
    return camp['channel']=='mixta' or (camp['channel']=='email' and channel=='email') or (camp['channel']=='telefono' and channel=='phone')

def prepare(c,co,i,d):
    if set(d)!={'segment_id','segment_revision','campaign_revision','channel'} or d['channel'] not in CHANNELS or any(type(d[k]) is not int or d[k]<=0 for k in ('segment_id','segment_revision','campaign_revision')):
        raise HTTPException(422,'Selección incompatible')
    camp=campaign(c,co,i);seg=segment(c,co,d['segment_id'])
    if camp['revision']!=d['campaign_revision'] or seg['revision']!=d['segment_revision']:raise HTTPException(409,'Revisión modificada; previsualiza de nuevo')
    if camp['state'] not in ('borrador','planificada') or not seg['active'] or not compatible(camp,d['channel']):
        raise HTTPException(409,'Campaña o segmento no disponible para preparar este canal')
    sql,args=candidate_query(co,seg['criteria'])
    n=c.execute('SELECT COUNT(*) FROM ('+sql+')',args).fetchone()[0]
    if n>LIMIT:raise HTTPException(422,'Reduce el segmento a un máximo de 5000 candidatos por operación')
    existing=rows(c,'SELECT kind,recipient_id,destination FROM crm_campaign_recipients WHERE company_id=? AND campaign_id=? AND channel=?',(co,i,d['channel']))
    seen_dest={x['destination'] for x in existing};seen_ids={(x['kind'],x['recipient_id']) for x in existing}
    counts={k:0 for k in ('eligible','duplicate','blocked','unverified','missing','inactive')}
    accepted=[]
    for v in rows(c,'SELECT kind,id,name FROM ('+sql+') ORDER BY kind,id',args):
        s=status(c,co,v['kind'],v['id'],d['channel']);dest=s['current_destination'];key=(v['kind'],v['id'])
        outcome=s['effective_state']
        if outcome=='documented':
            if dest in seen_dest or key in seen_ids:outcome='duplicate'
            else:
                outcome='eligible';seen_dest.add(dest);seen_ids.add(key)
                accepted.append({**v,'destination':dest,'evidence_revision':s['revision']})
        counts[outcome]+=1
    return counts,accepted

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');admin(c,r,co);counts,accepted=prepare(c,co,i,d)
        return {'counts':counts,'items':accepted[:PAGE],'count':len(accepted),'page_size':PAGE,
            'note':'Preparación interna. Evidencia documentada no equivale a permiso jurídico de envío. Se recalcula al confirmar.'}

def add(co:int,i:int,r:Request,d:dict):
    if not isinstance(d.get('reason'),str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')
    selection={k:v for k,v in d.items() if k!='reason'}
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);counts,accepted=prepare(c,co,i,selection)
        n=c.execute('SELECT COUNT(*) FROM crm_campaign_recipients WHERE company_id=? AND campaign_id=?',(co,i)).fetchone()[0]
        if n+len(accepted)>LIMIT:raise HTTPException(409,'Límite de destinatarios de campaña')
        for v in accepted:
            c.execute("""INSERT INTO crm_campaign_recipients(company_id,campaign_id,segment_id,segment_revision,kind,recipient_id,channel,destination,evidence_revision,actor)
              VALUES(?,?,?,?,?,?,?,?,?,?)""",(co,i,selection['segment_id'],selection['segment_revision'],v['kind'],v['id'],selection['channel'],v['destination'],v['evidence_revision'],u['id']))
        if accepted:audit(c,u,co,'crm.campaign.recipients.import',f"{i}/{selection['segment_id']}/{len(accepted)}: {d['reason'].strip()}")
        return {'added':len(accepted),'counts':counts}

def listing(co:int,i:int,r:Request,offset:int=0):
    if not 0<=offset<=LIMIT:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);camp=campaign(c,co,i)
        records=rows(c,"""SELECT t.*,x.reason exclusion_reason FROM crm_campaign_recipients t
          LEFT JOIN crm_campaign_recipient_exclusions x ON x.company_id=t.company_id AND x.campaign_id=t.campaign_id AND x.recipient_row_id=t.id
          WHERE t.company_id=? AND t.campaign_id=? ORDER BY t.id""",(co,i))
        counts={k:0 for k in ('reviewable','excluded','blocked','changed','unverified','missing','inactive','channel_changed')}
        for v in records:
            name='Registro no disponible'
            try:
                p=recipient(c,co,v['kind'],v['recipient_id']);name=p['name']
                s=status(c,co,v['kind'],v['recipient_id'],v['channel'],p)
                state=s['effective_state']
                if s['current_destination']!=v['destination']:state='changed'
                elif state=='documented':state='reviewable'
                if not compatible(camp,v['channel']):state='channel_changed'
            except HTTPException as e:
                if e.status_code!=404:raise
                state='inactive'
            if v['exclusion_reason'] is not None:state='excluded'
            v.update(name=name,effective_state=state);counts[state]+=1
        return {'items':records[offset:offset+PAGE],'counts':counts,'count':len(records),'offset':offset,'page_size':PAGE,
            'note':'Instantánea de preparación. Se revalida el estado actual al consultar; ninguna fila autoriza automáticamente una comunicación.'}

def exclude(co:int,i:int,j:int,r:Request,d:dict):
    if set(d)!={'reason'} or not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);campaign(c,co,i)
        one(c,'SELECT id FROM crm_campaign_recipients WHERE company_id=? AND campaign_id=? AND id=?',(co,i,j))
        if c.execute('SELECT 1 FROM crm_campaign_recipient_exclusions WHERE company_id=? AND campaign_id=? AND recipient_row_id=?',(co,i,j)).fetchone():raise HTTPException(409,'Ya excluido')
        c.execute('INSERT INTO crm_campaign_recipient_exclusions(company_id,campaign_id,recipient_row_id,reason,actor) VALUES(?,?,?,?,?)',(co,i,j,d['reason'].strip(),u['id']))
        audit(c,u,co,'crm.campaign.recipients.exclude',f'{i}/{j}')
        return {'id':j,'excluded':True}

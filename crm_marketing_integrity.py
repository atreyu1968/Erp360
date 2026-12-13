"""Read-only checks of campaign and communications history."""
from crm_campaigns import FIELDS,TRANSITIONS,normalize
from datetime import date

def valid_transition(old,new):
    if old is None:return new['state']=='borrador'
    return (new['state'] in TRANSITIONS.get(old['state'],()) and
        any(new[k]!=old[k] for k in FIELDS-{'reason'}) and
        (new['state'] not in ('finalizada','cancelada') or
         all(new[k]==old[k] for k in FIELDS-{'state','reason'})))

def valid_reversal(original,entry):
    return bool(original and original['reversal_of'] is None and
        original['amount_cents']>0 and entry['amount_cents']==-original['amount_cents'] and
        entry['category']==original['category'] and entry['reference']==original['reference'] and
        entry['cost_date']>=original['cost_date'])

def valid_evidence(old,new):
    if new['state'] not in ('unverified','documented','blocked'):return False
    if not 1<=len(new['reason'].strip())<=500 or len(new['evidence'].strip())>1000:return False
    if new['state']=='documented' and not (new['destination'].strip() and new['evidence'].strip()):return False
    if old and old['state']=='blocked' and new['state']!='blocked' and not new['evidence'].strip():return False
    return True

def checks(c):
    result={k:[] for k in ('crm_campaign_history','crm_campaign_cost_integrity','crm_communication_history','crm_campaign_attribution_integrity')}
    for h in c.execute('SELECT * FROM crm_campaigns ORDER BY id'):
        co,i=h['company_id'],h['id'];old=None
        try:
            events=c.execute('SELECT * FROM crm_campaign_events WHERE company_id=? AND campaign_id=? ORDER BY revision',(co,i)).fetchall()
            if not events or events[0]['actor']!=h['created_by']:raise ValueError()
            for n,e in enumerate(events,1):
                x={k:e[k] for k in FIELDS}
                if e['revision']!=n or normalize(x)!=x or not valid_transition(old,x):raise ValueError()
                if x['center_id'] is not None and not c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=?',(co,x['center_id'])).fetchone():raise ValueError()
                old=x
        except Exception:
            result['crm_campaign_history'].append({'company_id':co,'campaign_id':i})
    originals={};seen=set()
    for e in c.execute('SELECT * FROM crm_campaign_costs ORDER BY id'):
        co,i,j=(e[k] for k in ('company_id','campaign_id','id'));key=(co,i,j)
        try:
            if date.fromisoformat(e['cost_date']).isoformat()!=e['cost_date']:raise ValueError()
            if e['reversal_of'] is None:
                if e['amount_cents']<=0:raise ValueError()
                originals[key]=e
            else:
                origin=(co,i,e['reversal_of'])
                if origin in seen or not valid_reversal(originals.get(origin),e):raise ValueError()
                seen.add(origin)
        except Exception:
            result['crm_campaign_cost_integrity'].append({'company_id':co,'cost_id':j})
    previous={}
    for e in c.execute('SELECT * FROM crm_communication_events ORDER BY company_id,kind,recipient_id,channel,revision'):
        key=tuple(e[k] for k in ('company_id','kind','recipient_id','channel'));co,kind,i,channel=key;old=previous.get(key)
        sql="SELECT 1 FROM contacts WHERE company_id=? AND id=? AND kind='cliente'" if kind=='cliente' else 'SELECT 1 FROM crm_prospects WHERE company_id=? AND id=?'
        if (kind not in ('cliente','prospecto') or channel not in ('email','phone') or
            not c.execute(sql,(co,i)).fetchone() or e['revision']!=(old['revision']+1 if old else 1) or not valid_evidence(old,e)):
            result['crm_communication_history'].append({'company_id':co,'kind':kind,'recipient_id':i,'channel':channel,'revision':e['revision']})
        previous[key]=e
    previous={}
    for e in c.execute('SELECT * FROM crm_campaign_attribution ORDER BY company_id,opportunity_id,revision'):
        co,j=e['company_id'],e['opportunity_id'];key=(co,j);old=previous.get(key)
        valid=e['revision']==(old['revision']+1 if old else 1)
        if e['state']=='linked':
            valid=valid and (old is None or old['state']=='revoked') and bool(c.execute(
                "SELECT 1 FROM crm_campaign_actions WHERE company_id=? AND campaign_id=? AND recipient_row_id=? AND outcome IN ('contactado','reunion','interesado')",
                (co,e['campaign_id'],e['recipient_row_id'])).fetchone())
        elif e['state']=='revoked':
            valid=valid and old is not None and old['state']=='linked' and all(e[k]==old[k] for k in ('campaign_id','recipient_row_id'))
        else:valid=False
        if not valid:result['crm_campaign_attribution_integrity'].append({'company_id':co,'opportunity_id':j,'revision':e['revision']})
        previous[key]=e
    return result

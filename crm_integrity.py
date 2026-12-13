"""Offline CRM integrity checks. No repair, migration or authorization side effects."""
import json,re
from datetime import date
from crm_forecast_snapshots import digest,canonical,unpack
from crm_forecast import month_index,month_name,blank,finish,MAX_ROWS
from crm_teams import normalize,validate_month

def require(condition):
    if not condition:raise ValueError('CRM integrity violation')

def reason(s,limit=500):
    return isinstance(s,str) and 1<=len(s.strip())<=limit and s==s.strip()

def present(c,table,uid):
    # Table names are fixed internal constants, never supplied by a caller.
    return c.execute('SELECT 1 FROM '+table+' WHERE id=?',(uid,)).fetchone() is not None

def snapshot(c,v):
    d=unpack(v)
    require(isinstance(d,dict) and canonical(d)==v['report_json'])
    require(reason(v['label'],150) and reason(v['reason']) and 1<=len(v['request_key'].strip())<=80)
    params=d['parameters']
    require(set(params)=={'start','months','down_bp','up_bp','team_id','owner_id'})
    require(all(params[k]==d[k] for k in params))
    n=month_index(d['start']);months=d['months']
    require(type(months) is int and 1<=months<=24 and n+months<=2100*12)
    require(all(type(d[k]) is int and 0<=d[k]<=10000 for k in ('down_bp','up_bp')))
    require(date.fromisoformat(d['as_at']).isoformat()==d['as_at'])
    co=v['company_id'];tid=d['team_id'];owner=d['owner_id']
    if tid is not None:
        require(type(tid) is int and c.execute('SELECT 1 FROM crm_teams WHERE company_id=? AND id=?',(co,tid)).fetchone() is not None)
    if owner is not None:require(tid is not None and type(owner) is int and present(c,'users',owner))
    cohort=d['cohort']
    require(isinstance(cohort,list) and len(cohort)<=MAX_ROWS and all(type(i) is int and i>0 for i in cohort))
    require(len(set(cohort))==len(cohort))
    count=c.execute('SELECT COUNT(*) FROM crm_opportunities WHERE company_id=? AND id IN (SELECT value FROM json_each(?))',(co,json.dumps(cohort))).fetchone()[0]
    require(count==len(cohort))
    keys=blank();total=blank();quarters={}
    require(isinstance(d['monthly'],list) and len(d['monthly'])==months)
    for i,b in enumerate(d['monthly']):
        require(b['month']==month_name(n+i))
        values={k:b[k] for k in keys}
        require(all(type(x) is int and x>=0 for x in values.values()))
        require(all(b[k]==x for k,x in finish(values).items()))
        qkey=b['month'][:4]+'-T'+str((int(b['month'][5:])-1)//3+1)
        q=quarters.setdefault(qkey,{'months':[],**blank()});q['months'].append(b['month'])
        for k,x in values.items():total[k]+=x;q[k]+=x
    require(d['totals']==finish(total))
    require(len(cohort)==total['open_count']+total['won_count'])
    require(d['quarterly']==[{'quarter':k,**finish(b)} for k,b in quarters.items()])
    for k in ('overdue','outside'):
        vals={key:d[k][key] for key in keys}
        require(all(type(x) is int and x>=0 for x in vals.values()) and d[k]==finish(vals))

def assignment_checks(c,result,members):
    for table,key,origin,report in (
        ('crm_assignment_events','opportunity_id','crm_opportunities','crm_assignment_history'),
        ('crm_customer_assignment_events','contact_id','contacts','crm_customer_assignment_history')):
        previous={}
        for e in c.execute('SELECT * FROM '+table+' ORDER BY company_id,'+key+',revision'):
            co,i=e['company_id'],e[key];scope=(co,i)
            pair=e['team_id'],e['owner_id'];rev,old=previous.get(scope,(0,(None,None)))
            try:
                require(e['revision']==rev+1 and pair!=old and reason(e['reason']))
                require((pair[0] is None)==(pair[1] is None))
                sql='SELECT 1 FROM '+origin+' WHERE company_id=? AND id=?'
                if origin=='contacts':sql+=" AND kind='cliente'"
                require(c.execute(sql,(co,i)).fetchone() is not None)
                if pair[0] is not None:
                    require(pair[1] in members.get((co,pair[0]),set()))
            except Exception:
                result[report].append({'company_id':co,key:i,'revision':e['revision']})
            previous[scope]=(e['revision'],pair)

def goal_checks(c,result,members):
    previous={}
    for e in c.execute('SELECT * FROM crm_goal_events ORDER BY company_id,team_id,owner_key,month,revision'):
        co,tid,owner,month=(e[k] for k in ('company_id','team_id','owner_key','month'))
        key=(co,tid,owner,month);rev,old=previous.get(key,(0,None))
        pair=e['target_count'],e['target_cents']
        try:
            require(e['revision']==rev+1 and pair!=old and reason(e['reason']))
            require(validate_month(month)==month and (co,tid) in members)
            require(owner==0 or owner in members[(co,tid)])
            require(type(pair[0]) is int and 0<=pair[0]<=10000 and type(pair[1]) is int and 0<=pair[1]<=10**14 and any(pair))
        except Exception:
            result['crm_goal_history'].append({'company_id':co,'team_id':tid,'owner_key':owner,'month':month,'revision':e['revision']})
        previous[key]=(e['revision'],pair)

def checks(c):
    result={k:[] for k in ('crm_scope_history','crm_team_history','crm_forecast_snapshot_integrity','crm_assignment_history','crm_customer_assignment_history','crm_goal_history')}
    prev={}
    for v in c.execute('SELECT * FROM crm_scope_events ORDER BY company_id,revision'):
        co=v['company_id'];old=prev.get(co,('company',0))
        if v['revision']!=old[1]+1 or v['mode'] not in ('company','assigned') or v['mode']==old[0] or not reason(v['reason']):
            result['crm_scope_history'].append({'company_id':co,'revision':v['revision']})
        prev[co]=(v['mode'],v['revision'])
    historic_members={}
    for h in c.execute('SELECT * FROM crm_teams ORDER BY id'):
        co=h['company_id'];tid=h['id']
        try:
            events=c.execute('SELECT * FROM crm_team_events WHERE company_id=? AND team_id=? ORDER BY revision',(co,tid)).fetchall()
            require(bool(events) and events[0]['actor']==h['created_by'] and events[0]['active']==1)
            for i,e in enumerate(events,1):
                members=json.loads(e['members_json'])
                x={'name':e['name'],'center_id':e['center_id'],'leader_id':e['leader_id'],'members':members,'active':bool(e['active']),'reason':e['reason']}
                require(e['revision']==i and e['active'] in (0,1) and normalize(x)==x)
                require(all(present(c,'users',uid) for uid in members))
                historic_members.setdefault((co,tid),set()).update(members)
                if e['center_id'] is not None:require(c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=?',(co,e['center_id'])).fetchone() is not None)
        except Exception:
            result['crm_team_history'].append({'company_id':co,'team_id':tid})
    assignment_checks(c,result,historic_members)
    goal_checks(c,result,historic_members)
    for v in c.execute('SELECT * FROM crm_forecast_snapshots ORDER BY id'):
        try:snapshot(c,v)
        except Exception:result['crm_forecast_snapshot_integrity'].append({'company_id':v['company_id'],'snapshot_id':v['id']})
    from crm_marketing_integrity import checks as marketing_checks
    result.update(marketing_checks(c))
    from crm_sales_integrity import checks as sales_checks
    result.update(sales_checks(c))
    return result

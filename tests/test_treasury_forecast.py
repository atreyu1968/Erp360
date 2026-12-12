from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base
import test_treasury_portfolio as portfolio
from integrity_report import inspect

class Forecast(base.V03):
 def fixtures(self):return portfolio.Portfolio.fixtures(self)
 def register(self,d,key):return portfolio.Portfolio.register(self,d,key)
 def make_document(self,*args,**kw):return portfolio.Portfolio.make_document(self,*args,**kw)
 def test_forecast_scenarios_and_revisions(self):
  q=self.req;a=self.a;pa=self.pa;y,chart,c,s,p,day=self.fixtures();ep=pa+'/treasury'
  cash=q(a,'POST',pa+'/accounting/accounts',{'code':'57000001','name':'Caja'})['id']
  q(a,'POST',ep+'/accounts',{'code':'CAJA','name':'Caja','kind':'caja','account_id':cash})
  j=q(a,'POST',pa+'/accounting/journal',{'request_key':'forecast-opening-001','date':day,'description':'Capital','lines':[{'account_id':cash,'debit':10000,'credit':0},{'account_id':chart['100'],'debit':0,'credit':10000}]})['id']
  q(a,'POST',pa+'/accounting/journal/'+str(j)+'/post',{'request_key':'forecast-post-0001','revision':0})
  dt=lambda n:(date.fromisoformat(day)+timedelta(days=n)).isoformat()
  for sale,contact,key,due in [(True,c,'F1',dt(5)),(False,s,'F2',dt(8)),(True,c,'F3',None)]:
   i=self.make_document(chart,contact,p,day,sale,key);path=ep+'/portfolio/documents/'+str(i)
   x=q(a,'GET',path);q(a,'POST',path+'/admit',{'request_key':'forecast-admit-'+key+'-0001','confirm_unpaid':True,'document_hash':x['data_hash'],'journal_hash':x['posted_hash'],'evidence':'Revisado','due_date':due})
  plan={'code':'ALQUILER','revision':0,'request_key':'forecast-manual-001','direction':'gasto','category':'alquiler','amount':3000,'active':True,'due_date':dt(10),'description':'Alquiler previsto','reason':'Contrato'}
  q(a,'POST',ep+'/plans',{**plan,'amount':0},422)
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(ep+'/plans',json=plan),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200]);i=rs[0].json()['id'];self.assertEqual(i,rs[1].json()['id'])
  url=ep+'/forecast?year_id='+str(y)+'&cutoff='+day+'&horizon=30&minimum=8000'
  b=q(a,'GET',url);self.assertEqual(b['opening'],10000);self.assertEqual(b['closing'],7000);self.assertEqual(b['maximum_gap'],1000);self.assertEqual(b['excluded']['undated_receipts'],9200)
  self.assertEqual(b['daily'][4]['receipts'],9200);self.assertEqual(b['daily'][7]['payments'],9200)
  snap={'year_id':y,'cutoff':day,'horizon':30,'minimum':8000,'scenario':'base','preview_hash':b['preview_hash'],'confirm':True,'request_key':'forecast-snapshot-001'}
  sid=q(a,'POST',ep+'/forecast-snapshots',snap)['id']
  self.assertTrue(q(a,'POST',ep+'/forecast-snapshots',snap)['replayed'])
  self.assertEqual(q(a,'GET',ep+'/forecast-snapshots/'+str(sid))['forecast']['closing'],7000)
  opt=q(a,'GET',url+'&scenario=optimista');self.assertEqual(opt['closing'],7300)
  pes=q(a,'GET',url+'&scenario=pesimista');self.assertEqual(pes['closing'],4860);self.assertEqual(pes['lowest_balance'],-2500);self.assertEqual(pes['maximum_gap'],10500)
  q(a,'POST',ep+'/plans/'+str(i),{**plan,'request_key':'forecast-manual-002','active':False},409)
  q(a,'POST',ep+'/plans/'+str(i),{**plan,'revision':1,'request_key':'forecast-manual-002','active':False})
  self.assertEqual(q(a,'GET',url)['closing'],10000)
  self.assertEqual(q(a,'GET',ep+'/forecast-snapshots/'+str(sid))['forecast']['closing'],7000)
  self.assertEqual(len(q(a,'GET',ep+'/plans/'+str(i))['history']),2)
  r=a.get(url.replace('/forecast?','/forecast/export?'));self.assertEqual(r.status_code,200);self.assertTrue(r.content.startswith(b'PK'))
  self.assertTrue(inspect(base.erp.DB)['ok'])
  q(self.b,'GET',url,status=403);q(self.b,'GET',ep+'/plans/'+str(i),status=403);q(self.b,'GET',ep.replace(pa,self.pb)+'/plans/'+str(i),status=404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(self.v,'GET',url);q(self.v,'POST',ep+'/plans',plan,403)

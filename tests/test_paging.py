import test_v03 as base
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
import statistics

class Paging(base.V03):
 def test_catalogue_volume_and_concurrent_reads(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  co=int(pa.split('/')[-1]);other=int(pb.split('/')[-1])
  with base.erp.db() as c:
   c.executemany('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',[(co,f'R-{i:05}',f'Artículo {i:05}',1000,700) for i in range(5000)])
   c.execute('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',(other,'PRIVATE','Exclusivo',1000,700))
   c.execute("UPDATE products SET active=0 WHERE company_id=? AND sku='R-04999'",(co,))
  first=q(a,'GET',pa+'/products-page')
  self.assertEqual((first['total'],len(first['items']),first['page']),(5000,25,1))
  second=q(a,'GET',pa+'/products-page?page=2')
  self.assertFalse(set(x['id'] for x in first['items'])&set(x['id'] for x in second['items']))
  self.assertEqual(q(a,'GET',pa+'/products-page?q=articulo%2004999')['total'],1)
  self.assertEqual(q(a,'GET',pa+'/products-page?status=archived')['total'],1)
  self.assertEqual(q(a,'GET',pa+'/products-page?status=active')['total'],4999)
  self.assertEqual(q(a,'GET',pa+'/products-page?q=PRIVATE')['total'],0)
  self.assertEqual(q(b,'GET',pb+'/products-page')['total'],1)
  q(b,'GET',pa+'/products-page',status=403)
  q(a,'GET',pa+'/products-page?size=5000',status=422)
  self.assertEqual(q(a,'GET',pa+'/products-page?page=99999&size=100')['page'],50)
  self.assertEqual(q(a,'GET',pa+'/catalogue?include_classifications=false')['classifications'],[])
  def request(i):
   start=perf_counter()
   r=a.get(pa+f'/products-page?page={i%50+1}&size=100&q=articulo')
   elapsed=perf_counter()-start
   self.assertEqual(r.status_code,200)
   self.assertEqual(len(r.json()['items']),100)
   self.assertEqual(r.json()['total'],5000)
   return elapsed
  start=perf_counter()
  with ThreadPoolExecutor(max_workers=8) as pool: times=list(pool.map(request,range(80)))
  total=perf_counter()-start
  print(f'Catalogue load: 5000 rows; 80 requests; 8 threads; wall={total:.3f}s; median={statistics.median(times):.3f}s; max={max(times):.3f}s')

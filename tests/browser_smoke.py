"""Browser smoke test using a disposable server and database."""
import os,sys,tempfile,subprocess,time,socket
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
PW='Test-browser-only-2026'
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    env={**os.environ,'ERP_DB':str(Path(tmp)/'smoke.sqlite3'),'ERP_SECURE_COOKIE':'0'}
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=env)
    try:
        for _ in range(100):
            try:
                with urlopen(url+'/api/setup',timeout=1):break
            except OSError:time.sleep(.1)
        else:raise RuntimeError('No arranca el servidor de pruebas')
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            ctx=browser.new_context(viewport={'width':1440,'height':900})
            page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def post(path,data):
                r=ctx.request.post(url+'/api'+path,data=data,headers={'X-ERP-Request':'1'})
                assert r.ok,(path,r.status,r.text())
                return r.json()
            post('/setup',{'email':'root@example.org','password':PW})
            co=post('/companies',{'name':'Empresa A','tax_id':'A','region':'IGIC','admin_email':'admin@example.org','admin_password':PW})['id']
            post('/companies',{'name':'Empresa B','tax_id':'B','region':'IVA','admin_email':'admin@example.org','admin_password':PW})
            post('/login',{'email':'admin@example.org','password':PW})
            for i in range(30):
                post(f'/c/{co}/products',{'sku':f'REF-{i:03}','name':f'Artículo {i:03}','price':'10','tax':'7'})
            page.goto(url);expect(page.locator('#content h1')).to_have_text('Tu empresa, bajo control.')
            page.locator('#nav [data-go="Artículos"]').click()
            expect(page.get_by_role('tab',name='Catálogo',exact=True)).to_have_attribute('aria-selected','true')
            catalog=page.locator('#panel-catalogue')
            expect(catalog.locator('tbody tr:visible')).to_have_count(25)
            catalog.get_by_role('button',name='Página siguiente').click()
            expect(catalog.locator('tbody tr:visible')).to_have_count(5)
            catalog.get_by_role('searchbox',name='Filtrar tabla').fill('articulo 029')
            expect(catalog.locator('tbody tr:visible')).to_have_count(1)
            catalog.get_by_role('searchbox',name='Filtrar tabla').fill('')
            page.get_by_role('tab',name='Familias').click()
            expect(page.locator('#panel-catalogue')).to_be_hidden()
            page.get_by_role('button',name='Nueva familia').click()
            expect(page.get_by_role('dialog')).to_be_visible()
            page.keyboard.press('Escape');expect(page.get_by_role('dialog')).to_be_hidden()
            page.locator('#nav [data-go="Almacenes"]').click()
            expect(page.get_by_role('tab',name='Existencias',exact=True)).to_have_attribute('aria-selected','true')
            page.get_by_role('tab',name='Calidad',exact=True).click()
            expect(page.locator('#panel-quality')).to_be_visible()
            expect(page.locator('#panel-stock')).to_be_hidden()
            page.get_by_role('tab',name='Lotes y series').click()
            expect(page.get_by_role('button',name='Nuevo lote / serie')).to_be_visible()
            page.locator('#nav [data-go="Compras"]').click()
            page.get_by_role('tab',name='Aprovisionamiento').click()
            expect(page.get_by_role('button',name='Priorizar coste')).to_be_visible()
            # B2B synthetic lifecycle through the actual invoice lab UI.
            issue=post(f'/c/{co}/billing/issuance-lab',{'request_key':'browser-b2b-issue-0001','region':'IGIC','base_cents':10000})['id']
            ep=f'/c/{co}/billing/issuance-lab/{issue}/b2b'
            page.locator('#nav [data-go="Facturación"]').click()
            def open_b2b():
                page.get_by_role('tab',name='Laboratorio',exact=True).click()
                page.get_by_role('button',name='Emisión de ensayo',exact=True).click()
                page.locator(f'[data-vfissueid="{issue}"]').click()
                page.get_by_role('button',name='Estados B2B',exact=True).click()
                expect(page.get_by_role('dialog')).to_be_visible()
            open_b2b()
            page.get_by_role('button',name='Registrar aceptación comercial',exact=True).click()
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            open_b2b()
            expect(page.locator('#fields')).to_contain_text('Aceptada')
            page.get_by_role('button',name='Registrar pago parcial',exact=True).click()
            page.locator('#f_amount').fill('20')
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            open_b2b()
            expect(page.locator('#fields')).to_contain_text('Pago parcial')
            page.get_by_role('button',name='Registrar pago completo',exact=True).click()
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            state=ctx.request.get(url+'/api'+ep).json()
            assert state['paid_cents']==10700 and state['outstanding_cents']==0 and state['revision']==3,state
            assert not state['transmission']
            # Document-to-accounting bridge, actual UI and persisted balanced proposal.
            import datetime
            sid=post(f'/c/{co}/billing/series',{'code':'F','label':'General','year':datetime.date.today().year,'kind':'ordinaria'})['id']
            cid=post(f'/c/{co}/contacts',{'kind':'cliente','name':'Cliente contable'})['id']
            pid=post(f'/c/{co}/products',{'sku':'ACCT','name':'Servicio contable','price':'100','tax':'7'})['id']
            src=post(f'/c/{co}/documents',{'kind':'factura_borrador','contact_id':cid,'lines':[{'product_id':pid,'quantity':'1'}]})['id']
            prep=post(f'/c/{co}/billing/preparations',{'source_id':src,'series_id':sid})['id']
            page.locator('#nav [data-go="Facturación"]').click()
            def open_accounting():
                page.get_by_role('tab',name='Borradores',exact=True).click()
                page.locator(f'[data-billing-detail="{prep}"]').click()
                page.get_by_role('button',name='Propuestas contables',exact=True).click()
                expect(page.get_by_role('dialog')).to_be_visible()
            open_accounting()
            page.locator('#f_acct_0').select_option('705')
            page.get_by_role('button',name='Generar propuesta contable',exact=True).click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            open_accounting()
            expect(page.locator('#fields')).to_contain_text('Prestaciones de servicios')
            expect(page.locator('#fields')).to_contain_text('Vigente')
            data=ctx.request.get(url+f'/api/c/{co}/billing/preparations/{prep}/accounting').json()
            assert len(data['history'])==1 and data['history'][0]['debit_total']==10700 and data['history'][0]['credit_total']==10700 and not data['posted'],data
            page.keyboard.press('Escape')
            # Extended billing audit and production blockers are visible in the actual UI.
            page.get_by_role('tab',name='Laboratorio',exact=True).click()
            page.get_by_role('button',name='Auditoría técnica',exact=True).click()
            expect(page.locator('#fields')).to_contain_text('auditoría ampliada')
            expect(page.locator('#fields')).to_contain_text('propuestas contables')
            expect(page.locator('#fields')).to_contain_text('NO APTO PARA EMISIÓN FISCAL')
            page.keyboard.press('Escape')
            # Accounting chart: company-scoped initialization, filter and custom subaccount.
            page.locator('#nav [data-go="Contabilidad"]').click()
            expect(page.locator('#content h1')).to_have_text('Plan contable')
            page.get_by_role('button',name='Cargar plantilla PGC',exact=True).click()
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            page.get_by_role('button',name='Nueva cuenta',exact=True).click()
            page.locator('#f_code').fill('43000001')
            page.locator('#f_name').fill('Cliente prueba contable')
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            page.get_by_role('searchbox',name='Filtrar tabla').fill('43000001')
            expect(page.locator('#content tbody')).to_contain_text('Cliente prueba contable')
            page.locator('#content tbody tr:visible').get_by_role('button',name='Editar ficha').click()
            expect(page.locator('#f_name')).to_have_value('Cliente prueba contable')
            page.keyboard.press('Escape')
            # Accounting years: create, select, and lock the first period through the UI.
            page.get_by_role('button',name='Ejercicios contables',exact=True).click()
            page.get_by_role('button',name='Nuevo ejercicio',exact=True).click()
            page.locator('#f_label').fill('Ejercicio prueba')
            page.locator('#f_start_date').fill('2026-07-01')
            page.locator('#f_end_date').fill('2027-06-30')
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            def open_year():
                page.get_by_role('button',name='Ejercicios contables',exact=True).click()
                page.get_by_role('button',name='Ver periodos',exact=True).click()
                expect(page.locator('#mt')).to_contain_text('Ejercicio prueba')
            open_year()
            page.get_by_role('button',name='Seleccionar ejercicio',exact=True).click()
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            expect(page.locator('#content')).to_contain_text('Ejercicio prueba')
            open_year()
            page.get_by_role('button',name='Bloquear',exact=True).first.click()
            page.locator('#f_reason').fill('Prueba de bloqueo')
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            open_year()
            expect(page.get_by_role('button',name='Desbloquear',exact=True)).to_be_visible()
            expect(page.locator('#fields')).to_contain_text('Prueba de bloqueo')
            page.keyboard.press('Escape')
            # Journal: enter a balanced manual entry, post and consult its immutable detail.
            page.get_by_role('button',name='Libro diario',exact=True).click()
            page.get_by_role('button',name='Nuevo asiento',exact=True).click()
            page.locator('#f_date').fill('2026-08-03')
            page.locator('#f_description').fill('Aportación de capital de prueba')
            page.locator('#f_reference').fill('CAP-001')
            page.locator('[data-jfield="account"]').nth(0).select_option(label='572 · Bancos e instituciones de crédito c/c vista, euros')
            page.locator('[data-jfield="account"]').nth(1).select_option(label='100 · Capital social')
            page.locator('[data-jfield="debit"]').nth(0).fill('1000')
            page.locator('[data-jfield="credit"]').nth(1).fill('1000')
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            page.get_by_role('button',name='Libro diario',exact=True).click()
            page.get_by_role('button',name='Ver asiento',exact=True).click()
            page.get_by_role('button',name='Contabilizar',exact=True).click()
            page.locator('#save').click()
            expect(page.get_by_role('dialog')).to_be_hidden()
            page.get_by_role('button',name='Libro diario',exact=True).click()
            page.get_by_role('button',name='Ver asiento',exact=True).click()
            expect(page.locator('#fields')).to_contain_text('contabilizado')
            expect(page.locator('#fields')).to_contain_text('Huella:')
            page.keyboard.press('Escape')
            # General ledger: inspect bank balance and navigate to the original entry.
            page.get_by_role('button',name='Libro mayor',exact=True).click()
            expect(page.locator('#mt')).to_contain_text('Libro mayor')
            page.locator('#f_account').select_option(label='572 · Bancos e instituciones de crédito c/c vista, euros')
            page.get_by_role('button',name='Consultar extracto',exact=True).click()
            expect(page.locator('#mt')).to_contain_text('572')
            expect(page.locator('#fields')).to_contain_text('Saldo final')
            expect(page.locator('#fields')).to_contain_text('CAP-001')
            page.get_by_role('button',name='Asiento 1',exact=True).click()
            expect(page.locator('#fields')).to_contain_text('Huella:')
            page.get_by_role('button',name='Volver al mayor',exact=True).click()
            expect(page.locator('#mt')).to_contain_text('572')
            page.keyboard.press('Escape')
            page.locator('#company').select_option(label='Empresa B')
            expect(page.locator('#content h1')).to_have_text('Tu empresa, bajo control.')
            page.locator('#nav [data-go="Artículos"]').click()
            expect(page.locator('#panel-catalogue tbody')).to_contain_text('Sin registros')
            page.set_viewport_size({'width':390,'height':844})
            page.locator('#hamb').click()
            page.locator('#nav [data-go="Almacenes"]').click()
            expect(page.get_by_role('tab',name='Existencias',exact=True)).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'),'Desbordamiento horizontal móvil'
            assert not errors,errors
            browser.close()
    finally:
        server.terminate()
        try:server.wait(timeout=10)
        except subprocess.TimeoutExpired:server.kill();server.wait()

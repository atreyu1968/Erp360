"""Read-only readiness assessment. Never a declaration of regulatory compliance."""
import json,os
from pathlib import Path
from datetime import datetime,timezone
from fastapi import Request
from billing_lab import check as lab_check
from verifactu_test import selftest
from fiscal_issuance_lab import check as issuance_check
from fiscal_lab_pdf import archive_check
from verifactu_xml import report_data as xml_report
from verifactu_queue import hash_bytes,mock_response,WAIT,MAX_ATTEMPTS
from verifactu_connection import local_report
from billing_audit import check_extended

BLOCKERS=[
 ('emision','Numeración fiscal, emisión y registro de alta atómicos','Motor aislado de ensayo; emisión fiscal no implementada'),
 ('rectificacion','Rectificación y anulación de registros emitidos','Anulación de altas de ensayo; no fiscal'),
 ('huella','Huella reglamentaria vinculada a cada registro fiscal','Solo vectores y XML sintético'),
 ('xml','Validación con XSD oficiales y reglas de negocio','Validación oficial y reglas pendientes'),
 ('qr','QR y leyenda en factura fiscal emitida','Solo hoja de ensayo'),
 ('remision','Remisión automática segura y respuestas oficiales','Sin transporte SOAP real'),
 ('recuperacion','Continuidad, conservación y exportación reglamentaria','Copias locales; pruebas integrales pendientes'),
 ('seguridad','Control de cambios, acceso y auditoría de seguridad','Sin auditoría independiente'),
 ('identidad','Autorización y confianza de certificados','Sin verificación de titularidad/revocación'),
 ('facturae','Facturae 3.2.2, XAdES y recepción','Firma ficticia; confianza, revocación y validación oficial pendientes'),
 ('face','FACe y DIR3','Directorio local sin verificación oficial ni presentación'),
 ('ubl','UBL 2.5 y EN 16931','Perfil sintético; XSD y reglas oficiales pendientes'),
 ('b2b','Estados B2B y solución pública','Historial local; formato, plazos y comunicaciones oficiales pendientes'),
 ('contabilidad','Integración contable y tesorería','Propuestas no contabilizadas; sin diario ni cobros reales'),
 ('declaracion','Declaración responsable del productor por versión','No emitida; cumplimiento no acreditado')
]
QUERIES={
 'series_empresa':"SELECT COUNT(*) FROM invoice_preparations p JOIN invoice_series s ON s.id=p.series_id WHERE p.company_id=? AND p.company_id<>s.company_id",
 'origen_empresa':"SELECT COUNT(*) FROM invoice_preparations p JOIN documents d ON d.id=p.source_id WHERE p.company_id=? AND p.company_id<>d.company_id",
 'enlaces_empresa':"SELECT COUNT(*) FROM invoice_source_links l JOIN invoice_preparations p ON p.id=l.preparation_id JOIN documents d ON d.id=l.source_id WHERE p.company_id=? AND p.company_id<>d.company_id",
 'enlace_principal':"SELECT COUNT(*) FROM invoice_preparations p WHERE p.company_id=? AND NOT EXISTS(SELECT 1 FROM invoice_source_links l WHERE l.source_id=p.source_id AND l.preparation_id=p.id)",
 'contrato_empresa':"SELECT COUNT(*) FROM billing_contracts b JOIN contacts c ON c.id=b.contact_id WHERE b.company_id=? AND b.company_id<>c.company_id",
 'periodo_empresa':"SELECT COUNT(*) FROM billing_contract_runs r JOIN billing_contracts b ON b.id=r.contract_id JOIN invoice_preparations p ON p.id=r.preparation_id WHERE b.company_id=? AND b.company_id<>p.company_id",
 'reversion_empresa':"SELECT COUNT(*) FROM draft_reversals r JOIN invoice_preparations p ON p.id=r.original_id JOIN invoice_preparations q ON q.id=r.reversal_id WHERE p.company_id=? AND p.company_id<>q.company_id",
 'laboratorio_empresa':"SELECT COUNT(*) FROM billing_lab_records r JOIN invoice_preparations p ON p.id=r.preparation_id JOIN invoice_series s ON s.id=r.series_id WHERE r.company_id=? AND (r.company_id<>p.company_id OR r.company_id<>s.company_id OR r.series_id<>p.series_id)"
}
def register_readiness(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','role')})
    app.add_api_route('/api/c/{co}/billing/readiness',report,methods=['GET'])

def check_company(c,co):
    checks={k:c.execute(q,(co,)).fetchone()[0] for k,q in QUERIES.items()}
    for k in ('borrador_estado','revision_historial','importe_lineas','cola_huella','cola_historial'):checks[k]=0
    for p in c.execute('SELECT * FROM invoice_preparations WHERE company_id=?',(co,)):
        try:
            s=json.loads(p['snapshot'])
            if s['status']!='borrador_no_fiscal' or s['number'] is not None:checks['borrador_estado']+=1
            t=s['totals'];ls=s['lines'];base=sum(x['base'] for x in ls);tax=sum(x['tax_amount'] for x in ls);extra=sum(x.get('surcharge_amount',0) for x in ls)
            if (t['base'],t['tax'],t.get('surcharge',0),t['total'],t.get('payable',t['total']))!=(base,tax,extra,base+tax+extra,base+tax+extra-t.get('withholding',0)):checks['importe_lineas']+=1
        except (ValueError,TypeError,KeyError):checks['borrador_estado']+=1
        revs=[x[0] for x in c.execute('SELECT revision FROM invoice_draft_revisions WHERE preparation_id=? ORDER BY revision',(p['id'],))]
        if p['revision']!=len(revs) or any(v!=i for i,v in enumerate(revs)):checks['revision_historial']+=1
    for q in c.execute('SELECT * FROM vf_lab_queue WHERE company_id=?',(co,)):
        if hash_bytes(q['payload'])!=q['payload_hash']:checks['cola_huella']+=1
        hs=list(c.execute('SELECT * FROM vf_lab_attempts WHERE job_id=? ORDER BY attempt',(q['id'],)))
        try:
            valid=len(hs)==q['attempts'] and len(hs)<=MAX_ATTEMPTS
            state='pendiente';last=None
            for i,h in enumerate(hs,1):
                when=datetime.fromisoformat(h['created']);r=json.loads(h['response'])
                valid=valid and h['attempt']==i and state in ('pendiente','espera') and (last is None or (when-last).total_seconds()>=WAIT) and r==mock_response(h['scenario'])
                state=('revision_manual' if i>=MAX_ATTEMPTS else 'espera') if not r['received'] else {'Correcto':'correcto','ParcialmenteCorrecto':'parcial','Incorrecto':'incorrecto'}[r['EstadoEnvio']]
                last=when
            valid=valid and q['state']==state
            if last is not None:valid=valid and (datetime.fromisoformat(q['next_attempt'])-last).total_seconds()==WAIT
            if not valid:checks['cola_historial']+=1
        except (ValueError,TypeError,KeyError):checks['cola_historial']+=1
    chain=lab_check(c,co)
    checks['cadena_lab']=len(chain['issues'])
    checks['emision_lab']=len(issuance_check(c,co)['issues'])
    checks['pdf_archivados_lab']=len(archive_check(c,co))
    checks.update(check_extended(c,co))
    return checks

def report(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion')
        checks=check_company(c,co);cert=local_report(c,co)['local_certificate']
    vectors=selftest()['ok']
    xml=xml_report(os.environ.get('ERP_VF_XSD_DIR',str(Path(__file__).parent/'aeat_xsd')))
    return {'version':app.version,'generated':datetime.now(timezone.utc).isoformat(),'environment':'DEVELOPMENT_ONLY','production_ready':False,'declaration_issued':False,'internal_checks_ok':not any(checks.values()) and vectors and xml['valid'] is not False,'checks':checks,'hash_vectors_ok':vectors,'local_xsd_status':xml['status'],'local_xsd_valid':xml['valid'],'certificate_local':cert,'blockers':[{'id':k,'requirement':title,'status':s} for k,title,s in BLOCKERS]}

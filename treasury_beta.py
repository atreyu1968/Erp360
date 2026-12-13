"""Treasury beta: explicit readiness and database protections."""
from fastapi import Request
from treasury import access

def register_beta(g):
    globals().update({k:g[k] for k in ('app','db')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute('PRAGMA user_version=58')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/treasury/readiness',readiness,methods=['GET'])

def readiness(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        counts={}
        for name,table in [('accounts','treasury_accounts'),('portfolio','treasury_portfolio'),('receipts','treasury_receipts'),
          ('payments','treasury_payments'),('statements','treasury_bank_statements'),('reconciliations','treasury_reconciliations'),
          ('batches','treasury_sepa_batches'),('forecasts','treasury_forecast_snapshots')]:
            counts[name]=c.execute(f'SELECT COUNT(*) FROM {table} WHERE company_id=?',(co,)).fetchone()[0]
        return {'counts':counts,'schema':c.execute('PRAGMA user_version').fetchone()[0],
          'bank_execution_enabled':False,'production_ready':False,
          'blockers':['Validación bancaria de XML ISO 20022 y reglas EPC; no transmisión real.',
          'Norma 43, CAMT.053, devoluciones y rectificación de extractos.',
          'Gestión de anticipos, comisiones, divisas y renegociación tras liquidaciones.',
          'Cifrado específico, segregación de autorizaciones, auditoría externa y pruebas de carga multiusuario.',
          'Verificación fiscal y comercial integral pendiente.'],
          'note':'Inventario de registros de esta empresa; no certificación de integridad, cumplimiento ni aptitud comercial.'}

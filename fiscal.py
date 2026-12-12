"""Structural fiscal checks for non-fiscal invoice drafts, not tax advice or a tax determination engine."""
from fastapi import HTTPException

TREATMENTS={
    'sujeta':'Sujeta y no exenta',
    'exenta':'Exenta',
    'no_sujeta':'No sujeta',
    'inversion':'Inversión del sujeto pasivo',
    'pendiente':'Pendiente de clasificación'
}
REFERENCES={
    'IVA':'https://www.boe.es/buscar/act.php?id=BOE-A-1992-28740',
    'IGIC':'https://www3.gobiernodecanarias.org/tributos/atc/es/w/igic-impuesto-general-indirecto-canario-',
    'facturacion':'https://www.boe.es/buscar/act.php?id=BOE-A-2012-14696'
}

def classify(line,tax,surcharge,region,reference):
    mode=line.get('treatment','sujeta' if tax else 'pendiente')
    if mode not in TREATMENTS:raise HTTPException(422,'Tratamiento fiscal desconocido')
    if mode in ('exenta','no_sujeta','inversion') and (tax or surcharge):
        raise HTTPException(422,'La operación sin repercusión no puede incluir cuota ni recargo')
    if mode in ('exenta','no_sujeta','inversion') and not reference:
        raise HTTPException(422,'Indica el fundamento fiscal de la operación sin repercusión')
    if mode=='pendiente' and (tax or surcharge):
        raise HTTPException(422,'La clasificación pendiente solo admite tipo cero')
    if mode=='sujeta' and not tax and not reference:
        raise HTTPException(422,'Justifica la aplicación del tipo cero')
    if surcharge and (region!='IVA' or mode!='sujeta' or not tax or not reference):
        raise HTTPException(422,'El recargo de equivalencia requiere IVA repercutido y fundamento fiscal')
    return mode

def group(lines):
    result={}
    for l in lines:
        mode=l.get('treatment','sujeta' if l['tax'] else 'pendiente')
        key=(mode,l['tax'],l.get('surcharge_rate',0),l.get('fiscal_reference',''))
        x=result.setdefault(key,dict(treatment=mode,rate=key[1],surcharge_rate=key[2],fiscal_reference=key[3],base=0,tax=0,surcharge=0))
        x['base']+=l['base'];x['tax']+=l['tax_amount'];x['surcharge']+=l.get('surcharge_amount',0)
    return [result[k] for k in sorted(result)]

def warnings(lines):
    result=[]
    if any(l.get('treatment','sujeta' if l['tax'] else 'pendiente')=='pendiente' for l in lines):
        result.append('Fiscal: hay líneas al 0 % pendientes de clasificación')
    if any(l.get('treatment','sujeta') in ('exenta','no_sujeta','inversion') or l.get('surcharge_rate',0) or not l['tax'] for l in lines):
        result.append('Fiscal: comprobar fundamento, localización y tipos aplicables antes de emitir')
    return result

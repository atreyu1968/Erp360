"""Windows publisher verification for staged installers; never executes them."""
import argparse
import base64
import json
import os
import sqlite3
import subprocess
from pathlib import Path

import update_center as u
import update_store as s
import update_staging as g

# Fixed program; untrusted paths are data in the environment, not source code.
SCRIPT=r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$sig = Microsoft.PowerShell.Security\Get-AuthenticodeSignature -LiteralPath $env:ERP360_VERIFY_FILE
if ($null -eq $sig -or @($sig).Count -ne 1) { throw 'Ambiguous signature' }
$sha = [System.Security.Cryptography.SHA256]::Create()
try {
    $signer = $null
    if ($null -ne $sig.SignerCertificate) {
        $signer = [BitConverter]::ToString($sha.ComputeHash($sig.SignerCertificate.RawData)).Replace('-','').ToLowerInvariant()
    }
    $result = @{
        status = $sig.Status.ToString()
        signature_type = $sig.SignatureType.ToString()
        signer_sha256 = $signer
        timestamp_present = ($null -ne $sig.TimeStamperCertificate)
    }
    $result | ConvertTo-Json -Compress
} finally { $sha.Dispose() }
"""

def platform_report(path):
    if os.name!='nt':
        raise u.UpdateError('Authenticode requiere Windows')
    system=Path(os.environ['SystemRoot'])
    exe=system/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    u.regular(exe)
    env={**os.environ,'ERP360_VERIFY_FILE':str(path)}
    # Avoid module discovery in user-writable directories. The OS is trusted.
    env['PSModulePath']=str(exe.parent/'Modules')
    command=base64.b64encode(SCRIPT.encode('utf-16-le')).decode('ascii')
    try:
        process=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive',
                                '-EncodedCommand',command],env=env,cwd=exe.parent,
                               capture_output=True,timeout=60,check=True)
    except (subprocess.SubprocessError,OSError) as exc:
        raise u.UpdateError('No se pudo completar la comprobación de Windows') from exc
    if len(process.stdout)>u.MAX_MANIFEST:
        raise u.UpdateError('Informe de Windows demasiado grande')
    return s.decode(process.stdout)

def check_report(report,fingerprint):
    if not u.matches(fingerprint,r'[0-9a-f]{64}'):
        raise u.UpdateError('Huella de editor inválida')
    if not isinstance(report,dict) or set(report)!={'status','signature_type','signer_sha256','timestamp_present'}:
        raise u.UpdateError('Informe Authenticode inválido')
    if report['status']!='Valid' or report['signature_type']!='Authenticode':
        raise u.UpdateError('Firma incrustada no validada por Windows')
    if report['signer_sha256']!=fingerprint:
        raise u.UpdateError('El certificado no coincide con el editor autorizado')
    if report['timestamp_present'] is not True:
        raise u.UpdateError('No se ha identificado certificado de sellado temporal')
    return {'authenticode_verified':True,'publisher_sha256':fingerprint,
            'timestamp_certificate_present':True,'installation_authorized':False}

def verify(root,stage_id,fingerprint,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación de la huella de editor externa')
    if not u.matches(fingerprint,r'[0-9a-f]{64}'):
        raise u.UpdateError('Huella de editor inválida')
    with s.maintenance(root) as root:
        now=s.current_date(today)
        before=g.recheck_locked(root,stage_id,now)
        # Portable ZIP is not a PE installer; its internal signatures need a separate policy.
        if not before['filename'].endswith('.exe'):
            raise u.UpdateError('Se requiere un instalador EXE; Portable no admitido')
        path=g.staging_root(root)/stage_id/before['filename']
        u.regular(path)
        result=check_report(platform_report(path),fingerprint)
        final_now=s.current_date(today)
        if final_now<now:
            raise u.UpdateError('Reloj anterior al inicio de comprobación')
        after=g.recheck_locked(root,stage_id,final_now)
        if before!=after:
            raise u.UpdateError('La preparación ha cambiado')
        return {**after,**result,'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--stage-id',required=True)
    parser.add_argument('--publisher-sha256',required=True)
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        result=verify(a.target,a.stage_id,a.publisher_sha256,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        parser.exit(1,f'Firma de editor rechazada: {exc}\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())

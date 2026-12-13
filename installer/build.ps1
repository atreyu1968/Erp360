param([string]$OutputDirectory = "", [string]$Compiler = "")
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $root 'dist\windows' }
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
if (-not $Compiler) {
    $candidate = Join-Path "${env:ProgramFiles(x86)}" 'Inno Setup 6\ISCC.exe'
    if (Test-Path $candidate) { $Compiler = $candidate }
    else { $Compiler = (Get-Command ISCC.exe -ErrorAction Stop).Source }
}
$match = [regex]::Match((Get-Content (Join-Path $root 'app.py') -Raw), "version='([A-Za-z0-9._-]+)'")
if (-not $match.Success) { throw 'No se encuentra la versión de ERP360' }
$version = $match.Groups[1].Value
$stage = Join-Path ([IO.Path]::GetTempPath()) ('erp360-installer-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path (Join-Path $stage 'payload') | Out-Null
    $payload = Join-Path $stage 'payload'
    # Allowlist: never include live data, backups, logs, credentials or .git.
    Get-ChildItem -LiteralPath $root -File | Where-Object { $_.Extension -in '.py','.bat','.cs' -and $_.Name -notlike 'test_*' } | Copy-Item -Destination $payload
    Copy-Item (Join-Path $root 'requirements.txt') $payload
    Copy-Item (Join-Path $root 'static') $payload -Recurse
    foreach ($name in @('ERP360.iss','ABRIR_CENTRO.bat','ANTES_DE_INSTALAR.txt','DESPUES_DE_INSTALAR.txt')) {
        Copy-Item (Join-Path $PSScriptRoot $name) $stage
    }
    & $Compiler '/Qp' "/DAppVersion=$version" "/O$OutputDirectory" (Join-Path $stage 'ERP360.iss')
    if ($LASTEXITCODE -ne 0) { throw "ISCC terminó con código $LASTEXITCODE" }
    $exe = Join-Path $OutputDirectory "ERP360-Local-Setup-$version.exe"
    if (-not (Test-Path $exe -PathType Leaf)) { throw 'No se generó el instalador' }
    $hash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $([IO.Path]::GetFileName($exe))" | Set-Content -Encoding ascii "$exe.sha256"
    Write-Output $exe
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}

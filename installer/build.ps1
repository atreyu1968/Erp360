param([string]$OutputDirectory = "", [string]$Compiler = "", [switch]$Offline)
$ErrorActionPreference = 'Stop'
if (-not $Offline) { throw 'Laboratorio: Online no autorizado hasta validar su runtime externo' }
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
    Get-ChildItem -LiteralPath $root -File | Where-Object { $_.Extension -in '.py','.bat','.cs' -and $_.Name -notlike 'test_*' -and $_.Name -notlike 'update_*' } | Copy-Item -Destination $payload
    Copy-Item (Join-Path $root 'requirements.txt') $payload
    $lock = Join-Path $root 'acceptance/windows-cp314-security.lock'
    Copy-Item -LiteralPath $lock -Destination $payload
    Copy-Item (Join-Path $root 'static') $payload -Recurse
    foreach ($name in @('ERP360.iss','ABRIR_CENTRO.bat','ANTES_DE_INSTALAR.txt','DESPUES_DE_INSTALAR.txt')) {
        Copy-Item (Join-Path $PSScriptRoot $name) $stage
    }
    # Reject syntax errors before generating an installer.
    & python -c "import pathlib,sys; [compile(pathlib.Path(p).read_text(encoding='utf-8-sig'),p,'exec') for p in sys.argv[1:]]" (Join-Path $PSScriptRoot 'offline_bootstrap.py') (Join-Path $root 'deploy.py') (Join-Path $root 'pip_bootstrap.py')
    if ($LASTEXITCODE -ne 0) { throw 'Código de instalación Python inválido' }
    $defines = @("/DAppVersion=$version")
    $suffix = ''
    if ($Offline) {
        $base = (& python -c "import sys,sqlite3,struct; assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0' and struct.calcsize('P')==8; print(sys.base_prefix)").Trim()
        if ($LASTEXITCODE -ne 0) { throw 'Se requiere runtime de laboratorio Python 3.14.11 x64 y SQLite 3.55.0' }
        $runtime = Join-Path $stage 'runtime'
        New-Item -ItemType Directory -Path $runtime | Out-Null
        foreach ($name in @('DLLs','Lib','tcl','python.exe','pythonw.exe','python3.dll','python314.dll','LICENSE.txt')) {
            Copy-Item -LiteralPath (Join-Path $base $name) -Destination $runtime -Recurse
        }
        Get-ChildItem -LiteralPath $base -Filter 'vcruntime*.dll' -File | Copy-Item -Destination $runtime
        $site = Join-Path $runtime 'Lib\site-packages'
        if (Test-Path $site) { Remove-Item -LiteralPath $site -Recurse -Force }
        New-Item -ItemType Directory -Path $site | Out-Null
        & (Join-Path $runtime 'python.exe') -I -c "import tkinter,sqlite3,venv,struct,sys; assert struct.calcsize('P')==8 and sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0'"
        if ($LASTEXITCODE -ne 0) { throw 'Runtime autónomo incompleto' }
        $wheels = Join-Path $stage 'wheels'
        New-Item -ItemType Directory -Path $wheels | Out-Null
        & python (Join-Path $root 'pip_bootstrap.py') --wheelhouse $wheels --allow-network --fetch-only
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo verificar pip fijado' }
        & python -I -m pip --isolated --disable-pip-version-check download --only-binary=:all: --require-hashes --dest $wheels -r $lock
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar el repositorio de ruedas' }
        & python (Join-Path $root 'pip_bootstrap.py') --wheelhouse $wheels --fetch-only
        if ($LASTEXITCODE -ne 0) { throw 'La rueda pip verificada ha cambiado' }
        & python -I (Join-Path $root 'dependency_lock.py') --lock $lock --wheelhouse $wheels
        if ($LASTEXITCODE -ne 0) { throw 'Repositorio de ruedas no autorizado' }
        foreach ($name in @('offline_bootstrap.py','ANTES_OFFLINE.txt','DESPUES_OFFLINE.txt','ABRIR_OFFLINE.bat')) {
            Copy-Item (Join-Path $PSScriptRoot $name) $stage
        }
        $defines += '/DOffline=1'
        $suffix = '-Offline'
    }
    # Build assets using the existing corporate logo and a temporary build dependency.
    $brandTools = Join-Path $stage 'brand-tools'
    $brandLock = Join-Path $stage 'brand.lock'
    Get-Content -LiteralPath $lock | Where-Object { $_ -match '^pillow==' } | Set-Content -Encoding ascii $brandLock
    & python -I -m pip --isolated --disable-pip-version-check install --no-index --find-links $wheels --no-deps --only-binary=:all: --require-hashes --target $brandTools -r $brandLock
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar el generador de identidad' }
    & python (Join-Path $PSScriptRoot 'brand_assets.py') --source (Join-Path $root 'static\logo360.webp') --output $stage --tools $brandTools
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron generar los recursos de marca' }
    & python (Join-Path $PSScriptRoot 'quickstart.py') --source (Join-Path $root 'static\logo360.webp') --output (Join-Path $stage 'GUIA-PRIMEROS-PASOS.html') --version $version
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar la guía' }
    $inventoryArgs = @('--requirements', (Join-Path $root 'requirements.txt'), '--output', (Join-Path $payload 'COMPONENTS.json'))
    if ($Offline) { $inventoryArgs += @('--edition', 'offline', '--wheels', $wheels, '--runtime', $runtime) }
    else { $inventoryArgs += @('--edition', 'online') }
    & python (Join-Path $PSScriptRoot 'component_inventory.py') @inventoryArgs
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo inventariar la distribución' }
    & $Compiler '/Qp' @defines "/O$OutputDirectory" (Join-Path $stage 'ERP360.iss')
    if ($LASTEXITCODE -ne 0) { throw "ISCC terminó con código $LASTEXITCODE" }
    $exe = Join-Path $OutputDirectory "ERP360-Local-Setup-$version$suffix.exe"
    if (-not (Test-Path $exe -PathType Leaf)) { throw 'No se generó el instalador' }
    $hash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $([IO.Path]::GetFileName($exe))" | Set-Content -Encoding ascii "$exe.sha256"
    Write-Output $exe
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}

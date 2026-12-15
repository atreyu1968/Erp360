param([string]$OutputDirectory = "")
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $root 'dist\portable' }
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$versionMatch = [regex]::Match((Get-Content (Join-Path $root 'app.py') -Raw), "version='([A-Za-z0-9._-]+)'")
if (-not $versionMatch.Success) { throw 'Versión no encontrada' }
$version = $versionMatch.Groups[1].Value
$schemaMatch = [regex]::Match((Get-Content (Join-Path $root 'deploy.py') -Raw), '(?m)^SCHEMA=([0-9]+)[\t\r ]*$')
if (-not $schemaMatch.Success) { throw 'Esquema no encontrado' }
$schema = [int]$schemaMatch.Groups[1].Value
$stage = Join-Path ([IO.Path]::GetTempPath()) ('erp360-portable-' + [guid]::NewGuid().ToString('N'))
$zip = Join-Path $OutputDirectory "ERP360-Local-Portable-$version-x64.zip"
if (Test-Path $zip) { throw 'El ZIP de salida ya existe; no se sobrescribe' }
try {
    $package = Join-Path $stage 'ERP360 Portable'
    $release = Join-Path $package 'releases\portable'
    $runtime = Join-Path $release '.runtime'
    New-Item -ItemType Directory -Path $runtime -Force | Out-Null
    $base = (& python -c "import sys,struct,sqlite3; assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0' and struct.calcsize('P')==8; print(sys.base_prefix)").Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Se requiere runtime de laboratorio Python 3.14.11 x64 y SQLite 3.55.0' }
    foreach ($name in @('DLLs','Lib','tcl','python.exe','pythonw.exe','python3.dll','python314.dll','LICENSE.txt')) {
        Copy-Item -LiteralPath (Join-Path $base $name) -Destination $runtime -Recurse
    }
    Get-ChildItem -LiteralPath $base -Filter 'vcruntime*.dll' -File | Copy-Item -Destination $runtime
    $site = Join-Path $runtime 'Lib\site-packages'
    if (Test-Path $site) { Remove-Item -LiteralPath $site -Recurse -Force }
    New-Item -ItemType Directory -Path $site | Out-Null
    $python = Join-Path $runtime 'python.exe'
    $wheels = Join-Path $stage 'wheels'
    New-Item -ItemType Directory -Path $wheels | Out-Null
    & python (Join-Path $root 'pip_bootstrap.py') --wheelhouse $wheels --allow-network --fetch-only
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo verificar pip fijado' }
    $lock = Join-Path $root 'acceptance/windows-cp314-security.lock'
    & python -I -m pip --isolated --disable-pip-version-check download --only-binary=:all: --require-hashes --dest $wheels -r $lock
    if ($LASTEXITCODE -ne 0) { throw 'Descarga de dependencias fallida' }
    & $python -I (Join-Path $root 'dependency_lock.py') --lock $lock --wheelhouse $wheels
    if ($LASTEXITCODE -ne 0) { throw 'Repositorio de ruedas no autorizado' }
    & $python -I (Join-Path $root 'pip_bootstrap.py') --wheelhouse $wheels
    if ($LASTEXITCODE -ne 0) { throw 'Bootstrap seguro de pip fallido' }
    & $python -I -m pip --isolated --disable-pip-version-check install --no-index --find-links $wheels --only-binary=:all: --require-hashes -r $lock
    if ($LASTEXITCODE -ne 0) { throw 'Instalación de dependencias fallida' }
    & $python -I (Join-Path $root 'dependency_lock.py') --lock $lock --installed
    if ($LASTEXITCODE -ne 0) { throw 'Entorno instalado no autorizado' }
    & $python -I -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependencias incompatibles' }
    & $python -I -c "import tkinter,sqlite3,fastapi,uvicorn,cryptography,reportlab,openpyxl,lxml,sys,pip; assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0' and pip.__version__=='26.3.1'"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime incompleto' }
    # The release only contains code and static assets, not working data.
    Get-ChildItem -LiteralPath $root -File | Where-Object { $_.Extension -eq '.py' -and $_.Name -notlike 'test_*' -and $_.Name -notlike 'update_*' -and $_.Name -ne 'deploy.py' } | Copy-Item -Destination $release
    Copy-Item (Join-Path $root 'static') $release -Recurse
    Copy-Item (Join-Path $root 'requirements.txt') $release
    Copy-Item -LiteralPath $lock -Destination $release
    $audit = & $python -I (Join-Path $release 'runtime_inventory.py') --requirements (Join-Path $release 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Entorno Portable no válido' }
    $audit | Set-Content -Encoding utf8NoBOM (Join-Path $release 'INSTALLED-COMPONENTS.json')
    foreach ($name in @('deploy.py','admin.py','server_task.py','license_verify.py','license_store.py')) {
        Copy-Item (Join-Path $root $name) $package
    }
    Copy-Item (Join-Path $PSScriptRoot 'PORTABLE_WINDOWS.bat') $package
    Copy-Item (Join-Path $PSScriptRoot 'PORTABLE_LEEME.txt') $package
    & python (Join-Path $PSScriptRoot 'quickstart.py') --source (Join-Path $root 'static\logo360.webp') --output (Join-Path $package 'GUIA-PRIMEROS-PASOS.html') --version $version
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar la guía' }
    @{ release='portable'; version=$version; schema=$schema } | ConvertTo-Json | Set-Content -Encoding utf8NoBOM (Join-Path $package 'active.json')
    @{ mode='portable'; version=$version } | ConvertTo-Json | Set-Content -Encoding utf8NoBOM (Join-Path $package 'portable.json')
    & python (Join-Path $PSScriptRoot 'component_inventory.py') --requirements (Join-Path $root 'requirements.txt') --edition portable --wheels $wheels --runtime $runtime --output (Join-Path $package 'COMPONENTS.json')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo inventariar la distribución portable' }
    # zipfile includes .runtime even when a Windows shell marks it hidden.
    & python -c "import shutil,sys; shutil.make_archive(sys.argv[1],'zip',root_dir=sys.argv[2],base_dir='ERP360 Portable')" ([IO.Path]::Combine($OutputDirectory, [IO.Path]::GetFileNameWithoutExtension($zip))) $stage
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $zip)) { throw 'No se generó el paquete' }
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $([IO.Path]::GetFileName($zip))" | Set-Content -Encoding ascii "$zip.sha256"
    Write-Output $zip
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}

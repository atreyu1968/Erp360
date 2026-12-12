$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$repo = 'https://github.com/atreyu1968/Erp360.git'
$dest = Join-Path (Split-Path $root -Parent) 'Erp360-git'
function GitChecked { & git @args; if ($LASTEXITCODE -ne 0) { throw 'Error de Git. No se ha completado la publicación.' } }
if (!(Test-Path (Join-Path $dest '.git'))) { GitChecked clone $repo $dest }
Push-Location $dest
try {
    if ((git status --porcelain)) { throw 'Hay cambios locales sin guardar en Erp360-git.' }
    GitChecked pull --ff-only origin main
    $files = @('app.py','extension.py','backup.py','README.md','requirements.txt','requirements-dev.txt','INICIAR_WINDOWS.bat','.gitignore','static/index.html','static/style.css','static/app.js','static/icons.js','tests/test_app.py','tests/test_v03.py','PUBLICAR_GITHUB.ps1')
    foreach ($f in $files) {
        $target = Join-Path $dest $f
        New-Item -ItemType Directory -Force (Split-Path $target -Parent) | Out-Null
        Copy-Item (Join-Path $root $f) $target -Force
    }
    GitChecked add -- @files
    if (git status --porcelain) { GitChecked commit -m 'ERP360 v0.3: fichas, centros y permisos' }
    GitChecked push origin main
} finally { Pop-Location }

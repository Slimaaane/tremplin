# Installe et lance Tremplin sous Windows. Passe par Tremplin.bat, qui appelle ce fichier.
param([ValidateSet('lancer', 'installer', 'activer', 'desactiver', 'etat')] [string] $Action = 'lancer')

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # sans cette ligne, le téléchargement est très lent
$env:PYTHONUTF8 = '1'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)

# Un outil installé à l'instant n'est pas encore connu des fenêtres déjà ouvertes.
$env:Path = @($env:Path, [Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'

$Version = '0.17.0'
$Empreinte = 'f61ce51f0b0ade1015b7de7ef368541c5424e9756ecbd0d7af97d6d48030845f'
$Moteur = 'outils\tectonic.exe'
$Interface = 'frontend\dist\index.html'
$EnFond = '-X utf8 -m app --sans-navigateur'

function Arreter([string] $Message) {
  Write-Host ''
  Write-Host $Message -ForegroundColor Yellow
  exit 1
}

trap { Arreter "Tremplin s'est arrêté : $($_.Exception.Message)" }

function Verifier([string] $Etape) {
  if ($LASTEXITCODE -ne 0) { Arreter "$Etape : l'installation n'est pas allée au bout. Vérifie ta connexion, puis rouvre Tremplin.bat." }
}

# L'interface est à construire si elle manque, ou si son code a changé depuis (après un « git pull »).
function InterfacePrete {
  if (-not (Test-Path $Interface)) { return $false }
  $date = (Get-Item $Interface).LastWriteTimeUtc
  $sources = @(Get-ChildItem 'frontend\src', 'frontend\public' -Recurse -File) + @(Get-Item 'frontend\index.html', 'frontend\package-lock.json')
  return (@($sources | Where-Object { $_.LastWriteTimeUtc -gt $date }).Count -eq 0)
}

function EstInstalle {
  return ((Test-Path '.venv\Scripts\python.exe') -and (Test-Path $Moteur) -and (InterfacePrete))
}

# Windows ouvre à chaque session ce qui se trouve dans ce dossier.
function CheminRaccourci {
  return (Join-Path ([Environment]::GetFolderPath('Startup', 'Create')) 'Tremplin.lnk')
}

# Arrête la copie qui tourne sans fenêtre, lancée par « activer » ou à l'ouverture de ta session.
function ArreterLeFond {
  Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" | Where-Object { $_.CommandLine -like "*$EnFond*" } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    Wait-Process -Id $_.ProcessId -Timeout 10 -ErrorAction SilentlyContinue
  }
}

function Installer {
  $prete = InterfacePrete

  # Dit tout de suite ce qui manque, avant les téléchargements.
  $manque = @()
  if (-not (Get-Command 'uv' -ErrorAction SilentlyContinue)) { $manque += 'winget install -e --id astral-sh.uv' }
  if (-not $prete -and -not (Get-Command 'npm.cmd' -ErrorAction SilentlyContinue)) { $manque += 'winget install -e --id OpenJS.NodeJS.LTS' }
  if ($manque) { Arreter "Il manque de quoi installer Tremplin. Ouvre PowerShell, lance cette commande, puis rouvre Tremplin.bat :`n`n  $($manque -join '; ')" }

  ArreterLeFond  # Windows refuse de remplacer un fichier en cours d'utilisation

  Write-Host '1/4  Environnement Python'
  & uv sync --quiet
  Verifier 'Environnement Python'

  Write-Host "2/4  Moteur LaTeX (Tectonic $Version)"
  if (Test-Path $Moteur) {
    Write-Host '     déjà présent'
  } else {
    $archive = "tectonic-$Version-x86_64-pc-windows-msvc.zip"
    $travail = Join-Path ([IO.Path]::GetTempPath()) "tremplin-$([guid]::NewGuid())"
    New-Item -ItemType Directory $travail | Out-Null
    try {
      [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
      Invoke-WebRequest -UseBasicParsing "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40$Version/$archive" -OutFile "$travail\$archive"
      if ((Get-FileHash -Algorithm SHA256 "$travail\$archive").Hash -ne $Empreinte) { throw "l'empreinte du moteur LaTeX ne correspond pas." }
      Expand-Archive "$travail\$archive" "$travail\extrait"
      New-Item -ItemType Directory -Force 'outils' | Out-Null
      Move-Item -Force "$travail\extrait\tectonic.exe" $Moteur
    } finally {
      Remove-Item -Recurse -Force $travail
    }
    Write-Host '     installé dans outils'
  }

  Write-Host '3/4  Polices et extensions LaTeX'
  if (Test-Path 'outils\cache-latex\formats') {
    Write-Host '     déjà présentes'
  } else {
    Write-Host '     téléchargement, environ deux minutes, une seule fois'
    & uv run --quiet python -m app --preparer-latex
    if ($LASTEXITCODE -ne 0) { Write-Host "     Pas de connexion ? Le premier PDF s'en chargera, il sera juste plus long." }
  }

  Write-Host '4/4  Interface web'
  if ($prete) {
    Write-Host '     déjà construite'
  } else {
    Push-Location 'frontend'
    & npm.cmd ci --no-fund --no-audit --silent
    if ($LASTEXITCODE -eq 0) { & npm.cmd run build --silent '--' --logLevel warn }
    Pop-Location
    Verifier 'Interface web'
    Write-Host '     construite'
  }
}

switch ($Action) {
  'installer' {
    Installer
    Write-Host ''
    Write-Host "C'est prêt. Pour ouvrir Tremplin : double-clique sur Tremplin.bat"
  }
  'lancer' {
    if (-not (EstInstalle)) { Installer }
    & uv run python -m app
    exit $LASTEXITCODE
  }
  'activer' {
    if (-not (EstInstalle)) { Arreter "Tremplin n'est pas encore installé : double-clique d'abord sur Tremplin.bat" }
    $programme = (Resolve-Path '.venv\Scripts\pythonw.exe').Path
    $dossier = (Get-Location).Path
    $lien = (New-Object -ComObject WScript.Shell).CreateShortcut((CheminRaccourci))
    $lien.TargetPath = $programme
    $lien.Arguments = $EnFond
    $lien.WorkingDirectory = $dossier
    $lien.Save()
    ArreterLeFond  # une copie déjà lancée garderait l'ancienne version
    Start-Process $programme $EnFond -WorkingDirectory $dossier
    Write-Host 'Activé. Tremplin tourne sur http://localhost:8420 et démarrera avec ta session.'
    Write-Host 'Si tu changes ce dossier de place, relance : .\Tremplin.bat activer'
  }
  'desactiver' {
    if (Test-Path (CheminRaccourci)) { Remove-Item (CheminRaccourci) }
    ArreterLeFond
    Write-Host 'Désactivé. Tes données ne bougent pas ; ouvre Tremplin avec Tremplin.bat quand tu en as besoin.'
  }
  'etat' {
    if (Test-Path (CheminRaccourci)) { Write-Host 'Le démarrage automatique est actif.' }
    else { Write-Host "Le démarrage automatique est inactif. Pour l'activer : .\Tremplin.bat activer" }
  }
}

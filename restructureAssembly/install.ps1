# =====================================================================================
# install.ps1
# -------------------------------------------------------------------------------------
# Stellt den Auslieferungsordner zusammen und meldet das Add-In bei Inventor an.
#
# Ergebnis:
#   restructureAssembly\Deploy\InventorBimToolkit.dll
#   restructureAssembly\Deploy\Tools.xml
#   restructureAssembly\Deploy\Rules\*.iLogicVb
#   %APPDATA%\Autodesk\Inventor 2027\Addins\Autodesk.InventorBimToolkit.addin
#
# Das Netzlaufwerk bekommt spaeter dasselbe Layout. Die Manifestdatei zeigt dann auf
# den Netzpfad statt auf Deploy.
#
# Inventor muss geschlossen sein: eine laufende Instanz sperrt die DLL.
#
# Aufruf:  .\install.ps1
#          .\install.ps1 -Configuration Debug
#          .\install.ps1 -AllUsers          (fuer alle Benutzer, braucht Adminrechte)
# =====================================================================================

param(
    [string]$InventorVersion = "2027",
    [string]$Configuration = "Release",
    [switch]$AllUsers
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

$dll        = Join-Path $root "AddIn\bin\$Configuration\InventorBimToolkit.dll"
$toolsXml   = Join-Path $root "AddIn\Tools.xml"
$template   = Join-Path $root "AddIn\Autodesk.InventorBimToolkit.addin"
$rulesSrc   = Join-Path $root "Rules"
$deploy     = Join-Path $root "Deploy"
$deployRules= Join-Path $deploy "Rules"

# --- Voraussetzungen ---
if (-not (Test-Path $dll)) {
    Write-Host "Die DLL fehlt: $dll" -ForegroundColor Red
    Write-Host "Zuerst  .\build.ps1  ausfuehren."
    exit 1
}
if (Get-Process -Name "Inventor" -ErrorAction SilentlyContinue) {
    Write-Host "Inventor laeuft noch und sperrt die DLL. Bitte zuerst schliessen." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $rulesSrc)) {
    Write-Host "Ordner Rules fehlt. Zuerst  .\sync-rules.ps1  ausfuehren." -ForegroundColor Yellow
}

# --- Auslieferungsordner aufbauen ---
foreach ($d in @($deploy, $deployRules)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null }
}

Copy-Item -Path $dll -Destination $deploy -Force
$pdb = [System.IO.Path]::ChangeExtension($dll, ".pdb")
if (Test-Path $pdb) { Copy-Item -Path $pdb -Destination $deploy -Force }
Copy-Item -Path $toolsXml -Destination $deploy -Force

if (Test-Path $rulesSrc) {
    Get-ChildItem -Path $rulesSrc -Filter "*.iLogicVb" | ForEach-Object {
        Copy-Item -Path $_.FullName -Destination $deployRules -Force
    }
}

Write-Host "Auslieferungsordner: $deploy" -ForegroundColor Cyan
Get-ChildItem -Path $deploy -Recurse -File | ForEach-Object {
    Write-Host ("  " + $_.FullName.Substring($deploy.Length + 1))
}

# --- Manifestdatei schreiben ---
if ($AllUsers) {
    $addinDir = "C:\ProgramData\Autodesk\Inventor $InventorVersion\Addins"
} else {
    $addinDir = Join-Path $env:APPDATA "Autodesk\Inventor $InventorVersion\Addins"
}
if (-not (Test-Path $addinDir)) { New-Item -ItemType Directory -Path $addinDir -Force | Out-Null }

$deployDll = Join-Path $deploy "InventorBimToolkit.dll"
$xml = Get-Content -Path $template -Raw -Encoding UTF8
$xml = $xml -replace '<Assembly>[^<]*</Assembly>', ("<Assembly>" + $deployDll + "</Assembly>")

$addinFile = Join-Path $addinDir "Autodesk.InventorBimToolkit.addin"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($addinFile, $xml, $utf8NoBom)

Write-Host ""
Write-Host "Angemeldet: $addinFile" -ForegroundColor Green
Write-Host "Zeigt auf : $deployDll"
Write-Host ""
Write-Host "Inventor starten. Die Registerkarte BIM erscheint im Baugruppen-Menueband."
Write-Host "Protokoll des Add-Ins: $env:TEMP\InventorBimToolkit.log"

# =====================================================================================
# uninstall.ps1
# -------------------------------------------------------------------------------------
# Meldet das Add-In wieder ab. Der Ordner Deploy bleibt stehen.
#
# Aufruf:  .\uninstall.ps1
#          .\uninstall.ps1 -AllUsers
# =====================================================================================

param(
    [string]$InventorVersion = "2027",
    [switch]$AllUsers
)

$ErrorActionPreference = "Stop"

if ($AllUsers) {
    $addinDir = "C:\ProgramData\Autodesk\Inventor $InventorVersion\Addins"
} else {
    $addinDir = Join-Path $env:APPDATA "Autodesk\Inventor $InventorVersion\Addins"
}

$addinFile = Join-Path $addinDir "Autodesk.InventorBimToolkit.addin"

if (Test-Path $addinFile) {
    Remove-Item -Path $addinFile -Force
    Write-Host "Entfernt: $addinFile" -ForegroundColor Green
} else {
    Write-Host "Nichts zu entfernen: $addinFile war nicht vorhanden."
}

Write-Host "Inventor neu starten, damit die Registerkarte verschwindet."

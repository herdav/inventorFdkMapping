# =====================================================================================
# build.ps1
# -------------------------------------------------------------------------------------
# Baut das Add-In. Voraussetzung ist das .NET SDK 10, passend zu Inventor 2027.
# Der reine .NET-Runtime, der mit Inventor mitkommt, genuegt zum Bauen NICHT.
#
# Aufruf:  .\build.ps1            (Release)
#          .\build.ps1 -Debug     (Debug, mit Symbolen)
# =====================================================================================

param(
    [switch]$Debug
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$proj = Join-Path $root "AddIn\InventorBimToolkit.vbproj"

if (-not (Test-Path $proj)) {
    Write-Host "Projektdatei nicht gefunden: $proj" -ForegroundColor Red
    exit 1
}

# --- SDK vorhanden? ---
$dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
if (-not $dotnet) {
    Write-Host "dotnet wurde nicht gefunden." -ForegroundColor Red
    Write-Host "Bitte das .NET SDK 10 installieren: https://dotnet.microsoft.com/download"
    exit 1
}

$sdks = & dotnet --list-sdks 2>$null
if (-not $sdks) {
    Write-Host "Es ist nur der .NET-Runtime installiert, kein SDK." -ForegroundColor Red
    Write-Host "Zum Bauen wird das .NET SDK 10 gebraucht:"
    Write-Host "  winget install Microsoft.DotNet.SDK.10"
    Write-Host "oder https://dotnet.microsoft.com/download/dotnet/10.0"
    exit 1
}

# --- Interop vorhanden? ---
$interop = "C:\Program Files\Autodesk\Inventor 2027\Bin\Public Assemblies\Autodesk.Inventor.Interop.dll"
if (-not (Test-Path $interop)) {
    Write-Host "Inventor-Interop nicht gefunden:" -ForegroundColor Yellow
    Write-Host "  $interop"
    Write-Host "Bei anderer Inventor-Version die Eigenschaft InventorVersion in der .vbproj anpassen."
}

$config = "Release"
if ($Debug) { $config = "Debug" }

Write-Host "Baue $config ..." -ForegroundColor Cyan
& dotnet build $proj -c $config --nologo
if ($LASTEXITCODE -ne 0) {
    Write-Host "Build fehlgeschlagen." -ForegroundColor Red
    exit $LASTEXITCODE
}

$out = Join-Path $root "AddIn\bin\$config\InventorBimToolkit.dll"
Write-Host ""
Write-Host "Fertig: $out" -ForegroundColor Green
Write-Host "Weiter mit:  .\install.ps1"

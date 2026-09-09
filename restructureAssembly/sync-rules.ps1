# =====================================================================================
# sync-rules.ps1
# -------------------------------------------------------------------------------------
# Erzeugt aus den Entwicklungsdateien die externen iLogic-Regeln im Ordner "Rules".
#
# restructureAssembly.vb bleibt die Arbeitsdatei und wird nie veraendert. Diese Datei
# hier haelt nur die Regelfassung damit im Gleichstand, damit es eine einzige Quelle gibt.
#
# Aufruf:  .\sync-rules.ps1
# =====================================================================================

$ErrorActionPreference = "Stop"
$root  = $PSScriptRoot
$rules = Join-Path $root "Rules"

# Quelle -> Regelname. Weitere Werkzeuge hier ergaenzen.
$map = @(
    @{ Source = "restructureAssembly.vb"; Rule = "BIM_Flatten" }
)

if (-not (Test-Path $rules)) {
    New-Item -ItemType Directory -Path $rules | Out-Null
    Write-Host "Ordner angelegt: $rules"
}

foreach ($entry in $map) {
    $src = Join-Path $root $entry.Source
    if (-not (Test-Path $src)) {
        Write-Host "FEHLT: $src" -ForegroundColor Yellow
        continue
    }
    $dst = Join-Path $rules ($entry.Rule + ".iLogicVb")
    Copy-Item -Path $src -Destination $dst -Force
    Write-Host ("{0,-24} -> {1}" -f $entry.Source, (Split-Path -Leaf $dst))
}

Write-Host ""
Write-Host "Regeln aktuell in: $rules"

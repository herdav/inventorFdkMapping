# Inventor BIM Toolkit

Schlankes Inventor-Add-in (Integrationsvariante C).  Es stellt nur die
Registerkarte im Menüband und die Befehle bereit.  Die eigentliche Arbeit
bleibt in externen iLogic-Regeln, die als Textdateien im Ordner `Rules`
liegen.  Eine Änderung an den Regeln braucht darum keinen Entwicklungsrechner,
nur einen Texteditor.

Zielumgebung: **Inventor 2027**, das auf **.NET 10** läuft.

---

## Ordner

```
restructureAssembly\
  restructureAssembly.vb   Arbeitsdatei der Flatten-Regel (die einzige Quelle der Regel)
  README.md                diese Datei

  AddIn\                   Quellcode des Add-ins
    InventorBimToolkit.vbproj
    StandardAddInServer.vb          Einstiegspunkt, baut das Menüband
    ToolCatalog.vb                  liest Tools.xml
    ToolCommand.vb                  verbindet Schaltfläche und Werkzeug
    RuleRunner.vb                   startet die iLogic-Regel
    AddInPaths.vb                   Auflösung der Pfade
    AddInLog.vb                     Protokoll der Add-in-Ebene
    Tools.xml                       Werkzeugkatalog
    Autodesk.InventorBimToolkit.addin   Vorlage des Manifests

  RuleCheck\               kompiliert die Regel ausserhalb von Inventor, siehe unten
    RuleCheck.vbproj
    ThisRule.vb                     Platzhalter für die Klasse, in die iLogic eine Regel einpackt
    Program.vb                      Unit-Checks der Benennung, Lauf ohne Oberfläche
    generated\                      eingepackte Kopie der Regel (erzeugt, nicht in git)

  Rules\                   erzeugte externe iLogic-Regeln (aus sync-rules.ps1)
  Deploy\                  Auslieferungsordner (aus install.ps1)

  sync-rules.ps1           restructureAssembly.vb  ->  Rules\BIM_Flatten.iLogicVb
  build.ps1                baut die DLL
  install.ps1              stellt Deploy zusammen und meldet das Add-in an
  uninstall.ps1            meldet das Add-in ab
  check-rule.ps1           kompiliert und prüft die Regel ohne den iLogic-Editor
  *.cmd                    Starter für die fünf Skripte, siehe unten
```

## Die Skripte ausführen

Windows sperrt PowerShell-Skripte standardmässig (`Restricted`).  Jedes Skript
hat darum einen gleichnamigen `.cmd`-Starter, der PowerShell mit
`-ExecutionPolicy Bypass` aufruft.  Am System ändert das nichts:

```
sync-rules.cmd
build.cmd
install.cmd
uninstall.cmd
check-rule.cmd
```

Parameter werden durchgereicht, zum Beispiel `install.cmd -Configuration Debug`.

Wer die Skripte lieber direkt aufruft, kann die Richtlinie einmal für das
eigene Benutzerkonto lockern.  Das ist eine Sicherheitseinstellung, also ein
bewusster Entscheid:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

---

## Voraussetzung

Auf diesem Rechner ist nur die .NET-**Runtime** installiert, die mit Inventor
kommt.  Zum Bauen braucht es das **.NET SDK 10**:

```powershell
winget install Microsoft.DotNet.SDK.10
```

Oder von <https://dotnet.microsoft.com/download/dotnet/10.0>.  Ohne das SDK
lassen sich die Regeln weiterhin direkt in iLogic verwenden, nur die
Registerkarte im Menüband fehlt.

---

## Erste Einrichtung

Zuerst Inventor schliessen; eine laufende Instanz sperrt die DLL.

```powershell
cd "d:\OneDrive\02_PROJEKTE\03_Weiterbildung\CAS-Digital-Construction\Zertifikatsarbeit\Application\restructureAssembly"
.\sync-rules.cmd
.\build.cmd
.\install.cmd
```

Dann Inventor starten.  Im Menüband der Baugruppe erscheint die Registerkarte
**BIM** mit der Gruppe **Aufbereitung** und der Schaltfläche **Phantome
auflösen**.

Beim Start meldet das Add-in den Ordner `Deploy\Rules` selbst als externes
Regelverzeichnis bei iLogic an und entfernt angemeldete Verzeichnisse, die es
nicht mehr gibt.  Misslingt das, steht es im Protokoll, und es lässt sich von
Hand unter *Extras → Optionen → iLogic → Externe Regelverzeichnisse*
nachholen.

**Nach dem Verschieben oder Umbenennen dieses Ordners `install.cmd` erneut
ausführen.**  Das Manifest in `%APPDATA%\Autodesk\Inventor 2027\Addins\` hält
den absoluten Pfad der DLL; mit einem veralteten Pfad überspringt Inventor
das Add-in stillschweigend, und die Registerkarte BIM fehlt.

---

## Was die Flatten-Regel tut

Die Schaltfläche erzeugt neben der aktiven Baugruppe eine Kopie
`<name>_no_phantoms.iam`.  Jede Phantom-Unterbaugruppe wird aufgelöst, jedes
Bauteil behält seine genaue Lage und wird fixiert.  Ein Dialog fragt nach drei
Dingen:

| Gruppe | Wahl | Vorgabe |
|---|---|---|
| Ordnerstruktur | keine / ein Ordner pro aufgelöster Unterbaugruppe / ein Ordner pro Bauteildatei | pro Bauteildatei |
| Namen der Komponenten | aufgelöste Komponenten nach ihrer Unterbaugruppe benennen | ein |
| Zieldatei | nur wenn sie existiert: überschreiben oder neue Nummer `_001` | neue Nummer |

### Namen aufgelöster Komponenten

Ein Bauteil, das aus einer aufgelösten Unterbaugruppe kommt, wird in
`<Präfix>_<Bezeichnung>` umbenannt:

- `<Bezeichnung>` ist der hintere Teil des Namens der umgebenden
  Unterbaugruppe nach ihrem letzten `_` oder `:`.  `S_3` ergibt `3`,
  `Mast_Fundament:2` ergibt `2`.  Bei verschachtelten Unterbaugruppen zählt
  die nächste aufgelöste, so wird `Fundament:1` in `Mast_Fundament:2` in
  `Geruest:1` zu `F_2`.
- `<Präfix>` kommt aus der Tabelle `PrefixByFile` oben in der Regel, nach dem
  Dateinamen des Bauteils: `Motorantrieb=MA; Leistungsschalter=S;
  Gestaenge=G; Fundament=F; Mast=M; Querstreben=QS`.  Eine nicht aufgeführte
  Datei verwendet ihren eigenen Namen als Präfix (`Querstreben:1` ergibt
  `Querstreben_1`).
- Komponenten auf der obersten Ebene der Quellbaugruppe behalten ihre Namen
  (`SA_1`, `SS_1`, `FD_A`, `FS_Cyan`, `ST_AB`).
- Ein schon vergebener Name bekommt ein Instanzsuffix (`F_1:2`) und eine
  Warnung im Protokoll; ein Name, den Inventor ablehnt, lässt Inventors
  eigenen Namen stehen.

Beispiel, der schematische Schaltposten `Schaltposten.iam`:

```
Schaltposten.iam                        Schaltposten_no_phantoms.iam
  S_1  (Leistungsschalter_Antrieb.iam)    Motorantrieb\        MA_1 MA_2 MA_3 MA_4
    Motorantrieb:1                        Leistungsschalter\   S_1  S_2  S_3  S_4
    Leistungsschalter:1                   Gestaenge\           G_1  G_2  G_3  G_4
    Gestaenge:1                           QS_1
  S_2 .. S_4  (gleich)                    Fundament\           F_1  F_2
  Geruest:1                               Mast\                M_1  M_2
    Querstreben:1                         SA_1  SS_1
    Mast_Fundament:1  (Fundament, Mast)   Fahrleitungssektor\  FS_Cyan FS_Magenta FS_Gruen
    Mast_Fundament:2  (Fundament, Mast)   Fahrdraht\           FD_A FD_B FD_C
  SA_1 SS_1 FS_* FD_* ST_AB               ST_AB
```

Das sind genau die Namen, die ifcMapping erwartet (`S_<n>`, `MA_<n>`, `G_<n>`,
siehe `ifcMapping/variants/schaltposten/variant.yaml`).  Ein neuer Bauteiltyp
braucht einen Eintrag in `PrefixByFile`, sonst nichts.

---

## Die Regel ohne Inventor prüfen

iLogic kompiliert eine Regel erst, wenn sie in Inventor gestartet wird, ein
Tippfehler zeigt sich also spät und in einem kleinen Fenster.
`check-rule.cmd` packt den Regeltext so ein, wie iLogic es tut, kompiliert ihn
mit dem .NET SDK und prüft die Namens-Hilfsfunktionen an bekannten Eingaben:

```
.\check-rule.cmd                                     kompilieren + Unit-Checks
.\check-rule.cmd -Run <pfad>\Schaltposten.iam        flacht zusätzlich die Baugruppe
                                                     in einem versteckten Inventor ab
```

Der Lauf ohne Oberfläche verwendet den zweiten Einstiegspunkt der Regel,
`RunWithOptions` (kein Dialog, keine Meldungsfenster), schreibt das Ergebnis
nach `%TEMP%\RuleCheck\` und listet jede Komponente des Ergebnisses mit ihrer
Datei.  Die Quelle wird nie geschrieben.  Browser-Ordner lassen sich in einer
versteckten Sitzung nicht zurücklesen; die Protokollzeilen der Regel
(`Part folder created: ...`) zeigen sie stattdessen.

---

## Ein Werkzeug hinzufügen

1. Die Regeldatei `<Name>.iLogicVb` nach `Rules\` legen.  Wird sie aus einer
   Arbeitsdatei erzeugt, die Zuordnung in `sync-rules.ps1` ergänzen.
2. Eine Zeile `<Tool>` in `AddIn\Tools.xml` ergänzen.  Vorlagen für die drei
   geplanten Werkzeuge stehen dort auskommentiert.
3. `.\install.ps1` ausführen und Inventor neu starten.

Einen neuen Build braucht es nur, wenn sich der Quellcode des Add-ins selbst
ändert.

---

## Wie ein Klick zur Regel wird

```
Schaltfläche  ->  ToolCommand.OnExecute  ->  RuleRunner.Run
              ->  iLogic-Add-in (späte Bindung)
              ->  RunExternalRule(Dokument, Regelname)
              ->  Rules\<Regelname>.iLogicVb
```

Der Zugriff auf iLogic läuft über späte Bindung statt über eine Referenz auf
die iLogic-Assemblies.  Diese liegen nicht in den öffentlichen Verzeichnissen
und ändern sich zwischen Inventor-Versionen.  So läuft dasselbe Add-in nach
einem Versionswechsel ohne neuen Build weiter.

---

## Protokolle

| Ebene | Ort |
|---|---|
| Add-in (Laden, Menüband, Regelstart) | `%TEMP%\InventorBimToolkit.log` |
| Regel (was die Regel selbst tut) | neben der Zieldatei, `*_no_phantoms.log` |
| iLogic | Protokollfenster in Inventor |
| RuleCheck | Konsole; der Lauf ohne Oberfläche schreibt das Regelprotokoll zudem nach `%TEMP%\RuleCheck\` |

---

## Verteilung im Netz

`Deploy\` hat genau den Aufbau, der später auf das Netzlaufwerk kommt.  Zum
Umstellen den Ordner dorthin kopieren und im Manifest unter
`%APPDATA%\Autodesk\Inventor 2027\Addins\` den Pfad in `<Assembly>` auf den
Netzpfad ändern.  Aktualisieren heisst dann: die Dateien im Netz ersetzen.

---

## Offene Punkte

- **Symbole.**  Die Schaltflächen zeigen bisher nur Text.  Symbole brauchen
  `IPictureDisp` und damit eine Referenz auf `stdole`.  Bewusst zurückgestellt.
- **Zielversion.**  `InventorVersion` in beiden `.vbproj` und die Vorgabe in
  den PowerShell-Skripten stehen auf 2027.  Bei einem Versionswechsel alle
  anpassen.
- **Signatur.**  Die Verteilung über die IT braucht vielleicht eine signierte DLL.

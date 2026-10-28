# IFCMapping — vom Einlinienschema zum simulierbaren IFC-Modell

Desktop-Anwendung für Bahnstrom-Schaltposten.  Aus dem Einlinienschema (DXF)
und dem IFC-Export aus Revit entsteht ein IFC4.3-Modell nach dem
SBB-Fachdatenkatalog (FDK), in dem sich Schaltzustände simulieren lassen und
das Modell gegen eine IDS geprüft wird.  Drei Schritte pro Projekt, mehrere
Projekte nebeneinander, jeder Zwischenstand bleibt erhalten.  Alles läuft
lokal, nichts verlässt den Rechner.

```
pip install -r requirements.txt
python ifcmapping.py                        # Startseite mit allen Projekten
python ifcmapping.py projects/<name>        # ein Projekt direkt öffnen
```

Die Anwendung öffnet auf ihrer Startseite; ein Projekt wird geladen, wenn es
dort gewählt oder auf der Kommandozeile genannt wird.  `Neues Projekt` fragt
nach einem Namen, der Variante (dem Anlagentyp, siehe unten), der Zeichnung
und dem IFC-Export.  Projekte liegen unter `projects/`; dieser Ordner gehört
dem Benutzer und bleibt ausserhalb von git.

## Die drei Schritte

**1  Schema aus DXF.** Die Zeichnung wird gelesen und die Topologie
hergeleitet: welcher Schalter welchen Sektor speist, wo ein Streckentrenner
trennt, welcher Text die Speiseleitung benennt.  Ein Klick auf einen Schalter
betätigt ihn, die Sektoren nehmen die Farbe ihres Zustands an; ein
Streckentrenner hat keine Stellung, er leitet nie.  Jede Sammelschiene ist
ein eigener Sektor, und ein Sektor, der von zwei Gerüsten gespeist wird, nennt
beide Felder.  Was die Zeichnung nicht sagt, wird in den Tabellen rechts
gesetzt (Rolle, Sektor und Speiseleitung eines Schalters, Name und Seiten
eines Trenners, Schlüssel eines Sektors) und lässt sich mit Rückgängig und
Wiederholen zurücknehmen.  Jeder Name wird gegen das IFC-Modell geprüft.  Am
Ende schreibt der Schritt `config/plant.yaml`, die Anlagenkonfiguration für
Schritt 2; die Abschnitte, die die Zeichnung nicht kennen kann (`control`,
`drives`, `assembly`), werden aus der bisherigen Datei übernommen.

**2  FDK-Mapping.** Der IFC-Export aus Revit besteht nur aus
`IfcBuildingElementProxy`.  Der Schritt macht daraus die passenden
IFC4.3-Klassen mit den FDK-Property-Sets, legt Ports und Verbindungen an,
baut Sektoren, Antriebssysteme, das Wurzelsystem über den Sektoren und die
Baugruppe und prüft drei Graphregeln.  Wo Katalog und Anlagenlogik
auseinandergehen, folgt das Modell dem Katalog und hält die Abweichung fest:
Der Streckentrenner ist ein Schaltgerät ohne Messer, der Perimeterkörper
eines Sektors ist kein Katalogobjekt, das Wurzelsystem hat keinen
Katalogtyp (siehe `fdkMapping/README.md`).  Zuerst als Probelauf, dann
geschrieben: `out/mapping/<name>_fdk.ifc`, `model.json` und `bericht.md`.
`plant.yaml` lässt sich im Reiter neben dem Bericht bearbeiten, und der
Reiter `Modell (IFC-Eingang)` zeigt das IFC, wie es ankommt: jeden Typ mit
seiner Mapping-Zeile, jedes Vorkommen mit Bezeichnung und GUID, was an einem
Namen nicht stimmt und was `plant.yaml` nennt, das dem Modell fehlt, damit
sich ein Befund des Berichts zu einem Teil zurückverfolgen lässt.

**3  Simulation und Prüfung.** Das angereicherte Modell in 3D: ein Klick auf
ein Schaltgerät, und sein Sektor wird spannungslos.  Zwei Ansichten: der
Schaltzustand, der jedes Teil unter Spannung in der Farbe seines Sektors und
jedes spannungslose grau malt, und der Objekttyp.  Die Schalter als
Kippschalter mit einem Punkt in derselben Farbe, das IFC als aufklappbarer
Strukturbaum vom Projekt bis zu den Ports, ein Inspektor, der trennt, was das
IFC sagt und was die Simulation daraus macht, und die Prüfung gegen die IDS
der Variante mit Bericht.  Die Grundstellung der Schalter kommt aus
`plant.yaml` über `model.json`; das IFC selbst hat keinen Platz dafür.  Ein
Streckentrenner ist laut Katalog ein `IfcSwitchingDevice`, trägt aber
`Trennmesser eingebaut = FALSE`: Er leitet nie und hat keinen Kippschalter.
Ein von zwei Seiten gespeister Sektor steht unter Spannung, solange eine
Seite es tut.  Eine Logiktabelle listet jede Kombination von
Schalterstellungen mit den Sektoren, die sie unter Spannung lässt; eine dort
gewählte Zeile wird in der Ansicht eingestellt.  Die IDS ist vorgegeben die
der Variante; Schritt 3 kann eine andere wählen, sie ändern oder eine neue
schreiben, abgelegt unter `config/ids/` des Projekts.

**Konfiguration.** Neben den Schritten öffnet die Karte *Konfiguration* in
der Seitenleiste alles, was das Projekt steuert: `variant.yaml`,
`mapping.csv` als Tabelle, die IDS mit ihren Regeln und die beiden
Projektdateien `edits.json` und `plant.yaml`.  Solange das Projekt mit der
Vorgabe seiner Variante läuft, werden die Dateien gezeigt, sind aber
gesperrt; `Im Projekt anpassen` kopiert sie ins Projekt, und von da an sind
sie dort bearbeitbar (siehe *Varianten* unten).  Eine gespeicherte Änderung
setzt die Schritte, die die Datei lesen, auf veraltet.

Ein Schritt ist *erledigt*, sobald er auf den aktuellen Dateien lief.  Ändert
sich danach eine seiner Eingaben (die manuellen Setzungen, `plant.yaml`, das
IFC, die Konfiguration, die er liest) oder wird ein früherer Schritt
veraltet, wird er *veraltet* und muss neu laufen.  Schritt 3 wird zudem
veraltet, wenn sein Modell von Hand neu geladen wird, weil das Prüfergebnis
damit weg ist.  Ein Schritt, dessen Ausgabe fehlt, ist *offen*.

## Projekte

Ein Projekt ist ein Ordner:

```
projects/<name>/
  project.json          Name, Variante, Eingaben, die IDS von Schritt 3, Status der Schritte
  input/                Zeichnung (DXF) und IFC-Export
  config/
    edits.json          manuelle Setzungen aus Schritt 1
    plant.yaml          Anlagenkonfiguration, von Schritt 1 geschrieben, in Schritt 2 bearbeitbar
    variant/            die eigene Kopie der Variante, erst nach dem Anpassen:
                        variant.yaml (mit based_on), mapping.csv, die IDS
    ids/                IDS-Dateien, die Schritt 3 gewählt, geändert oder geschrieben hat
  out/
    schema/             schema.json, schema.svg, bericht.md
    mapping/            <name>_fdk.ifc, model.json, bericht.md
    simulation/         szenario.json (Schalterstellungen), pruefung.json, pruefbericht.md
  history/              Arbeitsstände, siehe unten
```

Die Startseite zeigt, wie die drei Schritte und ihre Dateien zusammenhängen;
ein Klick auf ein Feld öffnet eine kurze Beschreibung dazu.  `Neues Projekt`
legt den Ordner an und kopiert Zeichnung und IFC nach `input/`.
`Projekt öffnen` nimmt jeden Ordner mit einer `project.json`.  Jedes offene
Projekt ist ein Reiter; Projekte unter `projects/` erscheinen von selbst auf
der Startseite.

## Arbeitsstände

Nach Schritt 1 und Schritt 2 legt die Anwendung einen Arbeitsstand ab, eine
Kopie von `config/` (die eigene Konfiguration des Projekts eingeschlossen),
`out/` und `project.json` unter `history/`.  Weitere Stände entstehen mit
`Sichern …` unter einem frei gewählten Namen.  `Zurück zu diesem Stand` setzt
die Dateien auf diesen Stand zurück; der aktuelle Stand wird vorher als «vor
Wiederherstellung» gesichert, so geht nichts verloren.  `Bereinigen …` löscht
mehrere Stände auf einmal; es schlägt die automatischen ausser den drei
neuesten vor, nie einen unter einem Namen gesicherten, und zeigt, wie viel
Platz sie belegen.  In Schritt 1 gibt es Rückgängig und Wiederholen für jede
einzelne Setzung; die Schalterstellungen von Schritt 3 werden bei jeder
Änderung in `szenario.json` festgehalten.

## Varianten: die Vorgaben und die eigene Kopie eines Projekts

Alles, was den Anlagentyp beschreibt, liegt in einem Ordner unter
`variants/`, der *Vorgabe* dieses Typs:

```
variants/schaltposten/
  variant.yaml                 Layernamen der Zeichnung, Bezeichnungen und
                               Portnamen, FDK-Objekttypen, Property Sets, Farben
  mapping.csv                  Revit-Typname, FDK-Objekttyp, IFC-Klasse
  sbb-fdk-schaltposten.ids     Prüfregeln (buildingSMART IDS 1.0)
```

Die drei Schritte lesen ihre Konventionen von dort und nirgendwo sonst.  Ein
weiterer Anlagentyp ist ein weiterer Ordner mit denselben Dateien; ein
Projekt nennt seine Variante in `project.json`.  Was eine `variant.yaml`
offen lässt, fällt auf die eingebaute Vorgabe des Pakets zurück, die der
Variante `schaltposten` entspricht.  Der FDK-Katalog, auf den sich die
Variante bezieht (`fdk-specification-17.0.0-de-DE.xlsx`), ist
Referenzmaterial und nicht Teil des Repositorys.

Die IDS hat eine Regel pro FDK-Objekttyp: Was diese `ObjectTypeID` trägt,
muss die IFC-Klasse haben, die `mapping.csv` ihm gibt.  Die Applicability
einer solchen Regel nennt jede Klasse, die ein Teil des Modells haben kann,
`IFCBUILDINGELEMENTPROXY` eingeschlossen, und die Requirements die
verlangte; so wird ein Teil mit falscher Klasse gemeldet, nicht übergangen.
`tests/test_contracts.py` hält die Regeln und `mapping.csv` im Gleichschritt.

Die Anwendung schreibt nie in `variants/`.  Ein Projekt, das etwas anderes
braucht, nimmt eine Kopie: `Im Projekt anpassen` auf der Seite
*Konfiguration* legt `variant.yaml`, `mapping.csv` und die IDS nach
`<projekt>/config/variant/`, mit `based_on: schaltposten` oben in der YAML,
und das Projekt läuft von da an mit dieser Kopie.  Was die Kopie nicht selbst
sagt, kommt aus der Vorgabe, auf der sie aufbaut.  Seitenleiste und
Startseite sagen, welche gilt: *Vorgabe Schaltposten* oder *eigene, aus
Schaltposten*.  `Zurück zur Vorgabe` verwirft die Kopie; `Als neue Vorgabe
ablegen` macht daraus einen neuen Ordner unter `variants/`, den andere
Projekte wählen können.

## Die Werkzeuge für sich

Die Schritte sind unabhängige Pakete und laufen ohne die Anwendung, auf der
Kommandozeile oder mit einem eigenen Fenster:

```
python -m dxfSchema projects/X/input/plan.dxf --edits projects/X/config/edits.json \
    --export projects/X/config
python dxfSchema/dxfSchemaGui.py

python -m fdkMapping projects/X/input/model.ifc --plant projects/X/config/plant.yaml --dry-run
python fdkMapping/fdkMappingGui.py

python -m ifcSimulation projects/X/out/mapping/model_fdk.ifc --open S_2
python ifcSimulation/ifcSimulationGui.py
```

Was jedes Paket tut, steht in seinem README: [dxfSchema](dxfSchema/README.md),
[fdkMapping](fdkMapping/README.md), [ifcSimulation](ifcSimulation/README.md).
Wie sie zusammenspielen und welche Schnittstellen zwischen ihnen gelten, steht
in [ARCHITECTURE.md](ARCHITECTURE.md).

## Tests

```
python -m unittest discover
```

führt die Vertragstests aus (`plant.yaml`, `model.json`, das angereicherte
IFC, `variant.yaml` und dass `mapping.csv` mit der IDS übereinstimmt), die
Schnittstellentests (die Panels und Funktionen, auf die sich die App
verlässt), die Logik von Schrittstatus und Konfiguration, die Simulationstests
von ifcSimulation, die GUI-Smoke-Tests, die jedes Panel und jede Seite auf der
offscreen-Plattform von Qt bauen, ohne ein Fenster zu öffnen, und den
Regressionstest von Schritt 1 an den Zeichnungen in `tests/fixtures/` (das
Beispiel, reduziert auf Layertabelle und Entities).  Dieselbe Sammlung läuft
in der Anwendung: Menü *Tests → Tests ausführen*, eine Zeile pro Schicht mit
dem, was sie bewacht, eine pro Test mit Ergebnis und Dauer, die Meldung eines
fehlgeschlagenen Tests darunter.  `python -m tests.runner` gibt denselben Lauf
als JSON-Zeilen aus.  Die ganze Kette von der Zeichnung bis zur Prüfung läuft
zusätzlich, wenn das Beispielprojekt auf dem Rechner liegt.

## Aufbau

```
ifcmapping.py        startet die Anwendung
app/                 Fenster, Startseite, Projektansicht, Projektmodell, Arbeitsstände;
                     steps/ die drei Schrittseiten, config/ die Seite Konfiguration
common/              Bericht, Variantenleser, Texteditor, Farbschema, Hilfen für
                     Bezeichnungen (names.py: FD_Blau steht für FD_Blau:1), allgemeine
                     Widgets (gemeinsam genutzt)
dxfSchema/           Schritt 1: Zeichnung lesen (dxf/), Topologie herleiten,
                     plant.yaml schreiben (export/)
fdkMapping/          Schritt 2: das IFC nach dem FDK anreichern
ifcSimulation/       Schritt 3: Portgraph, Simulation, 3D-Ansicht, IDS-Prüfung
variants/            die Vorgaben pro Anlagentyp, nie von der App geschrieben
tests/               Vertrags- und Schnittstellentests mit Fixtures
projects/            die eigenen Projekte (nicht in git)
ARCHITECTURE.md      Pakete, Verträge, Schnittstellen
```

Code und Konfigurationsschlüssel sind englisch, Kommentare, Dokumentation,
Oberfläche und Berichte deutsch.  Fachbegriffe bleiben deutsch (`Sektor`,
`Bezeichnung`, `Schaltposten`), IFC- und IDS-Begriffe englisch.

## Abhängigkeiten

| Paket | Wofür |
|---|---|
| PySide6 | Oberfläche und 3D-Ansicht (OpenGL 3.3) |
| ifcopenshell | IFC lesen und schreiben, Geometrie für die 3D-Ansicht |
| pyyaml | `variant.yaml` und `plant.yaml` |
| numpy | Dreiecke für die 3D-Ansicht |

Das Herauslösen aus dem DXF und die Simulation brauchen keines davon; die
Kommandozeile von dxfSchema läuft mit reinem Python, pyyaml nur für den Export.

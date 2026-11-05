# ifcMapping — vom Einlinienschema zum simulierbaren IFC-Modell

Desktop-Anwendung für Bahnstrom-Schaltposten.  Aus dem Einlinienschema (DXF)
und dem IFC-Export aus Revit entsteht ein IFC4.3-Modell nach dem
SBB-Fachdatenkatalog (FDK), in dem sich Schaltzustände simulieren lassen und
das Modell gegen eine IDS geprüft wird.  Drei Schritte pro Projekt, mehrere
Projekte nebeneinander, jeder Zwischenstand bleibt erhalten.  Alles läuft
lokal, nichts verlässt den Rechner.

```
pip install -r requirements.txt
python main.py                        # Startseite mit allen Projekten
python main.py projects/<name>        # ein Projekt direkt öffnen
```

Die Anwendung öffnet auf ihrer Startseite; ein Projekt wird geladen, wenn es
dort gewählt oder auf der Kommandozeile genannt wird.  `Neues Projekt` fragt
nach einem Namen, der Variante (dem Anlagentyp, siehe unten), der Zeichnung
und dem IFC-Export.  Projekte liegen unter `projects/`; die beiden Testanlagen
dort, `Testanlage-1` und `Testanlage-2`, gehören zum Repository.

Der Kippschalter rechts aussen in der Zeile der Menüs wählt das Theme:
eingeschaltet *Dunkel*, die Vorgabe, ausgeschaltet *Hell*.  Der Wechsel gilt
sofort in jedem Fenster, auch in der Hilfe, und bleibt für den nächsten Start
gemerkt.  `F1` öffnet die [Hilfe](#hilfe) bei dem Dokument, das die gezeigte
Seite beschreibt.  Das
Mausrad über einem Auswahlfeld oder über Reitern ändert nie die Wahl, es rollt,
was darum liegt, etwa die Tabelle oder die Seite.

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
Katalogtyp (siehe `fdkMapping/README.md`).  Ein Umschalter
«Probelauf | Schreiben» in der Zeile des Startknopfs entscheidet, ob ein Lauf
schreibt.  Er steht zuerst auf `Probelauf`: Über dem Bericht liegt ein gelber
Balken, der sagt, dass nichts geschrieben wird, und der Knopf heisst
`Probelauf starten`.  Auf `Schreiben` heisst er `Ausführen und schreiben`,
und der Lauf legt `out/mapping/<name>_fdk.ifc`, `model.json` und
`bericht.md` ab.
`plant.yaml` lässt sich im Reiter neben dem Bericht bearbeiten, und der
Reiter `Modell (IFC-Eingang)` zeigt das IFC, wie es ankommt: jeden Typ mit
seiner Mapping-Zeile, jedes Vorkommen mit Bezeichnung und GUID, was an einem
Namen nicht stimmt und was `plant.yaml` nennt, das dem Modell fehlt, damit
sich ein Befund des Berichts zu einem Teil zurückverfolgen lässt.

**3  Simulation und Prüfung.** Das angereicherte Modell in 3D, daneben jedes
Schaltgerät als Kippschalter mit einem Punkt, der unter Spannung in der Farbe
seines Sektors gefüllt ist: Ein Klick öffnet es, und der Sektor dahinter wird
spannungslos.  Zwei Ansichten, im Umschalter «Schaltzustand | Objekttyp»: der
Schaltzustand, der jedes Teil unter Spannung in der Farbe seines Sektors und
jedes spannungslose grau malt, und der Objekttyp.  Ein ViewCube oben rechts
in der 3D-Ansicht dreht sie auf eine Seite, eine Kante oder eine Ecke,
darunter wechselt `Persp` / `Ortho` die Projektion, und unten links zeigt ein
Achsenkreuz, wohin x, y und z weisen.  Dazu das IFC als aufklappbarer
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
`mapping.csv` als Tabelle, die IDS mit ihren Regeln und, nur zum Lesen, die
beiden Projektdateien `edits.json` und `plant.yaml`.  Solange das Projekt mit
der Vorgabe seiner Variante läuft, werden deren Dateien gezeigt, sind aber
gesperrt; `Im Projekt anpassen` kopiert sie ins Projekt, und von da an sind
sie dort bearbeitbar (siehe *Varianten* unten).  Eine gespeicherte Änderung
setzt die Schritte, die die Datei lesen, auf veraltet.

Ein Schritt ist *erledigt*, sobald er auf den aktuellen Dateien lief,
Schritt 2 mit einem Lauf auf `Schreiben`; ein Probelauf zählt nicht.  Ändert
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
    plant.yaml          Anlagenkonfiguration aus Schritt 1, in Schritt 2 bearbeitbar
    variant/            die eigene Kopie der Variante, erst nach dem Anpassen:
                        variant.yaml (mit based_on), mapping.csv, die IDS
    ids/                IDS-Dateien, die Schritt 3 gewählt, geändert oder geschrieben hat
  out/
    schema/             plant.yaml (aus der Zeichnung allein; es gilt die unter config/),
                        schema.json, schema.svg, bericht.md
    mapping/            <name>_fdk.ifc, model.json, bericht.md
    simulation/         szenario.json (Schalterstellungen), pruefung.json, pruefbericht.md,
                        vorschau.png (das Bild auf der Startseite)
  history/              Arbeitsstände, siehe unten
```

Die Startseite zeigt, wie die drei Schritte und ihre Dateien zusammenhängen;
ein Klick auf ein Feld öffnet eine kurze Beschreibung dazu.  `Neues Projekt`
legt den Ordner an und kopiert Zeichnung und IFC nach `input/`.
`Ordner öffnen` (im Menü *Projekt → Projekt öffnen …*) nimmt jeden Ordner
mit einer `project.json`.  Jedes offene Projekt ist ein Reiter; Projekte
unter `projects/` erscheinen von selbst auf der Startseite.

Darunter listet die Startseite die Projekte, jedes mit Name, dem Stand der
drei Schritte, der Konfiguration und dem Ordner, links ein kleines Bild der
3D-Ansicht.  Dieses Bild schreibt Schritt 3 nach `out/simulation/vorschau.png`,
sobald seine Seite verschwindet: beim Wechsel zu einem anderen Schritt, zur
Konfiguration oder zu einem anderen Reiter und beim Schliessen von Reiter oder
Fenster.  Es zeigt das ganze Modell, gedreht, projiziert und eingefärbt, wie
die 3D-Ansicht es zuletzt zeigte, auf durchsichtigem Grund; ein Modell von
anderswo gibt kein Bild.  Ein Projekt ohne dieses Bild zeigt den Rahmen leer.
Das Bild zählt für keinen Schritt, und git übergeht es.

## Arbeitsstände

Nach Schritt 1 und Schritt 2 legt die Anwendung einen Arbeitsstand ab, eine
Kopie von `config/` (die eigene Konfiguration des Projekts eingeschlossen),
`out/` und `project.json` unter `history/`.  Weitere Stände entstehen mit
`Sichern` unter einem frei gewählten Namen.  `Zurück zu diesem Stand` setzt
die Dateien auf diesen Stand zurück; der aktuelle Stand wird vorher als «vor
Wiederherstellung» gesichert, so geht nichts verloren.  `Bereinigen` löscht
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
`IfcBuildingElementProxy` eingeschlossen, und die Requirements die
verlangte; so wird ein Teil mit falscher Klasse gemeldet, nicht übergangen.
`tests/test_contracts.py` hält die Regeln und `mapping.csv` im Gleichschritt.

Die Anwendung schreibt nie in `variants/`.  Ein Projekt, das etwas anderes
braucht, nimmt eine Kopie: `Im Projekt anpassen` auf der Seite
*Konfiguration* legt `variant.yaml`, `mapping.csv` und die IDS nach
`<projekt>/config/variant/`, mit `based_on: schaltposten` oben in der YAML,
und das Projekt läuft von da an mit dieser Kopie.  Was die Kopie nicht selbst
sagt, kommt aus der Vorgabe, auf der sie aufbaut.  Seitenleiste und
Startseite sagen, welche gilt: *Vorgabe Schaltposten*, oder für eine Kopie
*eigene, aus Schaltposten* in der Seitenleiste und *eigene Konfiguration,
aus Schaltposten* auf der Startseite.  `Zurück zur Vorgabe` verwirft die
Kopie; `Als neue Vorgabe ablegen` macht daraus einen neuen Ordner unter
`variants/`, den andere Projekte wählen können.

## Hilfe

Die Hilfe zeigt die Dokumente der Anwendung in einem eigenen Fenster: dieses
README, den [Überblick](OVERVIEW.md), die READMEs der drei Schritte und der
[Varianten](variants/README.md) und [ARCHITECTURE.md](ARCHITECTURE.md).  `F1`
öffnet sie bei dem Dokument, das die Seite beschreibt, auf der man ist: auf
der Startseite bei diesem README, in einem Schritt beim README seines Pakets,
auf der Seite *Konfiguration* bei dem der Varianten.  In einem Fenster, das
eine Seite öffnet, etwa der IDS oder der Logiktabelle von Schritt 3, gilt
diese Seite, auch wenn das Hauptfenster inzwischen eine andere zeigt; in der
Hilfe selbst die Seite des Hauptfensters.  Dasselbe tut *Hilfe → Hilfe*;
*Hilfe → Architektur und Schnittstellen* öffnet ARCHITECTURE.md.  Zeigt das
Fenster dieses Dokument schon, holt `F1` es nur nach vorn, an derselben
Stelle.

Links im Fenster steht ein Baum mit den Dokumenten und ihren Kapiteln.  Ein
Klick auf ein Dokument zeigt es von oben, ein Klick auf ein Kapitel springt
dorthin.  Rechts steht der Text, wie GitHub ihn zeigt, in den Farben des
Themes.  Ein Link zu einem der Dokumente öffnet es im selben Fenster, auch
mit `Strg`, `Umschalt` oder der mittleren Maustaste geklickt; eine Adresse im
Netz geht an den Browser, eine andere Datei an das Programm, das das System
für sie nimmt.  `Alt+Links` und `Alt+Rechts` oder die Maustasten
Zurück und Vor gehen durch die besuchten Stellen.  Ein Rechtsklick in den
Text bietet Zurück, Vorwärts, Kopieren und Alles auswählen.

`Strg+F` öffnet die Suche über dem Text.  Sie markiert jeden Treffer schon
beim Tippen und zeigt daneben, der wievielte von wie vielen zu sehen ist, oder
«Nicht gefunden».  `Enter`, `F3` und `Weiter` springen zum nächsten Treffer,
`Umschalt+Enter`, `Umschalt+F3` und `Zurück` zum vorigen; `Esc` schliesst die
Suche und nimmt die Markierungen weg.  Ist sie zu, öffnen `F3` und
`Umschalt+F3` sie wieder und suchen weiter nach dem letzten Text.  Das Fenster
bleibt offen, während in der Anwendung weitergearbeitet wird, und schliesst
mit ihr.

## Die Werkzeuge für sich

Die Schritte sind unabhängige Pakete und laufen ohne die Anwendung, auf der
Kommandozeile oder mit einem eigenen Fenster:

```
python -m dxfSchema projects/X/input/plan.dxf --edits projects/X/config/edits.json \
    --export projects/X/config
python dxfSchema/dxfSchemaGui.py

python -m fdkMapping projects/X/input/model.ifc --plant projects/X/config/plant.yaml \
    --dry-run
python fdkMapping/fdkMappingGui.py

python -m ifcSimulation projects/X/out/mapping/model_fdk.ifc --open S_2
python ifcSimulation/ifcSimulationGui.py
```

Die eigenen Fenster starten im Theme, das in der Anwendung gewählt ist; den
Schalter des Themes und die Hilfe gibt es nur in der Anwendung.  Was jedes
Paket tut, steht in seinem README: [dxfSchema](dxfSchema/README.md),
[fdkMapping](fdkMapping/README.md), [ifcSimulation](ifcSimulation/README.md).
Wie sie zusammenspielen und welche Schnittstellen zwischen ihnen gelten, steht
in [ARCHITECTURE.md](ARCHITECTURE.md).

## Tests

```
python -m unittest discover
python -m unittest ifcSimulation.tests.test_viewcube tests.test_help tests.test_preview_gl tests.test_look_native tests.test_wheel
```

Der erste Befehl führt die Sammlung aus: die Vertragstests (`plant.yaml`,
`model.json`, das angereicherte IFC, `variant.yaml` und dass `mapping.csv` mit
der IDS übereinstimmt), die Schnittstellentests (die Panels und Funktionen,
auf die sich die App verlässt), die Logik von Schrittstatus und Konfiguration,
die Simulationstests von ifcSimulation und den Regressionstest von Schritt 1
an den Zeichnungen in `tests/fixtures/` (das Beispiel, reduziert auf
Layertabelle und Entities).  Die ganze Kette von der Zeichnung bis zur
IDS-Prüfung läuft an der Testanlage `projects/Testanlage-1`.  Dazu kommen die
GUI-Smoke-Tests, die jedes Panel und jede Seite auf der offscreen-Plattform
von Qt bauen, ohne ein Fenster zu öffnen, die Tests der beiden Themes und des
Aussehens (eckig, nichts nur in Grossbuchstaben, keine «…» an Knöpfen, die
Texte von Qt deutsch), der Hilfe (Kapitel, Links und Anker der Dokumente, F1),
des Vorschaubilds und des Mausrads über Auswahlfeldern und Reitern.  Was
OpenGL, QtWebEngine, die Schrift oder die Ereignisse von Windows braucht,
überspringt die Sammlung; der zweite Befehl führt es nativ aus, in
unsichtbaren Fenstern: die 3D-Ansicht mit ViewCube und Achsenkreuz, das
Fenster der Hilfe, das Vorschaubild aus der echten 3D-Ansicht, die Menüzeile
bei 100 %, 175 % und 200 % und das Mausrad, wie Windows es meldet.

## Aufbau

```
main.py              startet die Anwendung
app/                 Fenster, Startseite, Projektansicht, Projektmodell, Arbeitsstände;
                     steps/ die drei Schrittseiten, config/ die Seite Konfiguration,
                     help/ das Fenster der Hilfe
common/              Bericht, Variantenleser, Texteditor, die Themes Dunkel und Hell,
                     die deutschen Texte von Qt, das Mausrad über Auswahlfeldern,
                     Hilfen für Bezeichnungen (names.py: FD_Blau steht für FD_Blau:1),
                     allgemeine Widgets (gemeinsam genutzt)
dxfSchema/           Schritt 1: Zeichnung lesen (dxf/), Topologie herleiten,
                     plant.yaml schreiben (export/)
fdkMapping/          Schritt 2: das IFC nach dem FDK anreichern
ifcSimulation/       Schritt 3: Portgraph, Simulation, 3D-Ansicht, IDS-Prüfung
variants/            die Vorgaben pro Anlagentyp, nie von der App geschrieben
tests/               Vertrags-, Schnittstellen-, Projekt- und Oberflächentests mit Fixtures
projects/            die Projekte, darunter die beiden Testanlagen
ARCHITECTURE.md      Pakete, Verträge, Schnittstellen
```

Code und Konfigurationsschlüssel sind englisch, Kommentare, Dokumentation,
Oberfläche und Berichte deutsch.  Fachbegriffe bleiben deutsch (`Sektor`,
`Bezeichnung`, `Schaltposten`), IFC- und IDS-Begriffe englisch.  Auch die
Texte, die Qt selbst beisteuert, erscheinen deutsch, in Schweizer
Schreibweise: die Knöpfe einer Rückfrage (Ja, Abbrechen), die Kontextmenüs
der Textfelder (Kopieren, Einfügen).

## Abhängigkeiten

| Paket | Wofür |
|---|---|
| PySide6 | Oberfläche und 3D-Ansicht (OpenGL 3.3); sein QtWebEngine zeigt die Hilfe |
| ifcopenshell | IFC lesen und schreiben, Geometrie für die 3D-Ansicht |
| pyyaml | `variant.yaml` und `plant.yaml` |
| numpy | Dreiecke für die 3D-Ansicht |
| markdown-it-py | die Dokumente der Hilfe, als Markdown gelesen wie auf GitHub |

Das Herauslösen aus dem DXF und die Simulation brauchen keines davon; die
Kommandozeile von dxfSchema läuft mit reinem Python, pyyaml nur für den Export.

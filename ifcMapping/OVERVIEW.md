# ifcMapping — Überblick

Die fünf READMEs dieses Ordners auf Deutsch und ausführlicher: die
Anwendung, die drei Pakete, aus denen sie besteht, und die Varianten, die die
Konventionen enthalten.
Wie die Pakete technisch zusammenpassen und welche Verträge zwischen ihnen
gelten, steht in [ARCHITECTURE.md](ARCHITECTURE.md).

| Quelle | Gegenstand |
|---|---|
| [README.md](README.md) | die Anwendung: drei Schritte, Projekte, Arbeitsstände, Varianten, Hilfe, Tests |
| [dxfSchema/README.md](dxfSchema/README.md) | Schritt 1: Aus der Zeichnung (DXF) werden eine Topologie und `plant.yaml` |
| [fdkMapping/README.md](fdkMapping/README.md) | Schritt 2: Aus dem Revit-IFC wird ein IFC4.3-Modell nach dem FDK |
| [ifcSimulation/README.md](ifcSimulation/README.md) | Schritt 3: Simulation, 3D-Ansicht, IDS-Prüfung |
| [variants/README.md](variants/README.md) | die Vorgaben pro Anlagentyp und die eigene Kopie eines Projekts |

## Was die Anwendung tut

Desktop-Anwendung für Bahnstrom-Schaltposten.  Aus dem Einlinienschema (DXF)
und dem IFC-Export aus Revit entsteht ein IFC4.3-Modell nach dem
SBB-Fachdatenkatalog (FDK R17.0.0, Fachbereich 03 Fahrstrom), in dem sich
Schaltzustände simulieren lassen und das Modell gegen eine IDS geprüft wird.
Drei Schritte pro Projekt, mehrere Projekte nebeneinander, jeder
Zwischenstand bleibt erhalten.  Alles läuft lokal, nichts verlässt den
Rechner.

```
pip install -r requirements.txt
python main.py                        # Startseite mit allen Projekten
python main.py projects/<name>        # ein Projekt direkt öffnen
```

Die Anwendung öffnet auf ihrer Startseite.  `Neues Projekt` fragt nach Name,
Variante, Zeichnung und IFC-Export.  Projekte liegen unter `projects/`.  Zum
Repository gehören die beiden Testanlagen und je fünf Fehlerkopien davon
(`_P1` bis `_P5`).  P1 bis P4 haben einen Fehler in `config/plant.yaml`, der
genau eine der Graphregeln B1 bis B4 verletzt.  P5 hat einen fehlerhaften
IFC-Export, den die IDS-Prüfung findet.  Jeder Fehler ist mit «Fehler Pn
(Testprojekt)» markiert.  Ein neuer Lauf von Schritt 1 überschreibt die
Fehler P1 bis P4.  Der Kippschalter rechts
aussen in der Zeile der Menüs wechselt zwischen dunklem und hellem Theme.
Das Mausrad über einem Auswahlfeld oder über Reitern ändert nie die Wahl, es
rollt, was darum liegt.
`F1` öffnet die Hilfe, ein eigenes Fenster mit diesen Dokumenten: links ein
Baum aus Dokumenten und Kapiteln, rechts der Text wie auf GitHub, mit Suche
(`Strg+F`) und Links zwischen den Dateien.

## Die drei Schritte

**1  Schema aus DXF.**  Die Zeichnung wird gelesen und die Topologie
hergeleitet: welcher Schalter welchen Sektor speist, wo ein Streckentrenner
trennt, welcher Text die Speiseleitung benennt.  Ein Klick auf einen Schalter
betätigt ihn, die Sektoren nehmen die Farbe ihres Zustands an; ein
Streckentrenner hat keine Stellung, er leitet nie.  Jede Sammelschiene ist ein
eigener Sektor, und ein von zwei Gerüsten gespeister Sektor nennt beide
Felder.  Was die Zeichnung nicht sagt, wird in den Tabellen rechts gesetzt und
lässt sich mit Rückgängig und Wiederholen zurücknehmen.  Jeder Name wird gegen
das IFC-Modell geprüft.  Der Schritt schreibt `config/plant.yaml`; die
Abschnitte, die die Zeichnung nicht kennen kann (`control`, `drives`,
`assembly`), werden aus der bisherigen Datei übernommen.

**2  FDK-Mapping.**  Der IFC-Export aus Revit besteht nur aus
`IfcBuildingElementProxy`.  Der Schritt macht daraus die passenden
IFC4.3-Klassen mit den FDK-Property-Sets, legt Ports und Verbindungen an, baut
Sektoren, Antriebssysteme, das Wurzelsystem über den Sektoren und die
Baugruppe und prüft vier Graphregeln.  Wo Katalog und Anlagenlogik
auseinandergehen, folgt das Modell dem Katalog und hält die Abweichung fest.
Der Umschalter «Probelauf | Schreiben» steht zuerst auf `Probelauf`, mit
einem gelben Balken über dem Bericht; erst ein Lauf auf `Schreiben` legt
`out/mapping/<name>_fdk.ifc`, `model.json` und `bericht.md` ab.  Der Reiter
`Modell (IFC-Eingang)` zeigt das IFC, wie es ankommt, damit sich ein Befund
des Berichts zu einem Teil zurückverfolgen lässt.

**3  Simulation und Prüfung.**  Das angereicherte Modell in 3D, daneben
jedes Schaltgerät als Kippschalter: Ein Klick öffnet es, und der Sektor
dahinter wird spannungslos.  Zwei Ansichten, Schaltzustand und Objekttyp, das
IFC als Strukturbaum, ein Inspektor, der trennt, was das IFC sagt und was die
Simulation daraus macht, und die Prüfung gegen die IDS der Variante mit
Bericht.  Ein ViewCube dreht die 3D-Ansicht auf eine Seite, eine Kante oder
eine Ecke, ein Rechtsklick auf ihn wählt die Projektion, ein Achsenkreuz zeigt
x, y und z.  Die Grundstellung der Schalter kommt aus `plant.yaml` über
`model.json`; das IFC selbst hat keinen Platz dafür.  Ein Streckentrenner ist
laut Katalog ein `IfcSwitchingDevice`, trägt aber `Trennmesser eingebaut =
FALSE`: Er leitet nie und hat keinen Kippschalter.  Ein von zwei Seiten
gespeister Sektor steht unter Spannung, solange eine Seite es tut.

**Status pro Schritt.**  Ein Schritt ist *erledigt*, sobald er auf den
aktuellen Dateien lief, Schritt 2 mit einem Lauf auf `Schreiben`.  Ändert sich
danach eine seiner Eingaben oder wird ein früherer Schritt veraltet, wird er
*veraltet*.  Ein Schritt, dessen Ausgabe fehlt, ist *offen*.

## Projekte, Konfiguration, Arbeitsstände

Ein Projekt ist ein Ordner mit `project.json` (Name, Variante, Eingaben,
Status), `input/` (Zeichnung und IFC-Export), `config/` (`edits.json` aus
Schritt 1, `plant.yaml` und nach dem Anpassen die eigene `variant/` des
Projekts), `out/` (ein Ordner pro Schritt) und `history/`.  Jedes offene
Projekt ist ein Reiter; Projekte unter `projects/` erscheinen von selbst auf
der Startseite und lassen sich dort löschen, eines von anderswo auch nur aus
der Liste nehmen.  Jede Projektzeile zeigt links ein kleines Bild der
3D-Ansicht, das Schritt 3 beim Verlassen seiner Seite nach
`out/simulation/vorschau.png` schreibt; ohne dieses Bild bleibt der Rahmen
leer.

Die Karte *Konfiguration* öffnet alles, was das Projekt steuert:
`variant.yaml`, `mapping.csv` als Tabelle, die IDS und die beiden
Projektdateien.  Eine gespeicherte Änderung setzt die Schritte, die die Datei
lesen, auf veraltet.

Nach Schritt 1 und Schritt 2 legt die Anwendung einen Arbeitsstand von
`config/`, `out/` und `project.json` unter `history/` ab; weitere entstehen
von Hand.  `Zurück zu diesem Stand` setzt die Dateien zurück und sichert
vorher den aktuellen Stand; `Bereinigen` löscht alte automatische Stände in
einem Zug.  Schritt 1 hat Rückgängig und Wiederholen pro Setzung, Schritt 3
hält die Schalterstellungen bei jeder Änderung in `szenario.json` fest.

## Varianten

Alles, was den Anlagentyp beschreibt, liegt in einem Ordner unter
`variants/`: `variant.yaml` (Layernamen, Bezeichnungen und Portnamen,
FDK-Objekttypen, Property Sets, Farben), `mapping.csv` (Revit-Typname →
FDK-Objekttyp → IFC-Klasse) und die IDS.  Die drei Schritte lesen ihre
Konventionen von dort und nirgendwo sonst.  `schaltposten` ist der
SBB-Schaltposten und zugleich die eingebaute Vorgabe der Pakete.

Die Anwendung schreibt nie in `variants/`.  `Im Projekt anpassen` kopiert die
drei Dateien nach `<projekt>/config/variant/`, mit `based_on: <name>` oben in
der YAML; was die Kopie nicht selbst sagt, kommt aus der Vorgabe, auf der sie
aufbaut.  `Zurück zur Vorgabe` verwirft die Kopie, `Als neue Vorgabe ablegen`
macht daraus einen neuen Ordner unter `variants/`.  Der FDK-Katalog, auf den
sich die Variante bezieht (`fdk-specification-17.0.0-de-DE.xlsx`), ist
Referenzmaterial und nicht Teil des Repositorys.

## dxfSchema — aus der Zeichnung wird eine Topologie

Die Zeichnung trägt ihre Bedeutung in den Layernamen: die Leiter eines Sektors
auf einem Layer `Sektor -*`, Schaltgeräte auf `Schalter`, Trenner auf
`Streckentrenner`, alles im Posten auf `Schaltposten`.  Was die Layer nicht
sagen, sagt die Geometrie.  Linien und Polylinien werden Segmente,
Blockreferenzen Symbole, und Union-Find über die Endpunkte ergibt die
elektrischen Komponenten; ein Punkt, der *auf* einem Segment liegt, gilt als
verbunden, weil ein Abgang in der Mitte einer Sammelschiene anklemmt.
Schaltgeräte und Trennerlücken unterbrechen das Netz, so trennen sich die
Komponenten dort, wo sie sollen.  Die Komponente oberhalb eines Schalters
nennt seinen Sektor; ein Schalter, dessen Leiter das Blatt verlässt, ist ein
Speisefeld, hereinkommend oder hinausgehend.  Ein Text `SPL_1` an diesem
Leiter benennt die Speiseleitung, die dann ein eigenes Bauteil mit der
Einspeisung an ihrem freien Port wird.  Eine Sammelschiene ist, was die
unteren Anschlüsse von Schaltern teilen, so ergibt eine Zeichnung mit zwei
Gerüsten `SS_1` und `SS_2`; jede Sammelschiene ist ein eigener Sektor mit den
Schaltern daran als Mitgliedern, geschaltet am Speisefeld oder, an einem
Gerüst ohne Speisefeld, an den Feldern, deren Sektoren von anderswo gespeist
werden.  Ein von beiden Gerüsten gespeister Sektor nennt beide Felder als
Einspeisungen.  Ein Streckentrenner ist beidseitig verdrahtet und hat keine
Stellung.

Jeder hergeleitete Wert trägt seine Herkunft: `org` steht so in der
Zeichnung, `vermutet` musste angenommen werden, `edit` wurde von Hand gesetzt,
`offen` fehlt.  Manuelle Setzungen liegen als JSON und werden bei jedem Lesen
wieder angewendet.  Namen in `plant.yaml`, die kein Teil des IFC trägt,
erscheinen als Befunde mit einem Vorschlag.  Das Skript rät nichts
stillschweigend: Was nicht aus der Zeichnung folgt, steht im Bericht, in der
YAML und im Fenster.

Erzeugt wird: `plant.yaml`, `schema.json` (das Herausgelöste mit Herkunft),
`schema.svg` (das Schema neu gezeichnet, zum Vergleich mit dem Original) und
`bericht.md`.

```
python -m dxfSchema input/plan.dxf --edits config/edits.json --model model.ifc
python dxfSchema/dxfSchemaGui.py
```

## fdkMapping — aus dem Modell wird FDK-Semantik

Zwei Konfigurationsdateien: `mapping.csv` in der Variante enthält, was jede
Anlage mit denselben Bauteiltypen teilt, `plant.yaml` im Projekt beschreibt
diese eine Anlage: `feeds`, `connections`, `ports`, `control`,
`default_states`, `sectors`, `drives`, `assembly`.  Alles, was sich aus dem
Modell herleiten lässt, wird nicht konfiguriert: welche Teile es gibt, der
Objekttyp über den Revit-Typnamen, Sektormitglieder über das Namenssuffix, die
Antriebe über die Nummer.

Der Lauf klassiert Bauteile und Typ-Entities nach `mapping.csv` um und gibt
ihnen die FDK-Property-Sets, löst die Perimeter aus der räumlichen Struktur,
legt genau die Ports aus `plant.yaml` und ihre Verbindungen in zwei Netzen an
(`ELECTRICAL` und `CONTROL`, jeder verbundene Port `SOURCEANDSINK`, nur die
freien Enden mit Richtung), baut ein `IfcSystem` pro Sektor und pro
Antriebssystem, ein `IfcDistributionSystem` über den Sektoren, fasst den
Posten in eine `IfcElementAssembly` und prüft vier Regeln: mindestens eine
Einspeisung pro Sektor, zwei Leistungsports pro Schaltgerät, jeder
spannungsführende Leiter mit allen Schaltern geschlossen erreichbar, jeder
Leiter (Fahrdraht, Sammelschiene) Mitglied genau eines Sektors.

Die Schlüsselbeziehung ist
`IfcRelAssignsToProduct(RelatedObjects=[Sektor], RelatingProduct=Port)`,
eine pro Einspeisung: gerichtet, eindeutig, unabhängig von der Geometrie.  Ein
Sektor steht genau dann unter Spannung, wenn einer dieser Ports erreichbar
ist.  Ohne sie gibt es keine Simulation, nur eine Farbtabelle.  Der Antrieb
wirkt über `IfcRelFlowControlElements` auf seinen Schalter; der Sektor
versorgt seinen Perimeter über `IfcRelReferencedInSpatialStructure`.

Wo das Modell vom Katalog abweicht, hält das README es fest: Der
Streckentrenner ist das `IfcSwitchingDevice` des Katalogs mit `Trennmesser
eingebaut` immer FALSE; der Perimeterkörper eines Sektors ist kein
Katalogobjekt (die Fahrleitungszone des FDK ist ein Unterhaltsperimeter über
mehrere Sektoren) und wird eine `IfcSpatialZone USERDEFINED` mit `ObjectType
Sektorperimeter`; das Wurzelsystem hat keinen Katalogtyp; die Sammelschiene
ist ein Sektor mit `Sammelschienenfunktion = Ja`.

Der Export aus Revit muss IFC4X3_ADD2 sein; die Bahnklassen und
-aufzählungen des FDK gibt es erst ab IFC4.3.  Immer zuerst `--dry-run`: Er
rechnet alles durch, prüft die Konfiguration gegen das Modell und schreibt
nichts.  Im Fenster ist das der Umschalter auf `Probelauf`, die Vorgabe.

Erzeugt wird: `<name>_fdk.ifc`, `model.json` (der Portgraph im Vertrag
`ifcSimulation-model/1`) und `bericht.md`.

```
python -m fdkMapping model.ifc --plant config/plant.yaml --dry-run
python fdkMapping/fdkMappingGui.py
```

## ifcSimulation — Simulation und Prüfung

Liest aus dem angereicherten IFC dieselbe Struktur, die fdkMapping als
`model.json` schreibt, dazu die Dreiecke für die 3D-Ansicht, eine flache Sicht
jeder Entity für die IDS-Prüfung und den Strukturbaum; stattdessen lässt sich
eine fertige `model.json` lesen, dann ohne Geometrie.  Die Regeln, an die es
sich hält:

* `gid` ist der einzige Schlüssel zwischen Graph, Geometrie, Baum und
  Prüfung.  Nie über Name oder Reihenfolge zuordnen.
* Zwei Portnetze, die sich nie berühren.  Die Erreichbarkeitssuche läuft nur
  im Leistungsnetz, und die interne Kante eines Elements verbindet nur Ports
  desselben SystemType.
* Die Simulation ist zweiwertig, `LIVE` oder `DEAD`, dazu `AUSSERHALB` für
  Elemente ohne Leistungsports.
* Ein Sektor steht genau dann unter Spannung, wenn einer seiner `originPorts`
  erreichbar ist.  Ein Mitglied ohne Ports übernimmt den Zustand des Sektors,
  ein Schalter an der Sammelschiene behält, was seine Ports sagen.
* Ein isolierendes Element leitet nie: der Streckentrenner ohne Messer oder
  ein `PredefinedType INSULATOR`, mit Ports oder ohne, mit Zustand oder ohne.
* Die Einspeisung ist der freie Port der Speiseleitung, sonst der mit
  `SOURCE` markierte Port.
* Jeder Anwendungsfall ist eine Linse: `lens.paint()` gibt Farbe und Deckkraft
  zurück, und die 3D-Ansicht kennt weder Sektoren noch Zustände.  Ein Feld
  trägt die Farbe des Sektors, den es schaltet, der Sammelschienensektor die
  Einspeisefarbe.  Am Bildschirm heisst eine Linse «Ansicht».

Die IDS-Prüfung liest eine buildingSMART Information Delivery Specification
1.0 und prüft die Entities des IFC dagegen: die Facets `entity`, `attribute`
und `property` mit Werten, Aufzählungen, Patterns und Grenzen, die
Cardinalities und die Anzahlgrenzen der Applicability.  `classification`,
`material` und `partOf` sind nicht umgesetzt; eine Regel, die eine davon
braucht, gilt als ungeprüft und nie als erfüllt.  Der Bericht nennt pro Regel
die verletzenden Objekte und geht verlustfrei durch JSON.

```
python -m ifcSimulation model_fdk.ifc --open S_2
python -m ifcSimulation model_fdk.ifc --ids rules.ids --report pruefbericht.md
python ifcSimulation/ifcSimulationGui.py
```

Der Exit-Code ist 1, wenn das Modell nicht lesbar ist, 2, wenn die Prüfung
Verletzungen findet.

## Begriffe

| Kürzel | Bedeutung | FDK | IFC4.3 |
|---|---|---|---|
| `S_n` | Leistungsschalter in einem Feld | OBJ_FS_158 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR` |
| `MA_n` | Motorantrieb des Schalters | OBJ_FS_56 | `IfcActuator` / `ELECTRICACTUATOR` |
| `G_n` | Gestänge vom Antrieb zum Schalter | OBJ_FS_176 | `IfcMechanicalFastener` |
| `M_n` | Mast | OBJ_FS_144 | `IfcColumn` |
| `F_n` | Fundament | OBJ_FS_2 | `IfcFooting` / `PAD_FOOTING` |
| `QS_n` | Querstreben, die Schalter und Antriebe tragen | OBJ_FS_47 | `IfcDiscreteAccessory` / `BRACKET` |
| `SS_n` | Sammelschiene | OBJ_FS_89 | `IfcCableSegment` / `BUSBARSEGMENT` |
| `SPL_n` | Speiseleitung vom Unterwerk | OBJ_FS_68 | `IfcCableSegment` / `CONDUCTORSEGMENT` |
| `SA_n` | Schalterschrank | OBJ_FS_60 | `IfcDistributionBoard` / `SWITCHBOARD` |
| `ST_x-y` | Streckentrenner zwischen zwei Sektoren, ohne Messer | OBJ_FS_27 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR`, `Trennmesser eingebaut = FALSE` |
| `FD_x` | Fahrdraht eines Sektors | OBJ_FS_23 | `IfcCableSegment` / `CONTACTWIRESEGMENT` |
| `FS_x` | Perimeterkörper eines Sektors | keiner | `IfcSpatialZone` / `USERDEFINED`, `ObjectType Sektorperimeter` |
| `Sektor x` | Sektor, die logische Schaltgruppe | OBJ_FS_86 | `IfcSystem` |
| `Sektor SS_n` | der Sammelschienensektor, `Sammelschienenfunktion = Ja` | OBJ_FS_86 | `IfcSystem` |
| | Schalterantriebssystem | OBJ_FS_175 | `IfcSystem` |
| | das Wurzelsystem über den Sektoren | keiner | `IfcDistributionSystem` / `ELECTRICAL` |
| | der Schaltposten als Ganzes | OBJ_FS_90 | `IfcElementAssembly` / `TRACTION_SWITCHING_ASSEMBLY` |

`M_n` ist der Mast, nicht der Motor; der ist `MA_n`.  `SS_n` ist die
Sammelschiene, nicht die Speisung; die Speisung ist `SPL_n`.

## Tests und Abhängigkeiten

```
python -m unittest discover
python -m unittest ifcSimulation.tests.test_viewcube tests.test_help tests.test_preview_gl tests.test_look_native tests.test_wheel
```

Der erste Befehl führt die Vertragstests aus (`plant.yaml`, `model.json`, das
angereicherte IFC, `variant.yaml` und dass `mapping.csv` mit der IDS
übereinstimmt), die Schnittstellentests, die Logik von Schrittstatus und
Konfiguration, die Simulationstests von ifcSimulation, die GUI-Smoke-Tests
und die Tests von Themes, Aussehen, Hilfe, Vorschaubild und Mausrad auf der
offscreen-Plattform von Qt und den Regressionstest von Schritt 1 an den
Zeichnungen in `tests/fixtures/`.  Der zweite führt nativ und in unsichtbaren
Fenstern aus, was OpenGL, QtWebEngine, die Schrift oder die Ereignisse von
Windows braucht: die 3D-Ansicht, die Hilfe, das Vorschaubild, die Menüzeile
und das Mausrad.

| Paket | Wofür |
|---|---|
| PySide6 | Oberfläche und 3D-Ansicht (OpenGL 3.3); sein QtWebEngine zeigt die Hilfe |
| ifcopenshell | IFC lesen und schreiben, Geometrie für die 3D-Ansicht |
| pyyaml | `variant.yaml` und `plant.yaml` |
| numpy | Dreiecke für die 3D-Ansicht |
| markdown-it-py | die Dokumente der Hilfe, als Markdown gelesen wie auf GitHub |

Das Herauslösen aus dem DXF und die Simulation brauchen keines davon.

Code und Konfigurationsschlüssel sind englisch, Kommentare, Dokumentation,
Oberfläche und Berichte deutsch.  Fachbegriffe bleiben deutsch (`Sektor`,
`Bezeichnung`, `Schaltposten`), IFC- und IDS-Begriffe englisch.

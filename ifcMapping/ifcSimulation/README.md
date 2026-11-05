# ifcSimulation — Schaltsimulation und IDS-Prüfung

Die Schaltsimulation als Python-Paket: das angereicherte IFC lesen, den
Portgraphen bauen, die Erreichbarkeit berechnen, Elemente über Linsen
einfärben, das Modell gegen eine IDS prüfen und all das in einer 3D-Ansicht
mit Strukturbaum und Inspektor zeigen.  Schritt 3 von ifcMapping, läuft auch
für sich.

```
python -m ifcSimulation model_fdk.ifc                      # in Grundstellung
python -m ifcSimulation model_fdk.ifc --open S_2 S_3       # mit diesen Schaltern offen
python -m ifcSimulation model_fdk.ifc --ids rules.ids --report pruefbericht.md
python -m ifcSimulation model_fdk.ifc --dump model.json    # der Graph, wie er gelesen wird
python -m ifcSimulation model.json                         # ohne IFC und Geometrie
python ifcSimulation/ifcSimulationGui.py [model_fdk.ifc]   # eigenes Fenster
```

Die Kommandozeile nennt jedes Schaltgerät mit Stellung und Zustand und jeden
Sektor mit den Schaltern, an denen er hängt.  Ohne `--ids` nimmt sie die IDS
der Variante (`--variant`, sonst die erste unter `variants/`); `--no-ids`
überspringt die Prüfung.  Der Exit-Code ist 1, wenn das Modell nicht lesbar
ist, 2, wenn die Prüfung Verletzungen findet.

## Woher die Daten kommen

`ifcSimulation.ifc.read_ifc()` liest aus dem IFC dieselbe Struktur, die
fdkMapping als `model.json` schreibt (Vertrag `ifcSimulation-model/1`), dazu
die Dreiecke pro Element für die 3D-Ansicht, eine flache Sicht jeder Entity
für die IDS-Prüfung und den Strukturbaum.
`ifcSimulation.modeljson.load_model_json()` liest eine fertige `model.json`,
dann ohne Geometrie; eine Datei mit einer anderen Schema-Kennung wird
abgelehnt.

| Feld | Quelle im IFC |
|---|---|
| `gid` | `GlobalId`, der einzige Schlüssel |
| `name` | Pset `SBB-CFF-FFS_LO.Bezeichnung`, sonst `Name` |
| `type`, `fdk` | Pset `SBB-CFF-FFS.ObjectTypeName` / `.ObjectTypeID`; eine Perimeterzone ausserhalb des Katalogs hat ihren `ObjectType` als Typ und kein `fdk` |
| `class`, `predefined` | IFC-Klasse und `PredefinedType` |
| `insulating` | `PredefinedType INSULATOR`, oder ein Schaltgerät, dessen Pset `OBJ_FS_27_LO."Trennmesser eingebaut"` FALSE ist: der Streckentrenner ohne Messer |
| `switchable` | `IfcSwitchingDevice`, das nicht isoliert |
| `ports[]` | `IfcRelNests`: Element → `IfcDistributionPort` |
| `connections[]` | `IfcRelConnectsPorts` |
| `feeds[]` | die ELECTRICAL-Ports, die kein `IfcRelConnectsPorts` berührt: die einer Speiseleitung (`ObjectTypeID` OBJ_FS_68), sonst die mit `SOURCE` markierten, sonst alle |
| Sektor | `IfcSystem`, dessen `IfcRelAssignsToProduct` auf Ports zeigen; das sind seine `originPorts`, einer pro Einspeisung |
| Antriebssystem | `IfcSystem`, dessen Antrieb als Mitglied über `IfcRelFlowControlElements` einen Schalter bewegt; dieser Schalter ist `drives` |
| Netz | `IfcDistributionSystem` über den Sektoren, mit dem, was oberhalb von ihnen liegt, als Mitgliedern |
| `members` | `IfcRelAssignsToGroup` |
| `serves` | `IfcRelReferencedInSpatialStructure` mit dem Sektor als Related Element → `IfcSpatialZone` |
| `colour` | Pset `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |
| Struktur | `IfcRelAggregates`, `IfcRelContainedInSpatialStructure`, `IfcRelNests` vom `IfcProject` abwärts; die Systeme als zweite Wurzel |

Die Einspeisung ist, wo die Anlage an der Aussenwelt hängt: der freie Port
der Speiseleitung oder, wenn das Modell keine hat, der mit `SOURCE` markierte
Port.  Das IFC kennt keine Schalterstellung; nach dem Lesen ist jedes
Schaltgerät geschlossen.  Die Grundstellung kommt aus der `model.json`, die
fdkMapping neben das IFC schreibt (`adopt_default_state`) und die
`defaultState` aus `plant.yaml` trägt.

## Die Regeln

* **`gid` ist der einzige Schlüssel** zwischen Graph, Geometrie, Baum und
  Prüfung.  Nie über Name oder Reihenfolge zuordnen.
* **Zwei Portnetze, die sich nie berühren.**  `systemType` ist `ELECTRICAL`
  oder `CONTROL`.  Die Erreichbarkeitssuche läuft nur im Leistungsnetz, und
  die interne Kante eines Elements verbindet nur Ports desselben SystemType.
  Sonst zählte das Steuerkabel als Stromweg.
* **Die Simulation ist zweiwertig.**  `LIVE` oder `DEAD`, dazu `AUSSERHALB`
  für Elemente ohne Leistungsports.  Gegenstand ist das Sektorkonzept, nicht
  die Arbeit vor Ort; geerdet wird dort mit Erdungsstangen, das ist eine
  Handlung und kein Anlagenzustand.
* **Ein Sektor steht genau dann unter Spannung, wenn einer seiner
  `originPorts` erreichbar ist.**  Das sind die `IfcRelAssignsToProduct` aus
  dem IFC, eines pro Einspeisung; ein von zwei Gerüsten gespeister Sektor
  bleibt unter Spannung, solange eines davon ihn speist.  Ein Mitglied ohne
  Leistungsports (ein weiteres Stück Fahrdraht) und der Perimeter übernehmen
  den Zustand des Sektors; ein Mitglied mit Ports, etwa ein Schalter an der
  Sammelschiene, behält, was seine Ports sagen.
* **Ein isolierendes Element leitet nie.**  Ein Streckentrenner ohne Messer
  (`Trennmesser eingebaut = FALSE`, die einzige Art, die diese Variante
  kennt) und ein `PredefinedType INSULATOR` bekommen keine interne Kante, ob
  mit Ports oder ohne, und keinen Kippschalter.
* **Jeder Anwendungsfall ist eine Linse.**  `lens.paint(element, context)`
  gibt Farbe und Deckkraft zurück; die 3D-Ansicht kennt weder Sektoren noch
  Zustände.  Zwei Linsen: der Schaltzustand, der ein Teil unter Spannung in
  der Farbe seines Sektors und ein spannungsloses grau malt, und der
  Objekttyp.  Der Sammelschienensektor trägt die Einspeisefarbe, so werden
  Sammelschiene und Speisefeld darin gemalt; ein Feld trägt die Farbe des
  Sektors, den es schaltet, auch wenn es Mitglied des Sammelschienensektors
  ist oder den Sammelschienensektor eines zweiten Gerüsts von hinten
  schaltet; ein Trenner zwischen zwei Sektoren gehört zu keinem.  Dieselbe
  Regel, `state_colour`, gibt den Listen und dem Inspektor ihre Punkte.  Am
  Bildschirm heisst eine Linse «Ansicht».

## Das Fenster

Links die Bedienung, in der Mitte die 3D-Ansicht (siehe
[unten](#die-3d-ansicht)), rechts die Struktur des IFC und die Auswahl.

* **Ansicht.**  Der Umschalter «Schaltzustand | Objekttyp» wählt die Linse.
  Mit dem Objekttyp lässt sich unter `Farben` eine Palette wählen, vorgegeben
  ist «Farbsicher (Okabe-Ito)», sicher für Farbsehschwache, dazu drei weitere,
  und eine Legende listet jeden Objekttyp im Modell mit Farbe und Anzahl.  Ein
  Klick auf einen Typ in der Legende zeigt ihn allein: seine Teile in ihrer
  Farbe, alle anderen grau; ein zweiter Klick zeigt wieder alle.  Linse und
  Palette werden im Szenario gespeichert.
* **Schaltgeräte.**  Jedes als Kippschalter mit einem Punkt, der in der
  Sektorfarbe gefüllt ist, wenn das Gerät unter Spannung steht.  Neben
  `Grundstellung` öffnet `Logiktabelle` ein Fenster mit jeder Kombination
  der Schalterstellungen, eine Zeile pro Kombination (1 geschlossen, 0 offen),
  und dem Zustand jedes Sektors darin (1 unter Spannung, 0 spannungslos); ein
  Sektor unter Spannung liegt auf einem hellen Ton seiner Farbe, ein
  geschlossener Schalter ist fett auf einem abgehobenen Grund.  Eine gewählte
  Zeile wird im Panel eingestellt, das Fenster bleibt offen und folgt einem
  von Hand bewegten Schalter.  `Im Hauptfenster anzeigen` dockt die Tabelle
  unter der 3D-Ansicht an, `Als Fenster lösen` nimmt sie wieder heraus.
* **Sektoren** mit den Schaltern, die sie speisen.
* **Prüfung.**  Die Prüfkarte nennt die IDS, die Zahl ihrer Regeln und, nach
  `Prüfung starten`, das Ergebnis; `Bericht` zeigt es Regel für Regel und
  bleibt offen, während daraus Objekte gewählt werden.  `IDS` zeigt die
  Regeln, und `IDS öffnen` dort übergibt die IDS einem Editorfenster, in dem
  sie sich ändern lässt; die IDS einer Variante öffnet schreibgeschützt und
  wird zuerst kopiert.
* **Struktur.**  Rechts die Struktur des IFC, vom Projekt bis zu den Ports,
  mit einer Filterzeile und der Linsenfarbe vor jedem Element; ein Doppelklick
  auf eine Zeile rückt dieses Element in der 3D-Ansicht ins Bild.
* **Auswahl.**  Darunter der Inspektor, der «Aus dem IFC» von «Aus Simulation
  und Bedienung» trennt.

## Die 3D-Ansicht

Die Szene steht wie das IFC in Metern mit Z nach oben.  Drehen mit der linken
Maustaste, Verschieben mit der rechten oder der mittleren, Zoomen mit dem Rad;
`Pos1`, `F` oder ein Doppelklick in die Szene zeigt alles.  Ein Klick wählt
das Element unter dem Mauszeiger; durchscheinende Elemente (Masten, Ausleger,
alles ausserhalb des Leistungsnetzes) lassen den Klick zum Element dahinter
durch.  Eine Pause des Mauszeigers über einem Element zeigt seine
Bezeichnung.  Die Tasten wirken, sobald die 3D-Ansicht den Fokus hat, etwa
nach einem Klick hinein.

* **ViewCube.**  Oben rechts dreht sich ein Würfel mit der Kamera.  Seine
  Flächen heissen Oben, Unten, Vorne, Hinten, Rechts und Links; Vorne ist der
  Blick von −y her, wie die Südansicht in Revit.  Ein Klick auf eine Fläche,
  eine Kante oder eine Ecke dreht die Ansicht dorthin, insgesamt 26 Richtungen;
  das Feld unter dem Mauszeiger leuchtet in der Akzentfarbe.  Der erste Klick
  auf Oben gibt die Draufsicht mit dem bisherigen Drehwinkel, der zweite dreht
  sie um die Hochachse, bis die Anlage waagrecht liegt, ihre Hauptrichtung von
  links nach rechts; Unten tut dasselbe für die Untersicht.  Ziehen auf dem
  Würfel dreht wie die linke Maustaste.
* **Projektion.**  Unter dem Würfel steht, welche gilt, `Persp` oder `Ortho`;
  ein Klick darauf oder die Taste `P` wechselt.  Die Ebene, auf die die Kamera
  zielt, behält dabei ihre Grösse.  Der Würfel folgt: In der Perspektive
  erscheinen seine näheren Kanten länger.
* **Achsenkreuz.**  Unten links zeigen drei Pfeile, wohin x (rot), y (grün)
  und z (blau) gerade weisen; jeder Name steht knapp hinter der Spitze seines
  Pfeils und geht mit ihm.  Zeigt eine Achse zum Auge, bleibt ihr Name auf der
  Seite, von der die Ansicht kam, und zwei Namen, die sich zu nah kommen,
  rücken auseinander.  Dreht die Ansicht durch die Richtung einer Achse
  hindurch, gleitet ihr Name auf die andere Seite, statt zu springen.

Würfel, Umschalter und Achsenkreuz wählen nie ein Element, und
`Ansicht als Bild` speichert die 3D-Ansicht als PNG ohne sie.  In der
Anwendung schreibt Schritt 3 zudem ein Vorschaubild für die Startseite nach
`out/simulation/vorschau.png`, sobald seine Seite verschwindet: das ganze
Modell aus derselben Richtung, in derselben Projektion und denselben Farben,
ohne Raster und Navigation, auf durchsichtigem Grund.

## Die IDS-Prüfung

`ifcSimulation.ids` liest eine buildingSMART *Information Delivery
Specification* 1.0 und prüft die Entities des IFC dagegen.  Geprüft werden
die Facets `entity`, `attribute` und `property` mit `simpleValue`,
`xs:enumeration`, `xs:pattern`, Längen- und Wertgrenzen, die cardinality
`required`, `prohibited`, `optional` und `minOccurs` / `maxOccurs` der
Applicability.  `classification`, `material` und `partOf` sind nicht
umgesetzt; eine Regel, die eine davon braucht, gilt als *ungeprüft* und nie
als erfüllt.  Der Bericht nennt pro Regel die verletzenden Objekte mit Grund,
lässt sich als Markdown schreiben, und das Ergebnis geht verlustfrei durch
JSON, damit ein Fenster es später wieder zeigen kann.

Die IDS nennt Entities in Grossbuchstaben (`IFCACTUATOR`).  Das Fenster
zeigt sie, wie IFC sie schreibt (`IfcActuator`): auf der Prüfkarte, in den
Regeln, im Bericht und im Inspektor.  Die IDS-Datei, die Prüfung und der
Bericht als Markdown bleiben bei den Grossbuchstaben.

## Aufbau

```
conventions.py   Property Sets, Leistungsnetz, Farben, die IDS der Variante
model.py         Index: das Modell einmal indexiert; Loaded: Modell, Geometrie,
                 Entities, Struktur; Node: eine Zeile des Baums
ifc.py           das IFC lesen (ifcopenshell), Geometrie in Metern und Z nach oben, Struktur
modeljson.py     model.json lesen, defaultState aus der Begleitdatei übernehmen
graph.py         Adjazenz pro Netz, Breitensuche
simulate.py      LIVE / DEAD / AUSSERHALB, Einspeiser eines Sektors, Inseln, die
                 Kombinationen der Logiktabelle
lenses.py        Farbe pro Element
ids.py           eine IDS-Prüfung lesen, beschreiben, ausführen und speichern;
                 eine neue IDS als Ausgangspunkt
locate.py        wo vorgegeben nach Modellen gesucht wird
cli.py           Kommandozeile
gui/
  viewer.py      Viewer3D: QOpenGLWidget mit Auswahl über Farb-IDs, Bezeichnung unter
                 dem Mauszeiger, Bild der Ansicht und Vorschaubild
  camera.py      die Kamera als Rechnung: Kreisbahn, Projektion, Einpassen, Hauptrichtung
  viewcube.py    der ViewCube als Rechnung: 26 Richtungen und was ein Klick trifft
  navigation.py  Würfel, Umschalter der Projektion und Achsenkreuz über der Szene
  tree.py        StructureTree
  inspector.py   Inspector
  controls.py    LensBar, PaletteChooser, SwitchList, SectorList, CheckCard
  dialogs.py     die Regeln und der Bericht einer IDS, ein Bild speichern
  logictable.py  LogicTable: jede Kombination von Schalterstellungen, angedockt
                 unter der 3D-Ansicht oder in einem LogicTableWindow
  idseditor.py   IdsEditor: eine IDS als Text, mit ihren Regeln
  panel.py       SimulationPanel, das die App einbettet
  window.py      das eigenständige Fenster
tests/           test_simulate.py: die Simulation gegen testanlage.json, das von Hand
                 geschriebene Abbild des Testmodells (mit dem Trenner ST_AD ohne Messer);
                 test_viewcube.py: Kamera, ViewCube und Navigation der 3D-Ansicht
```

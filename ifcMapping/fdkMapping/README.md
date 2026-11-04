# fdkMapping — der Schaltposten nach dem Fachdatenkatalog

Reichert ein IFC aus der Kette **Inventor → Revit** mit Anlagensemantik nach
dem SBB-Fachdatenkatalog FDK R17.0.0, Fachbereich 03 Fahrstrom, an.  Aus
`IfcBuildingElementProxy` werden die passenden IFC4.3-Entities, aus den
Bezeichnungen Ports, Verbindungen, Sektoren und Perimeter.  Schritt 2 von
ifcMapping, läuft auch für sich.

```
python -m fdkMapping model.ifc --plant config/plant.yaml --dry-run   # zuerst prüfen
python -m fdkMapping model.ifc --plant config/plant.yaml             # dann schreiben
python fdkMapping/fdkMappingGui.py [model.ifc]                       # eigenes Fenster
```

`mapping.csv` kommt aus der Variante (`--variant`, sonst die erste unter
`variants/`), `--mapping` nimmt eine andere.  Die Ausgabe geht nach
`--out-dir`, sonst nach `fdkMapping/out/`.

**Beim ersten Lauf immer `--dry-run`.**  Er rechnet alles durch, prüft die
Konfiguration gegen das Modell und schreibt nichts.  Im Fenster ist das die
Stellung `Probelauf` des Umschalters «Probelauf | Schreiben», die Vorgabe.

**Der Export aus Revit muss IFC4X3_ADD2 sein.**  Die bahnspezifischen Klassen
und Aufzählungen des FDK gibt es erst ab IFC4.3.  In einem IFC4-Export fehlen
`IfcDistributionBoard` für den Schalterschrank und die Aufzählungswerte
`CONTACTWIRESEGMENT` und `TRACTION_SWITCHING_ASSEMBLY`; das Skript meldet das
und weicht auf `USERDEFINED` mit `ObjectType` aus.

Erzeugt wird:

| Datei | Inhalt |
|---|---|
| `<name>_fdk.ifc` | das angereicherte Modell |
| `model.json` | der Portgraph im Vertrag `ifcSimulation-model/1`, siehe unten |
| `bericht.md` | was getan wurde, was fehlt, welche Prüfregeln verletzt sind |

## Die beiden Konfigurationsdateien

`mapping.csv` (in der Variante) gilt für jede Anlage mit denselben
Bauteiltypen: Revit-Typname, FDK-Objekttyp, IFC-Klasse, Typklasse,
PredefinedType, Rolle, schaltbar.  `plant.yaml` (im Projekt) beschreibt diese
eine Anlage:

```yaml
feeds: [SPL_1.in]       # Wurzel der Erreichbarkeit: der freie Port der Speiseleitung
connections:            # Leistungsnetz, der erste Port speist
  - [SPL_1.out, S_1.in]
  - [S_1.out, SS_1.in]
  - [SS_1.out2, S_2.in]
  - [S_2.out, FD_A.feed]
ports: [S_8.out]        # optional: Anschlüsse ohne Gegenstück (ein Abgang)
control:                # Steuernetz, Schalterschrank zum Motorantrieb
  - [SA_1.ctrl2, MA_2.ctrl]
default_states: {}      # Grundstellung, alles Ungenannte geschlossen; ein Trenner hat keine
sectors:
  SS_1: {long_name: "Sektor SS_1", busbar: true, members: [SS_1, S_2],
         colour: "#d64541", source: S_1.out}
  A: {long_name: "Sektor A", colour: "#b0479f", source: S_2.out}
  C: {long_name: "Sektor C", colour: "#1f96a8",
      source: [S_3.out, S_7.out]}  # von zwei Gerüsten gespeist
drives: {S_1: , S_2: }  # ein Antriebssystem pro Schalter
assembly:
  name: "Schaltposten SP 1"
  exclude_types: [Fahrdraht, Fahrleitungssektor, Streckentrenner, Speiseleitung]
```

**Herleitbar** aus dem Modell und darum nicht konfiguriert: welche Teile es
gibt und wo sie liegen, der FDK-Objekttyp über den Revit-Typnamen, die
Sektormitglieder und Perimeter über das Namenssuffix (`A` ergibt `FD_A`,
`FS_A`), die Antriebe über die Nummer (`S_3` ergibt `MA_3`, `G_3`).  Die Datei
enthält nur, was das CAD nicht weiss: die Topologie, die Einspeisung, die
Grundstellung, die Sektorfarben.  dxfSchema schreibt die Topologie aus der
Zeichnung; `control`, `drives` und `assembly` übernimmt es aus der bisherigen
Datei oder leitet sie aus dem Modell her, von Hand lassen sie sich anpassen.

## Was das Skript tut

1. **Bauteile umklassieren.**  Jeder Proxy wird zu seiner Klasse aus
   `mapping.csv`.  GlobalId, Name, Platzierung und Geometrie bleiben, jede
   Referenz im Modell wird umgebogen.  Pro Bauteil `Pset SBB-CFF-FFS` mit
   `ObjectTypeID` und `ObjectTypeName` und `SBB-CFF-FFS_LO` mit der
   `Bezeichnung`.  Eine Zeile ohne `fdk_id` ist ein Objekt ausserhalb des
   Katalogs: Es bekommt `USERDEFINED` mit dem `fdk_name` als `ObjectType` und
   nur die Bezeichnung (der Perimeter, siehe unten).  Ein Streckentrenner
   (OBJ_FS_27) bekommt `OBJ_FS_27_LO."Trennmesser eingebaut" = FALSE`.  Das
   nicht mehr zutreffende `Pset_BuildingElementProxyCommon` wird entfernt.
   Die FDK-Psets hängen nur am Vorkommen, nicht am Typ: Ein Viewer führt
   Typ- und Vorkommens-Psets in einer Liste zusammen und zeigte
   `SBB-CFF-FFS` doppelt.
2. **Typ-Entities umklassieren.**  `IfcBuildingElementProxyType` wird zu
   `IfcColumnType`, `IfcFootingType` und so weiter, wie der FDK es in der
   Spalte `IFC4x3-Mapping_Type` nennt.
3. **Perimeter herauslösen.**  `IfcSpatialZone` darf nicht in
   `IfcRelContainedInSpatialStructure` erscheinen; sie ist eine nicht
   hierarchische Überlagerung.
4. **Ports und Verbindungen.**  Genau die Ports, die in `plant.yaml`
   vorkommen, über `IfcRelNests` verschachtelt, über `IfcRelConnectsPorts`
   verbunden.  Zwei getrennte Netze: `connections` ist das Leistungsnetz
   (`SystemType ELECTRICAL`), `control` die Steuerverkabelung (`SystemType
   CONTROL`).  Jeder verbundene Port ist `SOURCEANDSINK`, bei 15 kV 16,7 Hz
   fliesst Leistung in beide Richtungen; nur die freien Enden tragen eine
   Richtung, `SOURCE` an der Einspeisung, `SINK` an einem Abgang.
5. **Sektoren.**  Ein `IfcSystem` (OBJ_FS_86) pro Sektor.  Die Speisung kommt
   über `IfcRelAssignsToProduct` auf den abgehenden Port des Schalters, eine
   pro Einspeisung: Ein von zwei Gerüsten gespeister Sektor hat zwei.  Der
   Sammelschienensektor (`busbar: true`) enthält die Sammelschiene und ihre
   Schalter und trägt `Sammelschienenfunktion = Ja` in `OBJ_FS_86_SPEZ`.  Der
   modellierte Perimeterkörper ist eine `IfcSpatialZone USERDEFINED` mit
   `ObjectType Sektorperimeter`; der Sektor versorgt ihn über
   `IfcRelReferencedInSpatialStructure` mit dem Sektor als Related Element
   (`IfcRelServicesBuildings` ist in IFC4.3 veraltet).
6. **Antriebssysteme.**  Ein `IfcSystem` (OBJ_FS_175) pro Schalter über
   Motorantrieb und Gestänge.  Der Antrieb wirkt über
   `IfcRelFlowControlElements` auf den Schalter, die Beziehung des Schemas von
   einem Steuerelement zum Flusselement, das es steuert.  Bewusst ohne Port:
   Er würde Steuer- und Leistungsseite im selben Teil verbinden.
7. **Wurzelsystem.**  Ein `IfcDistributionSystem ELECTRICAL`
   («Bahnstrom 15 kV 16,7 Hz») aggregiert die Sektoren und enthält als
   direkte Mitglieder, was oberhalb von ihnen liegt, die Speiseleitung und
   das Speisefeld.  Kein Katalogobjekt: Der FDK hat kein Fahrstromobjekt für
   die ganze Anlage, und `IfcRelDeclares` braucht eine Wurzel.
8. **Baugruppe.**  `IfcElementAssembly` mit `TRACTION_SWITCHING_ASSEMBLY`
   (OBJ_FS_90) über allem, was zum Posten gehört; die Teile werden über die
   Baugruppe verortet.  Fahrleitung und Speiseleitung bleiben aussen vor.
9. **Prüfen.**  B1: Jeder Sektor hat mindestens eine Speisezuweisung.  B2:
   Jedes Schaltgerät hat mindestens zwei Leistungsports.  B3: Jeder
   spannungsführende Leiter ist mit allen Schaltern geschlossen von der
   Einspeisung aus erreichbar.  Die Suche läuft nur im Leistungsnetz; Ports
   verschiedener SystemTypes werden nie verbunden, auch nicht innerhalb eines
   Teils, und ein Streckentrenner ist keine Kante.
10. **Schreiben.**  IFC, `model.json`, Bericht.

## Die Schlüsselbeziehung

Die Aussage «Schalter `S_2` speist Sektor A» lautet

```
IfcRelAssignsToProduct(RelatedObjects=[Sektor A], RelatingProduct=Port S_2.out)
```

Gerichtet, eindeutig und unabhängig von der Geometrie.  Ein Sektor steht genau
dann unter Spannung, wenn einer dieser Ports erreichbar ist.  Ohne dieses Feld
gibt es keine Simulation, nur eine Farbtabelle.  `IfcRelAssignsToGroup`
dagegen sagt *gehört zu* und macht die Fahrdrähte zu Mitgliedern ihres
Sektors und die Schalter zu Mitgliedern des Sammelschienensektors.

## Wo das Modell vom Katalog abweicht

Für eine Lieferung ist der Katalog verbindlich; jede Abweichung ist hier mit
ihrem Grund festgehalten.

| Katalog | Modell | Warum |
|---|---|---|
| **Streckentrenner:** `IfcSwitchingDevice SWITCHDISCONNECTOR` mit `Trennmesser eingebaut` | wie der Katalog sagt, die Property immer FALSE | diese Variante kennt nur Trenner ohne Messer; ein solches Teil hat keine Stellung und leitet nie, so behandelt es die Erreichbarkeitssuche |
| **Perimeter eines Sektors:** die Fahrleitungszone OBJ_FS_116 gruppiert einen oder mehrere Sektoren, ein Unterhaltsperimeter | `IfcSpatialZone USERDEFINED`, `ObjectType Sektorperimeter`, keine `ObjectTypeID` | die umgekehrte Kardinalität: ein Körper pro Sektor, unterhalb des Sektors; eine `OBJ_FS_116` liesse eine Katalogprüfung eine Unterhaltszone lesen |
| **Wurzel der Systeme:** kein Objekt für die ganze Fahrstromanlage | `IfcDistributionSystem ELECTRICAL` | die Sektoren brauchen einen Behälter und `IfcRelDeclares` eine Wurzel |
| **Speisung eines Sektors:** keine Beziehung zwischen Sektor und Schalter | `IfcRelAssignsToProduct` Sektor → Port, «an diesem Port geschaltet», eine pro Einspeisung | das Schema dokumentiert es für `IfcDistributionCircuit`; der Katalog macht den Sektor zum `IfcSystem`, die Bedeutung ist also eine Konvention |
| **Antrieb am Schalter:** das Schalterantriebssystem ohne Bezug zu seinem Schalter | `IfcRelFlowControlElements` Antrieb → Schalter | die eigene Beziehung des Schemas dafür |
| **Sektor am Perimeter:** keine Beziehung | `IfcRelReferencedInSpatialStructure` Sektor → Zone | `IfcRelServicesBuildings` ist veraltet |
| **Ports:** keine Regel | `SOURCEANDSINK` an jedem verbundenen Port | Leistung fliesst in beide Richtungen; die Speiserichtung ist die Zuweisung oben |

## Begriffe

| Kürzel | Bedeutung | FDK | IFC4.3 |
|---|---|---|---|
| `S_n` | Leistungsschalter in einem Feld | OBJ_FS_158 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR` |
| `MA_n` | Motorantrieb des Schalters | OBJ_FS_56 | `IfcActuator` / `ELECTRICACTUATOR` |
| `G_n` | Gestänge vom Antrieb zum Schalter | OBJ_FS_176 | `IfcMechanicalFastener` |
| `M_n` | Mast | OBJ_FS_144 | `IfcColumn` |
| `F_n` | Fundament | OBJ_FS_2 | `IfcFooting` / `PAD_FOOTING` |
| `QS_n` | Querstreben, die Schalter und Antriebe tragen | OBJ_FS_47 Apparatekonsole | `IfcDiscreteAccessory` / `BRACKET` |
| `SS_n` | Sammelschiene | OBJ_FS_89 | `IfcCableSegment` / `BUSBARSEGMENT` |
| `SPL_n` | Speiseleitung vom Unterwerk | OBJ_FS_68 Hochspannungskabel | `IfcCableSegment` / `CONDUCTORSEGMENT` |
| `SA_n` | Schalterschrank | OBJ_FS_60 | `IfcDistributionBoard` / `SWITCHBOARD` |
| `ST_x-y` | Streckentrenner zwischen zwei Sektoren, ohne Messer | OBJ_FS_27 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR`, `Trennmesser eingebaut = FALSE` |
| `FD_x` | Fahrdraht eines Sektors | OBJ_FS_23 | `IfcCableSegment` / `CONTACTWIRESEGMENT` |
| `FS_x` | Perimeterkörper eines Sektors | keiner (nicht OBJ_FS_116) | `IfcSpatialZone` / `USERDEFINED`, `ObjectType Sektorperimeter` |
| `Sektor x` | Sektor, die logische Schaltgruppe | OBJ_FS_86 | `IfcSystem` |
| `Sektor SS_n` | der Sammelschienensektor, `Sammelschienenfunktion = Ja` | OBJ_FS_86 | `IfcSystem` |
| | Schalterantriebssystem | OBJ_FS_175 | `IfcSystem` |
| | das Wurzelsystem über den Sektoren | keiner | `IfcDistributionSystem` / `ELECTRICAL` |
| | der Schaltposten als Ganzes | OBJ_FS_90 | `IfcElementAssembly` / `TRACTION_SWITCHING_ASSEMBLY` |

`M_n` ist der Mast, nicht der Motor; der ist `MA_n`.  `SS_n` ist die
Sammelschiene, nicht die Speisung.  Objekttypen, IFC-Zuordnungen und
Property-Set-Namen stammen aus dem Katalog
`fdk-specification-17.0.0-de-DE.xlsx`, den die Variante als Referenz nennt; er
ist nicht Teil des Repositorys.

## model.json

Der Portgraph im Vertrag `ifcSimulation-model/1`, wie ifcSimulation ihn liest:

| Feld | Inhalt |
|---|---|
| `schema` | `"ifcSimulation-model/1"`; eine andere Kennung lehnt ifcSimulation ab |
| `model` | `name`, `units`, `geometry` (`"ifc"`: die Körper kommen aus dem IFC), `sourceFile` |
| `elements[]` | `gid`, `name`, `type`, `fdk`, `class`, `predefined`, `switchable`, `insulating`, `pos` |
| `ports[]` | `id` (`S_1.in`), `gid`, `el` (gid des Elements), `flow`, `systemType` |
| `connections[]` | `a`, `b` (Port-IDs), `systemType` |
| `feeds[]` | Port-IDs, Wurzeln der Erreichbarkeit |
| `defaultState` | gid des Elements → `"open"`, alles Ungenannte gilt als geschlossen |
| `groups[]` | Sektoren (`kind: "sector"` mit `originPorts`, `busbar`, `members`, `serves`, `colour`), Antriebssysteme (`kind: "drive"` mit `drives`) und die Wurzel (`kind: "network"` mit `members`, `sectors`) |

## Das Fenster

IFC, `plant.yaml` und `mapping.csv` wählen und den Lauf starten; der Bericht
erscheint farbig, während der Lauf läuft.  Der Umschalter «Probelauf |
Schreiben» links über dem Bericht entscheidet, ob ein Lauf schreibt, und
steht zuerst auf `Probelauf`.  Dann liegt über dem Bericht ein gelber Balken,
«Probelauf: Es wird nichts geschrieben.», und der Knopf rechts heisst
`Probelauf starten`.  Auf `Schreiben` verschwindet der Balken, der Knopf
heisst `Ausführen und schreiben`, und der Lauf legt die drei Dateien ab.
Während eines Laufs ist der Umschalter gesperrt.

Im Reiter `plant.yaml` lässt sich die Konfiguration bearbeiten und mit
Syntaxprüfung speichern.

Der Reiter `Modell (IFC-Eingang)` zeigt das IFC, wie es ankommt, vor jedem
Mapping: jeden Revit-Typ mit der Mapping-Zeile, auf die er führt, jedes
Vorkommen mit Bezeichnung und GUID, was an einem Namen nicht stimmt (ein
gezähltes Vorkommen, eines, das niemand umbenannt hat, eines, das doppelt
vorkommt), welche Abschnitte von `plant.yaml` es nennen, und die Namen, die
`plant.yaml` verwendet, die aber kein Teil trägt.  Ein Filter, das Häkchen
«nur Auffälligkeiten» und eine Detailzeile zur gewählten Zeile machen einen
Befund des Berichts zu einem Teil rückverfolgbar; jede Spalte lässt sich
breiter oder schmaler ziehen.

Der Reiter `model.json (Ergebnis)` zeigt die Datei, die der
letzte Lauf geschrieben hat, roh (`Roh`) und unter `Graph` ihre Verdrahtung
als Adjazenzliste und Adjazenzmatrix (`common.graphview`, dieselbe Ansicht wie
in Schritt 1): der Bauteile oder der Ports, pro Netz (Leistung oder
Steuerung), ungerichtet oder in der Speiserichtung, die `plant.yaml` angibt
(der erste Port speist den zweiten).  Die Liste nennt pro Knoten, mit wie
vielen und mit welchen Knoten er verbunden ist oder, mit Richtung, was er
speist und wovon er gespeist wird; die Matrix trägt die Namen auf beiden
Achsen und erklärt darunter, wie sie zu lesen ist.  Es zählen nur
`connections[]`; der Weg durch ein Bauteil ist keine Verbindung.

## Aufbau

```
conventions.py   FDK-ids, Property Sets, Netze, Präfixe, aus der Variante
config.py        mapping.csv und plant.yaml lesen
ifc.py           Hilfsfunktionen auf ifcopenshell: umklassieren, Property Sets, Namen
reclassify.py    Schritte 1 bis 3
ports.py         Schritt 4
systems.py       Schritte 5 bis 7
assembly.py      Schritt 8
checks.py        Schritt 9
modeljson.py     model.json
pipeline.py      run_mapping(): alle Schritte, schreibt im 10. die Dateien
cli.py           Kommandozeile
inventory.py     das Eingangs-IFC als Typen und Vorkommen mit Status, für das Fenster
adjacency.py     die Verdrahtung einer model.json als Adjazenzliste und -matrix
gui/             worker.py (Lauf in einem Thread), yamledit.py (Editor für plant.yaml),
                 modeltree.py (der Reiter Modell), modeljsonview.py (der Reiter model.json),
                 panel.py (Umschalter, Bericht, Editor, Modellbaum, model.json),
                 window.py (eigenes Fenster)
```

## Bekannte offene Punkte in der Testanlage

* Inventor zählt ein weiteres Vorkommen eines Teils als `FD_A:2` und ein
  kopiertes Teil als Typ `Fahrdraht-2`.  Das Mapping liest beide als das, was
  sie sind (ein Stück von `FD_A`, der Typ `Fahrdraht`), und vermerkt es;
  sauberer sind `FD_A_2` und ein Typ pro Objekttyp.
* Die Einspeisung ist der freie Port der Speiseleitung `SPL_1`, sobald das
  Modell eine trägt; bis dahin ist der Anschluss `S_1.in` des Speisefelds die
  Wurzel der Erreichbarkeit und bleibt als `SOURCE` markiert.
* Der Schaltzustand steht nur in `model.json`.  Der FDK hat keine
  Zustands-Property für den Leistungsschalter; dafür wird nichts erfunden.

Die räumliche Struktur `IfcProject → IfcSite → IfcBuilding →
IfcBuildingStorey` bleibt, wie Revit sie geschrieben hat.  Der Wechsel auf
`IfcRailway`, das Fahrleitungssystem und eine Kilometrierung über
`IfcAlignment` oder das Property Set `SBB-CFF-FFS_Lineare-Gleistrassierung`
sind bewusst nicht modelliert.

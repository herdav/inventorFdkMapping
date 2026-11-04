# dxfSchema — das Anlagenschema aus dem DXF lesen

Liest ein Einlinienschema einer Anlage als DXF und leitet seine Topologie her:
welcher Schalter welchen Sektor speist, wo ein Streckentrenner trennt.
Daraus schreibt es die `plant.yaml`, die fdkMapping liest.  Schritt 1 von
ifcMapping, läuft auch für sich.

```
python -m dxfSchema input/plan.dxf                       # schreibt nach dxfSchema/out/
python -m dxfSchema input/plan.dxf --edits config/edits.json --model model.ifc
python -m dxfSchema input/plan.dxf --export projects/X/config   # plant.yaml auch dorthin
python dxfSchema/dxfSchemaGui.py [input/plan.dxf]        # eigenes Fenster
```

Ohne Argument nimmt die Kommandozeile die neueste Zeichnung unter
`projects/`.  Ohne `--model` prüft sie die Bezeichnungen gegen das neueste
IFC unter `projects/`, gleich aus welchem Projekt; `--model` nennt das
richtige, `--no-model` lässt die Prüfung weg.  `--variant` wählt einen anderen
Variantenordner als den ersten unter `variants/`.

Erzeugt wird:

| Datei | Inhalt |
|---|---|
| `plant.yaml` | die Anlagenkonfiguration in der Form, die fdkMapping liest, jede Zeile mit ihrer Herkunft als Kommentar |
| `schema.json` | das ganze Herausgelöste mit Herkunft pro Wert, maschinenlesbar |
| `schema.svg` | das Schema, neu gezeichnet aus dem Herausgelösten, zum Vergleich mit dem Original |
| `bericht.md` | was erkannt, was angenommen wurde und was noch offen ist |

## Wie es funktioniert

Die Zeichnung trägt ihre Bedeutung in den Layernamen: Die Leiter eines Sektors
liegen auf einem Layer `Sektor -*`, Schaltgeräte sind Blockreferenzen auf
`Schalter`, Trenner auf `Streckentrenner`, alles im Posten auf
`Schaltposten`.  Was die Layer nicht sagen, sagt die Geometrie.

1. Jede `LINE` und `LWPOLYLINE` wird ein Segment, jeder `INSERT` ein Symbol.
2. Union-Find über die Segmentendpunkte ergibt die elektrischen Komponenten.
   Ein Abgang klemmt in der Mitte der Sammelschiene an, nicht an ihrem Ende,
   darum wird auch jeder Punkt verbunden, der *auf* einem Segment liegt.
3. Ein Schaltgerät und die Lücke eines Trenners unterbrechen das Netz von
   selbst, so trennen sich die Komponenten genau dort, wo sie sollen.
4. Die Komponente oberhalb eines Schalters nennt über ihren Layer den Sektor.
   Liegt sie auf keinem Sektorlayer und verlässt sie das Blatt, ist der
   Schalter ein Speisefeld: vermutlich die Einspeisung, aber die Zeichnung
   kann eine hereinkommende Leitung nicht von einer hinausgehenden
   unterscheiden, darum bietet das Fenster beides an (`Speisung, Zugang` /
   `Speisung, Abgang`).  Ein Pfeilsymbol am Leiter macht aus der Vermutung
   eine Tatsache.
5. Ein Trenner sitzt zwischen den beiden Komponenten beidseits seiner Lücke,
   gesucht entlang der Achse, in die sein Block gedreht ist, so funktioniert
   eine schräge Querverbindung wie eine waagrechte.  Jede Seite wird über den
   Layer des Leiterendes benannt, ob dieser Stich mit dem Hauptzug des
   Sektors verbunden ist oder nicht (ein loser Stich wird gemeldet).  Er hat
   keine Stellung: Er ist beidseitig verdrahtet und leitet nie, wie der
   Streckentrenner des Katalogs ohne `Trennmesser eingebaut`.
6. Eine Sammelschiene ist, was die unteren Anschlüsse von Schaltern teilen.
   Eine Zeichnung mit zwei Gerüsten ergibt zwei Sammelschienen, `SS_1` und
   `SS_2` von links, und jeder Schalter hängt an seiner eigenen.  Jede
   Sammelschiene ist ein eigener Sektor, `Sektor SS_1`: Die Sammelschiene und
   die Schalter daran sind seine Mitglieder, der abgehende Port des
   Speisefelds ist seine Einspeisung; ein Gerüst ohne Speisefeld wird an den
   eingehenden Ports der Felder geschaltet, deren Sektoren von anderswo
   gespeist werden.  Ein von beiden Gerüsten gespeister Sektor nennt beide
   Felder als Einspeisungen.
7. Ein Text `SPL_1` auf dem Posten-Layer am Leiter oberhalb des Speisefelds
   benennt die Speiseleitung.  Sie wird dann ein eigenes Bauteil: Die
   Einspeisung ist `SPL_1.in`, und `SPL_1.out` liefert auf `S_1.in`.  Ohne
   den Text ist der eigene Anschluss des Felds die Einspeisung.

Die Simulation ist dieselbe Erreichbarkeitssuche wie in ifcSimulation: Ports
als Knoten, ein geschlossenes Schaltgerät als interne Kante, Breitensuche ab
den Einspeiseports.  Die Portnamen sind die der exportierten `plant.yaml`, so
wird genau das Netz geprüft, das fdkMapping ins IFC schreibt.

## Herkunft jedes Werts

Jeder hergeleitete Wert ist ein `Field` mit seiner Herkunft: `org` steht so in
der Zeichnung, `vermutet` musste angenommen werden, `edit` wurde von Hand
gesetzt, `offen` fehlt.  Manuelle Setzungen liegen als JSON neben der
Zeichnung (`<name>.edits.json`) oder dort, wohin `--edits` zeigt, und werden
bei jedem Lesen wieder angewendet.  Eine Setzung, die einer Tatsache der
Zeichnung entspricht, ist keine Setzung; eine Setzung, die eine Annahme
bestätigt, schon.  Eine Setzung, die auf etwas verweist, das die Zeichnung
nicht mehr hat, wird gemeldet und verworfen.

## Modellabgleich

Jeder Name in `plant.yaml` muss ein Element im IFC treffen, sonst findet
fdkMapping es nicht.  Mit `--model` (oder dem Feld IFC im Fenster) werden die
Bezeichnungen direkt aus der IFC-Datei gelesen, ohne ifcopenshell.  Namen, die
das Modell nicht kennt, erscheinen als Befunde mit einem Vorschlag:
*«ST_A-B gibt es im Modell nicht, das Modell kennt ST_A-D»*.  Dann entweder
das Bauteil in Inventor nach der Konvention benennen oder hier den
Modellnamen setzen.

## Konventionen

Die Namen folgen der Variante (`variants/<name>/variant.yaml`, Abschnitte
`drawing` und `naming`).  Für den Schaltposten:

| Was | Regel | Quelle |
|---|---|---|
| Schalter | `S_<Beschriftung>` | Text neben dem Block auf Layer `Schalter` |
| Sammelschiene | `SS_1`, ein zweites Gerüst `SS_2`; Ports `in` und `out<n>` pro Feld `S_<n>` | Variante, von links gezählt |
| Fahrdraht | `FD_<Schlüssel>`, Ports `feed` und `end` | Sektorschlüssel |
| Streckentrenner | `ST_<a>-<b>` aus den beiden Sektorschlüsseln (`naming.separator_name` in der Variante), Ports `p1`, `p2`; die Zeichnung bestimmt die Reihenfolge, ausser das Modell kennt nur die andere; keine Stellung, leitet nie | hergeleitet, überschreibbar |
| Sektor | Schlüssel `<Schlüssel>`, `long_name` `Sektor <Schlüssel>`, Farbe aus dem ACI des Layers, `source` ein Feld oder beide | Schlüssel von Hand, Farbe org |
| Sammelschienensektor | Schlüssel `SS_n`, `busbar: true`, Mitglieder die Sammelschiene und ihre Schalter, Farbe `drawing.busbar_colour` | hergeleitet |
| Speisefeld, Zugang | `feeds: [S_1.in]`, `[S_1.out, SS_1.in]` | angenommen, wenn der Leiter das Blatt verlässt |
| Speiseleitung | Text `SPL_1` an diesem Leiter: `feeds: [SPL_1.in]`, `[SPL_1.out, S_1.in]` | org, oder im Reiter `Schalter` gesetzt |
| Speisefeld, Abgang | `[SS_2.out8, S_8.in]`, `ports: [S_8.out]` | von Hand gesetzt; der ferne Anschluss hat in der Zeichnung kein Gegenstück |
| Grundstellung | `default_states: {}`; jeder Schalter startet geschlossen, ein Trenner hat keine | |
| `control`, `drives`, `assembly` | aus der bisherigen `plant.yaml` oder aus dem Modell hergeleitet | Vorlage oder Modell |

Die Sektorschlüssel kommen aus dem Layernamen (`Sektor -Grün` wird `Gruen`),
und vom Modell wird dasselbe Wort erwartet: `FD_Gruen`, `FS_Gruen`,
`Sektor Gruen`, der Trenner `ST_Cyan-Gruen` aus den beiden Schlüsseln.  Ein
Modell, das andere Schlüssel verwendet (Buchstaben, Zahlen), bekommt sie im
Reiter `Sektoren`; die Setzung wird mit dem Projekt gespeichert.  Der
Modellabgleich zeigt, welche Namen das Modell nicht hat; ein Name, den das
Modell nur in gezählten Stücken hat (`FD_Gruen:1`, `FD_Gruen:2`), gilt als
vorhanden, die Stücke sind ein Fahrdraht.

## Das Fenster

Links das Schema, rechts die Verknüpfungen, unten der Bericht.

* Ein Klick auf einen Schalter öffnet oder schliesst ihn; die Sektoren nehmen
  die Farbe ihrer Erreichbarkeit von der Einspeisung an.  Ein Trenner lässt
  sich nicht anklicken, er leitet nie.  `Grundstellung`, `Alle zu`,
  `Alle auf` schalten durch.
* Was das Skript nicht klären kann, ist orange markiert: im Schema mit einem
  `?`, in den Tabellen als Status, im Reiter mit einem Zähler.  Namen, die
  das Modell nicht kennt, sind rot mit `≠`.
* Manuelle Setzungen sind blau, im Schema gestrichelt, `✎ manuell` beim
  Sektor.  `Original (org)` zeigt nur, was die Zeichnung sagt.  Rückgängig
  und Wiederholen (Ctrl+Z, Ctrl+Y) gehen Setzung für Setzung zurück.
* `plant.yaml exportieren` fragt, woher `control`, `drives` und `assembly`
  kommen: aus der bestehenden Datei, aus einer anderen YAML im Ordner oder
  hergeleitet.  Eine bestehende Datei wird als `plant.yaml.bak` gesichert.
* Der Reiter `Graph` neben den Verknüpfungen zeigt den Portgraphen, den dieser
  Schritt herleitet (`wiring.edges_of`), als Adjazenzliste und
  Adjazenzmatrix, der Bauteile oder der Ports, mit oder ohne Speiserichtung.
  Er folgt den Verknüpfungen und der Wahl zwischen `Bearbeitet (edit)` und
  `Original (org)`; Schalterstellungen ändern ihn nicht.

## Aufbau

```
conventions.py   was die Zeichnung ist und wie Dinge heissen, aus der Variante
dxf/             die Zeichnung lesen, noch ohne Deutung
  reader.py        DXF lesen: Gruppencodes, ENTITIES, Layertabelle
  geometry.py      Punkte mit Toleranz, Union-Find
  extract.py       Geometrie: Segmente, Symbole, Komponenten
derive.py        Komponenten: Schalter, Trenner, Sektoren, Anlage (Schema)
fields.py        Field: ein Wert und seine Herkunft
model.py         Schema mit den geltenden Werten
edits.py         manuelle Setzungen lesen, anwenden und speichern
modelcheck.py    Bezeichnungen des IFC, Abgleich
status.py        was pro Objekt noch offen ist
wiring.py        der Portgraph; edges_of() für den Reiter Graph
simulate.py      Erreichbarkeit
checks.py        die Befunde des Berichts
export/          was ein Lauf schreibt
  plantyaml.py     plant.yaml mit Herkunftskommentaren
  outputs.py       schema.json, schema.svg, bericht.md
pipeline.py      load_schema() und run()
cli.py           Kommandozeile
gui/             canvas.py (Schema), links.py (Tabellen und Reiter Graph), panel.py
                 (beides mit Bericht und Rückgängig), window.py (eigenes Fenster)
```

Das Lesen (`dxf/`) weiss nichts von Schaltern, der Kern weiss nichts von
Dateien, `export/` schreibt nur.  Ein Modul importiert nach unten, nie nach
oben.

Das Skript rät nichts stillschweigend: Was nicht aus der Zeichnung folgt,
steht als Befund im Bericht, als Herkunft in `plant.yaml` und als offene
Verknüpfung im Fenster.  Andere Layer- oder Blocknamen oder
Sammelschienenkupplungen brauchen eine eigene Variante.

Fixtures: `tests/fixtures/testanlage.dxf` (ein Gerüst, ein
Speiseleitungstext) und `tests/fixtures/zweigeruest.dxf` (zwei Gerüste, ein
schräger Trenner, eine doppelte Schalterbeschriftung); `tests/test_drawing.py`
hält ihre Herleitung stabil.

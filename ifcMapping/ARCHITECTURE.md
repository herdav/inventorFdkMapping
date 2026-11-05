# ifcMapping — Architektur und Schnittstellen

Wie die Anwendung und ihre drei Pakete zusammenpassen, welche Dateien und
Python-Objekte die Nahtstellen zwischen ihnen bilden und was vor einer
Änderung zu prüfen ist, die eine dieser Nahtstellen überschreitet.  Vor der
Arbeit an einem einzelnen Paket lesen; die Tests unter `tests/` setzen durch,
was hier steht.

## 1. Pakete und die Abhängigkeitsregel

```
main.py ── app/ ─────────┬──▶ dxfSchema/      ──┐
                         ├──▶ fdkMapping/     ──┼──▶ common/
                         └──▶ ifcSimulation/  ──┘
```

| Paket | Rolle | Hängt ab von |
|---|---|---|
| `common/` | Bericht, Variantenleser, die zwei Themes (Dunkel, Hell), die deutschen Texte von Qt, das Mausrad über Auswahlfeldern und Reitern, allgemeine Widgets, Hilfen für Bezeichnungen (`names.py`) | PySide6, pyyaml |
| `dxfSchema/` | Schritt 1: Zeichnung (DXF) → Topologie → `plant.yaml` | `common` |
| `fdkMapping/` | Schritt 2: Revit-IFC + `plant.yaml` → angereichertes IFC, `model.json` | `common`, ifcopenshell |
| `ifcSimulation/` | Schritt 3: angereichertes IFC → Portgraph, Simulation, 3D, IDS-Prüfung | `common`, ifcopenshell, numpy |
| `app/` | Projekte, Schritte, Arbeitsstände, die Hilfe (`app/help/`, F1); setzt die drei Panels zusammen | alles oben, markdown-it-py und QtWebEngine aus PySide6 (die Hilfe) |

Die Regel: **Ein Paket importiert sich selbst und `common`, sonst nichts.**
Nie `dxfSchema` aus `fdkMapping`, nie `ifcSimulation` aus `dxfSchema`.
`common` importiert kein Paket.  `app` ist der einzige Ort, an dem sich die drei
treffen.  Jedes Paket läuft für sich:

| Paket | Kommandozeile | Eigenes Fenster |
|---|---|---|
| dxfSchema | `python -m dxfSchema plan.dxf` | `python dxfSchema/dxfSchemaGui.py` |
| fdkMapping | `python -m fdkMapping model.ifc --plant plant.yaml` | `python fdkMapping/fdkMappingGui.py` |
| ifcSimulation | `python -m ifcSimulation model_fdk.ifc` | `python ifcSimulation/ifcSimulationGui.py` |

Die Befehle laufen aus dem Ordner `ifcMapping`.  Die Skripte der Fenster und
die Starter der Kommandozeile, `dxfSchema/dxfSchema.py`,
`fdkMapping/fdkMapping.py` und `ifcSimulation/ifcSimulation.py`, setzen
diesen Ordner selbst auf `sys.path` und laufen so von überall.

## 2. Der Datenfluss: Dateien sind die Schnittstellen

```
plan.dxf ─────┐
edits.json ───┴─▶ dxfSchema ──▶ schema.json, schema.svg, bericht.md
                     │
                     ▼
                 plant.yaml
                     │
revit.ifc ────┐      ▼
mapping.csv ──┴─▶ fdkMapping ──▶ bericht.md
                     │
                     ├──▶ <name>_fdk.ifc ──┐
                     └──▶ model.json ──────┤
                                           ▼
rules.ids ─────────────────────────▶ ifcSimulation ──▶ pruefbericht.md, pruefung.json,
                                                       szenario.json

variant.yaml ──▶ dxfSchema, fdkMapping, ifcSimulation (über ihre Conventions)
```

In einem Projekt legt die App sie hier ab:

| Datei | Geschrieben von | Gelesen von |
|---|---|---|
| `input/<plan>.dxf`, `input/<model>.ifc` | dem Benutzer | dxfSchema, fdkMapping |
| `config/edits.json` | dxfSchema (SchemaPanel.save_edits) | dxfSchema |
| `config/plant.yaml` | dxfSchema (Schritt 1), dem Editor in Schritt 2 | fdkMapping |
| `out/schema/*` | dxfSchema | niemandem, Dokumentation |
| `out/mapping/<model>_fdk.ifc` | fdkMapping | ifcSimulation |
| `out/mapping/model.json` | fdkMapping | ifcSimulation (defaultState) |
| `out/mapping/bericht.md` | fdkMapping | niemandem |
| `out/simulation/szenario.json` | App (Schritt 3) | App (Schritt 3) |
| `out/simulation/pruefung.json`, `pruefbericht.md` | App (Schritt 3) | App (Schritt 3) |
| `out/simulation/vorschau.png` | App (Schritt 3, wenn seine Seite verschwindet) | App (Startseite) |
| `variants/<v>/variant.yaml`, `mapping.csv`, `*.ids` | dem Betreuer, nie der App | allen dreien |
| `config/variant/` (dieselben drei Dateien) | App (`app.config`), Seite Konfiguration | allen dreien, anstelle von `variants/<v>/`, solange es existiert |
| `config/ids/*.ids` | App (Schritt 3: gewählt, geändert oder neu, `app.config.projectids`) | ifcSimulation, anstelle der IDS der Konfiguration, solange `project.json → ids` eine nennt |

Die Verträge A bis D unten beschreiben die vier Nahtstellen.  Alles andere,
was ein Paket schreibt, ist seine eigene Sache.

## 3. Vertrag A: `plant.yaml` (dxfSchema → fdkMapping)

Ein YAML-Dokument, neun Abschnitte auf oberster Ebene, einer davon optional.
dxfSchema schreibt die ersten sechs aus der Zeichnung und ihren manuellen
Setzungen und übernimmt die letzten drei aus einer Vorlage (meist der
bisherigen `plant.yaml`) oder leitet sie her.  fdkMapping liest mit
`fdkMapping.config.load_plant` und verwendet:

| Abschnitt | Form | Verwendet für |
|---|---|---|
| `plant` | `{name, chainage?, source}` | Name der Baugruppe, Modellname |
| `feeds` | `[Port-ID, …]` das freie Ende der Speiseleitung (`SPL_1.in`), wenn die Zeichnung eine nennt, sonst der Anschluss des Speisefelds (`S_1.in`) | Wurzeln der Erreichbarkeit, `FlowDirection SOURCE`, `model.json` |
| `connections` | `[[a, b], …]` Port-IDs, der erste speist den zweiten | Leistungsnetz, `SystemType ELECTRICAL`, beide Ports `SOURCEANDSINK` |
| `ports` (optional) | `[Port-ID, …]` Anschlüsse ohne Gegenstück: die Leitung eines abgehenden Speisefelds verlässt die Zeichnung | Leistungsports, `FlowDirection SINK`, damit der Schalter zwei Anschlüsse behält |
| `default_states` | `{Bezeichnung: open}` nur Schaltgeräte; ein Streckentrenner hat keine Stellung | `model.json defaultState` |
| `sectors` | `{Schlüssel: {long_name, colour, source, busbar?, members?}}`; `source` ist eine Port-ID oder eine Liste davon | ein `IfcSystem` pro Schlüssel, ein `IfcRelAssignsToProduct` pro Port in `source`; `busbar: true` markiert den Sammelschienensektor (`Sammelschienenfunktion = Ja`, Mitglieder genannt) |
| `control` | `[[a, b], …]` | Steuernetz, `SystemType CONTROL` |
| `drives` | `{Bezeichnung des Schalters: null}` | ein Antriebssystem pro Schalter, Mitglieder `MA_n`, `G_n`; der Antrieb wirkt auf den Schalter (`IfcRelFlowControlElements`) |
| `assembly` | `{name, exclude_types}` | die `IfcElementAssembly`; die Speiseleitung bleibt aussen vor |

Regeln:

* Eine Port-ID ist `<Bezeichnung>.<Port>`, zum Beispiel `S_2.out`.  Die
  Bezeichnung muss `SBB-CFF-FFS_LO.Bezeichnung` eines Elements im IFC
  entsprechen, die Portnamen folgen `variant.yaml → naming.ports`.
* Sammelschienen werden von links nummeriert, `SS_1`, `SS_2`; ein Schalter
  hängt an der Sammelschiene, die sein unterer Anschluss erreicht
  (`SS_2.out7 → S_7.in`).  Jede Sammelschiene ist ein eigener Sektor
  (Schlüssel `SS_1`, `busbar: true`): Die Sammelschiene und die Schalter daran
  sind seine Mitglieder, er wird am abgehenden Port seines Speisefelds
  geschaltet oder, an einem Gerüst ohne Speisefeld, an den eingehenden Ports
  der Felder, deren Sektoren von anderswo gespeist werden.  Ein von zwei
  Gerüsten gespeister Sektor nennt beide Felder in `source`.
* Ein Streckentrenner (`ST_<a>-<b>`) ist beidseitig verdrahtet und leitet nie;
  er bekommt keinen Eintrag in `default_states`.  Eine Speiseleitung ist nur
  dann ein eigenes Bauteil, wenn die Zeichnung ihren Text trägt (`SPL_1`);
  dann ist die Einspeisung ihr freier Port, und sie liefert auf das
  Speisefeld.
* Die Kommentare, die dxfSchema schreibt, tragen die Herkunft (`org`, `edit`,
  `vermutet`) und werden von jedem YAML-Leser verworfen.  Nichts darf von
  ihnen abhängen.
* Die Abschnittsnamen stehen in
  `dxfSchema.conventions.Conventions.kept_sections` und
  `fdkMapping.conventions.Conventions.networks`; der Test `PlantYamlContract`
  prüft, dass fdkMapping keinen anderen Abschnitt liest.

Fixture: `tests/fixtures/plant.yaml`.

## 4. Vertrag B: `model.json`, Schema `ifcSimulation-model/1` (fdkMapping → ifcSimulation)

Geschrieben von `fdkMapping.modeljson.build_model_json`, gelesen von
`ifcSimulation.modeljson.load_model_json`.  Der Schemaname ist auf jeder Seite
eine Konstante (`SCHEMA`), und der Test `ModelJsonContract` hält beide gleich.
Eine Datei mit einer anderen Kennung (etwa `railbim-model/1`) lehnt der Leser
ab; Schritt 2 muss dann neu laufen.

| Feld | Inhalt |
|---|---|
| `schema` | `"ifcSimulation-model/1"` |
| `model` | `id`, `name`, `units`, `geometry` (`"ifc"`: die Netze kommen aus dem IFC), `ifcSchema`, `sourceFile`, `source` |
| `elements[]` | `gid`, `name`, `type`, `fdk` (null ausserhalb des Katalogs), `class`, `predefined`, `role`, `switchable`, `insulating` (leitet nie: der Streckentrenner ohne Messer), `pos` |
| `ports[]` | `id` (`S_1.in`), `gid`, `name`, `el` (gid des Elements), `flow`, `systemType` |
| `connections[]` | `a`, `b` (Port-IDs), `systemType` |
| `feeds[]` | Port-IDs |
| `defaultState` | gid des Elements → `"open"`; alles Ungenannte ist geschlossen |
| `groups[]` | `kind: "sector"` mit `originPorts` (die Ports, an denen der Sektor geschaltet wird; `originPort` ist der erste davon, für ältere Leser behalten), `busbar`, `members`, `serves`, `colour`; `kind: "drive"` mit `drives`, `members`; `kind: "network"` mit `members` (oberhalb der Sektoren) und `sectors` |

`ifcSimulation.modeljson.REQUIRED` nennt die Felder, ohne die ein Leser nicht
auskommt.  Die Regel der Begleitdatei: Liest ifcSimulation ein IFC, sucht es
im selben Ordner eine `model.json` und übernimmt daraus `defaultState`
(`adopt_default_state`), wenn `model.sourceFile` dasselbe Modell nennt (mit
oder ohne `_fdk`).  Das IFC selbst hat keine Schalterstellungen.

Fixture: `tests/fixtures/model.json`.

## 5. Vertrag C: das angereicherte IFC (fdkMapping → ifcSimulation)

`ifcSimulation.ifc.read_ifc` leitet aus dem IFC dieselbe Struktur wie
`model.json` her, dazu Netze, den Strukturbaum und eine flache Sicht der
Entities für die IDS-Prüfung.  Es verlässt sich auf genau das:

| Feld in ifcSimulation | Quelle im IFC, geschrieben von fdkMapping |
|---|---|
| `gid` | `GlobalId`, überall der einzige Schlüssel |
| `name` | Pset `SBB-CFF-FFS_LO.Bezeichnung`, sonst `Name` |
| `type`, `fdk` | Pset `SBB-CFF-FFS.ObjectTypeName` / `.ObjectTypeID`; ein Objekt ausserhalb des Katalogs (der Perimeter, `IfcSpatialZone USERDEFINED` mit `ObjectType = Sektorperimeter`) hat kein Katalog-Pset, sein `type` ist der `ObjectType` |
| `class`, `predefined` | IFC-Klasse und `PredefinedType` |
| `insulating` | `PredefinedType INSULATOR`, oder Pset `OBJ_FS_27_LO."Trennmesser eingebaut"` = FALSE an einem Schaltgerät: der Streckentrenner ohne Messer (R7) |
| `switchable` | die Klasse `IfcSwitchingDevice`, ausser isolierend |
| `ports[]` | `IfcRelNests` Element → `IfcDistributionPort`, mit `FlowDirection`, `SystemType` |
| `connections[]` | `IfcRelConnectsPorts` |
| `feeds[]` | die ELECTRICAL-Ports, die kein `IfcRelConnectsPorts` berührt: die einer Speiseleitung (`ObjectTypeID` in `feed_types`, OBJ_FS_68), sonst die mit `SOURCE` markierten, sonst alle (ein Abgang endet in einem unberührten `SINK`; jeder verbundene Port ist `SOURCEANDSINK`, R8) |
| Sektor | `IfcSystem`, dessen `IfcRelAssignsToProduct` auf **Ports** zeigen (`originPorts`, eine pro Einspeisung, R4); `busbar`, wenn `OBJ_FS_86_SPEZ.Sammelschienenfunktion` `Ja` ist |
| Antrieb | `IfcSystem`, von dem ein Mitglied das Steuerelement eines `IfcRelFlowControlElements` ist; dessen `RelatingFlowElement` ist `drives` (R5) |
| Netz | `IfcDistributionSystem` (`ELECTRICAL`, `Bahnstrom 15 kV 16,7 Hz`, R1): seine Mitglieder liegen oberhalb der Sektoren, `IfcRelAggregates` nennt die Sektoren |
| `members` | `IfcRelAssignsToGroup` |
| `serves` | `IfcRelReferencedInSpatialStructure` mit dem Sektor als Related Element → `IfcSpatialZone` (R6); eine ältere Datei: `IfcRelServicesBuildings` |
| `colour` | Pset `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |
| Struktur | `IfcRelAggregates`, `IfcRelContainedInSpatialStructure`, `IfcRelNests` vom `IfcProject` abwärts |
| Elemente | `IfcElement` und `IfcSpatialZone`, ohne `IfcElementAssembly` und Feature-Elemente |

Simulationsregeln darüber: zwei Netze, die sich nie berühren (eine interne
Kante verbindet nur Ports desselben `SystemType`), ein Sektor steht genau dann
unter Spannung, wenn einer seiner `originPorts` erreichbar ist, ein
isolierendes Element leitet nie, egal was ein Zustand sagt, ein Mitglied ohne
eigene Leistungsports übernimmt den Zustand seines Sektors, während ein
Mitglied mit Ports (ein Schalter an der Sammelschiene) behält, was seine Ports
sagen.  Namen: Der Sektorschlüssel ist ein Wort (`Cyan`, `A`, `1`); der
Trenner zwischen zwei Sektoren ist `ST_<a>-<b>` (`variant.yaml →
naming.separator_name`); eine Bezeichnung `FD_A_2` oder Inventors gezähltes
Vorkommen `FD_A:2` ist ein weiteres Stück von `FD_A` und Mitglied desselben
Sektors, und hat das Modell nur Stücke, steht der Anlagenname für das erste
(`FD_Blau` → `FD_Blau:1`, die Ports kommen dorthin, siehe `common.names`); ein
Typname mit Kopienzähler (`Fahrdraht-2`) wird als sein Grundtyp gelesen.  Die
Pset- und Netznamen kommen aus `variant.yaml → mapping.psets` und
`mapping.power`, gelesen von `fdkMapping.conventions` und
`ifcSimulation.conventions`.

Test: `EnrichedIfcContract` baut das kleinste solche IFC mit ifcopenshell und
liest es zurück; `EndToEnd` lässt die echte Kette an der Testanlage
`projects/Testanlage-1` laufen, von der Zeichnung bis zur IDS-Prüfung.

## 6. Vertrag D: `variant.yaml` (→ alle drei)

Eine Datei pro Anlagentyp unter `variants/<name>/`, gelesen über
`common.variant.Variant`.  Jedes Paket macht daraus mit
`Conventions.from_variant(variant)` ein eingefrorenes `Conventions`-Objekt;
die eingebauten Vorgaben jeder `Conventions` entsprechen der Variante
`schaltposten`, und `VariantContract` schlägt fehl, wenn sie auseinanderlaufen.

| Abschnitt | Gelesen von | Wofür |
|---|---|---|
| `naming` | dxfSchema, fdkMapping | Bezeichnungen, Präfixe (`feed_line_prefix` für `SPL_1`), Portnamen (`line_in`, `line_out`), lange Namen |
| `drawing` | dxfSchema | Layernamen, Toleranzen, ACI-Farben, `busbar_colour` (die Darstellungsfarbe des Sammelschienensektors) |
| `mapping` | fdkMapping, ifcSimulation | `table` (mapping.csv), FDK-ids (`separator`, `feed_types`, `live_types`), `root_system`, `perimeter_object_type`, Psets (`knife_pset`, `knife_key`, `busbar_function_key`), Netze, Leistungsnetz, übernommene Abschnitte |
| `simulation` | ifcSimulation | `ids` (Datei), Farben der Zustandslinse |

Ein neuer Schlüssel in `variant.yaml` braucht ein Feld in der passenden
`conventions.py` (mit derselben Vorgabe) und eine Zeile in
`variants/schaltposten/variant.yaml`; sonst darf nichts die YAML direkt lesen.

**Vorgaben und Kopien.**  Die Ordner unter `variants/` sind die Vorgaben; die
Anwendung schreibt nie dorthin.  Eine variant.yaml kann oben
`based_on: <id>` tragen: Dann fallen `Variant.get`, `section` und `file` für
jeden Schlüssel und jede Datei, die die Kopie nicht selbst hat, auf diese
Vorgabe zurück (`Variant.base`), `Variant.effective()` ist das
zusammengeführte Ergebnis, das die Pakete sehen, und `Variant.files()` nennt
die Dateien, aus denen sie besteht.  Die App legt eine solche Kopie unter
`<projekt>/config/variant/` ab, wenn ein Projekt seine Konfiguration anpasst
(`app.config.variants`: `adopt`, `drop`, `publish`); `Project.variant_folder()`
sagt, welche gilt, und die Fingerabdrücke der Schritte verwenden
`Project.variant_digest()`, einen Hash des wirksamen Inhalts, so ist eine
Kopie mit Kommentarkopf keine Änderung.  Der Test `VariantContract` deckt den
Rückfall ab, `Configuration` in `tests/test_project.py` die Kopie;
`test_mapping_and_ids_agree_on_the_classes` verhindert, dass sich
`mapping.csv` und die IDS einer Variante widersprechen.

## 7. Python-Schnittstellen, die die App verwendet

Die App setzt ein Panel pro Schritt ein.  Ein Panel ist ein `QWidget`, das
Dateien nur über die Methoden unten kennt und über Signale meldet; die
Schrittseite darum entscheidet, welche Projektdatei wohin geht.  Diese Namen
prüft `tests/test_interfaces.py`.

### common

| Objekt | Zweck |
|---|---|
| `common.report.Report(sink)` | `info/step/note/warn/error`, `summary()`, `as_markdown(title, source, clean_line)`, `ok`; `print_sink`, `silent_sink` |
| `common.variant` | `Variant` (`id`, `name`, `description`, `based_on`, `base`, `get(*keys)`, `section(key)`, `file(*keys)`, `effective()`, `files()`), `load_variant(path, root)`, `find_variants`, `default_variant`, `ROOT`, `VARIANTS_DIR`, `VARIANT_FILE`, `BASED_ON` (der Schlüssel `based_on`) |
| `common.names` | `known_as(name, candidates)`: wofür ein Anlagenname im Modell steht, er selbst oder sein erstes gezähltes Stück (`FD_Blau` → `FD_Blau:1`); für dxfSchema und fdkMapping |
| `common.theme` | `THEMES` (`dark` Dunkel, die Vorgabe, und `light` Hell), `PALETTES`, `COLOURS` und `STATUS_COLOURS` (die Farben des geltenden Themes; ein Wechsel schreibt in dieselben dicts), `STATUS_WORDS`, `SOURCE_WORDS`, `OPEN_LEVELS` (die Stufen, die als offen gelten), `current_theme()`, `apply_theme(app, name=None)` (beim Start; `None` ist die gespeicherte Wahl), `set_theme(name)` (zur Laufzeit: anwenden, unter `theme` in `QSettings("ifcMapping", "ifcMapping")` speichern, melden, jedes Widget neu zeichnen), Signal `notifier.changed(name)` nach einem Wechsel, `set_tone(widget, tone)`, `tone_colour(tone)` (die Farbe einer Stufe), `tint(item, foreground, background, column, alpha)`, `append_log(log, level, text)`, `make_log_pane()`; das Stylesheet baut `common.stylesheet` aus den Farben |
| `common.winframe` | die Fensterrahmen unter Windows: die Titelleiste passend zum Theme und eckige Ecken, auch wo Windows 11 sie rundet (`DWMWA_WINDOW_CORNER_PREFERENCE` = `DWMWCP_DONOTROUND`); `window_attributes(dark)` nennt die DWM-Attribute jedes Fensters, `follow(app, dark)` setzt sie an offenen Fenstern und über einen Ereignisfilter an jedem, das sich zeigt (Dialoge, Meldungen, Menüs, Auswahllisten, Tooltips), `style_window(widget, dark)`, `supported(app)`; `apply_theme` ruft es auf |
| `common.translation` | `install_translations(app) -> bool`: lädt jede Datei aus `CATALOGUES` (`qtbase_de`, `qtwebengine_de`) aus `translations_folder()`, dem Übersetzungsordner von Qt (`QLibraryInfo.path(TranslationsPath)`, bei PySide6 `PySide6/translations`), in je einen `SwissTranslator` (ss statt ß; was die Übersetzung nicht kennt, bleibt englisch) und setzt sie ein, damit Qt seine eigenen Texte deutsch schreibt (Standardknöpfe wie Ja, Abbrechen, Speichern, die Kontextmenüs der Textfelder, die Texte von QtWebEngine in der Hilfe); `False` ohne Meldung, wenn keine lädt, ein zweiter Aufruf setzt nichts doppelt ein; die App und die drei eigenständigen Fenster rufen es gleich nach dem Anlegen der `QApplication` auf |
| `common.widgets` | `heading`, `muted`, `open_path`, `blend(a, b, t)` (die Mischfarbe zweier Farben), `ToggleSwitch`, `SegmentedSwitch(options, current)` (aneinanderstossende, eckige Knöpfe, genau einer gewählt; Signal `chosen(key)` nur bei einer anderen Wahl des Benutzers, `set_options(options, current)` mit Optionen `(Schlüssel, Text[, Tooltip])`, `set_current(key)` still, `current()`, Attribut `buttons`; der Umschalter «Probelauf \| Schreiben» in Schritt 2 und die Linsen in Schritt 3), `InfoMark(html)` (ein «i» in einem Kästchen, sein Text als Tooltip, auf einen Klick sofort; `set_text(html)`), `FlowLayout`, `chip(text, tone, mono, link)` (mit `link` ein `LinkChip`, der die Adresse im Browser öffnet), `chips_row`, `ScrollDialog` (`add_head_info(html)` setzt ein «i» hinter den Titel), `clear_layout` |
| `common.editor` | `TextFileEditor(validator, placeholder, save_text)`: `load(path)`, `reload()`, `save() -> bool`, `set_read_only(read_only, why)` (die Zustandszeile unter dem Text nennt `why`, ohne `why` bleibt sie leer), `text()`, `dirty`, `path`, Signal `saved(path)`; `yaml_validator`, `json_validator` |
| `common.graph` | `Edge` (a, b, Netz), `adjacency_of(edges, network, directed) -> Adjacency` (`nodes`, `neighbours`, `matrix()`, `incoming()`, `edge_count()`), `networks_of`, `natural`, `LEVELS` |
| `common.graphview` | `GraphView(basis)`: `set_edges({level: [Edge]})`, Attribute `level`, `network`, `directed` (ein `ToggleSwitch`), `list`, `matrix`, `current`; verwendet von Schritt 1 (`dxfSchema.wiring.edges_of`) und Schritt 2 (`fdkMapping.adjacency.edges_of`) |
| `common.wheel` | das Mausrad über einem Auswahlfeld oder einer Reiterleiste (`GUARDED`: `QComboBox`, `QTabBar`) ändert nichts, gibt ihm keinen Fokus und rollt, was darum liegt: `app_style()`, ein `WheelStyle` (Fusion, der beim Polieren den Filter `PassWheel` an jedes solche Widget legt und die Fokusregel `WheelFocus` auf `StrongFocus` herabsetzt), bei jedem Aufruf derselbe; `apply_theme` setzt ihn beim ersten Aufruf als Stil der Anwendung |

### dxfSchema

| Objekt | Signatur |
|---|---|
| `gui.panel.SchemaPanel()` | Signale `changed()`, `loaded(bool)`, `status(text, level)`; `load(dxf_path, edits_path, model_path, conv)`, `set_model(path)`, `clear()`, `refresh()`, `save_edits() -> bool`, `confirm_discard() -> bool`, `open_items() -> list[str]`, `report() -> Report`, `append(level, text)`, `undo()`, `redo()`; Attribute `schema`, `dirty`, `edits_path` |
| `pipeline.load_schema(input, edits, report, model, conv) -> Schema` | lesen, herleiten, Setzungen anwenden, prüfen |
| `pipeline.run(...) -> dict` | die Kommandozeile in einem Aufruf |
| `export.outputs.write_outputs(schema, out_dir, report, edits_name)` | `plant.yaml` (aus der Zeichnung allein), `schema.json`, `schema.svg`, `bericht.md` |
| `export.plantyaml.export_plant_yaml(schema, target, report, keep_from, edits_name)` | schreibt `plant.yaml`, behält die Handabschnitte |
| `export.plantyaml.template_candidates(folder)` | aus welcher YAML die Abschnitte übernommen werden |
| `conventions.Conventions.from_variant(variant)` | |

### fdkMapping

| Objekt | Signatur |
|---|---|
| `gui.panel.MappingPanel()` | Signale `finished(MappingResult)`, `failed(str)`, `status(text, level)`, `busy_changed(bool)`; `configure(input_path, mapping_path, plant_path, out_dir, conv)`, `missing() -> list[str]`, `start(dry_run=None)` (`None`: wie der Umschalter steht; ein Wert stellt ihn um), `set_dry_run(on)`, `shutdown()`, `model_json_path()`; Property `dry_run` (der Umschalter «Probelauf \| Schreiben», ein neues Panel steht auf Probelauf); Attribute `dry_run_switch` (`common.widgets.SegmentedSwitch`, Schlüssel `dry_run` und `write`, gesperrt während eines Laufs), `dry_run_bar` (der gelbe Balken, nur auf Probelauf), `run_button` («Probelauf starten» oder «Ausführen und schreiben»), `yaml_editor` (`PlantYamlEditor`, ein `common.editor.TextFileEditor`), `model_tree`, `model_json` (`ModelJsonView`: roh, Adjazenzliste und -matrix), `handle`, `last_result` |
| `adjacency.edges_of(model)`, `adjacency(model, level, system, directed) -> Adjacency`, `systems_of(model)` | die Verdrahtung einer model.json als Kanten für `common.graph`, nur aus `connections[]` |
| `pipeline.run_mapping(input, mapping, plant, out_dir, dry_run, report, conv) -> MappingResult` | die zehn Schritte |
| `pipeline.output_targets(input, out_dir) -> {ifc, json, report}` | wohin die Dateien gehen |
| `pipeline.MappingResult` | `report`, `dry_run`, `schema`, `products`, `targets`, `written`, `checks` |
| `conventions.Conventions.from_variant(variant)` | |

### ifcSimulation

| Objekt | Signatur |
|---|---|
| `gui.panel.SimulationPanel(conv)` | Signale `status(text, level)`, `model_loaded(Loaded)`, `checked(IdsResult)`, `scenario_changed()`, `selection_changed(gid)`, `ids_requested()`; `load_ifc(path) -> bool`, `load_json(path) -> bool`, `clear()`, `set_ids(path)`, `set_conventions(conv)`, `scenario() -> dict`, `apply_scenario(dict) -> bool`, `apply_state(state)`, `run_check() -> IdsResult`, `set_result(result)`, `select(gid)`, `frame(gid)`, `toggle(gid, closed)`, `reset_state()`, `set_lens(id)`, `set_focus_type(key)`, `show_logic_table()`, `dock_logic_table(docked)`, `hide_logic_table()`, `show_rules()`, `show_report()`, `summary()`, `check_summary()`, `snapshot() -> QImage`, `preview(width, height) -> QImage` (das ganze Modell auf durchsichtigem Grund, ohne Raster und Navigation; leer ohne OpenGL oder Modell); Attribute `current` (Loaded), `index`, `state`, `sim`, `result`, `ids`, `can_check`, `source_path`, `source_name`, `focus_type`, `logic_table` (`LogicTable`), `logic_window`, `logic_docked`, `dock_box`, `report_dialog`, `report_file` (vom Gastgeber: `() -> Path \| None`, der Bericht als Datei, den der Prüfbericht öffnet) |
| `ifc.read_ifc(path, conv, with_geometry, progress) -> Loaded` | |
| `modeljson.load_model_json(path) -> Loaded`, `adopt_default_state(loaded, ifc_path) -> list[str]` | |
| `model.Index(model)`, `model.Loaded`, `model.Node`, `model.natural_key` | |
| `graph.default_state`, `graph.is_open`, `simulate.simulate(index, state) -> Simulation`, `simulate.switches_feeding`, `simulate.islands`, `simulate.combinations(index) -> (devices, states)`, `simulate.row_of(devices, state) -> int` | die Logiktabelle: jede Kombination von Stellungen, höchstens `MAX_COMBINED` Geräte |
| `lenses.build_lenses(conv) -> list[Lens]`, `lenses.Context(index, state, sim, conv)`, `lenses.state_colour(el, ctx)` | zwei Linsen, `schaltzustand` und `objekttyp` (`Lens`: `id`, `label`, `paint`, `hint`, der Tooltip ihres Knopfs im Umschalter `gui.controls.LensBar`, einem `common.widgets.SegmentedSwitch`); `state_colour` ist die eine Regel für unter Spannung und spannungslos |
| `ids.parse_ids(xml, title) -> Ids` (`Ids.schema`: das erste Schema, das die IDS nennt), `run_ids(ids, entities) -> IdsResult`, `result_markdown`, `result_to_json`, `result_from_json`, `describe_facet`, `new_ids_text(title, pset, key)` | |
| `ids.ifc_spelling(text, schema) -> str` | die Namen des IFC-Schemas in einem Text, wie IFC sie schreibt (`IFCACTUATOR` → `IfcActuator`), nachgeschlagen in ifcopenshell, sonst `IFC4X3_ADD2`; nur für die Anzeige, die IDS-Datei, die Prüfung und die Berichte bleiben in Grossbuchstaben |
| `gui.dialogs.IdsRulesDialog(parent, ids, on_run, on_open, focus)` (`focus`: die Regel, ab 0, hervorgehoben und oben; jede Entity ein Link auf `documentation(entity, schema)`, ihre Seite bei buildingSMART), `IdsReportDialog(parent, result, model_name, on_select, schema, report_file, on_rule)` (`choose(gid)`, `open_rule(n)`; mit `report_file` ein Knopf «pruefbericht.md öffnen» neben «Schliessen», mit `on_rule` ist jede Regel ein Link auf ihre Karte), `save_image_dialog` | |
| `gui.logictable.LogicTable`, `LogicTableWindow` | die Tabelle: Signale `chosen(state)`, `dock_toggled()`, `close_requested()`; `set_model(index, state)`, `set_state(state)`, `set_docked(flag)`, `select_row(row)`, `current_row()`, Attribut `model`; das Fenster hält sie nur (`hold(table)`), solange sie nicht angedockt ist |
| `gui.idseditor.IdsEditor`, `ids_validator(text)` | Signale `saved(path)`, `copy_requested()`; `load(path, read_only, note, copy_text)`, `confirm_close() -> bool`, Attribut `path` |
| `conventions.Conventions.from_variant(variant)` | Felder inkl. `ids_path` |

### Wie die App sie verbindet

`app.steps.StepContext.build(project, variant)` hält das Projekt, die
Variante und die drei `Conventions`; `rebind(variant)` tauscht sie aus, wenn
sich die geltende Konfiguration ändert, und das `reload()` jeder Seite
verwirft, was sie hält, damit das nächste `enter()` neu liest.  Jede
Schrittseite (`app/steps/*.py`) legt ihr Panel an, gibt die Projektpfade
hinein und schreibt auf die Signale des Panels hin die Projektdateien und
sendet `completed(summary)`.  Die Panels berühren nie `project.json`, die
Arbeitsstände oder die Dateien der anderen Schritte; die einzige Datei, die
ein Panel selbst schreibt, ist `edits.json` über `SchemaPanel.save_edits`, an
dem Pfad, den es in `load()` bekommen hat.  Die Seite Konfiguration
(`app/config/page.py`) bearbeitet die Variantendateien der Projektkopie mit
`common.editor.TextFileEditor` und `app.config.table.MappingTableEditor` und
sendet `changed()`; die `ProjectView` verbindet dann den Kontext neu und lädt
die Seiten neu.  Schritt 3 prüft gegen die IDS, die das Projekt nennt
(`Project.ids`, eine Datei unter `config/ids/`, die `app.config.projectids`
kopiert oder schreibt), sonst gegen `ctx.simulation.ids_path`, und öffnet sie
in `ifcSimulation.gui.idseditor.IdsEditor`, wenn das Panel `ids_requested()`
sendet; die IDS einer Variante öffnet dort schreibgeschützt und wird ins
Projekt kopiert, bevor sie sich ändert.  Verschwindet die Seite von Schritt 3
(ein anderer Schritt, die Konfiguration, ein anderer Reiter, der Reiter oder das
Fenster schliesst), schreibt sie `SimulationPanel.preview` in der Grösse
`app.project.PREVIEW_SIZE` nach `Project.preview_path`, nur für das eigene
Modell des Projekts; `app.startpage.StartPage` zeigt das Bild halb so gross
links in jeder Projektzeile.

## 8. Schrittstatus in der App

`app.project.Project` hält pro Schritt `done`, `stale` oder `open` fest, mit
einem Fingerabdruck (sha1) der Dateien, auf denen der Schritt lief:

| Schritt | Läuft auf | Erzeugt | Erledigt, wenn |
|---|---|---|---|
| schema | `input/*.dxf`, `config/edits.json`, die Variante | `config/plant.yaml` | «plant.yaml erzeugen» lief |
| mapping | `config/plant.yaml`, `input/*.ifc`, die Variante, `mapping.csv` | `out/mapping/*_fdk.ifc` | ein Lauf (kein Probelauf) beendet wurde |
| simulation | `out/mapping/*_fdk.ifc`, die Variante, die geltende IDS (`Project.ids_in_force()`: die eigene des Projekts unter `config/ids/`, sonst die der Konfiguration) | `out/simulation/pruefbericht.md` | die IDS-Prüfung am eigenen Modell des Projekts lief |

«Die Variante» ist `Project.variant_digest()`, ein Hash des wirksamen Inhalts
der geltenden Konfiguration (Vertrag D); die übrigen Einträge sind
Datei-Hashes.  Das Vorschaubild `out/simulation/vorschau.png` zählt für keinen
Schritt.

`refresh_status()` setzt einen erledigten Schritt auf veraltet, wenn sich sein
Fingerabdruck geändert hat **oder ein früherer Schritt veraltet ist**, und auf
offen, wenn seine Ausgabe fehlt.  Eine Seite kann zudem `invalidate_step()`
aufrufen (Schritt 3 tut es, wenn das Modell von Hand neu geladen wird: Das
Prüfergebnis ist weg, der Schritt bleibt veraltet, bis die Prüfung wieder
läuft).  Ein Arbeitsstand (`app.history`) kopiert `config/`, `out/` und
`project.json` nach Schritt 1 und 2 und auf Wunsch nach `history/`;
`cleanup_candidates` schlägt die automatischen über die drei neuesten hinaus
für `delete_snapshots` vor.

## 9. An einem Paket für sich arbeiten

Frei zu ändern, ohne jemandem Bescheid zu geben: alles in einem Paket, was in
den Abschnitten 3 bis 7 nicht aufgeführt ist.  Eine Vertragsänderung ist eines
davon:

* ein Abschnitt oder Feld in `plant.yaml`, `model.json` oder den
  IFC-Beziehungen,
* ein Schlüssel in `variant.yaml` oder ein Feld einer `Conventions`,
* ein Signal, eine Methode oder ihre Parameter an einem Panel oder eine der
  Funktionen in Abschnitt 7.

Dann in dieser Reihenfolge: Schreiber und Leser ändern (oder Panel und Seite),
die Fixture oder den Builder in `tests/test_contracts.py` nachführen, die
Tabelle hier nachführen, alles laufen lassen:

```
cd ifcMapping
# Verträge, Schnittstellen, Projektstatus, Simulation, Oberfläche (offscreen)
python -m unittest discover
# nativ, in unsichtbaren Fenstern: 3D-Ansicht, Hilfe, Vorschaubild, Menüzeile, Mausrad
python -m unittest ifcSimulation.tests.test_viewcube tests.test_help tests.test_preview_gl tests.test_look_native tests.test_wheel
python -m pyflakes app common dxfSchema fdkMapping ifcSimulation tests main.py
python -m dxfSchema --help && python -m fdkMapping --help && python -m ifcSimulation --help
```

Die Sammlung (`discover`) läuft auf der offscreen-Plattform von Qt und
überspringt dort, was OpenGL, QtWebEngine, die Schrift oder die Ereignisse
von Windows braucht; der Aufruf mit den fünf Modulen führt es nativ aus.

**Jede Korrektur bringt ihren Test mit.**  Ein Fehler, der den Benutzer
erreicht hat, ist ein fehlender Test.  Die Änderung, die ihn behebt, ergänzt
in der Schicht, in der der Fehler lag, den Test, der ihn erzwungen hätte: Die
Prüfung, dass `mapping.csv` und die IDS dieselben Klassen nennen, ist das
Muster.  Ein Lauf der ganzen Sammlung ist ein Befehl,
`python -m unittest discover`, und dauert Sekunden.

Konventionen, die überall gelten: Code und Konfigurationsschlüssel englisch;
Kommentare, Docstrings, OVERVIEW.md und diese Datei deutsch, die READMEs
englisch und knapp; Text für den Benutzer und
Berichte deutsch, mit den Fachbegriffen, wie sie sind (`Sektor`,
`Bezeichnung`, `Schaltposten`), IFC- und IDS-Begriffe englisch; READMEs
beschreiben, was die Software tut, nicht wie sie entstanden ist; nichts
Anlagenspezifisches ausserhalb von `variant.yaml` und den Vorgaben in
`conventions.py`.

Für die Oberfläche: Jede Farbe, die vom Theme abhängt, kommt beim Zeichnen
aus `common.theme` (`COLOURS`, `set_tone`, `tint`, `append_log`), damit ein
Wechsel jedes Widget erreicht; die Farben der Sektoren und der Paletten
gehören zum Modell und bleiben in beiden Themes gleich.  Alles ist eckig,
rund bleiben nur Kippschalter, Punkte, Radioknöpfe, die Nummern der Schritte
und Chips, und kein Text steht nur in Grossbuchstaben, ausser Abkürzungen wie
IFC, IDS oder FDK.  Kein Knopf endet auf «…»; ein Menüeintrag, der einen
Dialog öffnet, behält es.  `tests/test_theme.py` und `tests/test_look.py`
setzen das durch.  Das Mausrad über einem Auswahlfeld oder einer
Reiterleiste ändert nie die Wahl, in jedem Fenster und ohne Zutun der Seite
(`common.wheel`, `tests/test_wheel.py`).
Die READMEs, OVERVIEW.md und diese Datei sind zugleich die Hilfe der
Anwendung (`app.help.docs.DOCUMENTS`): Ihre Überschriften `##` und `###` sind
die Kapitel im Baum, und `tests/test_help.py` prüft, dass jeder Link und jeder
Anker darin ein Ziel hat und dass sie nur schreiben, was die Hilfe wie GitHub
zeigt: CommonMark mit Tabellen und Durchstreichen, ohne HTML, nackte Adressen,
Aufgabenlisten, Fussnoten oder Hinweiskästen.

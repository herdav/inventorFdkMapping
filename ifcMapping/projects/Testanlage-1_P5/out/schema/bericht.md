# Auswertung Schaltplan-Testanlage-1.dxf

Erzeugt von `dxfSchema`. Jede Zeile nennt ihre Herkunft: *Zeichnung* steht so im DXF, *vermutet* musste das Skript annehmen, *manuell* wurde in der Oberflaeche gesetzt, *offen* fehlt noch.

## Anlage
- Name: SP 1 (Zeichnung)
- Kilometrierung: km 00.000 (Zeichnung)
- Sammelschienen: SS_1
- Speiseleitung: `SPL_1`
- Sektor SS_1 (Sammelschienenfunktion): SS_1, S_2, S_3, S_4, geschaltet an S_1.out

## Erkannte Topologie

| Feld | Schiene | Rolle | speist | Herkunft | Position x |
|---|---|---|---|---|---|
| S_1 | SS_1 | Speisung, Zugang | keiner | Speisung, Zugang, von Hand gesetzt | 39.806 |
| S_2 | SS_1 | Abgangsfeld | Sektor Magenta | aus der Zeichnung | 49.808 |
| S_3 | SS_1 | Abgangsfeld | Sektor Cyan | aus der Zeichnung | 59.808 |
| S_4 | SS_1 | Abgangsfeld | Sektor Gruen | aus der Zeichnung | 69.812 |

| Sektor | Schluessel | Layer | ACI | gespeist von | Grundstellung | Ausdehnung x |
|---|---|---|---|---|---|---|
| Sektor Cyan | Cyan (Zeichnung) | `Sektor -Cyan` | 4 | S_3 | unter Spannung | 31.45 … 79.84 |
| Sektor Magenta | Magenta (Zeichnung) | `Sektor -Magenta` | 6 | S_2 | unter Spannung | 31.49 … 59.58 |
| Sektor Gruen | Gruen (Zeichnung) | `Sektor -Grün` | 3 | S_4 | unter Spannung | 63.58 … 79.84 |

**ST_Magenta-Gruen** (`Gleistrenner`) bei x = 61.585 trennt Sektor Magenta und Sektor Gruen: aus der Zeichnung; ohne Trennmesser, keine Stellung, leitet nie.

## Modellabgleich

Bezeichnungen gegen `Schaltposten-Testanlage-1_P5_IFC4X3_ADD2.ifc` (26 Bauteile): alle vorhanden.

## Offene Verknuepfungen

Keine. Jeder Schalter, jeder Trenner und jeder Sektor ist verknuepft.

## Befunde

1. **S_1**: von Hand gesetzt, Speisung, Zugang (Zeichnung: Speisung, Zugang, vermutet).
2. **S_1** wird von der Speiseleitung `SPL_1` gespeist (kein Text SPL_… am Leiter oberhalb: die Speiseleitung ist kein eigenes Bauteil, das Feld selbst ist die Einspeisung). Die Einspeisung ist `SPL_1.in`, die Leitung muss im Modell so heissen.
3. **Sektor SS_1** (Sammelschienenfunktion): `SS_1` und S_2, S_3, S_4, geschaltet an S_1.out.
4. **S_1** sitzt 0.0179 Zeichnungseinheiten neben der Sammelschiene SS_1 (Anschluss y=18.28048, Schiene y=18.26262). Die Toleranz von 0.05 faengt es ab, sauber angeschlossen ist es nicht.
5. 1 Streckentrenner ohne Trennmesser: keine Stellung, leiten nie. Im Modell IfcSwitchingDevice mit "Trennmesser eingebaut" = FALSE, wie der Katalog es abbildet.
6. Leiter auf `Schaltposten` ab (69.808, 18.263) ist um 0.0035 Einheiten aus dem Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.
7. Die Layernamen sind fuer die Weiterverarbeitung unguenstig: `Sektor -Cyan`, `Sektor -Magenta`, `Sektor -Grün`. Leerzeichen und Umlaute. Das Skript bildet daraus ASCII-Schluessel, sauberer waere eine Konvention wie `SEKTOR_A` im Layernamen.
8. Die Sektoren tragen **keine Bezeichnung in der Zeichnung**, sie sind nur ueber den Layernamen unterscheidbar. Fuer den Bezug zum 3D-Modell (`FD_A`, `FS_A`) braucht jeder Sektor den Schluessel des Modells; im Schema von Hand setzen oder die Zeichnung beschriften.
9. Die Schalterbeschriftungen sind blosse Zaehler (1, 2, 3, 4), keine Anlagenbezeichnungen. Der Bezug zum 3D-Modell entsteht ueber `S_<Nummer>`.
10. Alle Schaltgeraete verwenden denselben Block `LS_EIN`. Ein Zustand (EIN/AUS) ist damit nicht codiert, richtig so fuer ein Anlagenschema.


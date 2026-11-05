# Auswertung Schaltplan_Testanlage-2.dxf

Erzeugt von `dxfSchema`. Jede Zeile nennt ihre Herkunft: *Zeichnung* steht so im DXF, *vermutet* musste das Skript annehmen, *manuell* wurde in der Oberflaeche gesetzt, *offen* fehlt noch.

## Anlage
- Name: SP 2 (Zeichnung)
- Kilometrierung: km 00.000 (Zeichnung)
- Sammelschienen: SS_1, SS_2
- Speiseleitung: `SPL_1`
- Sektor SS_1 (Sammelschienenfunktion): SS_1, S_2, S_3, S_4, geschaltet an S_1.out
- Sektor SS_2 (Sammelschienenfunktion): SS_2, S_5, S_6, S_7, S_8, geschaltet an S_6.in, S_7.in

## Erkannte Topologie

| Feld | Schiene | Rolle | speist | Herkunft | Position x |
|---|---|---|---|---|---|
| S_1 | SS_1 | Speisung, Zugang | keiner | Speisung, Zugang, von Hand gesetzt | 39.806 |
| S_2 | SS_1 | Abgangsfeld | Sektor Magenta | aus der Zeichnung | 49.808 |
| S_3 | SS_1 | Abgangsfeld | Sektor Cyan | aus der Zeichnung | 59.808 |
| S_4 | SS_1 | Abgangsfeld | Sektor Gruen | aus der Zeichnung | 69.812 |
| S_5 | SS_2 | Abgangsfeld | Sektor Blau | aus der Zeichnung | 91.204 |
| S_6 | SS_2 | Abgangsfeld | Sektor Gruen | aus der Zeichnung | 101.206 |
| S_7 | SS_2 | Abgangsfeld | Sektor Cyan | aus der Zeichnung | 111.206 |
| S_8 | SS_2 | Speisung, Abgang | keiner | Speisung, Abgang, von Hand gesetzt | 121.210 |

| Sektor | Schluessel | Layer | ACI | gespeist von | Grundstellung | Ausdehnung x |
|---|---|---|---|---|---|---|
| Sektor Cyan | Cyan (Zeichnung) | `Sektor -Cyan` | 4 | S_3, S_7 | unter Spannung | 31.45 … 129.16 |
| Sektor Magenta | Magenta (Zeichnung) | `Sektor -Magenta` | 6 | S_2 | unter Spannung | 31.49 … 59.58 |
| Sektor Blau | Blau (Zeichnung) | `Sektor-Blau` | 5 | S_5 | unter Spannung | 31.49 … 129.11 |
| Sektor Gruen | Gruen (Zeichnung) | `Sektor -Grün` | 3 | S_4, S_6 | unter Spannung | 63.58 … 129.16 |

**ST_Magenta-Gruen** (`Gleistrenner`) bei x = 61.585 trennt Sektor Magenta und Sektor Gruen: aus der Zeichnung; ohne Trennmesser, keine Stellung, leitet nie.
**ST_Gruen-Cyan** (`Gleistrenner`) bei x = 116.374 trennt Sektor Cyan und Sektor Gruen: aus der Zeichnung; ohne Trennmesser, keine Stellung, leitet nie.

## Modellabgleich

Bezeichnungen gegen `Schaltposten_Testanlage-2_P5_IFC4X3_ADD2.ifc` (50 Bauteile): alle vorhanden.

## Offene Verknuepfungen

Keine. Jeder Schalter, jeder Trenner und jeder Sektor ist verknuepft.

## Befunde

1. 2 Sammelschienen (Gerueste) erkannt, von links: `SS_1` mit S_1, S_2, S_3, S_4; `SS_2` mit S_5, S_6, S_7, S_8. Die Nummer folgt der Reihenfolge von links; im Modell muessen die Bezeichnungen so heissen.
2. **S_1**: von Hand gesetzt, Speisung, Zugang (Zeichnung: Speisung, Zugang, vermutet).
3. **S_8**: von Hand gesetzt, Speisung, Abgang (Zeichnung: Speisung, Zugang, vermutet).
4. **S_1** wird von der Speiseleitung `SPL_1` gespeist (kein Text SPL_… am Leiter oberhalb: die Speiseleitung ist kein eigenes Bauteil, das Feld selbst ist die Einspeisung). Die Einspeisung ist `SPL_1.in`, die Leitung muss im Modell so heissen.
5. **Sektor SS_1** (Sammelschienenfunktion): `SS_1` und S_2, S_3, S_4, geschaltet an S_1.out.
6. **Sektor SS_2** (Sammelschienenfunktion): `SS_2` und S_5, S_6, S_7, S_8, geschaltet an S_6.in, S_7.in.
7. **S_1** sitzt 0.0179 Zeichnungseinheiten neben der Sammelschiene SS_1 (Anschluss y=18.28048, Schiene y=18.26262). Die Toleranz von 0.05 faengt es ab, sauber angeschlossen ist es nicht.
8. **S_5** sitzt 0.0179 Zeichnungseinheiten neben der Sammelschiene SS_2 (Anschluss y=18.78048, Schiene y=18.76262). Die Toleranz von 0.05 faengt es ab, sauber angeschlossen ist es nicht.
9. 2 Streckentrenner ohne Trennmesser: keine Stellung, leiten nie. Im Modell IfcSwitchingDevice mit "Trennmesser eingebaut" = FALSE, wie der Katalog es abbildet.
10. **Sektor Cyan** wird von 2 Feldern gespeist (S_3 auf SS_1, S_7 auf SS_2): zweiseitig speisbar, jedes Feld wird in plant.yaml ein Speiseport des Sektors.
11. Layer `Sektor -Cyan` traegt 2 getrennte Leiterzuege. Einer bestimmt die Ausdehnung des Sektors; Schalter und Trenner an den anderen werden ueber den Layer zugeordnet. Sauberer: die Leiter verbinden.
12. **Sektor Gruen** wird von 2 Feldern gespeist (S_4 auf SS_1, S_6 auf SS_2): zweiseitig speisbar, jedes Feld wird in plant.yaml ein Speiseport des Sektors.
13. Layer `Sektor -Grün` traegt 2 getrennte Leiterzuege. Einer bestimmt die Ausdehnung des Sektors; Schalter und Trenner an den anderen werden ueber den Layer zugeordnet. Sauberer: die Leiter verbinden.
14. Leiter auf `Schaltposten` ab (69.808, 18.263) ist um 0.0035 Einheiten aus dem Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.
15. Leiter auf `Sektor -Magenta` ab (49.808, 30.763) ist um 0.0074 Einheiten aus dem Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.
16. Leiter auf `Sektor -Grün` ab (69.812, 30.763) ist um 0.0035 Einheiten aus dem Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.
17. Leiter auf `Schaltposten` ab (121.206, 18.763) ist um 0.0035 Einheiten aus dem Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.
18. Leiter auf `Sektor -Cyan` ab (111.206, 30.513) ist um 0.0036 Einheiten aus dem Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.
19. Die Layernamen sind fuer die Weiterverarbeitung unguenstig: `Sektor -Cyan`, `Sektor -Magenta`, `Sektor -Grün`. Leerzeichen und Umlaute. Das Skript bildet daraus ASCII-Schluessel, sauberer waere eine Konvention wie `SEKTOR_A` im Layernamen.
20. Die Sektoren tragen **keine Bezeichnung in der Zeichnung**, sie sind nur ueber den Layernamen unterscheidbar. Fuer den Bezug zum 3D-Modell (`FD_A`, `FS_A`) braucht jeder Sektor den Schluessel des Modells; im Schema von Hand setzen oder die Zeichnung beschriften.
21. Die Schalterbeschriftungen sind blosse Zaehler (1, 2, 3, 4, 5, 6, 7, 8), keine Anlagenbezeichnungen. Der Bezug zum 3D-Modell entsteht ueber `S_<Nummer>`.
22. Alle Schaltgeraete verwenden denselben Block `LS_EIN`. Ein Zustand (EIN/AUS) ist damit nicht codiert, richtig so fuer ein Anlagenschema.


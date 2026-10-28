# FDK-Mappingbericht

Quelle: `Schaltposten-2_IFC4X3_ADD2.ifc`

## Durchgeführt

- 50 Bauteile umklassiert und mit FDK-Psets versehen
- 50 nicht mehr zutreffende Pset_BuildingElementProxyCommon entfernt
- 18 Typentitäten auf die FDK-Typklassen umklassiert
- 4 Sektorperimeter aus der Bauteilenthaltung gelöst
- 51 Ports an 25 Bauteilen, 26 Portverbindungen, davon 16 Ports im Steuernetz; 1 Einspeisung(en) als SOURCE, alles Verbundene SOURCEANDSINK
- 6 Sektoren als IfcSystem angelegt, davon 2 mit Sammelschienenfunktion, 4 Perimeterzonen versorgt
- 8 Schalterantriebssysteme als IfcSystem angelegt, 8 wirken auf ihren Schalter (IfcRelFlowControlElements)
- Wurzelsystem 'Bahnstrom 15 kV 16,7 Hz' (IfcDistributionSystem ELECTRICAL) über 6 Sektoren, direkte Mitglieder oberhalb der Sektoren: S_1; mit 4 Perimeterzonen im Projekt deklariert
- IfcElementAssembly TRACTION_SWITCHING_ASSEMBLY mit 38 Teilen, 38 Teile aus der direkten Geschossenthaltung genommen
- B1, B2 und B3 bestanden: jeder Sektor gespeist, jedes Schaltgerät zweipolig, keine Inseln

## Hinweise

- 'FD_Gruen:1' ist ein weiteres Vorkommnis von FD_Gruen (Zähler aus Inventor); es zählt als Teil von FD_Gruen. Sauberer wäre FD_Gruen_1
- 'F_2:2' ist ein weiteres Vorkommnis von F_2 (Zähler aus Inventor); es zählt als Teil von F_2. Sauberer wäre F_2_2
- 'FD_Gruen:2' ist ein weiteres Vorkommnis von FD_Gruen (Zähler aus Inventor); es zählt als Teil von FD_Gruen. Sauberer wäre FD_Gruen_2
- 'F_1:2' ist ein weiteres Vorkommnis von F_1 (Zähler aus Inventor); es zählt als Teil von F_1. Sauberer wäre F_1_2
- 'M_2:2' ist ein weiteres Vorkommnis von M_2 (Zähler aus Inventor); es zählt als Teil von M_2. Sauberer wäre M_2_2
- 'FD_Cyan:2' ist ein weiteres Vorkommnis von FD_Cyan (Zähler aus Inventor); es zählt als Teil von FD_Cyan. Sauberer wäre FD_Cyan_2
- 'FD_Blau:1' ist ein weiteres Vorkommnis von FD_Blau (Zähler aus Inventor); es zählt als Teil von FD_Blau. Sauberer wäre FD_Blau_1
- 'FD_Magenta:1' ist ein weiteres Vorkommnis von FD_Magenta (Zähler aus Inventor); es zählt als Teil von FD_Magenta. Sauberer wäre FD_Magenta_1
- 'M_1:2' ist ein weiteres Vorkommnis von M_1 (Zähler aus Inventor); es zählt als Teil von M_1. Sauberer wäre M_1_2
- 'FD_Cyan:1' ist ein weiteres Vorkommnis von FD_Cyan (Zähler aus Inventor); es zählt als Teil von FD_Cyan. Sauberer wäre FD_Cyan_1
- 2 Streckentrenner als IfcSwitchingDevice mit OBJ_FS_27_LO."Trennmesser eingebaut" = FALSE: ohne Trennmesser, keine Stellung, leitet nie
- Typ 'Fahrdraht-2' als 'Fahrdraht' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrdraht-3' als 'Fahrdraht' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrdraht-4' als 'Fahrdraht' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrdraht-5' als 'Fahrdraht' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor-2' als 'Fahrleitungssektor' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor-3' als 'Fahrleitungssektor' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor-4' als 'Fahrleitungssektor' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- Typ 'Fahrleitungssektor-2' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- Typ 'Fahrleitungssektor-3' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- Typ 'Fahrleitungssektor-4' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- 'FD_Magenta' gibt es im Modell nur in Stücken, die Ports hängen an FD_Magenta:1
- 'FD_Cyan' gibt es im Modell nur in Stücken, die Ports hängen an FD_Cyan:1
- 'FD_Gruen' gibt es im Modell nur in Stücken, die Ports hängen an FD_Gruen:1
- 'FD_Blau' gibt es im Modell nur in Stücken, die Ports hängen an FD_Blau:1
- Sektor SS_2: 2 Speisungen (S_6.in, S_7.in), von mehreren Seiten speisbar
- Sektor Cyan: Mitglieder aus dem Namen abgeleitet (FD_Cyan:2, FD_Cyan:1)
- Sektor Cyan: Perimeter 'FS_Cyan' versorgt, 2 Leiter darin referenziert
- Sektor Cyan: 2 Speisungen (S_3.out, S_7.out), von mehreren Seiten speisbar
- Sektor Magenta: Mitglieder aus dem Namen abgeleitet (FD_Magenta:1)
- Sektor Magenta: Perimeter 'FS_Magenta' versorgt, 1 Leiter darin referenziert
- Sektor Blau: Mitglieder aus dem Namen abgeleitet (FD_Blau:1)
- Sektor Blau: Perimeter 'FS_Blau' versorgt, 1 Leiter darin referenziert
- Sektor Gruen: Mitglieder aus dem Namen abgeleitet (FD_Gruen:1, FD_Gruen:2)
- Sektor Gruen: Perimeter 'FS_Gruen' versorgt, 2 Leiter darin referenziert
- Sektor Gruen: 2 Speisungen (S_4.out, S_6.out), von mehreren Seiten speisbar
- Antrieb S_1: Mitglieder aus dem Namen abgeleitet (MA_1, G_1)
- Antrieb S_2: Mitglieder aus dem Namen abgeleitet (MA_2, G_2)
- Antrieb S_3: Mitglieder aus dem Namen abgeleitet (MA_3, G_3)
- Antrieb S_4: Mitglieder aus dem Namen abgeleitet (MA_4, G_4)
- Antrieb S_5: Mitglieder aus dem Namen abgeleitet (MA_5, G_5)
- Antrieb S_6: Mitglieder aus dem Namen abgeleitet (MA_6, G_6)
- Antrieb S_7: Mitglieder aus dem Namen abgeleitet (MA_7, G_7)
- Antrieb S_8: Mitglieder aus dem Namen abgeleitet (MA_8, G_8)

Keine Warnungen. Das Modell trägt die Anlagenlogik vollständig.

# FDK-Mappingbericht

Quelle: `Schaltposten-Testanlage-1_P5_IFC4X3_ADD2.ifc`

## Durchgeführt

- 26 Bauteile umklassiert und mit FDK-Psets versehen
- 26 nicht mehr zutreffende Pset_BuildingElementProxyCommon entfernt
- 16 Typentitäten auf die FDK-Typklassen umklassiert
- 3 Sektorperimeter aus der Bauteilenthaltung gelöst
- 29 Ports an 15 Bauteilen, 14 Portverbindungen, davon 8 Ports im Steuernetz; 1 Einspeisung(en) als SOURCE, alles Verbundene SOURCEANDSINK
- 4 Sektoren als IfcSystem angelegt, davon 1 mit Sammelschienenfunktion, 3 Perimeterzonen versorgt
- 4 Schalterantriebssysteme als IfcSystem angelegt, 4 wirken auf ihren Schalter (IfcRelFlowControlElements)
- Wurzelsystem 'Bahnstrom 15 kV 16,7 Hz' (IfcDistributionSystem ELECTRICAL) über 4 Sektoren, direkte Mitglieder oberhalb der Sektoren: SPL_1, S_1; mit 3 Perimeterzonen im Projekt deklariert
- IfcElementAssembly TRACTION_SWITCHING_ASSEMBLY mit 18 Teilen, 18 Teile aus der direkten Geschossenthaltung genommen
- B1 bis B4 bestanden: jeder Sektor gespeist, jedes Schaltgerät zweipolig, keine Inseln, jeder Leiter in genau einem Sektor

## Hinweise

- 'FD_Gruen:1' ist ein weiteres Vorkommnis von FD_Gruen (Zähler aus Inventor); es zählt als Teil von FD_Gruen. Sauberer wäre FD_Gruen_1
- 'FD_Cyan:1' ist ein weiteres Vorkommnis von FD_Cyan (Zähler aus Inventor); es zählt als Teil von FD_Cyan. Sauberer wäre FD_Cyan_1
- 'M_1:2' ist ein weiteres Vorkommnis von M_1 (Zähler aus Inventor); es zählt als Teil von M_1. Sauberer wäre M_1_2
- 'FD_Magenta:1' ist ein weiteres Vorkommnis von FD_Magenta (Zähler aus Inventor); es zählt als Teil von FD_Magenta. Sauberer wäre FD_Magenta_1
- 1 Streckentrenner als IfcSwitchingDevice mit OBJ_FS_27_LO."Trennmesser eingebaut" = FALSE: ohne Trennmesser, keine Stellung, leitet nie
- Typ 'Fahrdraht-3' als 'Fahrdraht' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrdraht-4' als 'Fahrdraht' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor-2' als 'Fahrleitungssektor' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor-4' als 'Fahrleitungssektor' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Speiseleitung-1' als 'Speiseleitung' gelesen: das Zählsuffix stammt von einer Kopie in Inventor
- Typ 'Fahrleitungssektor' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- Typ 'Fahrleitungssektor-2' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- Typ 'Fahrleitungssektor-4' ist kein FDK-Objekt: IfcSpatialZone USERDEFINED mit ObjectType 'Sektorperimeter', ohne ObjectTypeID
- 'FD_Magenta' gibt es im Modell nur in Stücken, die Ports hängen an FD_Magenta:1
- 'FD_Cyan' gibt es im Modell nur in Stücken, die Ports hängen an FD_Cyan:1
- 'FD_Gruen' gibt es im Modell nur in Stücken, die Ports hängen an FD_Gruen:1
- Sektor Cyan: Mitglieder aus dem Namen abgeleitet (FD_Cyan:1)
- Sektor Cyan: Perimeter 'FS_Cyan' versorgt, 1 Leiter darin referenziert
- Sektor Magenta: Mitglieder aus dem Namen abgeleitet (FD_Magenta:1)
- Sektor Magenta: Perimeter 'FS_Magenta' versorgt, 1 Leiter darin referenziert
- Sektor Gruen: Mitglieder aus dem Namen abgeleitet (FD_Gruen:1)
- Sektor Gruen: Perimeter 'FS_Gruen' versorgt, 1 Leiter darin referenziert
- Antrieb S_1: Mitglieder aus dem Namen abgeleitet (MA_1, G_1)
- Antrieb S_2: Mitglieder aus dem Namen abgeleitet (MA_2, G_2)
- Antrieb S_3: Mitglieder aus dem Namen abgeleitet (MA_3, G_3)
- Antrieb S_4: Mitglieder aus dem Namen abgeleitet (MA_4, G_4)

## Warnungen

- Typ 'Fundament_neu' steht nicht in mapping.csv, bleibt IfcBuildingElementProxy

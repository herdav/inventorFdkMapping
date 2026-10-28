# Prüfbericht SBB FDK: Schaltposten Bahnstrom

Geprüft an: `Schaltposten SP 2`, 117 Objekte

19 von 21 Regeln erfüllt, 2 verletzt

## Jedes Bauteil trägt eine FDK-Objekttyp-ID: erfüllt (61 von 61)

Pset SBB-CFF-FFS.ObjectTypeID ist gesetzt und hat die Form OBJ_FS_<Nummer>. Der Sektorperimeter (IFCSPATIALZONE) und das Wurzelsystem (IFCDISTRIBUTIONSYSTEM) sind keine FDK-Objekte und tragen keine.

## Jedes Bauteil trägt einen FDK-Objekttypnamen: erfüllt (61 von 61)

Pset SBB-CFF-FFS.ObjectTypeName ist gesetzt.

## Jedes Bauteil trägt eine Bezeichnung: erfüllt (65 von 65)

Pset SBB-CFF-FFS_LO.Bezeichnung ist gesetzt; sie ist der Name, den die Anlage im Feld führt.

## Leistungsschalter (OBJ_FS_158): erfüllt (8 von 8)

Leistungsschalter wird als IFCSWITCHINGDEVICE, SWITCHDISCONNECTOR abgebildet, die Bezeichnung folgt dem Muster S_[0-9]+.

## Streckentrenner (OBJ_FS_27): erfüllt (2 von 2)

Streckentrenner wird nach Katalog als IFCSWITCHINGDEVICE, SWITCHDISCONNECTOR abgebildet und trägt in OBJ_FS_27_LO das Property "Trennmesser eingebaut" (IFCBOOLEAN); ohne Trennmesser hat er keine Stellung und leitet nie. Die Bezeichnung folgt dem Muster ST_<Schlüssel a>-<Schlüssel b> der beiden Sektoren.

## Speiseleitung (OBJ_FS_68): erfüllt (0 von 0)

Die Speiseleitung vom Unterwerk wird als IFCCABLESEGMENT, CONDUCTORSEGMENT abgebildet, die Bezeichnung folgt dem Muster SPL_[0-9]+. Ihr freier Port ist die Einspeisung der Anlage.

## Motorantrieb (OBJ_FS_56): erfüllt (8 von 8)

Motorantrieb wird als IFCACTUATOR, ELECTRICACTUATOR abgebildet, die Bezeichnung folgt dem Muster MA_[0-9]+.

## Gestänge (OBJ_FS_176): erfüllt (8 von 8)

Gestänge wird als IFCMECHANICALFASTENER abgebildet, die Bezeichnung folgt dem Muster G_[0-9]+.

## Mast (OBJ_FS_144): verletzt (2 von 4)

Mast wird als IFCCOLUMN abgebildet, die Bezeichnung folgt dem Muster M_[0-9]+.

- **M_2:2**: Property „SBB-CFF-FFS_LO“.„Bezeichnung“ ist Bezeichnung = M_2:2, erwartet Pattern M_[0-9]+
- **M_1:2**: Property „SBB-CFF-FFS_LO“.„Bezeichnung“ ist Bezeichnung = M_1:2, erwartet Pattern M_[0-9]+

## Fundament (OBJ_FS_2): verletzt (2 von 4)

Fundament wird als IFCFOOTING, PAD_FOOTING abgebildet, die Bezeichnung folgt dem Muster F_[0-9]+.

- **F_2:2**: Property „SBB-CFF-FFS_LO“.„Bezeichnung“ ist Bezeichnung = F_2:2, erwartet Pattern F_[0-9]+
- **F_1:2**: Property „SBB-CFF-FFS_LO“.„Bezeichnung“ ist Bezeichnung = F_1:2, erwartet Pattern F_[0-9]+

## Apparatekonsole (OBJ_FS_47): erfüllt (2 von 2)

Apparatekonsole wird als IFCDISCRETEACCESSORY, BRACKET abgebildet, die Bezeichnung folgt dem Muster QS_[0-9]+.

## Sammelschiene (OBJ_FS_89): erfüllt (2 von 2)

Sammelschiene wird als IFCCABLESEGMENT, BUSBARSEGMENT abgebildet, die Bezeichnung folgt dem Muster SS_[0-9]+.

## Fahrdraht (OBJ_FS_23): erfüllt (6 von 6)

Fahrdraht wird als IFCCABLESEGMENT, CONTACTWIRESEGMENT abgebildet, die Bezeichnung folgt dem Muster FD_<Schlüssel>; ein weiteres Stück desselben Sektors heisst FD_<Schlüssel>_2.

## Schalterschrank (OBJ_FS_60): erfüllt (2 von 2)

Schalterschrank wird als IFCDISTRIBUTIONBOARD, SWITCHBOARD abgebildet, die Bezeichnung folgt dem Muster SA_[0-9]+.

## Sektorperimeter (kein FDK-Objekt): erfüllt (4 von 4)

Der Perimeterkörper eines Sektors ist eine IFCSPATIALZONE mit USERDEFINED und ObjectType Sektorperimeter, ohne FDK-Objekttyp: die Fahrleitungszone des Katalogs (OBJ_FS_116) ist ein Wartungsperimeter über mehreren Sektoren, das Gegenteil. Die Bezeichnung folgt dem Muster FS_<Schlüssel> oder Sektor_<Schlüssel>.

## Sektor (OBJ_FS_86): erfüllt (6 von 6)

Sektor wird als IFCSYSTEM abgebildet, die Bezeichnung folgt dem Muster Sektor <Schlüssel>; der Sammelschienen-Sektor heisst nach seiner Schiene, Sektor SS_1.

## Schalterantriebssystem (OBJ_FS_175): erfüllt (8 von 8)

Schalterantriebssystem wird als IFCSYSTEM abgebildet, die Bezeichnung folgt dem Muster Schalterantriebssystem .+.

## Schaltposten (OBJ_FS_90): erfüllt (1 von 1)

Schaltposten wird als IFCELEMENTASSEMBLY, TRACTION_SWITCHING_ASSEMBLY abgebildet, die Bezeichnung folgt dem Muster Schaltposten .+.

## Sektor trägt eine Darstellungsfarbe: erfüllt (6 von 6)

Pset OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor" ist ein Hexwert wie #2E7A4F.

## Jeder Port nennt sein Netz und seine Flussrichtung: erfüllt (51 von 51)

IfcDistributionPort.SystemType ist ELECTRICAL oder CONTROL, ohne diese Angabe liesse sich die Steuerleitung nicht vom Leistungsweg trennen. FlowDirection ist SOURCEANDSINK an jedem verbundenen Port, weil bei 15 kV 16,7 Hz Leistung in beide Richtungen fliesst; nur die freien Enden tragen eine Richtung, SOURCE an der Einspeisung, SINK an einem Abgang.

## Ein Wurzelsystem über den Sektoren (kein FDK-Objekt): erfüllt (1 von 1)

Genau ein IFCDISTRIBUTIONSYSTEM mit ELECTRICAL fasst die Sektoren; der Katalog hat kein Fahrstrom-Objekt für die Gesamtanlage, die Sektoren brauchen einen Träger. Es ist über seinen Namen erkennbar, nicht über eine ObjectTypeID.

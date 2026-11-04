# Varianten

Ein Ordner pro Anlagentyp, die *Vorgabe* dieses Typs.  Die Anwendung und die
drei Pakete lesen ihre Konventionen von hier und nirgendwo sonst, und die
Anwendung schreibt nie in diese Ordner.

```
<name>/
  variant.yaml     Layernamen der Zeichnung, Bezeichnungen und Portnamen,
                   FDK-Objekttypen, Property Sets, Netze, Farben, die IDS
  mapping.csv      Revit-Typname; FDK-Objekttyp; IFC-Klasse; Typklasse;
                   PredefinedType; Rolle; schaltbar; Anmerkung
  <regeln>.ids     buildingSMART IDS 1.0 für die Prüfung in Schritt 3
```

`schaltposten` ist der SBB-Bahnstrom-Schaltposten nach FDK R17.0.0 und
zugleich die eingebaute Vorgabe der Pakete.  Ein weiterer Anlagentyp ist ein
weiterer Ordner; seine `variant.yaml` muss nur nennen, was anders ist.  Ein
Projekt wählt seine Variante beim Anlegen; der Name steht in `project.json`.

## Eine Variante im Projekt anpassen

Die Seite *Konfiguration* eines Projekts zeigt oben, welche Konfiguration
gilt, und darunter die Reiter `variant.yaml`, `mapping.csv` (als Tabelle),
`IDS` (mit ihren Regeln) und `Projektdateien`: `edits.json` und `plant.yaml`,
hier nur zum Lesen, bearbeitet in Schritt 1 und 2.  Die Dateien einer Vorgabe
sind zu sehen, aber gesperrt.

Ein Projekt, das etwas anderes braucht, rührt die Vorgabe nicht an.  Auf
seiner Seite *Konfiguration* kopiert `Im Projekt anpassen` die Dateien
`variant.yaml`, `mapping.csv` und die IDS nach `<projekt>/config/variant/`,
schreibt `based_on: <name>` oben in die Kopie, und von da an läuft das
Projekt mit dieser Kopie.  Alles, was die Kopie nicht selbst sagt (ein
Schlüssel, eine Datei), kommt aus der Vorgabe, auf der sie aufbaut; eine
Kopie darf also auf die abweichenden Zeilen reduziert sein.  Die Kopie wird
in der Anwendung bearbeitet, mit jedem Arbeitsstand des Projekts gesichert
und lässt sich wieder verwerfen (`Zurück zur Vorgabe`) oder als neuer Ordner
hier ablegen (`Als neue Vorgabe ablegen`), damit andere Projekte sie wählen
können.

Was die Abschnitte bedeuten, erklären die Kommentare in
[schaltposten/variant.yaml](schaltposten/variant.yaml).  Der dort unter
`mapping.catalogue` genannte FDK-Katalog ist Referenzmaterial und liegt nicht
im Repository.

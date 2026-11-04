"""
Die kurzen Beschreibungen hinter den Feldern des Ablaufdiagramms auf der
Startseite: was ein Feld ist, was dort geschieht, wohin seine Dateien gehen.
Ein Eintrag pro Feldschlüssel von app.flow; der Test der Startseite hält
beide im Gleichschritt.
"""

from __future__ import annotations

KIND_WORDS = {"variant": "Konfiguration", "input": "Eingabe", "step": "Schritt",
              "handover": "Übergabe an den nächsten Schritt", "output": "Ergebnis"}

DETAILS: dict[str, str] = {
    "variant": (
        "Die Variante beschreibt den Anlagentyp, hier den Bahnstrom-Schaltposten. variant.yaml "
        "legt fest, wie die Zeichnung aufgebaut ist (Layer, Farben), wie Bauteile und Ports "
        "heissen und welche FDK-Objekttypen und Property Sets das Mapping schreibt. mapping.csv "
        "ordnet jedem Revit-Typ einen FDK-Objekttyp und eine IFC-Klasse zu, die IDS enthält die "
        "Prüfregeln von Schritt 3.\n\n"
        "Alle drei Schritte lesen hier. Die Vorgabe unter variants/ bleibt unverändert; ein "
        "Projekt kann auf der Seite Konfiguration eine eigene Kopie anpassen."),
    "input:schema": (
        "Das einpolige Anlagenschema des Schaltpostens, als DXF gespeichert. Schritt 1 liest "
        "daraus die Sammelschienen, die Schalter und Streckentrenner (Blöcke auf eigenen Layern), "
        "die Sektoren (ein Layer je Sektor, seine Farbe wird die Darstellungsfarbe) und die "
        "Einspeisung.\n\n"
        "Die Datei wird beim Anlegen des Projekts nach input/ kopiert; das Original bleibt, wo es ist."),
    "input:mapping": (
        "Das 3D-Modell des Schaltpostens aus Revit, exportiert als IFC 4.3 (Schema IFC4X3_ADD2). "
        "Es bringt die Geometrie, die Typnamen und die Namen der Bauteile mit, aber noch keine "
        "Zuordnung zum Fachdatenkatalog, keine Ports und keine Sektoren; die ergänzt Schritt 2.\n\n"
        "Auch diese Datei wird nach input/ kopiert."),
    "step:schema": (
        "Liest die Zeichnung und leitet daraus die Topologie ab: welche Schalter an welcher "
        "Sammelschiene hängen, welchen Sektor jeder speist, wo die Einspeisung ist und wo "
        "Streckentrenner zwei Sektoren trennen. Die Zeichnung lässt sich schalten, um das "
        "Ergebnis zu prüfen.\n\n"
        "Was die Zeichnung nicht eindeutig sagt, wird von Hand gesetzt; diese Setzungen liegen in "
        "config/edits.json und bleiben beim erneuten Lesen erhalten. Am Ende schreibt der Schritt "
        "die plant.yaml."),
    "handover:schema": (
        "Die Anlagenkonfiguration, die Schritt 1 schreibt und Schritt 2 liest: Einspeisung, "
        "Verbindungen zwischen den Ports, Grundstellung der Schaltgeräte, Sektoren mit Farbe und "
        "Speisepunkt, dazu Steuernetz, Antriebe und Baugruppe.\n\n"
        "Sie liegt unter config/plant.yaml und lässt sich in Schritt 2 von Hand bearbeiten."),
    "step:mapping": (
        "Reichert das Revit-Modell nach dem SBB-Fachdatenkatalog an. Über mapping.csv bekommt "
        "jedes Bauteil seinen FDK-Objekttyp, seine IFC-Klasse und seine Property Sets; aus der "
        "plant.yaml entstehen Ports und Verbindungen, die Sektoren als Systeme, die "
        "Antriebssysteme und die Baugruppe.\n\n"
        "Hier lässt sich die plant.yaml nachbearbeiten und das Modell nach Typen durchsehen. Ein "
        "Probelauf zeigt, was geschähe, ohne Dateien zu schreiben."),
    "handover:mapping": (
        "Das angereicherte Modell <Name>_fdk.ifc mit FDK-Properties, Ports, Verbindungen und "
        "Systemen, das Schritt 3 liest. Daneben model.json: derselbe Graph in knapper Form, mit "
        "der Grundstellung der Schalter, die das IFC selbst nicht speichern kann.\n\n"
        "Beide liegen unter out/mapping/."),
    "step:simulation": (
        "Zeigt das angereicherte Modell in 3D. Ein Klick auf ein Schaltgerät öffnet oder "
        "schliesst es; Teile unter Spannung erscheinen in der Farbe ihres Sektors, spannungsfreie "
        "grau. Die Logiktabelle listet alle Kombinationen der Schalterstellungen.\n\n"
        "Dazu die Prüfung des Modells gegen die IDS, Regel für Regel, mit einem Bericht, der die "
        "verletzenden Objekte nennt. Die IDS ist die der Variante oder eine eigene des Projekts."),
    "output:schema": (
        "Die Nebenprodukte von Schritt 1 unter out/schema/: schema.json mit der abgeleiteten "
        "Topologie, schema.svg als Bild des Schemas in Grundstellung und bericht.md mit allen "
        "Hinweisen und offenen Punkten. Sie dienen der Dokumentation; weiter verwendet wird nur "
        "die plant.yaml."),
    "output:mapping": (
        "Der Bericht des Mappings unter out/mapping/bericht.md: welche Bauteile welchem "
        "Objekttyp zugeordnet wurden, was angelegt wurde, und Warnungen zu Bauteilen, die der "
        "Katalog nicht kennt oder die nicht zur plant.yaml passen."),
    "output:simulation": (
        "Unter out/simulation/: pruefbericht.md und pruefung.json mit dem Ergebnis jeder Regel "
        "der IDS, szenario.json mit den zuletzt gesetzten Schalterstellungen und der gewählten "
        "Ansicht, auf Wunsch die 3D-Ansicht als PNG-Bild.\n\n"
        "Der Schritt gilt als erledigt, sobald die Prüfung am eigenen Modell des Projekts gelaufen ist."),
}

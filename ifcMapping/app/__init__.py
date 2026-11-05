"""
app — die Desktop-Anwendung ifcMapping: ein Fenster, mehrere Projekte, drei
Schritte pro Projekt.

    main.py         startet die Anwendung
    window.py       das Hauptfenster: Startseite plus ein Reiter pro offenem Projekt
    startpage.py    oben das Ablaufdiagramm, unten die Projekte auf der Platte, jedes
                    mit dem Vorschaubild, das Schritt 3 hinterlässt
    flow.py         das Ablaufdiagramm: Schritte, Eingaben, Übergaben, Ergebnisse;
                    ein Klick auf ein Feld öffnet seine Beschreibung
    flowtexts.py    die kurzen Beschreibungen hinter diesen Feldern
    projectview.py  ein Projekt: links Schrittkarten und Verlauf, rechts der
                    aktuelle Schritt
    steps/          die drei Schrittseiten (Schema, Mapping, Simulation)
    config/         die Seite Konfiguration, die Kopie der Variante, die IDS von Schritt 3
    help/           die Hilfe: die Dokumente als Baum und Text wie auf GitHub, F1
    project.py      Project: Ordneraufbau, Eingaben, Schrittstatus, project.json
    history.py      Stände eines Projekts («Arbeitsstände»): wiederherstellen und aufräumen
    workspace.py    zuletzt geöffnete Projekte
    widgets.py      Kopf, Pfadzeilen, Schrittkarten, Verlaufsbereich
    dialogs.py      neues Projekt, neue Vorgabe, Name eines Stands, Stände aufräumen
"""

# Was «Über ifcMapping» zeigt
__version__ = "1.0.0"
DATED = "11.12.2026"
AUTHOR = "David Herren"
REPOSITORY = "github.com/herdav/inventorFdkMapping"

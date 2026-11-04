"""
common — das Wenige, das alle Schritte von ifcMapping teilen.

    report.py     Report: sammelt Schritte, Hinweise, Warnungen und Fehler und meldet sie laufend
    variant.py    Variant: die Konventionen eines Anlagentyps, gelesen aus variant.yaml
    theme.py      die beiden Themes (Dunkel, Hell), die Statusfarben und der Wechsel zur Laufzeit
    stylesheet.py das Stylesheet aller Fenster, aus den Farben eines Themes gebaut
    winframe.py   die Fensterrahmen unter Windows: Titelleiste nach Theme, eckige Ecken
    translation.py die eigenen Texte von Qt (Knöpfe, Kontextmenüs) auf Deutsch
    names.py      Bezeichnungen, wie Inventor sie übergibt (gezählte Stücke)
    graph.py      Adjazenzliste und -matrix einer Kantenmenge
    graphview.py  GraphView: der Reiter «Graph» in Schritt 1 und 2
    editor.py     TextFileEditor: Texteditor mit Prüfung vor dem Speichern
    widgets.py    kleine Qt-Bausteine, die mehrere Fenster brauchen
    wheel.py      das Mausrad über Auswahlfeldern und Reitern rollt, was darum liegt
"""

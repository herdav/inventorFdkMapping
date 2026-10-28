"""
Die Qt-Seite von fdkMapping.

    worker.py         das Mapping läuft neben dem UI-Thread und meldet seinen Bericht laufend
    yamledit.py       ein kleiner Editor für plant.yaml mit Syntaxprüfung und Speichern
    panel.py          MappingPanel: Bedienung, Bericht, plant.yaml-Editor,
                      genutzt vom eigenständigen Fenster und von der IFCMapping-App
    modeltree.py      ModelTree: das Eingangs-IFC als Baum, für die Fehlersuche
    modeljsonview.py  ModelJsonView: die geschriebene model.json, roh und als Graph
    window.py         das eigenständige Fenster um MappingPanel
"""

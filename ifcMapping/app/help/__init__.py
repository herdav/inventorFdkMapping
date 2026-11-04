"""
Die Hilfe: die Markdown-Dokumente der Anwendung in einem eigenen Fenster,
links als Baum aus Dokumenten und Kapiteln, rechts der Text, wie GitHub ihn zeigt.

    docs.py      welche Dokumente, ihre Kapitel und Anker, wohin ein Link führt,
                 welches Dokument F1 auf welcher Seite öffnet
    render.py    ein Dokument als HTML-Seite
    style.py     das Stylesheet dieser Seiten, aus den Farben des Themes
    view.py      die Seite im Fenster (QtWebEngine): Links, Anker, Suche, Theme
    findbar.py   die Suchleiste über dem Text (Strg+F)
    window.py    das Fenster, eines pro Anwendung: show_help()

Nur docs.py lädt die App beim Start; die übrigen Module und mit ihnen
QtWebEngine und markdown-it erst, wenn die Hilfe zum ersten Mal aufgeht.
"""

Imports System.Xml.Linq

' =====================================================================================
' ToolEntry / ToolCatalog - der Werkzeugkatalog aus Tools.xml
' -------------------------------------------------------------------------------------
' Ein neues Werkzeug hinzuzufuegen heisst: eine Regeldatei in den Ordner "Rules"
' legen und eine Zeile in Tools.xml ergaenzen. Kein Neubau des Add-Ins noetig.
' =====================================================================================

Friend Class ToolEntry
    Public Property RuleName As String = ""          ' Name der externen iLogic-Regel, ohne Endung
    Public Property DisplayName As String = ""       ' Beschriftung der Schaltflaeche
    Public Property ToolTip As String = ""
    Public Property Description As String = ""
    Public Property RibbonName As String = "Assembly"  ' Assembly, Part, Drawing, ZeroDoc
    Public Property PanelName As String = "Aufbereitung"
    Public Property AppliesTo As String = "Assembly"   ' Assembly, Part, Any

    ' Prueft, ob das Werkzeug zum aktiven Dokument passt. Verhindert, dass eine
    ' Baugruppenregel auf einer Zeichnung gestartet wird.
    Public Function Matches(ByVal doc As Inventor.Document) As Boolean
        If doc Is Nothing Then Return False
        Select Case AppliesTo.Trim().ToLowerInvariant()
            Case "any", ""
                Return True
            Case "part"
                Return doc.DocumentType = Inventor.DocumentTypeEnum.kPartDocumentObject
            Case "drawing"
                Return doc.DocumentType = Inventor.DocumentTypeEnum.kDrawingDocumentObject
            Case Else
                Return doc.DocumentType = Inventor.DocumentTypeEnum.kAssemblyDocumentObject
        End Select
    End Function
End Class

Friend Class ToolCatalog

    Public Property TabName As String = "BIM"
    Public Property RulesFolder As String = ""       ' leer = Ordner "Rules" neben der DLL
    Public ReadOnly Property Tools As New List(Of ToolEntry)

    ' Ein leerer Katalog, wenn Tools.xml fehlt oder nicht lesbar ist.
    Public Shared Function Empty() As ToolCatalog
        Return New ToolCatalog()
    End Function

    ' Liest Tools.xml; fehlende Angaben bekommen ihre Vorgaben.
    Public Shared Function Load(ByVal path As String) As ToolCatalog
        Dim catalog As New ToolCatalog()

        If Not System.IO.File.Exists(path) Then
            AddInLog.Write("WARNUNG: Tools.xml nicht gefunden unter " & path)
            Return catalog
        End If

        Dim doc As XDocument = XDocument.Load(path)
        Dim root As XElement = doc.Root
        If root Is Nothing Then Return catalog

        Dim settings As XElement = root.Element("Settings")
        If settings IsNot Nothing Then
            catalog.TabName = ReadValue(settings, "TabName", catalog.TabName)
            catalog.RulesFolder = ReadValue(settings, "RulesFolder", "")
        End If

        Dim toolsNode As XElement = root.Element("Tools")
        If toolsNode Is Nothing Then Return catalog

        For Each el As XElement In toolsNode.Elements("Tool")
            Dim entry As New ToolEntry()
            entry.RuleName = ReadAttr(el, "rule", "")
            If String.IsNullOrWhiteSpace(entry.RuleName) Then
                AddInLog.Write("WARNUNG: Werkzeug ohne Regelnamen uebersprungen.")
                Continue For
            End If
            entry.DisplayName = ReadAttr(el, "name", entry.RuleName)
            entry.ToolTip = ReadAttr(el, "tooltip", entry.DisplayName)
            entry.Description = ReadAttr(el, "description", entry.ToolTip)
            entry.RibbonName = ReadAttr(el, "ribbon", "Assembly")
            entry.PanelName = ReadAttr(el, "panel", "Aufbereitung")
            entry.AppliesTo = ReadAttr(el, "appliesTo", entry.RibbonName)
            catalog.Tools.Add(entry)
        Next

        Return catalog
    End Function

    ' Menuebaender in der Reihenfolge, in der sie in Tools.xml vorkommen.
    Public Function RibbonNames() As List(Of String)
        Dim names As New List(Of String)
        For Each t As ToolEntry In Tools
            If Not names.Contains(t.RibbonName, StringComparer.OrdinalIgnoreCase) Then
                names.Add(t.RibbonName)
            End If
        Next
        Return names
    End Function

    ' Die Gruppennamen eines Menuebands, in der Reihenfolge des Katalogs.
    Public Function PanelNames(ByVal ribbonName As String) As List(Of String)
        Dim names As New List(Of String)
        For Each t As ToolEntry In Tools
            If String.Equals(t.RibbonName, ribbonName, StringComparison.OrdinalIgnoreCase) Then
                If Not names.Contains(t.PanelName, StringComparer.OrdinalIgnoreCase) Then
                    names.Add(t.PanelName)
                End If
            End If
        Next
        Return names
    End Function

    ' Die Werkzeuge einer Gruppe in einem Menueband.
    Public Function ToolsIn(ByVal ribbonName As String, ByVal panelName As String) As List(Of ToolEntry)
        Dim result As New List(Of ToolEntry)
        For Each t As ToolEntry In Tools
            If String.Equals(t.RibbonName, ribbonName, StringComparison.OrdinalIgnoreCase) AndAlso
               String.Equals(t.PanelName, panelName, StringComparison.OrdinalIgnoreCase) Then
                result.Add(t)
            End If
        Next
        Return result
    End Function

    ' Ein Attribut des Elements, getrimmt; leer oder fehlend ergibt fallback.
    Private Shared Function ReadAttr(ByVal el As XElement, ByVal name As String, ByVal fallback As String) As String
        Dim a As XAttribute = el.Attribute(name)
        If a Is Nothing OrElse String.IsNullOrWhiteSpace(a.Value) Then Return fallback
        Return a.Value.Trim()
    End Function

    ' Der Text eines Kindelements, getrimmt; leer oder fehlend ergibt fallback.
    Private Shared Function ReadValue(ByVal parent As XElement, ByVal name As String, ByVal fallback As String) As String
        Dim el As XElement = parent.Element(name)
        If el Is Nothing OrElse String.IsNullOrWhiteSpace(el.Value) Then Return fallback
        Return el.Value.Trim()
    End Function

End Class

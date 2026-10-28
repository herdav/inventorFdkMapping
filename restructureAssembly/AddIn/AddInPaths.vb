Imports System.IO

' =====================================================================================
' AddInPaths - wo das Add-In seine Dateien sucht
' -------------------------------------------------------------------------------------
' Erwartetes Layout im Auslieferungsordner (lokal oder auf dem Netzlaufwerk):
'
'   <Ordner>\InventorBimToolkit.dll
'   <Ordner>\Tools.xml
'   <Ordner>\Rules\BIM_Flatten.iLogicVb
'
' Alles wird relativ zur DLL aufgeloest. Damit funktioniert derselbe Ordner lokal wie
' im Netz, ohne dass Pfade angepasst werden muessen.
' =====================================================================================
Friend Module AddInPaths

    ' Der Ordner, in dem die DLL des Add-Ins liegt.
    Public ReadOnly Property AddInFolder As String
        Get
            Dim location As String = GetType(StandardAddInServer).Assembly.Location
            If String.IsNullOrEmpty(location) Then Return AppContext.BaseDirectory
            Return Path.GetDirectoryName(location)
        End Get
    End Property

    ' Der Werkzeugkatalog Tools.xml neben der DLL.
    Public ReadOnly Property CatalogFile As String
        Get
            Return Path.Combine(AddInFolder, "Tools.xml")
        End Get
    End Property

    ' Leere Angabe in Tools.xml = Ordner "Rules" neben der DLL.
    ' Relative Angabe wird gegen den DLL-Ordner aufgeloest, absolute unveraendert genutzt.
    Public Function ResolveRulesFolder(ByVal configured As String) As String
        If String.IsNullOrWhiteSpace(configured) Then
            Return Path.Combine(AddInFolder, "Rules")
        End If
        If Path.IsPathRooted(configured) Then
            Return configured
        End If
        Return Path.GetFullPath(Path.Combine(AddInFolder, configured))
    End Function

End Module

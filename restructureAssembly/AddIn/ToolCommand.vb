Imports Inventor

' =====================================================================================
' ToolCommand - verbindet eine Schaltflaeche mit ihrem Werkzeug
' -------------------------------------------------------------------------------------
' Warum eine eigene Klasse: das Ereignis OnExecute liefert keine Auskunft darueber,
' welche Schaltflaeche geklickt wurde. Jede Schaltflaeche bekommt deshalb ihr eigenes
' Objekt, das den Bezug zum Werkzeug haelt.
'
' Wichtig: diese Objekte muessen im Add-In gespeichert bleiben. Ohne eine gehaltene
' Referenz raeumt der Speicherbereiniger sie ab und die Schaltflaeche reagiert nicht mehr.
' =====================================================================================
Friend Class ToolCommand

    Private ReadOnly definition As ButtonDefinition
    Private ReadOnly tool As ToolEntry
    Private ReadOnly runner As RuleRunner
    Private attached As Boolean = False

    Public Sub New(ByVal buttonDefinition As ButtonDefinition,
                   ByVal toolEntry As ToolEntry,
                   ByVal ruleRunner As RuleRunner)
        definition = buttonDefinition
        tool = toolEntry
        runner = ruleRunner
        AddHandler definition.OnExecute, AddressOf OnExecute
        attached = True
    End Sub

    Private Sub OnExecute(ByVal context As NameValueMap)
        Try
            runner.Run(tool)
        Catch ex As Exception
            AddInLog.Write("FEHLER beim Ausfuehren von '" & tool.DisplayName & "': " & ex.ToString())
        End Try
    End Sub

    Public Sub Detach()
        If Not attached Then Return
        Try
            RemoveHandler definition.OnExecute, AddressOf OnExecute
        Catch
        End Try
        attached = False
    End Sub

End Class

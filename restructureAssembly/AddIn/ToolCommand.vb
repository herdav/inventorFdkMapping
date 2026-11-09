Imports Inventor

' =====================================================================================
' ToolCommand: verbindet eine Schaltflaeche mit ihrem Werkzeug
' -------------------------------------------------------------------------------------
' Eigene Klasse, weil das Ereignis OnExecute nicht verraet, welche Schaltflaeche geklickt
' wurde. Darum bekommt jede Schaltflaeche ein eigenes Objekt mit dem Bezug zum Werkzeug.
'
' Wichtig: das Add-In muss diese Objekte halten. Sonst raeumt der Speicherbereiniger sie
' ab. Die Schaltflaeche reagiert dann nicht mehr.
' =====================================================================================
Friend Class ToolCommand

    Private ReadOnly definition As ButtonDefinition
    Private ReadOnly tool As ToolEntry
    Private ReadOnly runner As RuleRunner
    Private attached As Boolean = False

    ' Verbindet die Schaltflaeche mit dem Werkzeug und meldet sich fuer ihr Klickereignis an.
    Public Sub New(ByVal buttonDefinition As ButtonDefinition,
                   ByVal toolEntry As ToolEntry,
                   ByVal ruleRunner As RuleRunner)
        definition = buttonDefinition
        tool = toolEntry
        runner = ruleRunner
        AddHandler definition.OnExecute, AddressOf OnExecute
        attached = True
    End Sub

    ' Ein Klick auf die Schaltflaeche startet die Regel des Werkzeugs.
    Private Sub OnExecute(ByVal context As NameValueMap)
        Try
            runner.Run(tool)
        Catch ex As Exception
            AddInLog.Write("FEHLER beim Ausfuehren von '" & tool.DisplayName & "': " & ex.ToString())
        End Try
    End Sub

    ' Meldet sich vom Klickereignis ab, beim Entladen des Add-Ins.
    Public Sub Detach()
        If Not attached Then Return
        Try
            RemoveHandler definition.OnExecute, AddressOf OnExecute
        Catch
        End Try
        attached = False
    End Sub

End Class

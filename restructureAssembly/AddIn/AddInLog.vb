Imports System.IO

' =====================================================================================
' AddInLog - Protokoll der Add-In-Ebene
' -------------------------------------------------------------------------------------
' Bewusst getrennt vom Protokoll der Regeln. Hier steht, was beim Laden, beim Aufbau
' des Menuebands und beim Starten einer Regel passiert. Was die Regel selbst tut,
' protokolliert die Regel neben ihrer Zieldatei.
'
' Ablage im Temp-Verzeichnis des Benutzers: das Add-In kann im Netz liegen und dort
' keine Schreibrechte haben.
' =====================================================================================
Friend Module AddInLog

    Private ReadOnly gate As New Object()
    Private logPath As String = Nothing
    Private failed As Boolean = False

    ' Pfad der Protokolldatei im Temp-Ordner, beim ersten Zugriff festgelegt.
    Private ReadOnly Property Target As String
        Get
            If logPath Is Nothing Then
                logPath = Path.Combine(Path.GetTempPath(), "InventorBimToolkit.log")
            End If
            Return logPath
        End Get
    End Property

    ' Schreibt eine Zeile mit Zeitstempel ins Protokoll und in den Trace.
    Public Sub Write(ByVal message As String)
        If failed Then Return
        Dim line As String = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") & "  " & message
        SyncLock gate
            Try
                File.AppendAllText(Target, line & Environment.NewLine)
            Catch
                ' Einmal fehlgeschlagen reicht: danach still weiterlaufen, damit das
                ' Add-In nicht wegen des Protokolls stehen bleibt.
                failed = True
            End Try
        End SyncLock
        System.Diagnostics.Trace.WriteLine("[BimToolkit] " & message)
    End Sub

    ' Der Pfad der Protokolldatei, fuer Meldungen an den Benutzer.
    Public ReadOnly Property FilePath As String
        Get
            Return Target
        End Get
    End Property

End Module

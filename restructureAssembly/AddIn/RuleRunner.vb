Imports System.Reflection
Imports Inventor
Imports WF = System.Windows.Forms

' =====================================================================================
' RuleRunner - startet externe iLogic-Regeln
' -------------------------------------------------------------------------------------
' Der Zugriff auf iLogic laeuft bewusst ueber spaete Bindung (Reflection) statt ueber
' einen Verweis auf die iLogic-Assemblies. Grund: diese Assemblies liegen nicht in den
' oeffentlichen Verzeichnissen und aendern sich zwischen Inventor-Fassungen. Mit spaeter
' Bindung laeuft dasselbe Add-In ohne Neubau auch nach einem Versionswechsel.
' =====================================================================================
Friend Class RuleRunner

    ' Feste Kennung des iLogic-Add-Ins. Seit vielen Versionen unveraendert.
    Private Const ILogicAddInId As String = "{3BDD8D79-2179-4B11-8A5A-257B1C0263AC}"

    Private ReadOnly app As Inventor.Application

    ' Merkt sich die Inventor-Anwendung, in der die Regeln laufen.
    Public Sub New(ByVal inventorApp As Inventor.Application)
        app = inventorApp
    End Sub

    ' ---------------------------------------------------------------------------------
    ' Startet die Regel eines Werkzeugs auf dem aktiven Dokument.
    Public Sub Run(ByVal tool As ToolEntry)
        Dim doc As Document = Nothing
        Try
            doc = app.ActiveDocument
        Catch
        End Try

        If doc Is Nothing Then
            Warn("Bitte zuerst ein Dokument oeffnen.")
            Return
        End If

        If Not tool.Matches(doc) Then
            Warn("'" & tool.DisplayName & "' erwartet ein anderes Dokument (" & tool.AppliesTo & ").")
            Return
        End If

        Dim automation As Object = GetILogicAutomation()
        If automation Is Nothing Then
            Warn("iLogic ist nicht verfuegbar. Bitte das iLogic-Add-In in Inventor aktivieren.")
            Return
        End If

        AddInLog.Write("Starte Regel '" & tool.RuleName & "' auf " & doc.DisplayName)
        Try
            automation.GetType().InvokeMember(
                "RunExternalRule",
                BindingFlags.InvokeMethod,
                Nothing,
                automation,
                New Object() {doc, tool.RuleName})
            AddInLog.Write("Regel '" & tool.RuleName & "' beendet.")
        Catch ex As Exception
            Dim inner As String = If(ex.InnerException Is Nothing, ex.Message, ex.InnerException.Message)
            AddInLog.Write("FEHLER in Regel '" & tool.RuleName & "': " & ex.ToString())
            Warn("Die Regel '" & tool.RuleName & "' konnte nicht ausgefuehrt werden." & vbCrLf & vbCrLf &
                 inner & vbCrLf & vbCrLf &
                 "Pruefen: liegt die Datei " & tool.RuleName & ".iLogicVb im Regelordner und ist " &
                 "dieser Ordner unter Extras > iLogic als externes Regelverzeichnis eingetragen?")
        End Try
    End Sub

    ' ---------------------------------------------------------------------------------
    ' Meldet den mitgelieferten Regelordner bei iLogic an, damit die Regeln ohne
    ' manuelle Einrichtung gefunden werden. Raeumt dabei auch Eintraege auf, die nicht
    ' mehr existieren (z.B. nach einem Projektumzug) - sonst meldet iLogic bei jedem
    ' Start einen Fehler fuer den verwaisten alten Pfad. Schlaegt das fehl, bleibt der
    ' Weg ueber Extras > Optionen > iLogic offen - deshalb nur Protokoll, keine
    ' Fehlermeldung an den Anwender.
    Public Sub EnsureRuleDirectory(ByVal folder As String)
        If String.IsNullOrWhiteSpace(folder) OrElse Not System.IO.Directory.Exists(folder) Then
            AddInLog.Write("HINWEIS: Regelordner nicht vorhanden: " & folder)
            Return
        End If

        Try
            Dim automation As Object = GetILogicAutomation()
            If automation Is Nothing Then
                AddInLog.Write("HINWEIS: iLogic nicht verfuegbar, Regelordner nicht angemeldet.")
                Return
            End If

            Dim fileOptions As Object = automation.GetType().InvokeMember(
                "FileOptions", BindingFlags.GetProperty, Nothing, automation, Nothing)

            Dim current As String() = TryCast(fileOptions.GetType().InvokeMember(
                "ExternalRuleDirectories", BindingFlags.GetProperty, Nothing, fileOptions, Nothing), String())

            Dim wanted As String = folder.TrimEnd(System.IO.Path.DirectorySeparatorChar)

            ' Nur noch existierende Verzeichnisse behalten, Dubletten verwerfen.
            Dim list As New List(Of String)
            Dim removed As New List(Of String)
            If current IsNot Nothing Then
                For Each d As String In current
                    Dim trimmed As String = If(d, "").TrimEnd(System.IO.Path.DirectorySeparatorChar)
                    If String.IsNullOrWhiteSpace(trimmed) Then Continue For
                    If Not System.IO.Directory.Exists(trimmed) Then
                        removed.Add(trimmed)
                        Continue For
                    End If
                    If Not list.Contains(trimmed, StringComparer.OrdinalIgnoreCase) Then
                        list.Add(trimmed)
                    End If
                Next
            End If

            Dim alreadyPresent As Boolean = list.Contains(wanted, StringComparer.OrdinalIgnoreCase)
            If Not alreadyPresent Then list.Add(wanted)

            Dim changed As Boolean = removed.Count > 0 OrElse Not alreadyPresent
            If Not changed Then
                AddInLog.Write("Regelordner war bereits angemeldet: " & wanted)
                Return
            End If

            fileOptions.GetType().InvokeMember(
                "ExternalRuleDirectories", BindingFlags.SetProperty, Nothing, fileOptions,
                New Object() {list.ToArray()})

            For Each r As String In removed
                AddInLog.Write("Verwaisten Regelordner entfernt: " & r)
            Next
            AddInLog.Write("Regelordner bei iLogic angemeldet: " & wanted)

        Catch ex As Exception
            AddInLog.Write("HINWEIS: Regelordner konnte nicht automatisch angemeldet werden: " & ex.Message)
        End Try
    End Sub

    ' ---------------------------------------------------------------------------------
    Private Function GetILogicAutomation() As Object
        Try
            Dim addIn As ApplicationAddIn = app.ApplicationAddIns.ItemById(ILogicAddInId)
            If addIn Is Nothing Then Return Nothing
            If Not addIn.Activated Then addIn.Activate()
            Return addIn.Automation
        Catch ex As Exception
            AddInLog.Write("FEHLER beim Zugriff auf iLogic: " & ex.Message)
            Return Nothing
        End Try
    End Function

    ' Ein Hinweis an den Benutzer in einem einfachen Meldungsfenster.
    Private Shared Sub Warn(ByVal message As String)
        WF.MessageBox.Show(message, "BIM Toolkit",
                           WF.MessageBoxButtons.OK, WF.MessageBoxIcon.Information)
    End Sub

End Class

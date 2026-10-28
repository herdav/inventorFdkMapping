Imports System.Runtime.InteropServices
Imports Inventor

' =====================================================================================
' StandardAddInServer - Einstiegspunkt des Add-Ins
' -------------------------------------------------------------------------------------
' Inventor laedt diese Klasse ueber die Manifestdatei (.addin) anhand der ClassId.
' Aufgaben:
'   1. Werkzeugkatalog aus Tools.xml lesen
'   2. Regelordner bei iLogic anmelden
'   3. Registerkarte, Gruppen und Schaltflaechen im Menueband aufbauen
'
' Bewusst NICHT Aufgabe dieser Klasse: die fachliche Arbeit. Jede Schaltflaeche
' startet eine externe iLogic-Regel. Dadurch bleibt der Fachcode Text und laesst
' sich ohne Entwicklungsumgebung aendern.
' =====================================================================================
<ProgId("InventorBimToolkit.StandardAddInServer")>
<Guid("2E07AD6A-73D6-436C-A580-4AEDAD27F450")>
<ComVisible(True)>
Public Class StandardAddInServer
    Implements Inventor.ApplicationAddInServer

    ' Muss mit der ClientId in der Manifestdatei uebereinstimmen. Inventor ordnet
    ' darueber alle vom Add-In erzeugten Bedienelemente zu.
    Friend Const ClientId As String = "{541F8B01-31C6-4D29-B854-9C00F531B5BE}"

    Private inventorApp As Inventor.Application
    Private catalog As ToolCatalog
    Private runner As RuleRunner
    Private ReadOnly commands As New List(Of ToolCommand)
    Private ReadOnly createdTabs As New List(Of RibbonTab)

    ' ---------------------------------------------------------------------------------
    Public Sub Activate(ByVal addInSiteObject As ApplicationAddInSite,
                        ByVal firstTime As Boolean) Implements ApplicationAddInServer.Activate

        inventorApp = addInSiteObject.Application

        AddInLog.Write("=== Add-In aktiviert === erster Start: " & firstTime)
        AddInLog.Write("Programmordner: " & AddInPaths.AddInFolder)

        Try
            catalog = ToolCatalog.Load(AddInPaths.CatalogFile)
            AddInLog.Write("Katalog gelesen: " & catalog.Tools.Count & " Werkzeuge.")
        Catch ex As Exception
            AddInLog.Write("FEHLER beim Lesen von Tools.xml: " & ex.Message)
            catalog = ToolCatalog.Empty()
        End Try

        runner = New RuleRunner(inventorApp)
        runner.EnsureRuleDirectory(AddInPaths.ResolveRulesFolder(catalog.RulesFolder))

        Try
            BuildRibbon()
        Catch ex As Exception
            AddInLog.Write("FEHLER beim Aufbau des Menuebands: " & ex.ToString())
        End Try
    End Sub

    ' ---------------------------------------------------------------------------------
    Public Sub Deactivate() Implements ApplicationAddInServer.Deactivate
        AddInLog.Write("=== Add-In deaktiviert ===")

        For Each cmd As ToolCommand In commands
            cmd.Detach()
        Next
        commands.Clear()

        ' Die Registerkarte wieder entfernen, damit ein Neuladen keine Dublette erzeugt.
        For Each tab As RibbonTab In createdTabs
            Try
                tab.Delete()
            Catch
            End Try
        Next
        createdTabs.Clear()

        catalog = Nothing
        runner = Nothing
        inventorApp = Nothing

        GC.Collect()
        GC.WaitForPendingFinalizers()
    End Sub

    ' Veralteter Rueckruf aus alten Inventor-Fassungen. Bleibt leer.
    Public Sub ExecuteCommand(ByVal commandID As Integer) Implements ApplicationAddInServer.ExecuteCommand
    End Sub

    ' Kein Automatisierungsobjekt nach aussen.
    Public ReadOnly Property Automation As Object Implements ApplicationAddInServer.Automation
        Get
            Return Nothing
        End Get
    End Property

    ' ---------------------------------------------------------------------------------
    ' Menueband
    ' ---------------------------------------------------------------------------------
    ' Aufbau: je Menueband (Assembly, Part, ...) eine Registerkarte, darin je Gruppe
    ' eine Leiste, darin die Schaltflaechen. Welche Werkzeuge wo landen, steht in
    ' Tools.xml und nicht hier.
    Private Sub BuildRibbon()
        Dim uim As UserInterfaceManager = inventorApp.UserInterfaceManager

        For Each ribbonName As String In catalog.RibbonNames()
            Dim ribbon As Ribbon = Nothing
            Try
                ribbon = uim.Ribbons.Item(ribbonName)
            Catch
                AddInLog.Write("WARNUNG: Menueband '" & ribbonName & "' nicht gefunden, uebersprungen.")
                Continue For
            End Try

            Dim tab As RibbonTab = GetOrAddTab(ribbon, ribbonName)
            If tab Is Nothing Then Continue For

            For Each panelName As String In catalog.PanelNames(ribbonName)
                Dim panel As RibbonPanel = GetOrAddPanel(tab, ribbonName, panelName)
                If panel Is Nothing Then Continue For

                For Each tool As ToolEntry In catalog.ToolsIn(ribbonName, panelName)
                    AddToolButton(panel, tool)
                Next
            Next
        Next
    End Sub

    ' Die Registerkarte des Add-Ins im Menueband ribbonName; wird angelegt, wenn es sie noch nicht gibt.
    Private Function GetOrAddTab(ByVal ribbon As Ribbon, ByVal ribbonName As String) As RibbonTab
        Dim internalName As String = "BimToolkit_Tab_" & Sanitize(ribbonName)

        For Each existing As RibbonTab In ribbon.RibbonTabs
            If String.Equals(existing.InternalName, internalName, StringComparison.OrdinalIgnoreCase) Then
                Return existing
            End If
        Next

        Try
            Dim tab As RibbonTab = ribbon.RibbonTabs.Add(catalog.TabName, internalName, ClientId)
            createdTabs.Add(tab)
            AddInLog.Write("Registerkarte '" & catalog.TabName & "' in '" & ribbonName & "' angelegt.")
            Return tab
        Catch ex As Exception
            AddInLog.Write("FEHLER Registerkarte in '" & ribbonName & "': " & ex.Message)
            Return Nothing
        End Try
    End Function

    ' Die Gruppe panelName in der Registerkarte; wird angelegt, wenn es sie noch nicht gibt.
    Private Function GetOrAddPanel(ByVal tab As RibbonTab,
                                   ByVal ribbonName As String,
                                   ByVal panelName As String) As RibbonPanel
        Dim internalName As String = "BimToolkit_Panel_" & Sanitize(ribbonName) & "_" & Sanitize(panelName)

        For Each existing As RibbonPanel In tab.RibbonPanels
            If String.Equals(existing.InternalName, internalName, StringComparison.OrdinalIgnoreCase) Then
                Return existing
            End If
        Next

        Try
            Return tab.RibbonPanels.Add(panelName, internalName, ClientId)
        Catch ex As Exception
            AddInLog.Write("FEHLER Gruppe '" & panelName & "': " & ex.Message)
            Return Nothing
        End Try
    End Function

    ' Legt die Schaltflaeche eines Werkzeugs an (oder nimmt die bestehende) und verbindet sie mit ihrer Regel.
    Private Sub AddToolButton(ByVal panel As RibbonPanel, ByVal tool As ToolEntry)
        Dim internalName As String = "BimToolkit_Cmd_" & Sanitize(tool.RuleName)

        Try
            Dim defs As ControlDefinitions = inventorApp.CommandManager.ControlDefinitions
            Dim def As ButtonDefinition = Nothing

            ' Nach einem Neuladen kann die Definition noch bestehen.
            Try
                def = TryCast(defs.Item(internalName), ButtonDefinition)
            Catch
                def = Nothing
            End Try

            If def Is Nothing Then
                ' Ohne Symbole: Inventor zeigt dann reinen Text. Symbole koennen
                ' spaeter ueber die beiden Icon-Parameter ergaenzt werden.
                def = defs.AddButtonDefinition(
                    tool.DisplayName,
                    internalName,
                    CommandTypesEnum.kNonShapeEditCmdType,
                    ClientId,
                    tool.Description,
                    tool.ToolTip,
                    Type.Missing,
                    Type.Missing,
                    ButtonDisplayEnum.kAlwaysDisplayText)
            End If

            commands.Add(New ToolCommand(def, tool, runner))
            panel.CommandControls.AddButton(def, True)
            AddInLog.Write("Schaltflaeche '" & tool.DisplayName & "' -> Regel '" & tool.RuleName & "'.")
        Catch ex As Exception
            AddInLog.Write("FEHLER Schaltflaeche '" & tool.DisplayName & "': " & ex.Message)
        End Try
    End Sub

    ' Interne Namen duerfen nur aus Buchstaben, Ziffern und Unterstrich bestehen.
    Private Shared Function Sanitize(ByVal value As String) As String
        If String.IsNullOrEmpty(value) Then Return "X"
        Dim sb As New System.Text.StringBuilder()
        For Each c As Char In value
            If Char.IsLetterOrDigit(c) Then
                sb.Append(c)
            Else
                sb.Append("_"c)
            End If
        Next
        Return sb.ToString()
    End Function

End Class

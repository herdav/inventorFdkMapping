Imports System.Diagnostics
Imports Inventor

' =====================================================================================
' RuleCheck - prueft die Flatten-Regel, ohne den iLogic-Editor zu oeffnen
' -------------------------------------------------------------------------------------
' Zwei Stufen:
'   1. Unit-Checks der Namens-Hilfsfunktionen (DesignationSuffix, StripInstanceSuffix,
'      ParsePrefixTable). Kein Inventor noetig - der Build selbst beweist schon, dass
'      der Regeltext kompiliert.
'   2. Optionaler Lauf ohne Oberflaeche: RuleCheck <quelle.iam> [<ziel.iam>] startet ein
'      verstecktes Inventor, flacht die Quelle ueber den Einstieg RunWithOptions der
'      Regel ab (kein Dialog, keine Meldungsfenster) und listet Namen und Ordner des
'      Ergebnisses. Das Ziel liegt vorgegeben im Temp-Ordner des Benutzers, die Quelle
'      wird nie geschrieben.
'
' Exit-Code 0 = alles bestanden.
' =====================================================================================
Module Program

    ' Fuehrt die Unit-Checks aus und, wenn eine Quelle genannt ist, den Lauf ohne Oberflaeche.
    Function Main(ByVal args As String()) As Integer
        Dim failed As Integer = 0

        Console.WriteLine("Naming helpers")
        failed += UnitChecks()

        If args.Length >= 1 Then
            Dim target As String = ""
            If args.Length >= 2 Then target = args(1)
            failed += HeadlessRun(args(0), target)
        End If

        If failed = 0 Then
            Console.WriteLine("RuleCheck: OK")
            Return 0
        End If
        Console.WriteLine("RuleCheck: " & failed & " check(s) FAILED")
        Return 1
    End Function

    ' ---------------------------------------------------------------------------------
    ' Prueft die Namens-Hilfsfunktionen der Regel ohne Inventor; gibt die Zahl der Fehler zurueck.
    Private Function UnitChecks() As Integer
        Dim f As Integer = 0

        f += Expect("DesignationSuffix S_3", ThisRule.RVT_Flatten_Macro.DesignationSuffix("S_3"), "3")
        f += Expect("DesignationSuffix Mast_Fundament:2", ThisRule.RVT_Flatten_Macro.DesignationSuffix("Mast_Fundament:2"), "2")
        f += Expect("DesignationSuffix Geruest:1", ThisRule.RVT_Flatten_Macro.DesignationSuffix("Geruest:1"), "1")
        f += Expect("DesignationSuffix Leistungsschalter_Antrieb:12", ThisRule.RVT_Flatten_Macro.DesignationSuffix("Leistungsschalter_Antrieb:12"), "12")
        f += Expect("DesignationSuffix Mast-HEM240-HP1-15.0m:4", ThisRule.RVT_Flatten_Macro.DesignationSuffix("Mast-HEM240-HP1-15.0m:4"), "4")
        f += Expect("DesignationSuffix FS_Cyan", ThisRule.RVT_Flatten_Macro.DesignationSuffix("FS_Cyan"), "Cyan")
        f += Expect("DesignationSuffix Frame", ThisRule.RVT_Flatten_Macro.DesignationSuffix("Frame"), "")
        f += Expect("DesignationSuffix trailing underscore", ThisRule.RVT_Flatten_Macro.DesignationSuffix("S_"), "")
        f += Expect("DesignationSuffix empty", ThisRule.RVT_Flatten_Macro.DesignationSuffix(""), "")

        f += Expect("StripInstanceSuffix Motorantrieb:1", ThisRule.RVT_Flatten_Macro.StripInstanceSuffix("Motorantrieb:1"), "Motorantrieb")
        f += Expect("StripInstanceSuffix SA_1", ThisRule.RVT_Flatten_Macro.StripInstanceSuffix("SA_1"), "SA_1")
        f += Expect("StripInstanceSuffix A:B:12", ThisRule.RVT_Flatten_Macro.StripInstanceSuffix("A:B:12"), "A:B")
        f += Expect("StripInstanceSuffix ISO 7089 - 12:3", ThisRule.RVT_Flatten_Macro.StripInstanceSuffix("ISO 7089 - 12:3"), "ISO 7089 - 12")
        f += Expect("StripInstanceSuffix empty", ThisRule.RVT_Flatten_Macro.StripInstanceSuffix(""), "")

        Dim table = ThisRule.RVT_Flatten_Macro.ParsePrefixTable("Motorantrieb=MA; Gestaenge=G; broken; =x; y= ; Mast = M")
        f += Expect("ParsePrefixTable count", table.Count, 3)
        f += Expect("ParsePrefixTable Motorantrieb", table("Motorantrieb"), "MA")
        f += Expect("ParsePrefixTable case-insensitive", table("gestaenge"), "G")
        f += Expect("ParsePrefixTable trimmed", table("Mast"), "M")
        f += Expect("ParsePrefixTable empty", ThisRule.RVT_Flatten_Macro.ParsePrefixTable("").Count, 0)

        Return f
    End Function

    ' Vergleicht einen Wert mit dem erwarteten und druckt ok oder FAIL; 1 bei einem Fehler.
    Private Function Expect(ByVal what As String, ByVal actual As Object, ByVal expected As Object) As Integer
        If Object.Equals(actual, expected) Then
            Console.WriteLine("  ok    " & what)
            Return 0
        End If
        Console.WriteLine("  FAIL  " & what & ": expected '" & expected & "', got '" & actual & "'")
        Return 1
    End Function

    ' ---------------------------------------------------------------------------------
    ' Startet ein verstecktes Inventor, flacht die Quelle ueber die Regel ab und listet
    ' Bauteile und Ordner des Ergebnisses; 1 bei einem Fehler.
    Private Function HeadlessRun(ByVal sourcePath As String, ByVal targetPath As String) As Integer
        sourcePath = System.IO.Path.GetFullPath(sourcePath)
        If Not System.IO.File.Exists(sourcePath) Then
            Console.WriteLine("FAIL  source not found: " & sourcePath)
            Return 1
        End If
        If String.IsNullOrEmpty(targetPath) Then
            targetPath = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "RuleCheck", _
                System.IO.Path.GetFileNameWithoutExtension(sourcePath) & "_no_phantoms.iam")
        End If
        targetPath = System.IO.Path.GetFullPath(targetPath)
        System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(targetPath))

        Console.WriteLine()
        Console.WriteLine("Headless run")
        Console.WriteLine("  source : " & sourcePath)
        Console.WriteLine("  target : " & targetPath)
        Console.WriteLine("  starting Inventor (hidden) ...")

        Dim inv As Inventor.Application = Nothing
        Try
            Dim t As Type = Type.GetTypeFromProgID("Inventor.Application")
            If t Is Nothing Then
                Console.WriteLine("FAIL  Inventor is not registered on this machine.")
                Return 1
            End If
            inv = CType(Activator.CreateInstance(t), Inventor.Application)
            inv.Visible = False
            inv.SilentOperation = True
            Console.WriteLine("  Inventor " & inv.SoftwareVersion.DisplayVersion)

            ThisRule.ThisApplication = inv
            Dim src As AssemblyDocument = CType(inv.Documents.Open(sourcePath, False), AssemblyDocument)

            Dim opt As New ThisRule.RVT_Flatten_Macro.FlattenOptions()
            opt.Accepted = True
            opt.FolderMode = ThisRule.RVT_Flatten_Macro.FlattenOptions.ModeByPart
            opt.NameFromParent = True
            opt.TargetPath = targetPath

            Dim macro As New ThisRule.RVT_Flatten_Macro()
            Dim summary As String = macro.RunWithOptions(inv, src, opt, Sub(m) Console.WriteLine("  [rule] " & m))

            Console.WriteLine()
            Console.WriteLine("Summary")
            For Each line As String In summary.Split(New String() {vbCrLf, vbLf}, StringSplitOptions.None)
                Console.WriteLine("  " & line)
            Next

            If Not System.IO.File.Exists(targetPath) Then
                Console.WriteLine("FAIL  no result file was written.")
                Return 1
            End If

            Console.WriteLine()
            Console.WriteLine("Result components")
            Dim res As AssemblyDocument = CType(inv.Documents.Open(targetPath, False), AssemblyDocument)
            For Each occ As ComponentOccurrence In res.ComponentDefinition.Occurrences
                Dim fileName As String = ""
                Try : fileName = System.IO.Path.GetFileName(occ.ReferencedFileDescriptor.FullFileName) : Catch : End Try
                Console.WriteLine("  " & occ.Name.PadRight(28) & "<" & fileName & ">")
            Next

            Console.WriteLine()
            Console.WriteLine("Result folders")
            Try
                Dim pane As BrowserPane = res.BrowserPanes.Item("Model")
                Dim any As Boolean = False
                For Each bn As BrowserNode In pane.TopNode.BrowserNodes
                    Dim folder As BrowserFolder = TryCast(bn.NativeObject, BrowserFolder)
                    If folder Is Nothing Then Continue For
                    any = True
                    Dim labels As New List(Of String)
                    For Each c As BrowserNode In bn.BrowserNodes
                        labels.Add(c.BrowserNodeDefinition.Label)
                    Next
                    Console.WriteLine("  " & folder.Name.PadRight(28) & String.Join(", ", labels))
                Next
                If Not any Then Console.WriteLine("  (none)")
            Catch ex As Exception
                Console.WriteLine("  (not readable in a hidden session: " & ex.Message & ")")
            End Try
            Return 0

        Catch ex As Exception
            Console.WriteLine("FAIL  " & ex.ToString())
            Return 1
        Finally
            ' Jedes Dokument ohne Speichern schliessen, dann die versteckte Instanz beenden
            ' und warten, bis der Prozess wirklich weg ist - eine zurueckgebliebene Instanz
            ' wuerde das naechste install.ps1 blockieren (es laeuft nicht, solange Inventor laeuft).
            If inv IsNot Nothing Then
                Dim pid As Integer = 0
                Try : pid = inv.ProcessID : Catch : End Try
                Try
                    For i As Integer = inv.Documents.Count To 1 Step -1
                        inv.Documents.Item(i).Close(True)
                    Next
                Catch
                End Try
                Try : inv.Quit() : Catch : End Try
                Try : System.Runtime.InteropServices.Marshal.ReleaseComObject(inv) : Catch : End Try
                If pid <> 0 Then
                    Try
                        Dim proc As Process = Process.GetProcessById(pid)
                        If Not proc.WaitForExit(30000) Then
                            Console.WriteLine("WARN  Inventor (PID " & pid & ") is still running.")
                        End If
                    Catch
                        ' schon beendet
                    End Try
                End If
            End If
        End Try
    End Function

End Module

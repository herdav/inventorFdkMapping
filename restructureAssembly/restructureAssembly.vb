Imports Inventor
Imports System.Collections.Generic
Imports WF = System.Windows.Forms
' System.Windows.Forms laeuft bewusst nur ueber den Alias WF. Sonst waeren Typnamen wie
' View oder Application mit dem Inventor-Namespace mehrdeutig.

' =====================================================================================
' RVT_Flatten_Macro
' -------------------------------------------------------------------------------------
' Erzeugt eine Kopie der aktiven Baugruppe mit aufgeloesten Phantom-Unterbaugruppen.
' Jedes Bauteil behaelt seine genaue Lage aus der Originalbaugruppe.
'
' Ablauf:
'   1. Aktives Dokument pruefen und den Zielpfad ableiten.
'   2. Optionsdialog: Ordnermodus, Benennung der Komponenten. Existiert das Ziel schon:
'      ueberschreiben oder eine neue nummerierte Datei schreiben.
'   3. Phase 1  Den Quellbaum durchlaufen und Komponenten an ihrer absoluten Lage
'               einfuegen. Sie heissen nach ihrer Unterbaugruppe (siehe "Namen
'               aufgeloester Komponenten" in der Konfiguration). Die gewuenschte
'               Struktur wird als Baum im Speicher gesammelt (GNode).
'   4. Update.
'   5. Phase 2  Browser-Ordner nach dem gewaehlten Ordnermodus aufbauen.
'   6. Speichern, schliessen, mit lebender Oberflaeche neu oeffnen, protokollieren,
'      melden.
'
' Einstiegspunkte:
'   Main            die iLogic-Regel: Dialog, Arbeit, Meldungsfenster.
'   RunWithOptions  dieselbe Arbeit ohne Oberflaeche, fuer den Testrahmen (RuleCheck).
'
' Lagegenauigkeit: Ueber SubOccurrences erreichte Vorkommen sind Proxies im Kontext
' der obersten Baugruppe. occ.Transformation ist also bereits die ABSOLUTE Matrix in
' der Quellbaugruppe. Sie wird unveraendert verwendet, ohne Matrixaufsummierung.
'
' Verschachtelte Typen:
'   FlattenOptions  die Entscheide aus dem Dialog (Ordnermodus, Zielpfad)
'   RunLog          Laufprotokoll und Zaehler
'   OptionsDialog   das WinForms-Startfenster
'   GNode           Knoten des Zwischen-Strukturbaums
'   PathedNode      Hilfsknoten beim Umgruppieren nach dem Ordnerpfad der Quelle
' =====================================================================================
Class RVT_Flatten_Macro

	' =================================================================================
	' FlattenOptions: Ergebnis des Startdialogs
	' =================================================================================
	Friend Class FlattenOptions
		Public Const ModeNone As Integer = 0        ' flache Liste, keine Ordner
		Public Const ModeStructure As Integer = 1   ' aufgeloeste Unterbaugruppen werden Ordner
		Public Const ModeByPart As Integer = 2      ' ein Ordner pro Bauteil-DATEI mit allen ihren Instanzen

		Public Accepted As Boolean = False
		Public FolderMode As Integer = ModeByPart
		Public PreserveSourceFolders As Boolean = True
		Public NameFromParent As Boolean = True     ' <Praefix>_<Bezeichnung der aufgeloesten Unterbaugruppe>
		Public TargetPath As String = ""

		' Der Name eines Ordnermodus fuer Protokoll und Zusammenfassung.
		Public Shared Function ModeName(ByVal mode As Integer) As String
			If mode = ModeStructure Then Return "AssemblyStructure"
			If mode = ModeByPart Then Return "ByPartFile"
			Return "None"
		End Function
	End Class

	' =================================================================================
	' RunLog: Protokoll und Zaehler fuer die Zusammenfassung
	' -------------------------------------------------------------------------------
	' Der iLogic-"Logger" ist ein Instanzmitglied der aeusseren Regelklasse. Darum kommt
	' er hier als Callback an.
	' =================================================================================
	Private Class RunLog
		Private sb As New System.Text.StringBuilder()
		Private sink As Action(Of String)

		Public Inserted As Integer = 0
		Public Renamed As Integer = 0          ' nach ihrer Unterbaugruppe benannte Komponenten
		Public NameConflicts As Integer = 0    ' gewuenschter Name schon vergeben -> Suffix angehaengt
		Public NameFails As Integer = 0        ' Inventor hat den Namen abgelehnt
		Public Folders As Integer = 0
		Public FolderFails As Integer = 0
		Public SkippedNoFile As Integer = 0
		Public SkippedInvisible As Integer = 0
		Public FlexReposed As Integer = 0
		Public FlexWarnings As Integer = 0

		Public Sub New(ByVal iLogicSink As Action(Of String))
			sink = iLogicSink
		End Sub

		' Schreibt eine Zeile ins Protokoll, ins iLogic-Fenster und in den Trace.
		Public Sub Write(ByVal msg As String)
			sb.AppendLine(msg)
			If sink IsNot Nothing Then
				Try
					sink(msg)             ' iLogic-Protokollfenster
				Catch
				End Try
			End If
			Try
				System.Diagnostics.Trace.WriteLine("[Flatten] " & msg)
			Catch
			End Try
		End Sub

		' Speichert das Protokoll als Textdatei neben das Ergebnis.
		Public Sub SaveTo(ByVal logPath As String)
			Try
				System.IO.File.WriteAllText(logPath, sb.ToString())
			Catch
			End Try
		End Sub
	End Class

	' =================================================================================
	' OptionsDialog: ein einziges Startfenster, ohne Designer gebaut
	' -------------------------------------------------------------------------------
	' Vereint drei Entscheide:
	'   * den Ordnermodus (keine / Baugruppenstruktur / ein Ordner pro Bauteildatei),
	'   * ob aufgeloeste Komponenten nach ihrer Unterbaugruppe benannt werden,
	'   * nur bei bestehender Zieldatei: ueberschreiben oder neue Nummer.
	'
	' Layout: Lage und Groesse laufen nur ueber Integer-Mitglieder (SetBounds / Width /
	' Height). Der iLogic-Regelcompiler hat keine Referenz auf System.Drawing, also
	' kein Point und kein Size. Aus demselben Grund fehlen Form.ClientSize, Form.AcceptButton
	' und Form.CancelButton. Das Fenster misst sich ueber Width/Height plus einen festen
	' Zuschlag fuer Rahmen und Titelleiste. AutoSize ist bei jedem Label/CheckBox/
	' RadioButton aus. So gilt SetBounds und lange Beschriftungen brechen um.
	' =================================================================================
	Private Class OptionsDialog
		Private Const MaxIndex As Integer = 999   ' Obergrenze bei der Suche nach einem freien "_NNN"-Namen

		Private rbStructure As WF.RadioButton
		Private chkPreserve As WF.CheckBox
		Private chkNames As WF.CheckBox
		Private dpiScale As Double = 1.0

		' Zeigt den Dialog und gibt die gewaehlten Optionen zurueck; Accepted ist False bei Abbruch.
		Public Function Show(ByVal srcFileName As String, _
							 ByVal targetPath As String, _
							 ByVal defaultMode As Integer, _
							 ByVal defaultPreserve As Boolean, _
							 ByVal defaultNameFromParent As Boolean) As FlattenOptions

			Dim result As New FlattenOptions
			result.TargetPath = targetPath

			Dim targetExists As Boolean = System.IO.File.Exists(targetPath)
			Dim indexedPath As String = NextFreeIndexedPath(targetPath)

			Dim frm As New WF.Form()
			frm.Text = "Flatten assembly - options"
			frm.FormBorderStyle = WF.FormBorderStyle.FixedDialog
			frm.StartPosition = WF.FormStartPosition.CenterScreen
			frm.MinimizeBox = False
			frm.MaximizeBox = False
			frm.ShowInTaskbar = False
			frm.TopMost = True
			frm.AutoScaleMode = WF.AutoScaleMode.None

			' Lagen und Groessen unten sind Pixelwerte fuer 96 DPI. Text zeichnet Windows mit
			' den echten DPI. Auf einem skalierten Bildschirm (125%, 150%, ...) schneidet ein
			' festes 96-DPI-Feld seine Beschriftung darum ab. Control.DeviceDpi liefert die
			' echten DPI als Integer (ohne System.Drawing, siehe oben). S(...) skaliert jede
			' Konstante mit dpi / 96.
			dpiScale = CDbl(frm.DeviceDpi) / 96.0

			Dim W As Integer = S(720)                ' Breite des Inhaltsbereichs, auf der das Layout aufbaut
			Dim ChromeW As Integer = S(16)           ' linker + rechter Fensterrand
			Dim ChromeH As Integer = S(39)           ' Titelleiste + oberer/unterer Rand
			Dim M As Integer = S(14)                 ' aeusserer Rand
			Dim IW As Integer = W - 2 * M            ' innere Breite (Gruppenfelder)
			Dim CW As Integer = W - 2 * M - S(32)    ' Breite der Steuerelemente in einem Gruppenfeld

			Dim lblSrc As New WF.Label()
			lblSrc.AutoSize = False
			lblSrc.Text = "Source:  " & srcFileName
			lblSrc.AutoEllipsis = True
			lblSrc.SetBounds(M, S(12), IW, S(18))
			frm.Controls.Add(lblSrc)

			' --- Ordnermodus ---
			Dim grpSTop As Integer = S(38)
			Dim grpSHeight As Integer = S(158)
			Dim grpS As New WF.GroupBox()
			grpS.Text = "Folder structure"
			grpS.SetBounds(M, grpSTop, IW, grpSHeight)
			frm.Controls.Add(grpS)

			Dim rbNone As New WF.RadioButton()
			rbNone.AutoSize = False
			rbNone.Text = "None - flat list of all components"
			rbNone.Checked = (defaultMode = FlattenOptions.ModeNone)
			rbNone.SetBounds(S(16), S(24), CW, S(20))
			grpS.Controls.Add(rbNone)

			rbStructure = New WF.RadioButton()
			rbStructure.AutoSize = False
			rbStructure.Text = "Assembly structure - every dissolved sub-assembly becomes a folder with its name"
			rbStructure.Checked = (defaultMode = FlattenOptions.ModeStructure)
			rbStructure.SetBounds(S(16), S(48), CW, S(34))
			grpS.Controls.Add(rbStructure)

			' Abhaengige Unteroption: nur fuer den Modus Baugruppenstruktur sinnvoll.
			chkPreserve = New WF.CheckBox()
			chkPreserve.AutoSize = False
			chkPreserve.Text = "Also mirror browser folders that already exist in the source assembly"
			chkPreserve.Checked = defaultPreserve
			chkPreserve.Enabled = rbStructure.Checked
			chkPreserve.SetBounds(S(36), S(84), CW - S(20), S(20))
			grpS.Controls.Add(chkPreserve)

			Dim rbByPart As New WF.RadioButton()
			rbByPart.AutoSize = False
			rbByPart.Text = "By part file - all instances of the same file in one folder named after that file"
			rbByPart.Checked = (defaultMode = FlattenOptions.ModeByPart)
			rbByPart.SetBounds(S(16), S(110), CW, S(34))
			grpS.Controls.Add(rbByPart)

			AddHandler rbStructure.CheckedChanged, AddressOf OnFolderModeChanged

			' --- Namen der Komponenten ---
			Dim grpNTop As Integer = grpSTop + grpSHeight + M
			Dim grpNHeight As Integer = S(76)
			Dim grpN As New WF.GroupBox()
			grpN.Text = "Component names"
			grpN.SetBounds(M, grpNTop, IW, grpNHeight)
			frm.Controls.Add(grpN)

			chkNames = New WF.CheckBox()
			chkNames.AutoSize = False
			chkNames.Text = "Name dissolved components after their sub-assembly:  <prefix>_<designation>" & _
				"   (Motorantrieb inside S_3 becomes MA_3, Fundament inside Mast_Fundament:2 becomes F_2)"
			chkNames.Checked = defaultNameFromParent
			chkNames.SetBounds(S(16), S(22), CW, S(44))
			grpN.Controls.Add(chkNames)

			' --- Zieldatei / Umgang mit Konflikten ---
			Dim grpTTop As Integer = grpNTop + grpNHeight + M
			Dim grpTHeight As Integer = S(70)
			If targetExists Then grpTHeight = S(142)   ' zusaetzlicher Platz fuer die beiden Optionsknoepfe

			Dim grpT As New WF.GroupBox()
			grpT.Text = "Target file"
			grpT.SetBounds(M, grpTTop, IW, grpTHeight)
			frm.Controls.Add(grpT)

			Dim lblTarget As New WF.Label()
			lblTarget.AutoSize = False
			lblTarget.Text = targetPath
			lblTarget.AutoEllipsis = True
			lblTarget.SetBounds(S(16), S(22), CW, S(34))
			grpT.Controls.Add(lblTarget)

			Dim rbIndex As WF.RadioButton = Nothing
			If targetExists Then
				Dim lblWarn As New WF.Label()
				lblWarn.AutoSize = False
				lblWarn.Text = "This file already exists. How should it be handled?"
				lblWarn.SetBounds(S(16), S(60), CW, S(18))
				grpT.Controls.Add(lblWarn)

				' Vorgabe ist die nicht zerstoerende Option.
				rbIndex = New WF.RadioButton()
				rbIndex.AutoSize = False
				rbIndex.Text = "New index:  " & System.IO.Path.GetFileName(indexedPath)
				rbIndex.Checked = True
				rbIndex.SetBounds(S(16), S(82), CW, S(22))
				grpT.Controls.Add(rbIndex)

				Dim rbOverwrite As New WF.RadioButton()
				rbOverwrite.AutoSize = False
				rbOverwrite.Text = "Overwrite existing file"
				rbOverwrite.SetBounds(S(16), S(106), CW, S(22))
				grpT.Controls.Add(rbOverwrite)
			End If

			' --- Knoepfe (Schliessen ueber das X des Fensters gibt ebenfalls Cancel) ---
			Dim btnY As Integer = grpTTop + grpTHeight + M
			Dim btnW As Integer = S(90)
			Dim btnH As Integer = S(28)
			Dim btnOk As New WF.Button()
			btnOk.Text = "OK"
			btnOk.DialogResult = WF.DialogResult.OK
			btnOk.SetBounds(W - M - S(194), btnY, btnW, btnH)
			frm.Controls.Add(btnOk)

			Dim btnCancel As New WF.Button()
			btnCancel.Text = "Cancel"
			btnCancel.DialogResult = WF.DialogResult.Cancel
			btnCancel.SetBounds(W - M - S(90), btnY, btnW, btnH)
			frm.Controls.Add(btnCancel)

			frm.Width = W + ChromeW
			frm.Height = btnY + btnH + M + ChromeH

			result.Accepted = (frm.ShowDialog() = WF.DialogResult.OK)
			If result.Accepted Then
				If rbByPart.Checked Then
					result.FolderMode = FlattenOptions.ModeByPart
				ElseIf rbStructure.Checked Then
					result.FolderMode = FlattenOptions.ModeStructure
				Else
					result.FolderMode = FlattenOptions.ModeNone
				End If
				' Die Unteroption kann nie allein aktiv sein.
				result.PreserveSourceFolders = rbStructure.Checked AndAlso chkPreserve.Checked
				result.NameFromParent = chkNames.Checked
				If rbIndex IsNot Nothing AndAlso rbIndex.Checked Then result.TargetPath = indexedPath
			End If

			frm.Dispose()
			Return result
		End Function

		' Skaliert einen 96-DPI-Pixelwert auf die tatsaechlichen DeviceDpi des Dialogs (siehe dpiScale).
		Private Function S(ByVal px As Integer) As Integer
			Return CInt(Math.Round(px * dpiScale))
		End Function

		' Haelt die abhaengige Unteroption im Gleichschritt mit dem Optionsknopf Baugruppenstruktur.
		Private Sub OnFolderModeChanged(ByVal sender As Object, ByVal e As EventArgs)
			If rbStructure IsNot Nothing AndAlso chkPreserve IsNot Nothing Then
				chkPreserve.Enabled = rbStructure.Checked
			End If
		End Sub

		' Gibt den naechsten freien Dateinamen mit einem numerischen Suffix "_NNN" zurueck.
		' "Assembly_no_phantoms.iam"      -> "Assembly_no_phantoms_001.iam"
		' "Assembly_no_phantoms_007.iam"  -> "Assembly_no_phantoms_008.iam" (der erste freie)
		Private Function NextFreeIndexedPath(ByVal basePath As String) As String
			Dim dir As String = System.IO.Path.GetDirectoryName(basePath)
			Dim stem As String = System.IO.Path.GetFileNameWithoutExtension(basePath)
			Dim ext As String = System.IO.Path.GetExtension(basePath)
			Dim start As Integer = 1

			' Weiterzaehlen, wenn der Name schon eine Nummer traegt.
			Dim m As System.Text.RegularExpressions.Match = _
				System.Text.RegularExpressions.Regex.Match(stem, "^(.*)_(\d{1,4})$")
			If m.Success Then
				stem = m.Groups(1).Value
				start = CInt(m.Groups(2).Value) + 1
			End If

			For i As Integer = start To MaxIndex
				Dim p As String = System.IO.Path.Combine(dir, stem & "_" & i.ToString("000") & ext)
				If Not System.IO.File.Exists(p) Then Return p
			Next
			Return basePath   ' aufgeben: der Aufrufer ueberschreibt dann
		End Function
	End Class

	' =================================================================================
	' Baumknoten
	' =================================================================================
	' Knoten des Zwischenbaums (erst sammeln, Ordner nach Update2 bauen)
	Private Class GNode
		Public IsGroup As Boolean
		Public Name As String
		Public Occ As ComponentOccurrence
		Public Children As New List(Of GNode)
		Public SourceFolderPath As New List(Of String)   ' Ordnerpfad (aussen -> innen), in dem dieses Element im Browser der Quelle lag
	End Class

	' Hilfspaar beim Umgruppieren einer flachen Liste nach Ordnerpfad
	Private Class PathedNode
		Public Node As GNode
		Public Path As List(Of String)
		Public Sub New(ByVal n As GNode, ByVal p As List(Of String))
			Node = n
			Path = p
		End Sub
	End Class

	' =================================================================================
	' Konfiguration
	' =================================================================================
	' Vorauswahl im Optionsdialog
	Private Const DefaultFolderMode As Integer = FlattenOptions.ModeByPart
	Private Const DefaultPreserveSourceFolders As Boolean = True
	Private Const DefaultNameFromParent As Boolean = True

	' ---- Namen aufgeloester Komponenten ----
	' Eine Komponente aus einer aufgeloesten Unterbaugruppe heisst danach
	'   <Praefix>_<Bezeichnung>
	' <Bezeichnung> ist der Namensteil der umgebenden Unterbaugruppe nach dem letzten "_"
	' oder ":" ("S_3" -> 3, "Mast_Fundament:2" -> 2, "Geruest:1" -> 1). Bei verschachtelten
	' Unterbaugruppen zaehlt die naechste aufgeloeste: Fundament:1 in Mast_Fundament:2 in
	' Geruest:1 wird F_2. Hat ein Name kein solches Suffix, gilt die Bezeichnung der Ebene
	' darueber.
	' <Praefix> steht in PrefixByFile unter dem DATEInamen der Komponente ohne Endung.
	' Fehlt die Datei dort, gilt der Komponentenname ohne Instanzsuffix
	' ("Querstreben:1" -> "Querstreben_1").
	' Komponenten auf der obersten Ebene der Quelle behalten ihre Namen (SA_1, FD_A ...).
	' Ein schon vergebener Name bekommt ein Instanzsuffix ("F_1", "F_1:2", ...) und eine
	' Warnung im Protokoll. Die Vorauswahl laesst sich im Dialog fuer jeden Lauf aendern.
	'
	' Eintraege "<Dateiname>=<Praefix>", getrennt durch ";".
	Private Const PrefixByFile As String = _
		"Motorantrieb=MA; Leistungsschalter=S; Gestaenge=G; Fundament=F; Mast=M; Querstreben=QS"

	Private Const TargetSuffix As String = "_no_phantoms"
	Private Const OnlyDissolvePhantoms As Boolean = True   ' True = nur Phantom-Unterbaugruppen aufloesen, echte Unterbaugruppen behalten
	' False = alles bis auf einzelne Bauteile abflachen
	Private Const IncludeInvisible As Boolean = False
	Private Const IncludeReference As Boolean = False
	Private Const GroundComponents As Boolean = True
	Private Const OpenResult As Boolean = True
	Private Const ReopenResult As Boolean = True            ' Ergebnis schliessen + neu oeffnen, damit sein Fenster richtig gezeichnet wird
	Private Const VerboseLog As Boolean = False             ' True = jede einzelne Komponente protokollieren (langsam bei grossen Baugruppen)
	Private Const LogProgressEvery As Integer = 200         ' Fortschrittszeile alle N Bauteile, auch wenn VerboseLog = False
	Private Const VerifyTransforms As Boolean = False       ' True = jede Lage nach dem Einfuegen ueber COM pruefen (nur zur Fehlersuche)
	Private Const ReposeFlexibles As Boolean = True         ' innere Stellung flexibler, nicht aufgeloester Unterbaugruppen uebernehmen

	' Nur ModeByPart: kleinste Zahl Instanzen derselben Datei, ab der ein Ordner
	' entsteht. 2 = Duplikate gruppieren und Einzelteile auf oberster Ebene lassen,
	' 1 = jedem Bauteil einen eigenen Ordner geben.
	Private Const PartFolderMinCount As Integer = 2
	Private Const PartFolderShowCount As Boolean = False    ' True haengt " (12x)" an den Ordnernamen an

	' Teile von Vorkommens- oder Dateinamen (Gross-/Kleinschreibung egal). Solche Vorkommen
	' werden immer bis auf ihre Einzelteile aufgeloest, egal welche Stuecklistenstruktur
	' sie haben. Gedacht fuer Rohr- und Leitungsverlaeufe (Tube & Pipe): Inventor markiert
	' ihre innere Struktur meist als "Referenz" (sonst uebersprungen, siehe
	' IncludeReference). Oft behaelt er auch Zwischen-Unterbaugruppen der Segmente, die
	' nicht "Phantom" sind (dort hielte OnlyDissolvePhantoms eine Ebene zu frueh an).
	' Ein leeres Array schaltet dieses Verhalten ab.
	'
	' Der Knoten "Rohr-und Leitungsverlaeufe" oben im Browser ist KEIN Vorkommen. Er ist
	' eine eingebaute Kategorie wie "Ursprung" oder "Darstellungen" und trifft hier nie.
	' Treffen muessen die einzelnen Verlaeufe darunter ("Verlauf 01", "Verlauf 02", ...).
	' Alles darin (etwa "Flexibler Schlauch 01" / "Schlauch 01") wird dann ebenfalls
	' aufgeloest, weil die Rekursion das Aufloese-Flag weitergibt.
	Private ForceDissolveKeywords As String() = {"Verlauf", "Rohrverlauf", "Leitungsverlauf"}

	' =================================================================================
	' Zustand
	' =================================================================================
	Private opt As New FlattenOptions          ' vom Dialog gesetzt (oder von RunWithOptions)
	Private log As RunLog                      ' in Main angelegt (braucht den Logger-Callback)
	Private interactive As Boolean = True      ' False im Testrahmen: keine Meldungsfenster
	Private prefixTable As Dictionary(Of String, String)   ' aus PrefixByFile gelesen
	Private usedOccNames As New HashSet(Of String)(StringComparer.OrdinalIgnoreCase)

	Private app As Inventor.Application
	Private newDef As AssemblyComponentDefinition
	Private pane As BrowserPane                ' Browser-Fenster des neuen (Ziel-)Dokuments
	Private srcPane As BrowserPane             ' Browser-Fenster des Quelldokuments
	Private usedFolderNames As New HashSet(Of String)
	Private phantomCache As New Dictionary(Of String, Boolean)

	' Buchhaltung fuer ModeByPart: eingefuegte Vorkommen, gruppiert nach Dateiname der Quelle.
	Private insertedByFile As New Dictionary(Of String, List(Of ComponentOccurrence))(StringComparer.OrdinalIgnoreCase)
	Private insertedFileOrder As New List(Of String)

	' =================================================================================
	' Einstiegspunkt
	' =================================================================================
	' Die iLogic-Regel: aktive Baugruppe pruefen, Dialog zeigen, Arbeit ausfuehren, Ergebnis melden.
	Public Sub Main()
		app = ThisApplication
		log = New RunLog(AddressOf WriteToILogicLog)

		Dim srcDoc As AssemblyDocument = TryCast(app.ActiveDocument, AssemblyDocument)
		If srcDoc Is Nothing Then
			Notify("Please activate an assembly first.")
			Return
		End If
		If String.IsNullOrEmpty(srcDoc.FullFileName) Then
			Notify("Please save the assembly first.")
			Return
		End If

		Dim targetPath As String = BuildTargetPath(srcDoc.FullFileName)

		' Ein frueher erzeugtes Ergebnis zuerst schliessen: Es darf keine Sperre halten.
		' File.Exists muss fuer den Dialog den echten Stand auf der Platte zeigen.
		CloseIfOpen(targetPath, srcDoc)

		' Startdialog. Abbrechen beendet den Lauf. Bei bestehendem Ziel behaelt er den Pfad
		' (ueberschreiben) oder liefert den naechsten freien "_NNN"-Namen.
		Dim dlg As New OptionsDialog()
		opt = dlg.Show(System.IO.Path.GetFileName(srcDoc.FullFileName), targetPath, _
					   DefaultFolderMode, DefaultPreserveSourceFolders, DefaultNameFromParent)
		If Not opt.Accepted Then Return

		Notify(Execute(srcDoc))
	End Sub

	' Einstiegspunkt ohne Oberflaeche fuer den Testrahmen (RuleCheck): kein Dialog, keine
	' Meldungsfenster, alles geht ins Protokoll. Gibt die Zusammenfassung zurueck. Ein
	' leerer TargetPath heisst "neben der Quelle" wie in der Regel.
	Friend Function RunWithOptions(ByVal inventorApp As Inventor.Application, _
								   ByVal srcDoc As AssemblyDocument, _
								   ByVal options As FlattenOptions, _
								   ByVal logSink As Action(Of String)) As String
		app = inventorApp
		log = New RunLog(logSink)
		interactive = False
		opt = options
		If String.IsNullOrEmpty(opt.TargetPath) Then opt.TargetPath = BuildTargetPath(srcDoc.FullFileName)
		CloseIfOpen(opt.TargetPath, srcDoc)
		Return Execute(srcDoc)
	End Function

	' Die eigentliche Arbeit: die Kopie bauen, speichern, zeigen. Gibt den Text der
	' Schlussmeldung zurueck: die Zusammenfassung oder den Fehler.
	Private Function Execute(ByVal srcDoc As AssemblyDocument) As String
		Dim sw As System.Diagnostics.Stopwatch = System.Diagnostics.Stopwatch.StartNew()
		Dim targetPath As String = opt.TargetPath
		Dim failure As String = Nothing

		' Noch vorhanden => der Benutzer hat "ueberschreiben" gewaehlt. Vor dem Bauen entfernen.
		If System.IO.File.Exists(targetPath) Then
			Try
				System.IO.File.Delete(targetPath)
			Catch ex As Exception
				Return "Cannot overwrite the target file:" & vbCrLf & ex.Message
			End Try
		End If

		Dim logPath As String = System.IO.Path.ChangeExtension(targetPath, ".log")
		prefixTable = ParsePrefixTable(PrefixByFile)
		usedOccNames.Clear()

		log.Write("===== RVT_Flatten " & DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") & " =====")
		log.Write("Source : " & srcDoc.FullFileName)
		log.Write("Target : " & targetPath)
		log.Write("Options: FolderMode=" & FlattenOptions.ModeName(opt.FolderMode) & _
			"  OnlyDissolvePhantoms=" & OnlyDissolvePhantoms & _
			"  PreserveSourceFolders=" & opt.PreserveSourceFolders & _
			"  NameFromParent=" & opt.NameFromParent & _
			"  IncludeInvisible=" & IncludeInvisible & _
			"  IncludeReference=" & IncludeReference)
		If opt.NameFromParent Then log.Write("Prefixes: " & PrefixByFile)

		' Das Browser-Fenster der Quelle braucht es nur, wenn bestehende Ordner gespiegelt werden.
		If MirrorSourceFolders() Then
			srcPane = GetModelPane(srcDoc)
			If srcPane Is Nothing Then log.Write("WARN: source browser pane not found -> existing folders will not be preserved.")
		End If

		' Oberflaeche waehrend des Bauens ruhigstellen; der alte Zustand wird danach wiederhergestellt
		Dim prevScreen As Boolean = app.ScreenUpdating
		Dim prevSilent As Boolean = app.SilentOperation
		Dim prevInteraction As Boolean = app.UserInterfaceManager.UserInteractionDisabled
		Dim uiRestored As Boolean = False
		app.ScreenUpdating = False
		app.SilentOperation = True
		app.UserInterfaceManager.UserInteractionDisabled = True

		Dim newDoc As AssemblyDocument = Nothing
		Try
			Dim tmpl As String = app.FileManager.GetTemplateFile( _
				DocumentTypeEnum.kAssemblyDocumentObject)
			' das Dokument muss sichtbar/offen sein, damit Browser-Ordner funktionieren
			Dim makeVisible As Boolean = OpenResult Or (opt.FolderMode <> FlattenOptions.ModeNone)
			newDoc = CType(app.Documents.Add( _
				DocumentTypeEnum.kAssemblyDocumentObject, tmpl, makeVisible), AssemblyDocument)
			newDef = newDoc.ComponentDefinition

			' --- Phase 1: Komponenten einfuegen, Struktur als Zwischenbaum sammeln ---
			Dim tree As List(Of GNode) = CollectTree(srcDoc.ComponentDefinition.Occurrences)
			log.Write("Phase 1 done: " & log.Inserted & " components inserted, " & _
				log.SkippedNoFile & " skipped.")

			newDoc.Update2(True)

			' --- Phase 2: Browser-Ordner nach dem Update bauen ---
			If opt.FolderMode = FlattenOptions.ModeNone Then
				log.Write("Folder mode 'none' -> flat result.")
			Else
				Try
					newDoc.Activate()
				Catch
				End Try
				pane = GetModelPane(newDoc)
				If pane Is Nothing Then
					log.Write("WARN: Model browser pane not found -> no folders.")
				Else
					Dim pn As String = "?"
					Try : pn = pane.Name : Catch : End Try
					log.Write("BrowserPane: " & pn & "   top node children: " & _
						pane.TopNode.BrowserNodes.Count)

					If opt.FolderMode = FlattenOptions.ModeStructure Then
						BuildFolders(tree)
					Else
						BuildPartFolders()
					End If

					log.Write("Phase 2 done: " & log.Folders & " folders created, " & _
						log.FolderFails & " failed.")
					newDoc.Update2(True)
				End If
			End If

			newDoc.SaveAs(targetPath, False)
			log.Write("Saved.")

			' Die Oberflaeche wiederherstellen, bevor das Ergebnis erscheint. Ohne
			' ScreenUpdating und mit gesperrter Bedienung gebaut, bleibt das Fenster halb
			' gezeichnet (fehlende Browser-Symbole, veraltete Werkzeugleisten). Neu zeichnen
			' genuegt nicht. Das Fenster muss mit lebender Oberflaeche neu entstehen.
			app.ScreenUpdating = prevScreen
			app.SilentOperation = prevSilent
			app.UserInterfaceManager.UserInteractionDisabled = prevInteraction
			uiRestored = True

			If ReopenResult Then
				' Schliessen und neu oeffnen: Das frische Fenster entsteht mit voll lebender
				' Oberflaeche und wird darum richtig gezeichnet.
				newDoc.Close(True)
				newDoc = Nothing
				If OpenResult Then ShowResult(targetPath)
			ElseIf OpenResult Then
				RefreshWindow(newDoc)
			Else
				newDoc.Close(True)
				newDoc = Nothing
			End If
		Catch ex As Exception
			log.Write("ABORTED: " & ex.ToString())
			failure = "Error: " & ex.Message & vbCrLf & "Log: " & logPath
		Finally
			If Not uiRestored Then
				app.ScreenUpdating = prevScreen
				app.SilentOperation = prevSilent
				app.UserInterfaceManager.UserInteractionDisabled = prevInteraction
			End If
			sw.Stop()
			log.Write("Duration: " & FormatElapsed(sw.Elapsed))
			log.SaveTo(logPath)
		End Try

		If failure IsNot Nothing Then Return failure
		Return BuildSummary(sw.Elapsed, targetPath, logPath)
	End Function

	' Der Text der Schlussmeldung: Zaehler, Dauer, Zieldatei und Protokoll.
	Private Function BuildSummary(ByVal elapsed As TimeSpan, _
								  ByVal targetPath As String, _
								  ByVal logPath As String) As String
		Dim msg As String = log.Inserted & " components, " & log.Folders & " folders"
		If log.FolderFails > 0 Then msg &= " (" & log.FolderFails & " folders failed)"
		If log.FlexReposed > 0 OrElse log.FlexWarnings > 0 Then
			msg &= vbCrLf & log.FlexReposed & " flexible sub-assemblies repositioned"
			If log.FlexWarnings > 0 Then msg &= " (" & log.FlexWarnings & " with warnings, see log)"
		End If
		If log.Renamed > 0 OrElse log.NameConflicts > 0 OrElse log.NameFails > 0 Then
			msg &= vbCrLf & log.Renamed & " components named after their sub-assembly"
			If log.NameConflicts > 0 Then msg &= ", " & log.NameConflicts & " with an added instance suffix"
			If log.NameFails > 0 Then msg &= ", " & log.NameFails & " names refused (see log)"
		End If
		If log.SkippedNoFile > 0 Then msg &= vbCrLf & log.SkippedNoFile & " skipped (no file / virtual)"
		If log.SkippedInvisible > 0 Then msg &= vbCrLf & log.SkippedInvisible & " invisible components skipped (see log)"
		msg &= vbCrLf & "Duration: " & FormatElapsed(elapsed)
		msg &= vbCrLf & targetPath & vbCrLf & "Log: " & logPath
		Return msg
	End Function

	' Bruecke zum iLogic-Protokollfenster. "Logger" ist ein Instanzmitglied des Regeltyps.
	' Aus einer verschachtelten Klasse ist er nicht sichtbar.
	Private Sub WriteToILogicLog(ByVal msg As String)
		Try
			Logger.Info(msg)
		Catch
		End Try
	End Sub

	' Schlussmeldung: ein Meldungsfenster in der Regel, eine Protokollzeile im Testrahmen.
	Private Sub Notify(ByVal msg As String)
		If String.IsNullOrEmpty(msg) Then Return
		If interactive Then
			WF.MessageBox.Show(msg, "Flatten")
		Else
			log.Write(msg)
		End If
	End Sub

	' True, solange die Browser-Ordner der Quelle ins Ergebnis gespiegelt werden muessen.
	Private Function MirrorSourceFolders() As Boolean
		Return opt.FolderMode = FlattenOptions.ModeStructure AndAlso opt.PreserveSourceFolders
	End Function

	' ---------- Ergebnisfenster ----------
	' Oeffnet die gespeicherte Datei mit lebender Oberflaeche und passt die Ansicht ein.
	Private Sub ShowResult(ByVal targetPath As String)
		Try
			Dim resultDoc As Document = app.Documents.Open(targetPath, True)
			RefreshWindow(resultDoc)
		Catch ex As Exception
			log.Write("WARN: could not re-open the result: " & ex.Message)
		End Try
	End Sub

	' Zeichnet das Dokumentfenster neu. DoEvents arbeitet die anstehenden Zeichenmeldungen
	' vor Fit/Update ab. Sonst bleibt der Browser halb gezeichnet.
	Private Sub RefreshWindow(ByVal doc As Document)
		Try
			doc.Activate()
			WF.Application.DoEvents()
			Dim v As Inventor.View = doc.Views.Item(1)
			v.Fit()
			v.Update()
			WF.Application.DoEvents()
		Catch ex As Exception
			log.Write("WARN: view refresh failed: " & ex.Message)
		End Try
	End Sub

	' Eine Dauer lesbar: Stunden, Minuten, Sekunden.
	Private Function FormatElapsed(ByVal t As TimeSpan) As String
		If t.TotalHours >= 1 Then
			Return CInt(t.TotalHours) & " h " & t.Minutes & " min " & t.Seconds & " s"
		ElseIf t.TotalMinutes >= 1 Then
			Return CInt(t.TotalMinutes) & " min " & t.Seconds & " s"
		Else
			Return t.TotalSeconds.ToString("0.0") & " s"
		End If
	End Function

	' =================================================================================
	' Phase 1: den Quellbaum durchlaufen
	' =================================================================================
	' Durchlaeuft eine Ebene von Vorkommen und fuegt sie ein oder loest sie auf. Falls
	' eingeschaltet, gruppiert sie die Elemente nach den Browser-Ordnern der Quelle.
	'
	' forceDissolve: True in einem Teilbaum, den ForceDissolveKeywords trifft (etwa ein
	' Rohrverlauf aus Tube & Pipe). Dann wird jede verschachtelte Baugruppe aufgeloest,
	' egal ob Phantom oder Referenz. So erreicht die Rekursion die Einzelteile (Rohre,
	' Schlaeuche, Formstuecke). Sie haelt nicht an einer Zwischen-Unterbaugruppe an und
	' ueberspringt keine "Referenz".
	'
	' parentDesignation: Bezeichnung der aufgeloesten Unterbaugruppe um diese Ebene
	' ("3" fuer S_3), "" auf der obersten Ebene. Steuert die Benennung, siehe TargetName.
	Private Function CollectTree(ByVal occurrences As ComponentOccurrences, _
								 Optional ByVal forceDissolve As Boolean = False, _
								 Optional ByVal parentDesignation As String = "") As List(Of GNode)
		Dim raw As New List(Of GNode)
		Dim mirrorFolders As Boolean = MirrorSourceFolders()

		For Each occ As ComponentOccurrence In occurrences
			If occ.Suppressed Then
				If VerboseLog Then log.Write("  skip (suppressed): " & occ.Name)
				Continue For
			End If
			If (Not occ.Visible) AndAlso (Not IncludeInvisible) Then
				log.SkippedInvisible += 1
				log.Write("  skip (invisible): " & occ.Name)
				Continue For
			End If

			Dim isAssembly As Boolean = _
				(occ.DefinitionDocumentType = DocumentTypeEnum.kAssemblyDocumentObject)
			Dim zoneForceDissolve As Boolean = _
				forceDissolve OrElse (isAssembly AndAlso IsForceDissolveTarget(occ))
			If zoneForceDissolve AndAlso Not forceDissolve Then
				log.Write("  Entering force-dissolve zone (name match): " & occ.Name)
			End If

			' Elemente mit Stuecklistenstruktur Referenz fallen weg, ausser in einer
			' Aufloesezone. Verlaufsinhalte sind oft als "Referenz" markiert.
			If (Not IncludeReference) AndAlso (Not zoneForceDissolve) AndAlso _
				occ.BOMStructure = BOMStructureEnum.kReferenceBOMStructure Then
				If VerboseLog Then log.Write("  skip (reference): " & occ.Name)
				Continue For
			End If

			Dim node As GNode = Nothing

			If isAssembly AndAlso (IsPhantom(occ) OrElse Not OnlyDissolvePhantoms OrElse zoneForceDissolve) Then
				' Aufloesen: nicht einfuegen, sondern in den Inhalt absteigen. Der Inhalt heisst
				' nach der Bezeichnung dieser Baugruppe ("S_3" -> 3). Ohne Bezeichnung gilt die
				' der umgebenden Ebene.
				Dim designation As String = DesignationSuffix(occ.Name)
				If String.IsNullOrEmpty(designation) Then designation = parentDesignation
				Dim children As List(Of GNode) = CollectTree(occ.SubOccurrences, zoneForceDissolve, designation)
				log.Write("  Dissolved sub-assembly: " & occ.Name & "  (" & children.Count & " direct items)")
				If children.Count > 0 Then
					node = New GNode
					node.IsGroup = True
					node.Name = occ.Name
					node.Children = children
				End If
			Else
				' Behalten: Bauteil / Unterbaugruppe an seiner absoluten Lage einfuegen.
				Dim newOcc As ComponentOccurrence = InsertFlat(occ, parentDesignation)
				If newOcc IsNot Nothing Then
					' Behaltene flexible Unterbaugruppe: Ihre innere Stellung gilt pro Instanz.
					' Inventor uebernimmt sie nicht, darum neu setzen.
					If ReposeFlexibles AndAlso isAssembly Then
						Dim isFlex As Boolean = False
						Try : isFlex = occ.Flexible : Catch : End Try
						If isFlex Then ReposeFlexible(occ, newOcc)
					End If

					node = New GNode
					node.IsGroup = False
					node.Name = newOcc.Name
					node.Occ = newOcc
				End If
			End If

			If node IsNot Nothing Then
				If mirrorFolders Then node.SourceFolderPath = GetFolderPath(occ)
				raw.Add(node)
			End If
		Next

		If mirrorFolders Then
			Return GroupByFolderPath(raw)
		Else
			Return raw
		End If
	End Function

	' Fuegt ein Vorkommen an seiner absoluten Lage ins Ziel ein, fixiert und benennt es;
	' Nothing fuer virtuelle Komponenten oder fehlende Dateien.
	Private Function InsertFlat(ByVal occ As ComponentOccurrence, _
								ByVal parentDesignation As String) As ComponentOccurrence
		If TypeOf occ.Definition Is VirtualComponentDefinition Then
			If VerboseLog Then log.Write("  skip (virtual): " & occ.Name)
			log.SkippedNoFile += 1
			Return Nothing
		End If

		' Proxy-Transformation = absolute Lage in der Quellbaugruppe (siehe Kopf).
		Dim world As Matrix = occ.Transformation.Copy()
		Dim newOcc As ComponentOccurrence = Nothing

		' Schneller Weg: occ.Definition ist in diesem Inventor-Prozess schon geladen. Das
		' spart den Umweg ueber den Dateipfad (wichtig fuer wiederholte Bauteile und fuer
		' Dateien auf OneDrive/Netzlaufwerken).
		Try
			newOcc = newDef.Occurrences.AddByComponentDefinition(occ.Definition, world)
		Catch
			newOcc = Nothing
		End Try

		If newOcc Is Nothing Then
			' Rueckfall ueber den Dateipfad
			Dim path As String = SourceFilePath(occ)
			If String.IsNullOrEmpty(path) OrElse Not System.IO.File.Exists(path) Then
				log.Write("  skip (no file): " & occ.Name)
				log.SkippedNoFile += 1
				Return Nothing
			End If
			newOcc = newDef.Occurrences.Add(path, world)
		End If

		If VerifyTransforms AndAlso Not MatrixEquals(newOcc.Transformation, world) Then
			newOcc.Transformation = world
			If VerboseLog Then log.Write("  position reapplied: " & occ.Name)
		End If

		' Zuerst fixieren wuerde eine spaetere Aenderung der Transformation blockieren, darum zuletzt.
		If GroundComponents Then newOcc.Grounded = True

		Dim wanted As String = TargetName(occ, parentDesignation)
		ApplyName(newOcc, wanted, occ.Name, Not String.Equals(wanted, occ.Name))

		' Buchhaltung fuer ModeByPart: Die DATEI bestimmt die Gruppe, nicht der Browsername.
		If opt.FolderMode = FlattenOptions.ModeByPart Then RecordByFile(occ, newOcc)

		log.Inserted += 1
		If VerboseLog Then
			log.Write("  + " & occ.Name)
		ElseIf LogProgressEvery > 0 AndAlso log.Inserted Mod LogProgressEvery = 0 Then
			log.Write("  ... " & log.Inserted & " components inserted")
		End If
		Return newOcc
	End Function

	' Merkt ein eingefuegtes Vorkommen unter dem Dateinamen seiner Quelle vor (fuer ModeByPart).
	Private Sub RecordByFile(ByVal srcOcc As ComponentOccurrence, ByVal newOcc As ComponentOccurrence)
		Dim key As String = SourceFileName(srcOcc)
		Dim bucket As List(Of ComponentOccurrence) = Nothing
		If Not insertedByFile.TryGetValue(key, bucket) Then
			bucket = New List(Of ComponentOccurrence)
			insertedByFile(key) = bucket
			insertedFileOrder.Add(key)
		End If
		bucket.Add(newOcc)
	End Sub

	' Uebertraegt die flexible innere Stellung einer NICHT aufgeloesten Unterbaugruppe
	' vom Original auf das neu eingefuegte Vorkommen.
	'
	' srcOcc und newOcc verweisen auf dieselbe Datei. Ihre innere Struktur ist also gleich
	' (Zahl und Reihenfolge der Untervorkommen). Eine flexible Instanz kann trotzdem von
	' der Master-Geometrie abweichen (etwa ein Scharnier in anderer Stellung). Inventor
	' speichert das pro Vorkommen. Ohne Neusetzen zeigt das neue Vorkommen die
	' Master-Stellung.
	'
	' srcOcc.SubOccurrences liefert als Proxy-Kette die absolute Lage in der Quelle.
	' newOcc.SubOccurrences liefert die absolute Lage in der neuen Baugruppe. newOcc sitzt
	' genau an der Weltlage von srcOcc. Darum gehen die Werte Ebene fuer Ebene 1:1 hinueber.
	Private Sub ReposeFlexible(ByVal srcOcc As ComponentOccurrence, ByVal newOcc As ComponentOccurrence)
		Try
			newOcc.Flexible = True
		Catch ex As Exception
			log.FlexWarnings += 1
			log.Write("  WARN: could not set 'Flexible' for " & srcOcc.Name & ": " & ex.Message)
			Return
		End Try

		Dim warned As Boolean = False
		Try
			warned = CopyInternalPose(srcOcc.SubOccurrences, newOcc.SubOccurrences, srcOcc.Name)
		Catch ex As Exception
			warned = True
			log.Write("  WARN: internal pose of " & srcOcc.Name & " not fully applied: " & ex.Message)
		End Try

		log.FlexReposed += 1
		If warned Then log.FlexWarnings += 1
		If VerboseLog Then log.Write("  Flexible sub-assembly repositioned: " & srcOcc.Name)
	End Sub

	' Rekursiv, Ebene fuer Ebene. Gibt True zurueck, wenn mindestens eine Warnung auftrat.
	Private Function CopyInternalPose(ByVal srcChildren As ComponentOccurrences, _
									  ByVal newChildren As ComponentOccurrences, _
									  ByVal contextName As String) As Boolean
		Dim anyWarn As Boolean = False

		If srcChildren.Count <> newChildren.Count Then
			log.Write("  WARN: structure differs in " & contextName & " (" & _
				srcChildren.Count & " vs " & newChildren.Count & ") - pose may be incomplete.")
			anyWarn = True
		End If

		Dim n As Integer = System.Math.Min(srcChildren.Count, newChildren.Count)
		For i As Integer = 1 To n
			Dim sChild As ComponentOccurrence = srcChildren.Item(i)
			Dim nChild As ComponentOccurrence = newChildren.Item(i)
			Try
				nChild.Transformation = sChild.Transformation.Copy()
			Catch ex As Exception
				log.Write("  WARN: position not applied (" & contextName & "/" & sChild.Name & "): " & ex.Message)
				anyWarn = True
			End Try

			If sChild.DefinitionDocumentType = DocumentTypeEnum.kAssemblyDocumentObject Then
				If CopyInternalPose(sChild.SubOccurrences, nChild.SubOccurrences, _
									contextName & "/" & sChild.Name) Then anyWarn = True
			End If
		Next

		Return anyWarn
	End Function

	' ---------- Ordner der Quelle erkennen ----------
	' Die Browser-Ordner (aussen -> innen) direkt um dieses Vorkommen in der Quelle.
	' Endet beim ersten Elternteil, das kein Ordner ist (umgebendes Vorkommen oder
	' oberster Knoten).
	Private Function GetFolderPath(ByVal occ As ComponentOccurrence) As List(Of String)
		Dim path As New List(Of String)
		If srcPane Is Nothing Then Return path

		Dim node As BrowserNode = Nothing
		Try
			node = srcPane.GetBrowserNodeFromObject(occ)
		Catch
		End Try
		If node Is Nothing Then Return path

		Dim p As BrowserNode = Nothing
		Try : p = node.Parent : Catch : p = Nothing : End Try
		While p IsNot Nothing
			Dim folder As BrowserFolder = Nothing
			Try : folder = TryCast(p.NativeObject, BrowserFolder) : Catch : End Try
			If folder Is Nothing Then Exit While
			path.Insert(0, folder.Name)
			Try : p = p.Parent : Catch : p = Nothing : End Try
		End While

		Return path
	End Function

	' Gruppiert eine flache Liste nach SourceFolderPath zu einem Ordnerbaum. Elemente mit
	' leerem Pfad bleiben auf dieser Ebene.
	Private Function GroupByFolderPath(ByVal items As List(Of GNode)) As List(Of GNode)
		Dim entries As New List(Of PathedNode)
		For Each n As GNode In items
			entries.Add(New PathedNode(n, n.SourceFolderPath))
		Next
		Return GroupByPath(entries)
	End Function

	' Gruppiert nach dem ersten Pfadsegment und steigt fuer den Rest rekursiv ab.
	Private Function GroupByPath(ByVal entries As List(Of PathedNode)) As List(Of GNode)
		Dim result As New List(Of GNode)
		Dim bucketOrder As New List(Of String)
		Dim buckets As New Dictionary(Of String, List(Of PathedNode))

		For Each e As PathedNode In entries
			If E.Path.Count = 0 Then
				result.Add(E.Node)
			Else
				Dim key As String = E.Path(0)
				If Not buckets.ContainsKey(key) Then
					buckets(key) = New List(Of PathedNode)
					bucketOrder.Add(key)
				End If
				' Das erste Segment abtrennen; der Rest wird eine Ebene tiefer behandelt.
				buckets(key).Add(New PathedNode(E.Node, E.Path.GetRange(1, E.Path.Count - 1)))
			End If
		Next

		For Each key As String In bucketOrder
			Dim childItems As List(Of GNode) = GroupByPath(buckets(key))
			Dim g As New GNode
			g.IsGroup = True
			g.Name = key
			g.Children = childItems
			result.Add(g)
		Next

		Return result
	End Function

	' =================================================================================
	' Phase 2: Browser-Ordner bauen
	' =================================================================================
	' ModeStructure: baut Ordner von unten nach oben. Die Knoten der Kinder muessen
	' bereitstehen, wenn der umgebende Ordner entsteht. Gibt die BrowserNodes dieser
	' Ebene als ObjectCollection zurueck.
	Private Function BuildFolders(ByVal items As List(Of GNode)) As ObjectCollection
		Dim coll As ObjectCollection = app.TransientObjects.CreateObjectCollection()

		For Each it As GNode In items
			If it.IsGroup Then
				Dim childColl As ObjectCollection = BuildFolders(it.Children)
				If childColl.Count = 0 Then
					log.Write("  Folder skipped (empty): " & it.Name)
					Continue For
				End If
				Dim fName As String = UniqueFolderName(it.Name)
				Try
					Dim f As BrowserFolder = pane.AddBrowserFolder(fName, childColl)
					log.Folders += 1
					log.Write("  Folder created: " & fName & "  (" & childColl.Count & " items)")
					coll.Add(f.BrowserNode)
				Catch ex As Exception
					log.FolderFails += 1
					log.Write("  ERROR AddBrowserFolder '" & fName & "': " & ex.Message)
					' die Elemente flach weiterreichen, damit sie nicht verloren gehen
					For Each n As Object In childColl : coll.Add(n) : Next
				End Try
			Else
				Dim bn As BrowserNode = Nothing
				Try
					bn = pane.GetBrowserNodeFromObject(it.Occ)
				Catch ex As Exception
					log.Write("  ERROR GetBrowserNodeFromObject '" & it.Name & "': " & ex.Message)
				End Try
				If bn Is Nothing Then
					log.Write("  WARN: no BrowserNode for " & it.Name)
				Else
					coll.Add(bn)
				End If
			End If
		Next

		Return coll
	End Function

	' ModeByPart: ein flacher Ordner pro Quell-DATEI mit all ihren Instanzen. Die
	' Baugruppenstruktur faellt bewusst weg. Der Browser liest sich wie eine Stueckliste.
	Private Sub BuildPartFolders()
		Dim keys As New List(Of String)(insertedFileOrder)
		keys.Sort(StringComparer.OrdinalIgnoreCase)

		For Each key As String In keys
			Dim occs As List(Of ComponentOccurrence) = insertedByFile(key)
			If occs.Count < PartFolderMinCount Then
				If VerboseLog Then log.Write("  Part folder skipped (" & occs.Count & "x): " & key)
				Continue For
			End If

			Dim coll As ObjectCollection = app.TransientObjects.CreateObjectCollection()
			For Each o As ComponentOccurrence In occs
				Dim bn As BrowserNode = Nothing
				Try
					bn = pane.GetBrowserNodeFromObject(o)
				Catch ex As Exception
					log.Write("  ERROR GetBrowserNodeFromObject '" & key & "': " & ex.Message)
				End Try
				If bn IsNot Nothing Then coll.Add(bn)
			Next
			If coll.Count = 0 Then Continue For

			Dim fName As String = key
			If PartFolderShowCount Then fName &= "  (" & occs.Count & "x)"
			fName = UniqueFolderName(fName)
			Try
				pane.AddBrowserFolder(fName, coll)
				log.Folders += 1
				log.Write("  Part folder created: " & fName & "  (" & coll.Count & " instances)")
			Catch ex As Exception
				log.FolderFails += 1
				log.Write("  ERROR AddBrowserFolder '" & fName & "': " & ex.Message)
			End Try
		Next
	End Sub

	' =================================================================================
	' Hilfsfunktionen
	' =================================================================================
	' Voller Pfad der Datei, auf die ein Vorkommen verweist ("" wenn es keine gibt).
	Private Function SourceFilePath(ByVal occ As ComponentOccurrence) As String
		Dim path As String = Nothing
		Try
			path = occ.ReferencedFileDescriptor.FullFileName
		Catch
		End Try
		If String.IsNullOrEmpty(path) Then
			Try
				path = occ.Definition.Document.FullFileName
			Catch
			End Try
		End If
		If path Is Nothing Then Return ""
		Return path
	End Function

	' Dateiname ohne Endung: der Gruppierschluessel fuer ModeByPart. Bewusst NICHT
	' occ.Name. Der Browsername traegt ein Instanzsuffix ("Bracket:3") und laesst sich
	' pro Vorkommen umbenennen.
	Private Function SourceFileName(ByVal occ As ComponentOccurrence) As String
		Dim path As String = SourceFilePath(occ)
		If String.IsNullOrEmpty(path) Then Return occ.Name
		Return System.IO.Path.GetFileNameWithoutExtension(path)
	End Function

	' ---------- Namen ----------
	' Name fuer die eingefuegte Kopie von occ, siehe "Namen aufgeloester Komponenten" oben.
	' Der Quellname bleibt, wenn die Benennung aus ist oder occ auf der obersten Ebene liegt.
	Private Function TargetName(ByVal occ As ComponentOccurrence, ByVal parentDesignation As String) As String
		If Not opt.NameFromParent OrElse String.IsNullOrEmpty(parentDesignation) Then Return occ.Name
		Dim prefix As String = Nothing
		If prefixTable Is Nothing OrElse Not prefixTable.TryGetValue(SourceFileName(occ), prefix) Then
			prefix = StripInstanceSuffix(occ.Name)
		End If
		Return prefix & "_" & parentDesignation
	End Function

	' Setzt den Browsernamen eines neuen Vorkommens und haelt die Namen eindeutig.
	' generated = True   der Name wurde hergeleitet (<Praefix>_<Bezeichnung>): ein Duplikat
	'                    bekommt ein Instanzsuffix ("F_1:2") und eine Warnung.
	' generated = False  der Quellname bleibt. Ist er schon vergeben, bleibt Inventors
	'                    eigener Instanzname. Der ist eindeutig, keine Warnung noetig.
	' Ein Name, den Inventor ablehnt, ist nie fatal, der automatische Name bleibt.
	Private Sub ApplyName(ByVal newOcc As ComponentOccurrence, ByVal wanted As String, _
						  ByVal srcName As String, ByVal generated As Boolean)
		Dim name As String = wanted
		If usedOccNames.Contains(name) Then
			If Not generated Then
				If VerboseLog Then log.Write("  name '" & wanted & "' already taken, Inventor's stays: " & newOcc.Name)
				usedOccNames.Add(newOcc.Name)
				Return
			End If
			Dim k As Integer = 1
			While usedOccNames.Contains(name)
				k += 1
				name = wanted & ":" & k
			End While
			log.NameConflicts += 1
			log.Write("  WARN: name '" & wanted & "' already taken -> '" & name & "'  (source: " & srcName & ")")
		End If

		Try
			If Not String.Equals(newOcc.Name, name) Then newOcc.Name = name
			usedOccNames.Add(name)
			If generated Then
				log.Renamed += 1
				If VerboseLog Then log.Write("  named: " & srcName & " -> " & name)
			End If
		Catch ex As Exception
			If generated Then
				log.NameFails += 1
				log.Write("  WARN: name '" & name & "' refused for " & srcName & ": " & ex.Message)
			ElseIf VerboseLog Then
				log.Write("  name '" & name & "' refused, Inventor's stays: " & newOcc.Name)
			End If
			Try : usedOccNames.Add(newOcc.Name) : Catch : End Try
		End Try
	End Sub

	' Hintere Bezeichnung eines Unterbaugruppennamens: der Text nach dem letzten "_" oder ":".
	' "S_3" -> "3", "Mast_Fundament:2" -> "2", "Geruest:1" -> "1", "Frame" -> "".
	Friend Shared Function DesignationSuffix(ByVal name As String) As String
		If String.IsNullOrEmpty(name) Then Return ""
		Dim i As Integer = System.Math.Max(name.LastIndexOf("_"c), name.LastIndexOf(":"c))
		If i < 0 Then Return ""
		Return name.Substring(i + 1).Trim()
	End Function

	' "Motorantrieb:1" -> "Motorantrieb". Ein Name ohne Inventors Suffix ":n" bleibt, wie er ist.
	Friend Shared Function StripInstanceSuffix(ByVal name As String) As String
		If String.IsNullOrEmpty(name) Then Return ""
		Dim m As System.Text.RegularExpressions.Match = _
			System.Text.RegularExpressions.Regex.Match(name, "^(.*?):\d+$")
		If m.Success Then Return m.Groups(1).Value
		Return name
	End Function

	' "Motorantrieb=MA; Gestaenge=G" -> Dateiname -> Praefix, Schluessel ohne Ruecksicht auf
	' Gross-/Kleinschreibung. Fehlerhafte Eintraege werden uebergangen.
	Friend Shared Function ParsePrefixTable(ByVal table As String) As Dictionary(Of String, String)
		Dim result As New Dictionary(Of String, String)(StringComparer.OrdinalIgnoreCase)
		If String.IsNullOrEmpty(table) Then Return result
		For Each entry As String In table.Split(";"c)
			Dim eq As Integer = entry.IndexOf("="c)
			If eq <= 0 Then Continue For
			Dim key As String = entry.Substring(0, eq).Trim()
			Dim value As String = entry.Substring(eq + 1).Trim()
			If key.Length > 0 AndAlso value.Length > 0 Then result(key) = value
		Next
		Return result
	End Function

	' True, wenn Name oder Datei des Vorkommens ein Wort aus ForceDissolveKeywords enthaelt.
	Private Function IsForceDissolveTarget(ByVal occ As ComponentOccurrence) As Boolean
		If ForceDissolveKeywords Is Nothing OrElse ForceDissolveKeywords.Length = 0 Then Return False

		Dim occName As String = occ.Name
		Dim fileName As String = ""
		Try
			fileName = System.IO.Path.GetFileNameWithoutExtension(occ.Definition.Document.FullFileName)
		Catch
		End Try

		For Each kw As String In ForceDissolveKeywords
			If String.IsNullOrEmpty(kw) Then Continue For
			If occName.IndexOf(kw, StringComparison.OrdinalIgnoreCase) >= 0 Then Return True
			If fileName.IndexOf(kw, StringComparison.OrdinalIgnoreCase) >= 0 Then Return True
		Next
		Return False
	End Function

	' True fuer eine Phantom-Unterbaugruppe, am Vorkommen oder an ihrer Datei gesetzt.
	Private Function IsPhantom(ByVal occ As ComponentOccurrence) As Boolean
		If occ.BOMStructure = BOMStructureEnum.kPhantomBOMStructure Then Return True
		If occ.BOMStructure = BOMStructureEnum.kDefaultBOMStructure Then
			' Ergebnis pro Datei zwischenspeichern: Dieselbe Unterbaugruppe kommt in grossen
			' Baugruppen oft mehrfach vor. Das spart wiederholte COM-Zugriffe.
			Dim key As String = Nothing
			Try
				key = occ.Definition.Document.FullFileName
			Catch
			End Try
			If String.IsNullOrEmpty(key) Then Return False

			Dim cached As Boolean
			If phantomCache.TryGetValue(key, cached) Then Return cached

			Dim result As Boolean = False
			Try
				Dim d As Document = CType(occ.Definition.Document, Document)
				result = (d.ComponentDefinition.BOMStructure = BOMStructureEnum.kPhantomBOMStructure)
			Catch
			End Try
			phantomCache(key) = result
			Return result
		End If
		Return False
	End Function

	' True, wenn zwei 4x4-Matrizen bis auf Rundung gleich sind.
	Private Function MatrixEquals(ByVal a As Matrix, ByVal b As Matrix) As Boolean
		For r As Integer = 1 To 4
			For c As Integer = 1 To 4
				If System.Math.Abs(a.Cell(r, c) - b.Cell(r, c)) > 0.0000001 Then Return False
			Next
		Next
		Return True
	End Function

	' Ein im Ergebnis noch freier Ordnername; Doppelte bekommen " (2)", " (3)", ...
	Private Function UniqueFolderName(ByVal baseName As String) As String
		If String.IsNullOrEmpty(baseName) Then baseName = "Group"
		Dim name As String = baseName
		Dim k As Integer = 1
		While usedFolderNames.Contains(name.ToLowerInvariant())
			k += 1
			name = baseName & " (" & k & ")"
		End While
		usedFolderNames.Add(name.ToLowerInvariant())
		Return name
	End Function

	' Das Browser-Fenster "Model" eines Dokuments, sonst das aktive.
	Private Function GetModelPane(ByVal doc As AssemblyDocument) As BrowserPane
		Try
			Return doc.BrowserPanes.Item("Model")
		Catch
		End Try
		Try
			Return doc.BrowserPanes.ActivePane
		Catch
		End Try
		Return Nothing
	End Function

	' Der Zielpfad neben der Quelle: <name>_no_phantoms.iam.
	Private Function BuildTargetPath(ByVal src As String) As String
		Return System.IO.Path.Combine(System.IO.Path.GetDirectoryName(src), _
			System.IO.Path.GetFileNameWithoutExtension(src) & TargetSuffix & ".iam")
	End Function

	' Schliesst ein offenes Dokument mit dem Zielpfad (ausser keepDoc) ohne Speichern.
	Private Sub CloseIfOpen(ByVal targetPath As String, ByVal keepDoc As Document)
		For i As Integer = app.Documents.Count To 1 Step -1
			Dim d As Document = app.Documents.Item(i)
			If Not d Is keepDoc AndAlso _
				String.Equals(d.FullFileName, targetPath, StringComparison.OrdinalIgnoreCase) Then
				d.Close(True)
			End If
		Next
	End Sub

End Class

Imports Inventor
Imports System.Collections.Generic
Imports WF = System.Windows.Forms
' Note: System.Windows.Forms is deliberately NOT imported unqualified. It shares
' several type names with the Inventor namespace (View, Application, ...), which
' makes those names ambiguous. Everything from WinForms goes through the WF alias.

' =====================================================================================
' RVT_Flatten_Macro
' -------------------------------------------------------------------------------------
' Creates a copy of the active assembly in which phantom sub-assemblies are dissolved,
' while every part keeps its exact position from the original assembly.
'
' Flow:
'   1. Validate the active document and derive the target path.
'   2. Options dialog: folder mode, component naming, and - if the target already
'      exists - overwrite vs. write a new indexed file.
'   3. Phase 1  Walk the source tree, insert components at their absolute position,
'               name them after the sub-assembly they came from (see "Names of
'               dissolved components" in the configuration) and collect the intended
'               structure as an in-memory tree (GNode).
'   4. Update.
'   5. Phase 2  Build browser folders according to the chosen folder mode.
'   6. Save, close, re-open with a live UI, log, report.
'
' Entry points:
'   Main            the iLogic rule: dialog, work, message box.
'   RunWithOptions  the same work without any UI, for the test harness (RuleCheck).
'
' Position accuracy: occurrences reached through SubOccurrences are proxies in the
' context of the top-level assembly, so occ.Transformation is already the ABSOLUTE
' matrix in the source assembly. It is used as-is - no matrix accumulation.
'
' Nested types:
'   FlattenOptions  the choices the dialog produces (folder mode, target path)
'   RunLog          run protocol and counters
'   OptionsDialog   the WinForms start window
'   GNode           node of the intermediate structure tree
'   PathedNode      helper while regrouping by source folder path
' =====================================================================================
Class RVT_Flatten_Macro

	' =================================================================================
	' FlattenOptions - result of the start dialog
	' =================================================================================
	Friend Class FlattenOptions
		Public Const ModeNone As Integer = 0        ' flat list, no folders
		Public Const ModeStructure As Integer = 1   ' dissolved sub-assemblies become folders
		Public Const ModeByPart As Integer = 2      ' one folder per part FILE, holding all its instances

		Public Accepted As Boolean = False
		Public FolderMode As Integer = ModeByPart
		Public PreserveSourceFolders As Boolean = True
		Public NameFromParent As Boolean = True     ' <prefix>_<designation of the dissolved sub-assembly>
		Public TargetPath As String = ""

		Public Shared Function ModeName(ByVal mode As Integer) As String
			If mode = ModeStructure Then Return "AssemblyStructure"
			If mode = ModeByPart Then Return "ByPartFile"
			Return "None"
		End Function
	End Class

	' =================================================================================
	' RunLog - protocol plus the counters that end up in the summary
	' -------------------------------------------------------------------------------
	' The iLogic "Logger" is an instance member that only the outer rule class can
	' reach, so it is handed in as a callback instead of being called from here.
	' =================================================================================
	Private Class RunLog
		Private sb As New System.Text.StringBuilder()
		Private sink As Action(Of String)

		Public Inserted As Integer = 0
		Public Renamed As Integer = 0          ' components named after their sub-assembly
		Public NameConflicts As Integer = 0    ' wanted name already taken -> suffix added
		Public NameFails As Integer = 0        ' Inventor refused the name
		Public Folders As Integer = 0
		Public FolderFails As Integer = 0
		Public SkippedNoFile As Integer = 0
		Public SkippedInvisible As Integer = 0
		Public FlexReposed As Integer = 0
		Public FlexWarnings As Integer = 0

		Public Sub New(ByVal iLogicSink As Action(Of String))
			sink = iLogicSink
		End Sub

		Public Sub Write(ByVal msg As String)
			sb.AppendLine(msg)
			If sink IsNot Nothing Then
				Try
					sink(msg)             ' iLogic log window
				Catch
				End Try
			End If
			Try
				System.Diagnostics.Trace.WriteLine("[Flatten] " & msg)
			Catch
			End Try
		End Sub

		Public Sub SaveTo(ByVal logPath As String)
			Try
				System.IO.File.WriteAllText(logPath, sb.ToString())
			Catch
			End Try
		End Sub
	End Class

	' =================================================================================
	' OptionsDialog - single start window, built without a designer
	' -------------------------------------------------------------------------------
	' Combines three decisions:
	'   * the folder mode (none / assembly structure / one folder per part file),
	'   * whether dissolved components are named after their sub-assembly,
	'   * and - only if the target file already exists - overwrite vs. new index.
	'
	' Layout note: every position/size is set through the plain Integer members
	' (SetBounds / Width / Height). The iLogic rule compiler carries no reference to
	' System.Drawing, so System.Drawing.Point and System.Drawing.Size cannot be used
	' here. For the same reason Form.ClientSize, Form.AcceptButton and
	' Form.CancelButton are avoided - the window is sized via Width/Height plus a
	' fixed allowance for the dialog border and title bar. AutoSize is switched off
	' on every label/checkbox/radio so SetBounds applies and long captions wrap.
	' =================================================================================
	Private Class OptionsDialog
		Private Const MaxIndex As Integer = 999   ' upper bound when searching for a free "_NNN" name

		Private rbStructure As WF.RadioButton
		Private chkPreserve As WF.CheckBox
		Private chkNames As WF.CheckBox
		Private dpiScale As Double = 1.0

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

			' Every position/size below is an absolute pixel value tuned for a 96 DPI
			' layout. Text itself is always rendered at the real device DPI, so on a
			' scaled display (125%, 150%, ...) a fixed 96-DPI box is physically too
			' small for its own caption and clips it mid-word. Control.DeviceDpi (a
			' plain Integer - System.Drawing is not referenced by the iLogic rule
			' compiler, see note above) gives the actual DPI of the screen the dialog
			' opens on; every constant below is scaled by dpi / 96 through S(...).
			dpiScale = CDbl(frm.DeviceDpi) / 96.0

			Dim W As Integer = S(720)                ' client width the layout is built on
			Dim ChromeW As Integer = S(16)           ' left + right window border
			Dim ChromeH As Integer = S(39)           ' title bar + top/bottom border
			Dim M As Integer = S(14)                 ' outer margin
			Dim IW As Integer = W - 2 * M            ' inner width (group boxes)
			Dim CW As Integer = W - 2 * M - S(32)    ' control width inside a group box

			Dim lblSrc As New WF.Label()
			lblSrc.AutoSize = False
			lblSrc.Text = "Source:  " & srcFileName
			lblSrc.AutoEllipsis = True
			lblSrc.SetBounds(M, S(12), IW, S(18))
			frm.Controls.Add(lblSrc)

			' --- folder mode ---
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

			' Dependent sub-option: only meaningful for the assembly structure mode.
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

			' --- component names ---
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

			' --- target file / conflict handling ---
			Dim grpTTop As Integer = grpNTop + grpNHeight + M
			Dim grpTHeight As Integer = S(70)
			If targetExists Then grpTHeight = S(142)   ' extra room for the two radio buttons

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

				' Default is the non-destructive option.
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

			' --- buttons (closing via the window's X also returns Cancel) ---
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
				' Sub-option can never be active on its own.
				result.PreserveSourceFolders = rbStructure.Checked AndAlso chkPreserve.Checked
				result.NameFromParent = chkNames.Checked
				If rbIndex IsNot Nothing AndAlso rbIndex.Checked Then result.TargetPath = indexedPath
			End If

			frm.Dispose()
			Return result
		End Function

		' Scales a 96-DPI pixel value to the dialog's actual DeviceDpi (see dpiScale).
		Private Function S(ByVal px As Integer) As Integer
			Return CInt(Math.Round(px * dpiScale))
		End Function

		' Keeps the dependent sub-option in sync with the assembly-structure radio button.
		Private Sub OnFolderModeChanged(ByVal sender As Object, ByVal e As EventArgs)
			If rbStructure IsNot Nothing AndAlso chkPreserve IsNot Nothing Then
				chkPreserve.Enabled = rbStructure.Checked
			End If
		End Sub

		' Returns the next free file name with a numeric "_NNN" suffix.
		' "Assembly_no_phantoms.iam"      -> "Assembly_no_phantoms_001.iam"
		' "Assembly_no_phantoms_007.iam"  -> "Assembly_no_phantoms_008.iam" (first free one)
		Private Function NextFreeIndexedPath(ByVal basePath As String) As String
			Dim dir As String = System.IO.Path.GetDirectoryName(basePath)
			Dim stem As String = System.IO.Path.GetFileNameWithoutExtension(basePath)
			Dim ext As String = System.IO.Path.GetExtension(basePath)
			Dim start As Integer = 1

			' Continue counting if the name already carries an index.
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
			Return basePath   ' give up: caller then falls back to overwrite semantics
		End Function
	End Class

	' =================================================================================
	' Tree nodes
	' =================================================================================
	' Node of the intermediate tree (collect first, build folders after Update2)
	Private Class GNode
		Public IsGroup As Boolean
		Public Name As String
		Public Occ As ComponentOccurrence
		Public Children As New List(Of GNode)
		Public SourceFolderPath As New List(Of String)   ' folder path (outer -> inner) this item sat in, in the source browser
	End Class

	' Helper pair used while regrouping a flat list by folder path
	Private Class PathedNode
		Public Node As GNode
		Public Path As List(Of String)
		Public Sub New(ByVal n As GNode, ByVal p As List(Of String))
			Node = n
			Path = p
		End Sub
	End Class

	' =================================================================================
	' Configuration
	' =================================================================================
	' Pre-selection in the options dialog
	Private Const DefaultFolderMode As Integer = FlattenOptions.ModeByPart
	Private Const DefaultPreserveSourceFolders As Boolean = True
	Private Const DefaultNameFromParent As Boolean = True

	' ---- Names of dissolved components ----
	' A component that comes out of a dissolved sub-assembly is renamed to
	'     <prefix>_<designation>
	' <designation> is the trailing part of the enclosing sub-assembly's name, after
	' its last "_" or ":"  ("S_3" -> 3, "Mast_Fundament:2" -> 2, "Geruest:1" -> 1).
	' With nested sub-assemblies the nearest dissolved one counts, so Fundament:1
	' inside Mast_Fundament:2 inside Geruest:1 becomes F_2. A sub-assembly whose name
	' has no such suffix passes the designation of its own parent down.
	' <prefix> is looked up in PrefixByFile by the component's FILE name without
	' extension. Files that are not listed use the component's own name without its
	' instance suffix ("Querstreben:1" -> "Querstreben_1").
	' Components at the top level of the source assembly keep their names (SA_1, FD_A ...).
	' A name that is already taken gets an instance suffix ("F_1", "F_1:2", ...) and a
	' warning in the log. The pre-selection can be changed in the dialog for every run.
	'
	' Entries "<file name>=<prefix>", separated by ";".
	Private Const PrefixByFile As String = _
		"Motorantrieb=MA; Leistungsschalter=S; Gestaenge=G; Fundament=F; Mast=M; Querstreben=QS"

	Private Const TargetSuffix As String = "_no_phantoms"
	Private Const OnlyDissolvePhantoms As Boolean = True   ' True  = dissolve phantom sub-assemblies only, keep real sub-assemblies
	'                                                        False = flatten everything down to individual parts
	Private Const IncludeInvisible As Boolean = False
	Private Const IncludeReference As Boolean = False
	Private Const GroundComponents As Boolean = True
	Private Const OpenResult As Boolean = True
	Private Const ReopenResult As Boolean = True            ' close + re-open the result so its window is drawn correctly
	Private Const VerboseLog As Boolean = False             ' True = log every single component (slow on large assemblies)
	Private Const LogProgressEvery As Integer = 200         ' progress line every N parts, even if VerboseLog = False
	Private Const VerifyTransforms As Boolean = False       ' True = verify every position via COM after insert (debugging only)
	Private Const ReposeFlexibles As Boolean = True         ' apply internal pose of flexible, non-dissolved sub-assemblies

	' ModeByPart only: minimum number of instances of the same file before a folder is
	' created. 2 = group duplicates and leave unique parts at top level,
	' 1 = give every part its own folder.
	Private Const PartFolderMinCount As Integer = 2
	Private Const PartFolderShowCount As Boolean = False    ' True appends " (12x)" to the folder name

	' Occurrence/file names (case-insensitive substring match) that must always be
	' fully dissolved down to their leaf parts, no matter their own BOM structure.
	' Use this for Tube & Pipe / routing runs: Inventor typically marks their
	' internal structure as "Reference" (which would otherwise be skipped, see
	' IncludeReference) and/or keeps intermediate segment sub-assemblies that are
	' not themselves marked "Phantom" (which would otherwise stop OnlyDissolvePhantoms
	' one level too early). Leave the array empty to disable this behaviour.
	'
	' Note: the "Rohr-und Leitungsverlaeufe" node shown at the top of the browser is
	' NOT an occurrence (it is a native Inventor category, like "Origin" or
	' "Representations") and can never be matched here. The actual occurrences are
	' the individual runs Inventor generates below it, named "Verlauf 01", "Verlauf 02", ...
	' - that is what needs to be matched, and everything nested under it (e.g.
	' "Flexibler Schlauch 01" / "Schlauch 01") is then dissolved automatically as
	' the force-dissolve flag cascades down the recursion.
	Private ForceDissolveKeywords As String() = {"Verlauf", "Rohrverlauf", "Leitungsverlauf"}

	' =================================================================================
	' State
	' =================================================================================
	Private opt As New FlattenOptions          ' set by the dialog (or by RunWithOptions)
	Private log As RunLog                      ' created in Main (needs the Logger callback)
	Private interactive As Boolean = True      ' False in the test harness: no message boxes
	Private prefixTable As Dictionary(Of String, String)   ' parsed from PrefixByFile
	Private usedOccNames As New HashSet(Of String)(StringComparer.OrdinalIgnoreCase)

	Private app As Inventor.Application
	Private newDef As AssemblyComponentDefinition
	Private pane As BrowserPane                ' browser pane of the new (target) document
	Private srcPane As BrowserPane             ' browser pane of the source document
	Private usedFolderNames As New HashSet(Of String)
	Private phantomCache As New Dictionary(Of String, Boolean)

	' ModeByPart bookkeeping: inserted occurrences grouped by source file name.
	Private insertedByFile As New Dictionary(Of String, List(Of ComponentOccurrence))(StringComparer.OrdinalIgnoreCase)
	Private insertedFileOrder As New List(Of String)

	' =================================================================================
	' Entry point
	' =================================================================================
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

		' Close a previously generated result document first: it must not hold a lock,
		' and File.Exists has to reflect the real state on disk for the dialog.
		CloseIfOpen(targetPath, srcDoc)

		' Startup dialog. Cancel aborts the whole run. When the target already exists it
		' either keeps the path (overwrite) or returns the next free "_NNN" name.
		Dim dlg As New OptionsDialog()
		opt = dlg.Show(System.IO.Path.GetFileName(srcDoc.FullFileName), targetPath, _
					   DefaultFolderMode, DefaultPreserveSourceFolders, DefaultNameFromParent)
		If Not opt.Accepted Then Return

		Notify(Execute(srcDoc))
	End Sub

	' Entry point without any UI, used by the test harness (RuleCheck): no dialog, no
	' message boxes, everything goes to the log sink. Returns the summary text.
	' An empty TargetPath means "next to the source", like the rule does it.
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

	' The work itself: build the copy, save it, show it. Returns the text for the final
	' message - the summary, or the error.
	Private Function Execute(ByVal srcDoc As AssemblyDocument) As String
		Dim sw As System.Diagnostics.Stopwatch = System.Diagnostics.Stopwatch.StartNew()
		Dim targetPath As String = opt.TargetPath
		Dim failure As String = Nothing

		' Still present => the user chose "overwrite". Remove it before building.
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

		' The source browser pane is only needed when existing folders are mirrored.
		If MirrorSourceFolders() Then
			srcPane = GetModelPane(srcDoc)
			If srcPane Is Nothing Then log.Write("WARN: source browser pane not found -> existing folders will not be preserved.")
		End If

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
			' the document must be visible/open for browser folders to work
			Dim makeVisible As Boolean = OpenResult Or (opt.FolderMode <> FlattenOptions.ModeNone)
			newDoc = CType(app.Documents.Add( _
				DocumentTypeEnum.kAssemblyDocumentObject, tmpl, makeVisible), AssemblyDocument)
			newDef = newDoc.ComponentDefinition

			' --- Phase 1: insert components, collect structure as an intermediate tree ---
			Dim tree As List(Of GNode) = CollectTree(srcDoc.ComponentDefinition.Occurrences)
			log.Write("Phase 1 done: " & log.Inserted & " components inserted, " & _
				log.SkippedNoFile & " skipped.")

			newDoc.Update2(True)

			' --- Phase 2: build browser folders after the update ---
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

			' Restore the UI before the result is shown. Building with ScreenUpdating
			' off and user interaction disabled leaves the new document window in a
			' half-drawn state (missing browser icons, stale toolbars) - which is why
			' the window has to be brought back with a live UI, not just repainted.
			app.ScreenUpdating = prevScreen
			app.SilentOperation = prevSilent
			app.UserInterfaceManager.UserInteractionDisabled = prevInteraction
			uiRestored = True

			If ReopenResult Then
				' Close and re-open: the fresh window is created with the UI fully
				' live and is therefore drawn correctly.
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

	' Bridge to the iLogic log window. Must live in this class: "Logger" is an instance
	' member of the generated rule type and is not visible from a nested class.
	Private Sub WriteToILogicLog(ByVal msg As String)
		Try
			Logger.Info(msg)
		Catch
		End Try
	End Sub

	' Final message: a message box in the rule, a log line in the headless harness.
	Private Sub Notify(ByVal msg As String)
		If String.IsNullOrEmpty(msg) Then Return
		If interactive Then
			WF.MessageBox.Show(msg, "Flatten")
		Else
			log.Write(msg)
		End If
	End Sub

	' True while the source browser folders have to be mirrored into the result.
	Private Function MirrorSourceFolders() As Boolean
		Return opt.FolderMode = FlattenOptions.ModeStructure AndAlso opt.PreserveSourceFolders
	End Function

	' ---------- Result window ----------
	' Opens the saved file with the UI live and fits the view.
	Private Sub ShowResult(ByVal targetPath As String)
		Try
			Dim resultDoc As Document = app.Documents.Open(targetPath, True)
			RefreshWindow(resultDoc)
		Catch ex As Exception
			log.Write("WARN: could not re-open the result: " & ex.Message)
		End Try
	End Sub

	' Forces Inventor to redraw the document window. DoEvents lets the pending paint
	' messages run before Fit/Update, otherwise the browser can stay half-drawn.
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
	' Phase 1 - walk the source tree
	' =================================================================================
	' Walks one level of occurrences, inserts/dissolves them, and (if enabled)
	' regroups the resulting items according to the browser folders that already
	' exist for this level in the source document.
	'
	' forceDissolve: True once we are inside a sub-tree matched by
	' ForceDissolveKeywords (e.g. a Tube & Pipe routing run). While True, every
	' nested assembly is dissolved unconditionally - regardless of its own
	' Phantom/Reference BOM structure - so the recursion reaches the actual leaf
	' parts (tubes, pipes, fittings) instead of stopping at an intermediate
	' segment sub-assembly or being skipped as "Reference".
	'
	' parentDesignation: designation of the dissolved sub-assembly this level sits
	' in ("3" for S_3), "" at the top level. Drives the naming, see TargetName.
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

			' Reference-BOM items are skipped by default, but not inside a force-dissolve
			' zone - routing content is often marked "Reference" and must still come through.
			If (Not IncludeReference) AndAlso (Not zoneForceDissolve) AndAlso _
				occ.BOMStructure = BOMStructureEnum.kReferenceBOMStructure Then
				If VerboseLog Then log.Write("  skip (reference): " & occ.Name)
				Continue For
			End If

			Dim node As GNode = Nothing

			If isAssembly AndAlso (IsPhantom(occ) OrElse Not OnlyDissolvePhantoms OrElse zoneForceDissolve) Then
				' Dissolve: do not insert this assembly, recurse into its content instead.
				' Its content is named after this assembly's designation ("S_3" -> 3);
				' without one, the designation of the enclosing level is passed on.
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
				' Keep: insert the part / sub-assembly at its absolute position.
				Dim newOcc As ComponentOccurrence = InsertFlat(occ, parentDesignation)
				If newOcc IsNot Nothing Then
					' Kept (non-dissolved) but flexible sub-assembly: its internal pose is
					' per-instance and is not carried over automatically -> reapply it.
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

	Private Function InsertFlat(ByVal occ As ComponentOccurrence, _
								ByVal parentDesignation As String) As ComponentOccurrence
		If TypeOf occ.Definition Is VirtualComponentDefinition Then
			If VerboseLog Then log.Write("  skip (virtual): " & occ.Name)
			log.SkippedNoFile += 1
			Return Nothing
		End If

		' Proxy transformation = absolute position in the source assembly (see header).
		Dim world As Matrix = occ.Transformation.Copy()
		Dim newOcc As ComponentOccurrence = Nothing

		' Fast path: the definition is already loaded in this Inventor process
		' (occ.Definition), so no file/path round-trip is needed (relevant for
		' repeated parts, or files on OneDrive/network drives).
		Try
			newOcc = newDef.Occurrences.AddByComponentDefinition(occ.Definition, world)
		Catch
			newOcc = Nothing
		End Try

		If newOcc Is Nothing Then
			' Fallback via file path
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

		' Grounding first would block a later Transformation change, so it comes last.
		If GroundComponents Then newOcc.Grounded = True

		Dim wanted As String = TargetName(occ, parentDesignation)
		ApplyName(newOcc, wanted, occ.Name, Not String.Equals(wanted, occ.Name))

		' Bookkeeping for ModeByPart: the FILE decides the group, not the occurrence
		' name shown in the browser.
		If opt.FolderMode = FlattenOptions.ModeByPart Then RecordByFile(occ, newOcc)

		log.Inserted += 1
		If VerboseLog Then
			log.Write("  + " & occ.Name)
		ElseIf LogProgressEvery > 0 AndAlso log.Inserted Mod LogProgressEvery = 0 Then
			log.Write("  ... " & log.Inserted & " components inserted")
		End If
		Return newOcc
	End Function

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

	' Applies the individual (flexible) internal pose of a NON-dissolved sub-assembly
	' from the original to the newly inserted occurrence.
	'
	' Background: srcOcc/newOcc reference the same assembly file, so they have an
	' identical internal structure (same number/order of sub-occurrences). For a
	' flexible instance, the internal arrangement can still differ from the master
	' geometry (e.g. a hinge in a different position). That deviation is stored per
	' occurrence and has to be reapplied manually after inserting - otherwise the
	' new occurrence shows the master pose.
	'
	' srcOcc.SubOccurrences (as a proxy chain rooted at the source top-level assembly)
	' already returns the absolute position within the source assembly; newOcc.SubOccurrences
	' returns the equivalent absolute position within the new assembly. Since newOcc sits
	' exactly at srcOcc's world position, the values can be copied 1:1, level by level
	' (order does not matter since the structure is identical).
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

	' Recursive, level by level. Returns True if at least one warning occurred.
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

	' ---------- Source folder detection ----------
	' Returns the chain of browser folder names (outer -> inner) that directly
	' encloses this occurrence in the source document's browser, stopping as soon
	' as a non-folder parent (the real containing occurrence, or the top node) is
	' reached.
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

	' Regroups a flat list of items into a folder tree, based on each item's
	' SourceFolderPath. Items with an empty path stay at this level.
	Private Function GroupByFolderPath(ByVal items As List(Of GNode)) As List(Of GNode)
		Dim entries As New List(Of PathedNode)
		For Each n As GNode In items
			entries.Add(New PathedNode(n, n.SourceFolderPath))
		Next
		Return GroupByPath(entries)
	End Function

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
				' Strip the first segment; the rest is handled one level deeper.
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
	' Phase 2 - build browser folders
	' =================================================================================
	' ModeStructure: builds folders bottom-up: children first, so their nodes are
	' available when the enclosing folder is created. Returns an ObjectCollection with
	' the BrowserNodes of this level.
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
					' pass the items through flat so they are not lost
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

	' ModeByPart: one flat folder per source FILE, holding every instance of it.
	' The assembly structure is deliberately ignored here - the result reads like a
	' parts list in the browser.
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
	' Helpers
	' =================================================================================
	' Full path of the file an occurrence references ("" if there is none).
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

	' File name without extension - the grouping key for ModeByPart.
	' Deliberately NOT occ.Name: the browser name carries an instance suffix
	' ("Bracket:3") and can be renamed per occurrence.
	Private Function SourceFileName(ByVal occ As ComponentOccurrence) As String
		Dim path As String = SourceFilePath(occ)
		If String.IsNullOrEmpty(path) Then Return occ.Name
		Return System.IO.Path.GetFileNameWithoutExtension(path)
	End Function

	' ---------- Names ----------
	' Name for the inserted copy of occ, see "Names of dissolved components" above.
	' Returns the source name unchanged when the naming is off or occ sits at the
	' top level (no enclosing dissolved sub-assembly).
	Private Function TargetName(ByVal occ As ComponentOccurrence, ByVal parentDesignation As String) As String
		If Not opt.NameFromParent OrElse String.IsNullOrEmpty(parentDesignation) Then Return occ.Name
		Dim prefix As String = Nothing
		If prefixTable Is Nothing OrElse Not prefixTable.TryGetValue(SourceFileName(occ), prefix) Then
			prefix = StripInstanceSuffix(occ.Name)
		End If
		Return prefix & "_" & parentDesignation
	End Function

	' Sets the browser name of a new occurrence and keeps the names unique.
	'   generated = True   the name was derived (<prefix>_<designation>): a duplicate
	'                      gets an instance suffix ("F_1:2") and a warning.
	'   generated = False  the source name is kept: if another component already
	'                      carries it, Inventor's own instance name stays - it is
	'                      unique by construction, no warning needed.
	' A name Inventor refuses is never fatal, the automatic name stays.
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

	' Trailing designation of a sub-assembly name: the text after the last "_" or ":".
	' "S_3" -> "3", "Mast_Fundament:2" -> "2", "Geruest:1" -> "1", "Frame" -> "".
	Friend Shared Function DesignationSuffix(ByVal name As String) As String
		If String.IsNullOrEmpty(name) Then Return ""
		Dim i As Integer = System.Math.Max(name.LastIndexOf("_"c), name.LastIndexOf(":"c))
		If i < 0 Then Return ""
		Return name.Substring(i + 1).Trim()
	End Function

	' "Motorantrieb:1" -> "Motorantrieb". A name without Inventor's ":n" suffix stays as it is.
	Friend Shared Function StripInstanceSuffix(ByVal name As String) As String
		If String.IsNullOrEmpty(name) Then Return ""
		Dim m As System.Text.RegularExpressions.Match = _
			System.Text.RegularExpressions.Regex.Match(name, "^(.*?):\d+$")
		If m.Success Then Return m.Groups(1).Value
		Return name
	End Function

	' "Motorantrieb=MA; Gestaenge=G" -> file name -> prefix, keys case-insensitive.
	' Malformed entries are ignored.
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

	Private Function IsPhantom(ByVal occ As ComponentOccurrence) As Boolean
		If occ.BOMStructure = BOMStructureEnum.kPhantomBOMStructure Then Return True
		If occ.BOMStructure = BOMStructureEnum.kDefaultBOMStructure Then
			' Cache the result per referenced file: the same (phantom) sub-assembly often
			' appears multiple times in large assemblies -> avoids repeated COM access.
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

	Private Function MatrixEquals(ByVal a As Matrix, ByVal b As Matrix) As Boolean
		For r As Integer = 1 To 4
			For c As Integer = 1 To 4
				If System.Math.Abs(a.Cell(r, c) - b.Cell(r, c)) > 0.0000001 Then Return False
			Next
		Next
		Return True
	End Function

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

	Private Function BuildTargetPath(ByVal src As String) As String
		Return System.IO.Path.Combine(System.IO.Path.GetDirectoryName(src), _
			System.IO.Path.GetFileNameWithoutExtension(src) & TargetSuffix & ".iam")
	End Function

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

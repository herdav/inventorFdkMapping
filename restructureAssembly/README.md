# Inventor BIM Toolkit

Lean Inventor add-in. It only provides the ribbon tab and its commands. The
work is done by external iLogic rules, stored as text files in `Rules`, so
changing a rule needs a text editor, not a build machine.

Target: **Inventor 2027** on **.NET 10**.

## Folders

```
restructureAssembly\
  restructureAssembly.vb   the flatten rule (its only source)
  AddIn\                   add-in source
    StandardAddInServer.vb   entry point, builds the ribbon
    ToolCatalog.vb           reads Tools.xml
    ToolCommand.vb           connects button and tool
    RuleRunner.vb            starts the iLogic rule
    AddInPaths.vb            resolves paths
    AddInLog.vb              add-in log
    Tools.xml                tool catalogue
    Autodesk.InventorBimToolkit.addin   manifest template
  RuleCheck\               compiles and checks the rule outside Inventor
  Rules\                   generated external iLogic rules
  Deploy\                  deployment folder

  sync-rules.ps1           restructureAssembly.vb to Rules\BIM_Flatten.iLogicVb
  build.ps1                builds the DLL
  install.ps1              assembles Deploy and registers the add-in
  uninstall.ps1            unregisters the add-in
  check-rule.ps1           compiles and checks the rule
  *.cmd                    launchers for these scripts
```

Windows blocks PowerShell scripts by default. Each script therefore has a
`.cmd` launcher that runs it with `-ExecutionPolicy Bypass`, without changing
the system. Parameters pass through, for example
`install.cmd -Configuration Debug`.

## Setup

Building needs the .NET SDK 10 (`winget install Microsoft.DotNet.SDK.10`).
Without it the rules still work directly in iLogic, only the ribbon tab is
missing. Close Inventor first, a running instance locks the DLL:

```
cd restructureAssembly
.\sync-rules.cmd
.\build.cmd
.\install.cmd
```

Inventor then shows the tab **BIM** with the group **Aufbereitung** and the
button **Phantome auflösen** in assemblies. On start the add-in registers
`Deploy\Rules` as an external rule folder in iLogic.

**Run `install.cmd` again after moving or renaming this folder.** The manifest
in `%APPDATA%\Autodesk\Inventor 2027\Addins\` holds the absolute path of the
DLL, and Inventor silently skips an add-in with a stale path.

## Flatten rule

The button creates `<name>_no_phantoms.iam` next to the active assembly.
Every phantom subassembly is dissolved, every part keeps its exact position
and is grounded. A dialog asks for:

| Option | Choice | Default |
|---|---|---|
| Folders | none, one per dissolved subassembly, one per part file | per part file |
| Names | rename dissolved components after their subassembly | on |
| Target file | only if it exists: overwrite or new number `_001` | new number |

A component from a dissolved subassembly is renamed `<prefix>_<id>`:

* `<id>` is the end of the subassembly name after its last `_` or `:`.
  `S_3` gives `3`, `Mast_Fundament:2` gives `2`. With nesting, the nearest
  dissolved subassembly counts: `Fundament:1` in `Mast_Fundament:2` in
  `Geruest:1` becomes `F_2`.
* `<prefix>` comes from the table `PrefixByFile` at the top of the rule, by
  part file name: `Motorantrieb=MA; Leistungsschalter=S; Gestaenge=G;
  Fundament=F; Mast=M; Querstreben=QS`. Other files use their own name.
* Top level components keep their names (`SA_1`, `SS_1`, `FD_A`). A name
  already taken gets an instance suffix (`F_1:2`) and a warning in the log.

```
Schaltposten.iam                        Schaltposten_no_phantoms.iam
  S_1  (Leistungsschalter_Antrieb.iam)    Motorantrieb\        MA_1 MA_2 MA_3 MA_4
    Motorantrieb:1                        Leistungsschalter\   S_1  S_2  S_3  S_4
    Leistungsschalter:1                   Gestaenge\           G_1  G_2  G_3  G_4
    Gestaenge:1                           QS_1
  S_2 .. S_4  (same)                      Fundament\           F_1  F_2
  Geruest:1                               Mast\                M_1  M_2
    Querstreben:1                         SA_1  SS_1
    Mast_Fundament:1  (Fundament, Mast)   Fahrleitungssektor\  FS_Cyan FS_Magenta FS_Gruen
    Mast_Fundament:2  (Fundament, Mast)   Fahrdraht\           FD_A FD_B FD_C
  SA_1 SS_1 FS_* FD_* ST_AB               ST_AB
```

These are the names ifcMapping expects
(`ifcMapping/variants/schaltposten/variant.yaml`). A new part type only needs
an entry in `PrefixByFile`.

## Checking the rule without Inventor

iLogic compiles a rule only when it runs in Inventor. `check-rule.cmd` wraps
the rule text the way iLogic does, compiles it with the .NET SDK and checks
the naming helpers against known inputs:

```
.\check-rule.cmd                                compile and unit checks
.\check-rule.cmd -Run <path>\Schaltposten.iam   also flatten in a hidden Inventor
```

The headless run uses the second entry point of the rule, `RunWithOptions`
(no dialogs), writes to `%TEMP%\RuleCheck\` and lists every resulting
component with its file. The source is never written.

## Adding a tool

1. Put `<Name>.iLogicVb` into `Rules\`, or add its source to `sync-rules.ps1`.
2. Add a `<Tool>` line to `AddIn\Tools.xml` (templates are commented out
   there).
3. Run `install.cmd` and restart Inventor.

A new build is only needed when the add-in code itself changes.

## From click to rule

```
button -> ToolCommand.OnExecute -> RuleRunner.Run
       -> iLogic add-in (late binding) -> RunExternalRule(document, rule)
       -> Rules\<rule>.iLogicVb
```

Late binding avoids a reference to the iLogic assemblies, which are not
public and change between Inventor versions. The same add-in keeps working
after a version change without a new build.

## Logs

| Level | Location |
|---|---|
| add-in (loading, ribbon, rule start) | `%TEMP%\InventorBimToolkit.log` |
| rule | next to the target file, `*_no_phantoms.log` |
| iLogic | log window in Inventor |
| RuleCheck | console, the headless run also `%TEMP%\RuleCheck\` |

## Network deployment

`Deploy\` has the layout for a network share. Copy it there and point
`<Assembly>` in the manifest to the network path. Updating then means
replacing the files.

## Open points

* **Icons.** The buttons show text only. Icons need `IPictureDisp` and a
  reference to `stdole`.
* **Target version.** `InventorVersion` in both `.vbproj` and the default in
  the scripts are 2027. Change all of them for another version.
* **Signing.** Deployment by IT may require a signed DLL.

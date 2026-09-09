# Inventor BIM Toolkit

Lean Inventor add-in (integration variant C).  It provides only the ribbon
tab and the commands.  The actual work stays in external iLogic rules that
lie as text files in the folder `Rules`.  A change to the rules therefore
needs no development machine, only a text editor.

Target environment: **Inventor 2027**, which runs on **.NET 10**.

---

## Folders

```
restructureAssembly\
  restructureAssembly.vb   working file of the flatten rule (the only source of the rule)
  README.md                this file

  AddIn\                   source of the add-in
    InventorBimToolkit.vbproj
    StandardAddInServer.vb          entry point, builds the ribbon
    ToolCatalog.vb                  reads Tools.xml
    ToolCommand.vb                  connects button and tool
    RuleRunner.vb                   starts the iLogic rule
    AddInPaths.vb                   path resolution
    AddInLog.vb                     log of the add-in level
    Tools.xml                       tool catalogue
    Autodesk.InventorBimToolkit.addin   manifest template

  RuleCheck\               compiles the rule outside Inventor, see below
    RuleCheck.vbproj
    ThisRule.vb                     stand-in for the class iLogic wraps a rule in
    Program.vb                      unit checks of the naming, headless run
    generated\                      wrapped copy of the rule (generated, not in git)

  Rules\                   generated external iLogic rules (from sync-rules.ps1)
  Deploy\                  deployment folder (from install.ps1)

  sync-rules.ps1           restructureAssembly.vb  ->  Rules\BIM_Flatten.iLogicVb
  build.ps1                builds the DLL
  install.ps1              assembles Deploy and registers the add-in
  uninstall.ps1            unregisters the add-in
  check-rule.ps1           compiles and checks the rule without the iLogic editor
  *.cmd                    starters for the five scripts, see below
```

## Running the scripts

Windows blocks PowerShell scripts by default (`Restricted`).  Each script
therefore has a `.cmd` starter of the same name that calls PowerShell with
`-ExecutionPolicy Bypass`.  That changes nothing on the system:

```
sync-rules.cmd
build.cmd
install.cmd
uninstall.cmd
check-rule.cmd
```

Parameters are passed through, for example `install.cmd -Configuration Debug`.

Whoever prefers to call the scripts directly can relax the policy once for
their own user account.  That is a security setting, so a deliberate
decision:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

---

## Prerequisite

On this machine only the .NET **runtime** that comes with Inventor is
installed.  Building needs the **.NET SDK 10**:

```powershell
winget install Microsoft.DotNet.SDK.10
```

Or from <https://dotnet.microsoft.com/download/dotnet/10.0>.  Without the
SDK the rules can still be used directly in iLogic as before, only the
ribbon tab is missing.

---

## First setup

Close Inventor first; a running instance locks the DLL.

```powershell
cd "d:\OneDrive\02_PROJEKTE\03_Weiterbildung\CAS-Digital-Construction\Zertifikatsarbeit\Application\restructureAssembly"
.\sync-rules.cmd
.\build.cmd
.\install.cmd
```

Then start Inventor.  In the assembly ribbon the tab **BIM** appears with
the group **Aufbereitung** and the button **Phantome auflösen**.

On start the add-in registers the folder `Deploy\Rules` with iLogic as an
external rule directory by itself and drops registered directories that no
longer exist.  If that fails, it is in the log and can be done by hand under
*Extras → Optionen → iLogic → Externe Regelverzeichnisse*.

**After moving or renaming this folder, run `install.cmd` again.**  The
manifest in `%APPDATA%\Autodesk\Inventor 2027\Addins\` holds the absolute
path of the DLL; with a stale path Inventor silently skips the add-in and
the BIM tab is missing.

---

## What the flatten rule does

The button creates a copy `<name>_no_phantoms.iam` next to the active
assembly.  Every phantom sub-assembly is dissolved, every part keeps its
exact position and is grounded.  A dialog asks for three things:

| Group | Choice | Default |
|---|---|---|
| Folder structure | none / one folder per dissolved sub-assembly / one folder per part file | per part file |
| Component names | name dissolved components after their sub-assembly | on |
| Target file | only if it exists: overwrite or new index `_001` | new index |

### Names of dissolved components

A part that comes out of a dissolved sub-assembly is renamed to
`<prefix>_<designation>`:

- `<designation>` is the trailing part of the enclosing sub-assembly's name
  after its last `_` or `:`.  `S_3` gives `3`, `Mast_Fundament:2` gives `2`.
  With nested sub-assemblies the nearest dissolved one counts, so
  `Fundament:1` inside `Mast_Fundament:2` inside `Geruest:1` becomes `F_2`.
- `<prefix>` comes from the table `PrefixByFile` at the top of the rule,
  keyed by the part's file name: `Motorantrieb=MA; Leistungsschalter=S;
  Gestaenge=G; Fundament=F; Mast=M; Querstreben=QS`.  A file that is not
  listed uses its own name as prefix (`Querstreben:1` gives `Querstreben_1`).
- Components at the top level of the source assembly keep their names
  (`SA_1`, `SS_1`, `FD_A`, `FS_Cyan`, `ST_AB`).
- A name that is already taken gets an instance suffix (`F_1:2`) and a
  warning in the log; a name Inventor refuses leaves Inventor's own name.

Example, the schematic switching post `Schaltposten.iam`:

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

These are exactly the names IFCMapping expects (`S_<n>`, `MA_<n>`, `G_<n>`,
see `IFCMapping/variants/schaltposten/variant.yaml`).  A new part type needs
one entry in `PrefixByFile`, nothing else.

---

## Checking the rule without Inventor

iLogic compiles a rule only when it is started inside Inventor, so a typo
shows up late and in a small window.  `check-rule.cmd` wraps the rule text
the way iLogic does, compiles it with the .NET SDK and runs the naming
helpers against known inputs:

```
.\check-rule.cmd                                     compile + unit checks
.\check-rule.cmd -Run <path>\Schaltposten.iam        additionally flattens the
                                                     assembly in a hidden Inventor
```

The headless run uses the rule's second entry point `RunWithOptions` (no
dialog, no message boxes), writes the result to `%TEMP%\RuleCheck\` and lists
every component of the result with its file.  The source is never written.
Browser folders cannot be read back in a hidden session; the rule's log
lines (`Part folder created: ...`) show them instead.

---

## Adding a tool

1. Put the rule file `<Name>.iLogicVb` into `Rules\`.  If it is generated
   from a working file, add the mapping in `sync-rules.ps1`.
2. Add a `<Tool>` line in `AddIn\Tools.xml`.  Templates for the three
   planned tools are there, commented out.
3. Run `.\install.ps1` and restart Inventor.

A new build is only needed when the add-in source itself changes.

---

## How a click becomes a rule

```
button  ->  ToolCommand.OnExecute  ->  RuleRunner.Run
        ->  iLogic add-in (late binding)
        ->  RunExternalRule(document, rule name)
        ->  Rules\<rule name>.iLogicVb
```

Access to iLogic goes through late binding instead of a reference to the
iLogic assemblies.  Those do not lie in the public directories and change
between Inventor versions.  So the same add-in keeps running after a
version change without a rebuild.

---

## Logs

| Level | Place |
|---|---|
| add-in (loading, ribbon, rule start) | `%TEMP%\InventorBimToolkit.log` |
| rule (what the rule itself does) | next to the target file, `*_no_phantoms.log` |
| iLogic | log window in Inventor |
| RuleCheck | console; the headless run also writes the rule log to `%TEMP%\RuleCheck\` |

---

## Distribution on the network

`Deploy\` has exactly the layout that later goes onto the network drive.
To switch, copy the folder there and change the `<Assembly>` path in the
manifest under `%APPDATA%\Autodesk\Inventor 2027\Addins\` to the network
path.  Updating then means: replace the files on the network.

---

## Open points

- **Icons.**  The buttons show text only so far.  Icons need `IPictureDisp`
  and with it a `stdole` reference.  Deliberately postponed.
- **Target version.**  `InventorVersion` in both `.vbproj` files and the
  default in the PowerShell scripts are set to 2027.  Adjust all of them on
  a version change.
- **Signing.**  Distribution through IT may need a signed DLL.

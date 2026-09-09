# Inventor BIM Toolkit

Lean Inventor add-in (integration variant C).  It provides only the ribbon
tab and the commands.  The actual work stays in external iLogic rules that
lie as text files in the folder `Rules`.  A change to the rules therefore
needs no development machine, only a text editor.

Target environment: **Inventor 2027**, which runs on **.NET 10**.

---

## Folders

```
Script\
  restructureAssembly.vb   working file of the flatten rule. Stays unchanged.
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

  Rules\                   generated external iLogic rules (from sync-rules.ps1)
  Deploy\                  deployment folder (from install.ps1)

  sync-rules.ps1           restructureAssembly.vb  ->  Rules\BIM_Flatten.iLogicVb
  build.ps1                builds the DLL
  install.ps1              assembles Deploy and registers the add-in
  uninstall.ps1            unregisters the add-in
  *.cmd                    starters for the four scripts, see below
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
cd "d:\OneDrive\02_PROJEKTE\03_Weiterbildung\CAS-Digital-Construction\Zertifikatsarbeit\Application\scripts\restructureAssembly"
.\sync-rules.cmd
.\build.cmd
.\install.cmd
```

Then start Inventor.  In the assembly ribbon the tab **BIM** appears with
the group **Aufbereitung** and the button **Phantome auflösen**.

On start the add-in registers the folder `Deploy\Rules` with iLogic as an
external rule directory by itself.  If that fails, it is in the log and can
be done by hand under *Extras → Optionen → iLogic → Externe
Regelverzeichnisse*.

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
- **Target version.**  `InventorVersion` in the `.vbproj` and the default
  in the PowerShell scripts are set to 2027.  Adjust both on a version
  change.
- **Signing.**  Distribution through IT may need a signed DLL.

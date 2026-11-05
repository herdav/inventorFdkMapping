# Variants

One folder per plant type, the preset (*Vorgabe*) for that type. The app and
the three packages read their conventions from here only, and the app never
writes here.

```
<name>/
  variant.yaml     layer names, naming and port names, FDK object types,
                   property sets, networks, colours, the IDS
  mapping.csv      Revit type name; FDK object type; IFC class; type class;
                   PredefinedType; role; switchable; note
  <rules>.ids      buildingSMART IDS 1.0 for the check in step 3
```

`schaltposten` is the SBB traction power switching station according to FDK
R17.0.0 and the built-in default of the packages. Another plant type is
another folder whose `variant.yaml` only states what differs. A project picks
its variant when it is created.

## Adapting a variant in a project

The page *Konfiguration* shows the files of the variant, locked while the
project uses the preset. `Im Projekt anpassen` copies `variant.yaml`,
`mapping.csv` and the IDS to `<project>/config/variant/` and writes
`based_on: <name>` into the copy. From then on the project uses the copy.
What the copy leaves out comes from the preset, so it may hold only the lines
that differ. `Zurück zur Vorgabe` drops the copy, `Als neue Vorgabe ablegen`
stores it as a new folder here.

The comments in [schaltposten/variant.yaml](schaltposten/variant.yaml) explain
each section. The FDK catalogue named under `mapping.catalogue` is reference
material and not in the repository.

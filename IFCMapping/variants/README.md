# Variants

One folder per plant type, the *default* of that type.  The application
and the three packages read their conventions from here and nowhere
else, and the application never writes into these folders.

```
<name>/
  variant.yaml     layer names of the drawing, designations and port names,
                   FDK object types, property sets, networks, colours, the IDS
  mapping.csv      Revit type name; FDK object type; IFC class; type class;
                   PredefinedType; role; switchable; note
  <rules>.ids      buildingSMART IDS 1.0 for the check in step 3
```

`schaltposten` is the SBB traction power switching post according to FDK
R17.0.0 and at the same time the built-in default of the packages.
Another plant type is another folder; its `variant.yaml` only has to name
what is different.  A project chooses its variant when it is created; the
name is stored in `project.json`.

## Adapting a variant in a project

A project that needs something else does not touch the default.  On its
*Konfiguration* page, `Im Projekt anpassen` copies `variant.yaml`,
`mapping.csv` and the IDS into `<project>/config/variant/`, writes
`based_on: <name>` at the top of the copy, and from then on the project
runs on that copy.  Everything the copy does not say itself (a key, a
file) is taken from the default it is based on, so a copy may be reduced
to the lines that differ.  The copy is edited in the application, stored
with every snapshot of the project, and can be dropped again
(`Zurück zur Vorgabe`) or laid down as a new folder here
(`Als neue Vorgabe ablegen`) for other projects to pick.

What the sections mean is explained in the comments of
[schaltposten/variant.yaml](schaltposten/variant.yaml).  The FDK catalogue
named there under `mapping.catalogue` is reference material and is not
kept in the repository.

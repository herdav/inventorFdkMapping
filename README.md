# inventorFdkMapping

Tools that turn an Autodesk Inventor model of a traction power switching
station into an IFC 4.3 model following the SBB data catalogue (FDK).

| Folder | Contents |
|---|---|
| [ifcMapping](ifcMapping/README.md) | Desktop app: single-line diagram (DXF) and Revit IFC export in, FDK-enriched IFC 4.3 model out, with switching simulation and IDS check. |
| [restructureAssembly](restructureAssembly/README.md) | Inventor add-in and iLogic rule that flatten an assembly for the IFC export. |
| [webDemo](webDemo/README.md) | Browser version of ifcMapping for presentations: all projects, switching live, offline from one folder. |

The FDK catalogue and local helper scripts are not in the repository. The
projects under `ifcMapping/projects/` are: the two test plants with drawing
and IFC model, and five fault copies of each (`_P1` to `_P5`), every one with
a single injected error for the checks of step 2 and 3.

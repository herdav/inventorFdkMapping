# inventorFdkMapping

Tools that turn an Autodesk Inventor model of a traction power switching
station into an IFC 4.3 model following the SBB data catalogue (FDK).

| Folder | Contents |
|---|---|
| [ifcMapping](ifcMapping/README.md) | Desktop app: single-line diagram (DXF) and Revit IFC export in, FDK-enriched IFC 4.3 model out, with switching simulation and IDS check. |
| [restructureAssembly](restructureAssembly/README.md) | Inventor add-in and iLogic rule that flatten an assembly for the IFC export. |

The FDK catalogue and local helper scripts are not in the repository. The two
test plants under `ifcMapping/projects/` are, with drawing and IFC model.

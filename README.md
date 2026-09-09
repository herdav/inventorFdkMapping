# Inventor BIM

Tools for BIM models from Autodesk Inventor, on the example of a traction
power switching post.

| Folder | Content |
|---|---|
| [IFCMapping](IFCMapping/README.md) | Desktop application: from the single-line diagram (DXF) through the Revit export to an IFC4.3 model according to the SBB object type catalogue, with switching simulation and IDS check. Contains the standalone packages dxfSchema, fdkMapping and railbim; [ARCHITECTURE.md](IFCMapping/ARCHITECTURE.md) describes how they interact. |
| [railBIM](railBIM/README.md) | The web app: the switching simulation in the browser, served as static files. |
| [restructureAssembly](restructureAssembly/README.md) | Inventor add-in and iLogic rules that restructure an assembly for the IFC export. |

Project data (drawings, IFC models, catalogues), server configuration and
local helper scripts are not kept in the repository.

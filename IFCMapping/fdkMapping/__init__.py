"""
fdkMapping — enriches an IFC coming out of the Inventor to Revit chain with
the switching semantics of an SBB traction power switching post.

Revit exports every component as IfcBuildingElementProxy: geometry and
identity survive the chain, semantics do not.  This package restores them
from two configuration files, following the SBB Fachdatenkatalog (FDK
R17.0.0, Fachbereich 03 Fahrstrom).

Modules, in the order a run passes through them:

    conventions   FDK identifiers, property set names, networks, name prefixes
    config        mapping.csv and plant.yaml
    ifc           helpers on ifcopenshell: reclassify, property sets, names
    reclassify    steps 1 to 3: occurrences, types, spatial zones
    ports         step 4: ports and connections, two networks
    systems       steps 5 and 6: sectors and drive systems
    assembly      step 7: the switching post as IfcElementAssembly
    checks        step 8: B1, B2, B3
    modeljson     the port graph as model.json (ifcSimulation contract)
    pipeline      run_mapping()
    cli           the command line
    inventory     the input IFC as types and occurrences, for the window
    adjacency     a model.json as adjacency list and matrix, for the window
    gui/          the Qt panel and the standalone window
"""

from fdkMapping.conventions import Conventions
from fdkMapping.pipeline import MappingResult, output_targets, run_mapping

__all__ = ["Conventions", "MappingResult", "output_targets", "run_mapping"]

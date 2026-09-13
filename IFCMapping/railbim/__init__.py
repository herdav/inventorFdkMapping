"""
railbim — the switching simulation of the railBIM web app, as a Python
package without a browser.  Reads the enriched IFC (or a model.json), builds
the port graph, runs the two-valued reachability, colours through lenses and
checks the model against an IDS.

    conventions   property set names, the power network, the colours, the IDS
    model         Index: the model indexed once, everything else works on it
    ifc           enriched IFC -> model, geometry, flat entities, structure
    modeljson     model.json -> model; defaultState from the sidecar
    graph         adjacency per network, breadth-first reach
    simulate      LIVE / DEAD / AUSSERHALB, feeders of a sector, islands,
                  the combinations of the logic table
    lenses        (element, context) -> colour
    ids           IDS 1.0: parse, describe, run, report, a new IDS
    cli           python -m railbim model.ifc [--ids rules.ids]
    gui/          SimulationPanel and the standalone window (railbimGui.py)
    tests/        the simulation tests against testanlage.json

The graph rules are the ones of the web app: gid is the only key, power and
control never touch, the simulation is two-valued, a sector is live exactly
when its origin port is reachable, an insulator never conducts.
"""

from railbim.conventions import Conventions
from railbim.graph import POWER, default_state, is_open
from railbim.model import Index, Loaded, Node
from railbim.simulate import DEAD, LIVE, OUTSIDE, Simulation, islands, simulate, switches_feeding

__all__ = ["Conventions", "POWER", "default_state", "is_open", "Index", "Loaded", "Node",
           "DEAD", "LIVE", "OUTSIDE", "Simulation", "islands", "simulate",
           "switches_feeding"]

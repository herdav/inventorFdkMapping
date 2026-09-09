// A lens answers one question: what colour is this element right now?
//   lens(element, context) -> { colour, opacity }
// The 3D view knows nothing about sectors or states. It asks a lens.
// Every new use case is a new lens, not a new application.

import schaltzustand from './schaltzustand.js';
import sektor from './sektor.js';
import objekttyp from './objekttyp.js';

export const lenses = [schaltzustand, sektor, objekttyp];
export const GREY = '#8c8f93';

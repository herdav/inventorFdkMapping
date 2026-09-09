// One colour per FDK object type. Deterministic, so the same type keeps its
// colour across models — no palette to maintain by hand.
const PALETTE = ['#1f6e8c','#2e7a4f','#b0341f','#7a5c9e','#a8700f','#3f7d7a',
                 '#8c3d6b','#4a6fa5','#6b8f2e','#a34a2a'];

export default {
  id: 'objekttyp',
  label: 'Objekttyp',
  paint(el, ctx) {
    if (!el.fdk) return { colour: '#b9bcc0', opacity: 0.35 };
    const types = ctx.fdkTypes ?? (ctx.fdkTypes =
      [...new Set(ctx.index.model.elements.map(e => e.fdk).filter(Boolean))].sort());
    return { colour: PALETTE[types.indexOf(el.fdk) % PALETTE.length], opacity: 1 };
  }
};

export default {
  id: 'schaltzustand',
  label: 'Schaltzustand',
  paint(el, ctx) {
    switch (ctx.sim.elementState.get(el.gid)) {
      case 'LIVE': return { colour: '#c8442a', opacity: 1 };
      case 'DEAD': return { colour: '#7e8388', opacity: 1 };
      default:     return { colour: '#b9bcc0', opacity: 0.25 };
    }
  }
};

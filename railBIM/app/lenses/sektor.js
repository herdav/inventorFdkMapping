export default {
  id: 'sektor',
  label: 'Sektoren',
  paint(el, ctx) {
    for (const s of ctx.index.sectors) {
      const inSector = (s.members ?? []).includes(el.gid)
                    || (s.serves ?? []).includes(el.gid);
      if (inSector) return { colour: s.colour ?? '#8c8f93', opacity: 1 };
    }
    return { colour: '#b9bcc0', opacity: 0.25 };
  }
};

'use strict';

async function chosenPage(matches, id) {
  if (!id) {
    if (matches.length === 1) return matches[0];
    throw Error('Scegli la scheda dalla cartella Servizi del ponte');
  }
  for (const page of matches) {
    const cdp = await page.context().newCDPSession(page);
    try {
      const {targetInfo} = await cdp.send('Target.getTargetInfo');
      if (targetInfo.targetId === id) return page;
    } finally { await cdp.detach(); }
  }
  throw Error('La scheda scelta e cambiata. Usa Collega nella cartella Servizi.');
}
module.exports = {chosenPage};

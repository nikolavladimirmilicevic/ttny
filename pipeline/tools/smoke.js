// The check before new data goes live: both games are opened in a real browser with the new files, a draft is started
// (with the Scout's tip, which needs the second data file) and a Guess Who player is answered. Any error on the page, or
// numbers that cannot be right, fail the check, and the workflow then keeps yesterday's game files.
// Usage: node pipeline/tools/smoke.js http://localhost:8000/   (CHROME=/path/to/chromium to use a given browser)
const { chromium } = require('playwright');
const base = (process.argv[2] || 'http://localhost:8000/').replace(/\/?$/, '/');
const fail = m => { console.error('SMOKE FAILED: ' + m); process.exit(1); };
(async () => {
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const errs = [];
  const page = async () => { const p = await b.newPage({ viewport: { width: 390, height: 860 } }); p.on('pageerror', e => errs.push(e.message)); await p.route(/supabase/, r => r.request().method() === 'GET' ? r.fulfill({ status: 200, contentType: 'application/json', body: '[]' }) : r.fulfill({ status: 201, body: '' })); return p; };
  try {
    // the draft game
    const p = await page(); await p.goto(base, { timeout: 60000 });
    await p.waitForSelector('[data-act="start"]', { timeout: 60000 });
    const w = await p.evaluate(() => ({ live: W.meta.live, clubs: W.draftable.length, players: W.eligCount, weekly: !!W.weekly }));
    console.log('draft game:', JSON.stringify(w));
    if (!w.live) fail('the game fell back to its demo world: world.json did not load');
    if (w.clubs < 100) fail(`only ${w.clubs} clubs in the draft`);
    if (w.players < 3000) fail(`only ${w.players} players rated`);
    if (await p.$('#pname')) await p.fill('#pname', 'Smoke test');
    await p.click('[data-act="start"]');
    await p.waitForSelector('.prow', { timeout: 30000 });
    await p.waitForFunction(() => W.extraDone, null, { timeout: 30000 });
    const grades = await p.evaluate(() => Object.values(W.P).filter(x => x.gr && x.gr.length).length);
    console.log('players with grades:', grades);
    if (grades < 1000) fail(`world-extra.json gave grades to only ${grades} players`);
    await p.waitForFunction(() => !document.body.classList.contains('spin'), null, { timeout: 30000 });
    const tip = await p.$('[data-act="help"][data-k="tip"]:not([disabled])');
    if (tip){ await tip.click(); await p.waitForTimeout(800); }
    // Guess Who
    const g = await page(); await g.goto(base + 'guess.html', { timeout: 60000 });
    await g.waitForSelector('#go', { timeout: 60000 });
    // every career in the file, and the players in the game (those whose every club has a crest)
    const n = await g.evaluate(() => fetch('careers.json').then(r => r.json()).then(d => d.players.length)), inGame = await g.evaluate(() => DATA.players.length);
    console.log('guess who: careers', n, 'in the game', inGame);
    if (n < 1000) fail(`only ${n} careers`);
    if (inGame < 40) fail(`only ${inGame} players with a crest for every club`);
    if (await g.$('#nm')) await g.fill('#nm', 'Smoke test');
    await g.click('#go'); await g.waitForSelector('.opt', { timeout: 20000 });
    await g.click('.opt'); await g.waitForSelector('#nx', { timeout: 5000 });
    // Manager: a club, then the first match played to the end (only once cm.json exists)
    const m = await page(); await m.goto(base + 'manager.html', { timeout: 60000 });
    const hasCm = await m.evaluate(() => fetch('cm.json').then(r => r.ok).catch(() => false));
    if (hasCm){
      // new game: Select League(s) → Name → Nationality → Team → Take Control → Yes → Manager Status → file name
      await m.waitForSelector('#next', { timeout: 60000 });
      const nc = await m.evaluate(() => D.clubs.length), np = await m.evaluate(() => D.players.length);
      console.log('manager: clubs', nc, 'players', np);
      if (nc < 10 || np < 200) fail(`manager: only ${nc} clubs and ${np} players`);
      // the calendar moves on day by day: Continue until the pre-match screen of the first match
      for (let i = 0; i < 15 && !(await m.$('#cont')); i++){
        if (await m.$('#mnat')) { const v = await m.$eval('#mnat', e => e.value); if (!v) await m.selectOption('#mnat', { index: 1 }); } if (await m.$('#fn')) { await m.fill('#fn', 'Test'); if (await m.$('#dob')) await m.fill('#dob', '1980-03-15'); } if ((await m.$('[data-nat]')) && !(await m.$('.nat.on'))) await m.click('[data-nat]');
        for (const sel of ['[data-club]', '#take', '#yes', '#fok', '#next']){ const el = await m.$(sel + ':not([disabled])'); if (el){ await el.click(); break; } }
        await m.waitForTimeout(200);
      }
      for (let i = 0; i < 40 && !(await m.$('#tomatch')); i++){ await m.evaluate(() => { document.querySelectorAll('.mdl').forEach(x => x.remove()); (S.offers || []).forEach(o => { if (o.st === 'open') o.st = 'rej'; }); S.word = {}; S.bids = []; if (S.press) S.press.done = true; S.ntOffer = null; }); await m.click('#cont'); await m.waitForTimeout(150); }
      await m.click('#tomatch');
      // a confirmation may come up first (it can take a moment): answer it, then wait for the match screen
      for (let k = 0; k < 40 && !(await m.$('#skip')); k++){ const go = (await m.$('.mdl .btn.go')) || (await m.$('.sure [data-yes]')); if (go){ await go.click().catch(() => {}); } await m.waitForTimeout(250); }
      await m.waitForSelector('#skip', { timeout: 30000 }); await m.click('#skip');
      for (let k = 0; k < 80 && !(await m.$('#done')); k++){ const y = await m.$('.sure [data-yes]'); if (y) await y.click().catch(() => {}); await m.waitForTimeout(250); }
      await m.waitForSelector('#done', { timeout: 30000 }); await m.click('#done');
      await m.waitForSelector('#cont', { timeout: 10000 });
      // every screen of the menu opens without an error (after one match, so the tables and lists have something in them)
      const bad = await m.evaluate(() => { const out = [], seen = new Set(), V0 = V;
        for (const it of Object.values(MITEMS || {})){ if (!it || !it.v) continue; const k = JSON.stringify(it.v); if (seen.has(k)) continue; seen.add(k);
          try { V = JSON.parse(k); view(); } catch (e) { out.push(k + ': ' + e.message); }
          // every screen has its background drawing (artKey): none is an error, one guessed from its name is listed
          if (!document.documentElement.style.getPropertyValue('--bgart')) out.push(k + ': no background drawing');
          else if (typeof ART_GUESSED !== 'undefined' && ART_GUESSED) (window.__artG = window.__artG || []).push(k + ' → ' + document.documentElement.dataset.art); }
        V = V0; view(); return out; });
      if (bad.length) errs.push('screens: ' + bad.slice(0, 5).join(' | '));
      const guessed = await m.evaluate(() => window.__artG || []);
      if (guessed.length) console.log('manager: background drawing guessed from the name (give them their own in artKey): ' + guessed.join(', '));
      console.log('manager: menu screens checked');
    }
  } catch (e) { errs.push(e.message); }
  await b.close();
  if (errs.length) fail(errs.join(' | '));
  console.log('smoke test passed');
})();

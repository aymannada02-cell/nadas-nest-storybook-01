const { chromium } = require('playwright');
// usage: node frames.js <dir> <fps> <dur> [t1,t2,... for stills]
(async () => {
  const [dir, fps, dur, stills] = [process.argv[2], +process.argv[3], +process.argv[4], process.argv[5]];
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  const errs = [];
  p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  p.on('requestfailed', r => errs.push('FAILED ' + r.url()));
  await p.goto('file://' + dir + '/scene.html');
  await p.waitForLoadState('networkidle');
  await p.evaluate(() => document.fonts.ready);
  const times = stills ? stills.split(',').map(Number) : [...Array(Math.round(fps * dur)).keys()].map(i => i / fps);
  const out = stills ? dir + '/still' : dir + '/frames';
  require('fs').mkdirSync(out, { recursive: true });
  for (let i = 0; i < times.length; i++) {
    await p.evaluate(t => window.render(t), times[i]);
    await p.screenshot({ path: `${out}/f${String(i).padStart(4, '0')}.jpg`, type: 'jpeg', quality: 92 });
  }
  console.log('frames', times.length, 'errors', JSON.stringify(errs));
  await b.close();
})();

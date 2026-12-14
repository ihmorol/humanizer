// In-page helper for https://stealthwriter.ai/dashboard/humanizer (Claude in Chrome path).
// Load it in the page with the javascript tool:
//   eval(await (await fetch('http://127.0.0.1:8765/helper.js')).text())
// (or paste this whole file). Needs sw_receiver.py running: chunks are read from it
// and every result is posted back to it, so long text never has to pass through the tool.
//
//   sw.runChunk('chunk_01', {copies: 10})   // background job, returns at once
//   sw.status                               // progress text, poll it
//   await sw.checkFile('fused/chunk_01.txt') // score any text with "Check for AI" (1 daily scan)
//
// Daily budget on the free plan: 10 Humanize, 10 AI scans, 1,000 words per input.
// Only the first Humanize of a chunk uses the Humanize budget; Rehumanize is free. The FAQ
// calls rescans free too, but in a test "Check for AI" hit "Daily limit reached" after
// 4 checks plus about 18 copy scans, so copy scans seem to count. Use {scan: false} to save them.
window.sw = (() => {
  const API = 'http://127.0.0.1:8765';
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const out = () => document.querySelector('main div.whitespace-pre-wrap.leading-relaxed');
  const text = () => (out() ? out().innerText.trim() : '');
  const btn = label => [...document.querySelectorAll('button')].find(b => b.innerText.trim() === label && !b.disabled);
  const spans = () => (out() ? [...out().querySelectorAll('span[role]')] : []);
  const color = s => (String(s.className).match(/\bbg-([a-z]+)-\d+/) || [, 'none'])[1];
  const leaf = re => [...document.querySelectorAll('main *')].find(e => e.children.length === 0 && re.test((e.innerText || '').trim()));

  // Toasts, alerts and dialogs only, so FAQ text about limits never matches.
  function notice() {
    const els = document.querySelectorAll('[role=alert],[role=status],[role=alertdialog],[role=dialog],[data-sonner-toast]');
    for (const e of els) {
      const t = (e.innerText || '').trim();
      if (/limit|upgrade|exceeded|too many|try again|not enough|error/i.test(t)) return t.slice(0, 200);
    }
    return null;
  }

  async function post(name, data) {
    const body = typeof data === 'string' ? data : JSON.stringify(data, null, 1);
    const r = await fetch(`${API}/save?name=${encodeURIComponent(name)}`, {method: 'POST', headers: {'Content-Type': 'text/plain'}, body});
    if (!r.ok) throw new Error('receiver refused ' + name);
  }

  async function get(name) {
    const r = await fetch(`${API}/get?name=${encodeURIComponent(name)}`);
    if (!r.ok) throw new Error('receiver has no ' + name);
    return r.text();
  }

  function setInput(value) {
    const ta = document.querySelector('main textarea');
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(ta, value);
    ta.dispatchEvent(new Event('input', {bubbles: true}));
  }

  // Wait until the output differs from `before` and stays the same for 2 s.
  async function waitForOutput(before, timeoutMs = 180000) {
    const t0 = Date.now();
    let last = null, since = Date.now();
    while (Date.now() - t0 < timeoutMs) {
      await sleep(1000);
      const n = notice();
      if (n) throw new Error('site says: ' + n);
      const t = text();
      if (t && t !== before) {
        if (t === last) { if (Date.now() - since >= 2000) return t; } else { last = t; since = Date.now(); }
      }
    }
    throw new Error('no output before timeout');
  }

  function score() {
    const pct = leaf(/^\d+%$/), by = leaf(/^Scanned with V\d/);
    let card = by;
    for (let i = 0; i < 4 && card && !/%/.test(card.innerText); i++) card = card.parentElement;
    return {pct: pct ? parseInt(pct.innerText, 10) : null, by: by ? by.innerText.trim() : null,
            verdict: card ? card.innerText.replace(/\s+/g, ' ').trim().slice(0, 80) : null};
  }

  async function noticeGone(timeoutMs = 20000) {
    const t0 = Date.now();
    while (notice() && Date.now() - t0 < timeoutMs) await sleep(500);
  }

  // Click Humanize or Rehumanize and wait for new output. The site sometimes
  // answers "Humanizer timed out. Please try again", so retry twice.
  async function press(label, tries = 3) {
    for (let a = 1; a <= tries; a++) {
      await noticeGone();
      const before = text();
      const b = btn(label);
      if (!b) throw new Error(`no ${label} button (disabled, empty input or over the word limit?)`);
      b.click();
      try {
        return await waitForOutput(before);
      } catch (e) {
        if (a === tries || !/timed out|try again|no output/i.test(e.message)) throw e;
        // A timeout can clear the output, and then only Humanize (not free) is left.
        if (label === 'Rehumanize' && !btn('Rehumanize')) throw e;
        sw.status = `${label} attempt ${a} failed (${e.message}), retrying in 20 s`;
        await sleep(20000);
      }
    }
  }

  // Score the humanized output with the V2 detector (free rescan). Colors the sentences.
  async function scanOutput(timeoutMs = 60000) {
    const v2 = btn('V2');
    if (v2) { v2.click(); await sleep(400); }
    const b = btn('Scan with V2') || btn('Rescan with V2');
    if (!b) return score();
    b.click();
    await sleep(1500);
    return settledScore(s => /V2/.test(s.by || '') && spans().every(x => color(x) !== 'none'), timeoutMs);
  }

  // The score ring counts up from 0 to the final value, so wait until the
  // number has stayed the same for 2.5 s before reading it.
  async function settledScore(ready, timeoutMs = 60000) {
    const t0 = Date.now();
    let last = null, since = Date.now();
    while (Date.now() - t0 < timeoutMs) {
      await sleep(500);
      const n = notice();
      if (n) return {pct: null, by: 'site says: ' + n};
      const s = score();
      if (s.pct === null || !ready(s)) { last = null; continue; }
      const key = JSON.stringify(s);
      if (key !== last) { last = key; since = Date.now(); }
      else if (Date.now() - since >= 2500) return s;
    }
    return {pct: null, by: 'timeout'};
  }

  function picker() {
    const h = [...document.querySelectorAll('*')].find(e => e.children.length === 0 && /Pick a rewrite for this sentence/.test(e.innerText || ''));
    let b = h;
    for (let i = 0; i < 6 && b && !/New alternatives/.test(b.innerText); i++) b = b.parentElement;
    return b;
  }

  async function closePicker() {
    for (let i = 0; i < 5 && picker(); i++) {
      document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
      await sleep(300);
    }
  }

  // The picker lists up to 5 alternatives and the original sentence this one came from.
  async function options(i) {
    spans()[i].click();
    for (let k = 0; k < 20 && !picker(); k++) await sleep(150);
    const b = picker();
    if (!b) return null;
    const opts = [...b.querySelectorAll('button')].map(x => x.innerText.trim())
      .filter(t => /^(Option \d+|Original)\n/.test(t))
      .map(t => { const [label, ...rest] = t.split('\n'); return {label, text: rest.join(' ').trim()}; });
    await closePicker();
    return opts;
  }

  async function collect(chunk, n, scan = true) {
    sw.status = `${chunk} copy ${n}: ${scan ? 'scanning' : 'saving'}`;
    const sc = scan ? await scanOutput() : {pct: null, by: 'not scanned'};
    const ss = spans();
    const sentences = [];
    for (let i = 0; i < ss.length; i++) {
      sw.status = `${chunk} copy ${n}: reading sentence ${i + 1}/${ss.length}`;
      const opts = (await options(i)) || [];
      const orig = opts.find(o => o.label === 'Original');
      sentences.push({
        shown: ss[i].innerText.trim(),
        color: color(ss[i]),
        original: orig ? orig.text : null,
        alternatives: opts.filter(o => o.label !== 'Original').map(o => o.text),
      });
    }
    const name = `${chunk}/v${String(n).padStart(2, '0')}`;
    await post(`${name}.txt`, text());
    await post(`${name}.json`, {chunk, copy: n, score: sc, text: text(), sentences});
    return sc;
  }

  // copies: how many copies to save. startCopy: first copy number.
  // useCurrent: save what is on screen as copy startCopy instead of humanizing first.
  // scan: score each copy with V2 and record sentence colors. These scans seem to
  // count toward the 10 daily scans, so pass false to keep scans for the fused text.
  async function runChunk(chunk, {copies = 10, startCopy = 1, useCurrent = false, scan = true} = {}) {
    sw.status = `${chunk}: starting`;
    const scores = [];
    try {
      if (!useCurrent) {
        const want = (await get(`chunks/${chunk}.txt`)).trim();
        const box = document.querySelector('main textarea');
        // Rehumanize reuses the input box, which may hold another chunk's (or order's) text.
        if (startCopy === 1 || !btn('Rehumanize') || !box || box.value.trim() !== want) {
          // No output for this chunk on screen (first copy, a cleared timeout, or other text):
          // this uses one of the daily Humanize runs.
          setInput(want);
          await sleep(600);
          sw.status = `${chunk}: humanizing (uses 1 daily Humanize)`;
          await press('Humanize');
        } else {
          sw.status = `${chunk}: rehumanizing for copy ${startCopy}`;
          await press('Rehumanize');
        }
      }
      for (let n = startCopy; n <= copies; n++) {
        if (n > startCopy) {
          sw.status = `${chunk}: rehumanizing for copy ${n}`;
          if (!btn('Rehumanize')) throw new Error(`the output was cleared (site timeout?). Continue with sw.runChunk('${chunk}', {copies: ${copies}, startCopy: ${n}}), which uses 1 more daily Humanize`);
          await press('Rehumanize');
        }
        const sc = await collect(chunk, n, scan);
        scores.push(sc.pct);
        await sleep(1500 + Math.random() * 1500);
      }
      sw.status = `${chunk}: done, ${copies - startCopy + 1} copies, V2 human % ${scores.join(' ')}`;
    } catch (e) {
      sw.status = `${chunk}: stopped at copy ${scores.length + startCopy}: ${e.message}`;
    }
    await post(`${chunk}/status.txt`, sw.status).catch(() => {});
  }

  // Score any text with "Check for AI" on the V2 detector. Uses 1 daily scan.
  // Puts the text in the input box, so do this after the chunk's copies are saved.
  async function checkText(value, timeoutMs = 60000) {
    setInput(value);
    await sleep(600);
    const v2 = btn('V2');
    if (v2) { v2.click(); await sleep(400); }
    const c = btn('Check for AI');
    if (!c) return {pct: null, by: 'Check for AI is disabled'};
    c.click();
    await sleep(1500);
    return settledScore(s => /V2/.test(s.by || ''), timeoutMs);
  }

  async function checkFile(name) {
    const s = await checkText(await get(name));
    await post(name.replace(/\.(txt|md)$/, '') + '.score.json', s).catch(() => {});
    return s;
  }

  return {status: 'idle', runChunk, collect, scanOutput, checkText, checkFile, options, score, text, post, get, setInput, notice};
})();
'sw helper loaded';

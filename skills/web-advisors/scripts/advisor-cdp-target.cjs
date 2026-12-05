#!/usr/bin/env node
// CDP target helper for the advisor browser.
//
// node advisor-cdp-target.cjs pick <host>      -> prints the target id to keep (or empty)
// node advisor-cdp-target.cjs ready <targetId>  -> prints "yes" when the page has a composer
// node advisor-cdp-target.cjs reload <targetId> -> reloads the page
// node advisor-cdp-target.cjs fresh <targetId> <url> -> navigates the page to a clean URL
// node advisor-cdp-target.cjs settle <targetId> [ms] -> waits until the page stops changing
// node advisor-cdp-target.cjs diagnose <targetId> -> prints a one-line JSON snapshot of the page
//
// "diagnose" is the failure classifier's input: it reports what the page
// looked like at the moment an ask gave up, so a failure can be told apart
// (composer missing vs submit missing vs login wall vs modal) without
// guessing from the adapter's error string.
//
// "pick" keeps exactly one page target per host: it closes the duplicates
// (OPENCLI_CDP_TARGET is a substring match over title+url, so two live tabs
// for one site make target selection ambiguous and the adapter can attach to
// a half-loaded page) and returns the most loaded survivor.

const http = require('http');
const path = require('path');

// OPENCLI_CDP_PORT is the friendlier knob (matches advisor-ask.sh); fall back
// to an explicit endpoint, then the historical default.
const PORT = process.env.OPENCLI_CDP_PORT || '9333';
const ENDPOINT = process.env.OPENCLI_CDP_ENDPOINT
  || `http://127.0.0.1:${PORT}`;

// Resolve ws from wherever opencli keeps it, without assuming a global install.
function loadWs() {
 const candidates = [];
 try { candidates.push(require.resolve('ws')); } catch {}
 candidates.push(
 path.join(process.env.OPENCLI_DIR || path.join(process.env.HOME || '', '.opencli'), 'node_modules/ws'),
    '/home/tys203831/.nvm/versions/node/v24.18.1/lib/node_modules/@jackwener/opencli/node_modules/ws',
  );
 for (const c of candidates) {
 try { return require(c); } catch {}
  }
  // Fall back to whatever global node_modules has it.
 const { execSync } = require('child_process');
 try {
 const root = execSync('npm root -g', { encoding: 'utf8' }).trim();
 return require(path.join(root, '@jackwener/opencli/node_modules/ws'));
  } catch {}
 throw new Error('cannot resolve the "ws" module');
}

function getJson(p) {
 return new Promise((resolve, reject) => {
 http.get(ENDPOINT + p, (res) => {
 let d = '';
 res.on('data', (c) => (d += c));
 res.on('end', () => {
 try { resolve(JSON.parse(d)); } catch (e) { reject(e); }
      });
    }).on('error', reject);
  });
}

function closeTarget(id) {
 return new Promise((resolve) => {
 http.get(ENDPOINT + '/json/close/' + id, (res) => {
 res.resume();
 res.on('end', resolve);
    }).on('error', resolve);
  });
}

async function pick(host, keepId) {
 const needle = host.toLowerCase();
 const targets = await getJson('/json');
 const rows = [];
 for (const t of targets) {
 if (t.type !== 'page') continue;
 const url = (t.url || '').toLowerCase();
 const title = t.title || '';
 if (!url.includes(needle)) continue;
 // An error page is not a usable site at all. Chrome reports these as
 // chrome-error://chromewebdata/, which no longer contains the host, so it
 // is normally filtered out above; the explicit check keeps a target whose
 // title still carries the host from being chosen.
 if (url.startsWith('chrome-error://')) continue;
 let score = 0;
 if (url && url !== 'about:blank') score += 2;
 if (title && title.toLowerCase() !== 'new tab') score += 1;
 // Prefer a fresh conversation over an aged one. An aged chat carries the
 // previous question and its answer, and the adapter then reads the OLD
 // answer back instead of the new one - the ask appears to succeed with
 // the wrong content, or times out with the prompt still sitting in the
 // composer. Both failure modes were seen with a stale claude tab whose
 // title was still the host.
 const agedConversation = /\/chat\/[0-9a-f]{8,}|\/c\/[0-9a-f]{8,}|\/app\/[0-9a-f]{8,}/.test(url)
   || /\bconversation\b|\bchat with\b/i.test(title);
 if (!agedConversation) score += 4;
    // An explicit keep wins: the caller just opened this tab and wants it.
 if (keepId && t.id === keepId) score += 100;
 rows.push({ score, id: t.id });
  }
 if (!rows.length) return '';
 rows.sort((a, b) => b.score - a.score);
 for (const row of rows.slice(1)) await closeTarget(row.id);
 return rows[0].id;
}

const COMPOSER_SELECTORS = [
  '[contenteditable="true"][role="textbox"]',
  'form[data-chatgpt-composer] .ProseMirror[contenteditable="true"]',
  '[contenteditable="true"]',
  'textarea',
];

// A composer alone is not enough: Perplexity's "?new=1" page renders an editor
// before its submit button exists, and the adapter then fails with
// "Could not submit prompt (last: no-button)". Waiting for a submit control
// too removes that whole failure class.
const SUBMIT_SELECTORS = [
  'button[data-testid="submit-button"]',
  'button[aria-label*="Submit" i]',
  'button[aria-label*="Send" i]',
  'button[type="submit"]',
];

async function ready(targetId) {
 const { WebSocket } = loadWs();
 const targets = await getJson('/json');
 const t = targets.find((x) => x.id === targetId);
 if (!t || !t.webSocketDebuggerUrl) return false;
 const expression = `(() => {
 const S = ${JSON.stringify(COMPOSER_SELECTORS)};
 const B = ${JSON.stringify(SUBMIT_SELECTORS)};
 const isVisible = (el) => {
 if (!el || !(el instanceof HTMLElement)) return false;
 const cs = getComputedStyle(el);
 if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return false;
 const r = el.getBoundingClientRect();
 return r.width > 1 && r.height > 1;
    };
 // The submit button is checked for PRESENCE, not visibility. Claude keeps its
 // send button at visibility:hidden until text is typed, so a visibility
 // check can never pass and every claude ask burned the full readiness wait.
 // A hidden-but-laid-out button is still a usable signal that the page has
 // finished mounting its composer.
 const hasLayout = (el) => {
 if (!el || !(el instanceof HTMLElement)) return false;
 const r = el.getBoundingClientRect();
 return r.width > 1 && r.height > 1;
    };
 const hasComposer = S.some((s) => Array.from(document.querySelectorAll(s)).some(isVisible));
 // The submit button is only a signal on sites that HAVE one. Claude keeps its
 // send button at visibility:hidden until text is typed, and chatgpt has no
 // send button in the DOM at all (the adapter submits with Enter) - so
 // requiring a visible submit button made every claude ask burn the full
 // readiness wait and never pass. What matters is: if the site renders a
 // submit button, wait for it to have a layout box; if it renders none, do
 // not block on it.
 const submitEls = B.flatMap((s) => Array.from(document.querySelectorAll(s)));
 const hasSubmit = submitEls.length === 0 || submitEls.some(hasLayout);
 return hasComposer && hasSubmit;
  })()`;
 return new Promise((resolve) => {
 const ws = new WebSocket(t.webSocketDebuggerUrl);
 const done = (v) => { try { ws.close(); } catch {} resolve(v); };
 const timer = setTimeout(() => done(false), 5000);
 ws.on('open', () => ws.send(JSON.stringify({
 id: 1, method: 'Runtime.evaluate',
 params: { expression, returnByValue: true },
    })));
 ws.on('message', (m) => {
 let r; try { r = JSON.parse(m); } catch { return; }
 if (r.id === 1) {
 clearTimeout(timer);
 done(!!(r.result && r.result.result && r.result.result.value));
      }
    });
 ws.on('error', () => { clearTimeout(timer); done(false); });
  });
}

async function reload(targetId) {
 const { WebSocket } = loadWs();
 const targets = await getJson('/json');
 const t = targets.find((x) => x.id === targetId);
 if (!t || !t.webSocketDebuggerUrl) return false;
 return new Promise((resolve) => {
 const ws = new WebSocket(t.webSocketDebuggerUrl);
 const done = (v) => { try { ws.close(); } catch {} resolve(v); };
 const timer = setTimeout(() => done(false), 8000);
 ws.on('open', () => ws.send(JSON.stringify({ id: 1, method: 'Page.enable', params: {} })));
 ws.on('message', (m) => {
 let r; try { r = JSON.parse(m); } catch { return; }
 if (r.id === 1 && !r.error) {
   ws.send(JSON.stringify({ id: 2, method: 'Page.reload', params: { ignoreCache: false } }));
 } else if (r.id === 2) {
   if (r.error) { clearTimeout(timer); done(false); return; }
   // Page.reload resolves when the reload is issued, not when the document
   // has loaded and hydrated. Wait before reporting success so the caller
   // does not race the app's first render.
   setTimeout(() => { clearTimeout(timer); done(true); }, 2500);
 }
    });
 ws.on('error', () => { clearTimeout(timer); done(false); });
  });
}

// Bring a tab to the front. Claude's SPA does not paint a streaming response
// while its tab is a background tab: the server finishes the turn, the status
// announcer says "Claude finished the response", but no assistant message is
// ever rendered into the DOM. The ask then times out with EMPTY_RESULT even
// though the answer exists. Raising the tab fixes it (verified: 2m16s -> 9.7s).
// This only affects the automation browser's tab selection, not the user's
// desktop: the browser itself runs headless-on-Xvfb.
async function front(targetId) {
 const { WebSocket } = loadWs();
 const targets = await getJson('/json');
 const t = targets.find((x) => x.id === targetId);
 if (!t || !t.webSocketDebuggerUrl) return false;
 return new Promise((resolve) => {
 const ws = new WebSocket(t.webSocketDebuggerUrl);
 const done = (v) => { try { ws.close(); } catch {} resolve(v); };
 const timer = setTimeout(() => done(false), 5000);
 ws.on('open', () => ws.send(JSON.stringify({ id: 1, method: 'Page.enable', params: {} })));
 ws.on('message', (m) => {
 let r; try { r = JSON.parse(m); } catch { return; }
 if (r.id === 1 && !r.error) {
 ws.send(JSON.stringify({ id: 2, method: 'Page.bringToFront', params: {} }));
 } else if (r.id === 2) {
 clearTimeout(timer);
 done(!r.error);
 }
 });
 ws.on('error', () => { clearTimeout(timer); done(false); });
 });
}

async function close(targetId) {
 await closeTarget(targetId);
 return true;
}

async function fresh(targetId, url) {
 const { WebSocket } = loadWs();
 const targets = await getJson('/json');
 const t = targets.find((x) => x.id === targetId);
 if (!t || !t.webSocketDebuggerUrl) return false;
 return new Promise((resolve) => {
 const ws = new WebSocket(t.webSocketDebuggerUrl);
 const done = (v) => { try { ws.close(); } catch {} resolve(v); };
 const timer = setTimeout(() => done(false), 8000);
 ws.on('open', () => ws.send(JSON.stringify({ id: 1, method: 'Page.navigate', params: { url } })));
 ws.on('message', (m) => {
 let r; try { r = JSON.parse(m); } catch { return; }
 if (r.id === 1) { clearTimeout(timer); done(true); }
    });
 ws.on('error', () => { clearTimeout(timer); done(false); });
  });
}

async function diagnose(targetId) {
 const { WebSocket } = loadWs();
 const targets = await getJson('/json');
 const t = targets.find((x) => x.id === targetId);
 if (!t || !t.webSocketDebuggerUrl) return { error: 'target-not-found', targetId };
 const expression = `(() => {
 const S = ${JSON.stringify(COMPOSER_SELECTORS)};
 const B = ${JSON.stringify(SUBMIT_SELECTORS)};
 const isVisible = (el) => {
 if (!el || !(el instanceof HTMLElement)) return false;
 const cs = getComputedStyle(el);
 if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return false;
 const r = el.getBoundingClientRect();
 return r.width > 1 && r.height > 1;
    };
 const found = (list) => list.filter((s) => Array.from(document.querySelectorAll(s)).some(isVisible));
 const composerHits = found(S);
 const submitHits = found(B);
 // A modal only counts if it actually blocks the composer. A page-wide
 // wrapper (an overlay container, or a fixed banner) is not a modal, and
 // treating one as a modal produced a false "modal-blocking" failure on
 // chatgpt, whose "Free offer" banner matched the overlay selector while
 // the composer was perfectly usable.
 const modalSel = 'dialog[open], [role="dialog"], [class*="modal" i]';
 const blocksComposer = (el) => {
   const composer = document.querySelector(S.find(Boolean));
   if (!composer) return true;
   const cr = composer.getBoundingClientRect();
   const r = el.getBoundingClientRect();
   // The composer is covered when the element overlaps its centre.
   const cx = cr.left + cr.width / 2;
   const cy = cr.top + cr.height / 2;
   return cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom;
 };
 const modalEls = Array.from(document.querySelectorAll(modalSel)).filter(isVisible);
 const blocking = modalEls.filter(blocksComposer);
 const modal = blocking.length;
 const modalText = blocking.slice(0, 2).map((el) => (el.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 160));
 const loginWall = Array.from(document.querySelectorAll('input[type="password"], [class*="login" i], [class*="signin" i]'))
   .filter(isVisible).length;
 return {
   url: location.href,
   title: document.title,
   ready: document.readyState,
   composer: composerHits.length > 0,
   composerSelectors: composerHits,
   submit: submitHits.length > 0,
   submitSelectors: submitHits,
   modal,
   modalText,
   loginWall,
   bodyTextLen: (document.body ? document.body.innerText : '').length,
    };
  })()`;
 const value = await evaluate(targetId, expression, 5000);
 return value === null ? { error: 'evaluate-failed', targetId } : value;
}

// Wait until the page has stopped changing, i.e. the SPA finished hydrating.
//
// A reload returns as soon as the document is committed; the app then
// fetches and paints the thread over the next seconds. Attaching an
// adapter to that window reads a nearly empty page and reports
// "requires a logged-in session with a visible composer" for a site that
// is logged in fine.
//
// "Stopped changing" is measured on the body's text length: the composer
// appears early, but the thread text arrives later, and the body length
// only holds still once the app is done painting.
async function settle(targetId, timeoutMs) {
 const deadline = Date.now() + (timeoutMs || 20000);
 let last = -1;
 let stable = 0;
 while (Date.now() < deadline) {
 const len = await evaluate(
 targetId,
 'document.body ? (document.body.innerText || "").length : 0',
 3000,
 );
 if (typeof len !== 'number') {
 stable = 0;
 } else if (len === last && len > 200) {
 stable += 1;
 if (stable >= 3) return true;
 } else {
 stable = 0;
 }
 last = len;
 await new Promise((r) => setTimeout(r, 700));
 }
 return false;
}

// Run an expression in the page and return its value.
function evaluate(targetId, expression, timeoutMs) {
 return new Promise((resolve) => {
 const { WebSocket } = loadWs();
 getJson('/json').then((targets) => {
 const t = targets.find((x) => x.id === targetId);
 if (!t || !t.webSocketDebuggerUrl) return resolve(null);
 const ws = new WebSocket(t.webSocketDebuggerUrl);
 const done = (v) => { try { ws.close(); } catch {} resolve(v); };
 const timer = setTimeout(() => done(null), timeoutMs || 5000);
 ws.on('open', () => ws.send(JSON.stringify({
 id: 1, method: 'Runtime.evaluate',
 params: { expression, returnByValue: true },
    })));
 ws.on('message', (m) => {
 let r; try { r = JSON.parse(m); } catch { return; }
 if (r.id === 1) {
 clearTimeout(timer);
 const res = r.result && r.result.result;
 done(res && 'value' in res ? res.value : null);
      }
    });
 ws.on('error', () => { clearTimeout(timer); done(null); });
   }).catch(() => resolve(null));
 });
}

(async () => {
 const [cmd, arg, arg2] = process.argv.slice(2);
 if (cmd === 'pick') {
 console.log(await pick(arg, arg2));
  } else if (cmd === 'ready') {
 console.log((await ready(arg)) ? 'yes' : 'no');
  } else if (cmd === 'reload') {
 console.log((await reload(arg)) ? 'yes' : 'no');
 } else if (cmd === 'front') {
 console.log((await front(arg)) ? 'yes' : 'no');
  } else if (cmd === 'fresh') {
 console.log((await fresh(arg, arg2)) ? 'yes' : 'no');
  } else if (cmd === 'settle') {
 console.log((await settle(arg, Number(arg2) || 20000)) ? 'yes' : 'no');
  } else if (cmd === 'close') {
 console.log((await close(arg)) ? 'yes' : 'no');
  } else if (cmd === 'diagnose') {
 console.log(JSON.stringify(await diagnose(arg)));
 } else {
 console.error('usage: advisor-cdp-target.cjs {pick <host>|ready <targetId>|reload <targetId>|front <targetId>|fresh <targetId> <url>|settle <targetId> [timeoutMs]|close <targetId>|diagnose <targetId>}');
 process.exit(2);
  }
})().catch((e) => { console.error(String((e && e.message) || e)); process.exit(1); });

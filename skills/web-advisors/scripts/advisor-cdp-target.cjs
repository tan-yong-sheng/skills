#!/usr/bin/env node
// CDP target helper for the advisor browser.
//
// node advisor-cdp-target.cjs pick <host>      -> prints the target id to keep (or empty)
// node advisor-cdp-target.cjs ready <targetId>  -> prints "yes" when the page has a composer
// node advisor-cdp-target.cjs reload <targetId> -> reloads the page
// node advisor-cdp-target.cjs fresh <targetId> <url> -> navigates the page to a clean URL
//
// "pick" keeps exactly one page target per host: it closes the duplicates
// (OPENCLI_CDP_TARGET is a substring match over title+url, so two live tabs
// for one site make target selection ambiguous and the adapter can attach to
// a half-loaded page) and returns the most loaded survivor.

const http = require('http');
const path = require('path');

const ENDPOINT = process.env.OPENCLI_CDP_ENDPOINT || 'http://127.0.0.1:9333';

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
 let score = 0;
 if (url && url !== 'about:blank') score += 2;
 if (title && title.toLowerCase() !== 'new tab') score += 1;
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
 const hasComposer = S.some((s) => Array.from(document.querySelectorAll(s)).some(isVisible));
 const hasSubmit = B.some((s) => Array.from(document.querySelectorAll(s)).some(isVisible));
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
 const timer = setTimeout(() => done(false), 5000);
 ws.on('open', () => ws.send(JSON.stringify({ id: 1, method: 'Page.reload', params: { ignoreCache: false } })));
 ws.on('message', (m) => {
 let r; try { r = JSON.parse(m); } catch { return; }
 if (r.id === 1) { clearTimeout(timer); done(true); }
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

(async () => {
 const [cmd, arg, arg2] = process.argv.slice(2);
 if (cmd === 'pick') {
 console.log(await pick(arg, arg2));
  } else if (cmd === 'ready') {
 console.log((await ready(arg)) ? 'yes' : 'no');
  } else if (cmd === 'reload') {
 console.log((await reload(arg)) ? 'yes' : 'no');
  } else if (cmd === 'fresh') {
 console.log((await fresh(arg, arg2)) ? 'yes' : 'no');
  } else if (cmd === 'close') {
 console.log((await close(arg)) ? 'yes' : 'no');
  } else {
 console.error('usage: advisor-cdp-target.cjs {pick <host>|ready <targetId>|reload <targetId>|fresh <targetId> <url>|close <targetId>}');
 process.exit(2);
  }
})().catch((e) => { console.error(String((e && e.message) || e)); process.exit(1); });

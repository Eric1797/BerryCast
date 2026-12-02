// Persistent YouTube JS-challenge solver for yt-dlp (same yt-dlp-ejs solver code, kept alive).
// yt-dlp normally starts node per video and re-compiles YouTube's player (~25 s on a Pi 2B);
// here the compiled player is kept, so later challenges take milliseconds.
// Protocol: one JSON request per stdin line (what yt-dlp-ejs's jsc() takes), one JSON reply per stdout line.
// Started with node's permission model (no network, read-only access to the solver dir), like yt-dlp does.
'use strict';
const fs = require('fs');
const readline = require('readline');

const dir = process.argv[2];
const read = f => fs.readFileSync(`${dir}/${f}`, 'utf8');
const jsc = Function(`${read('lib.min.js')}\nObject.assign(globalThis, lib);\n${read('core.min.js')}\nreturn jsc;`)();

let cachedPlayer = null, solvers = null;

function solve(req) {
  if (req.type !== 'preprocessed') return jsc(req);
  if (req.preprocessed_player !== cachedPlayer) {
    solvers = { n: null, sig: null };
    Function('_result', req.preprocessed_player)(solvers); // the slow part, once per player version
    cachedPlayer = req.preprocessed_player;
  }
  return {
    type: 'result',
    responses: req.requests.map(r => {
      const fn = solvers[r.type];
      if (!fn) return { type: 'error', error: `Failed to extract ${r.type} function` };
      try {
        return { type: 'result', data: Object.fromEntries(r.challenges.map(c => [c, fn(c)])) };
      } catch (e) {
        return { type: 'error', error: String((e && e.stack) || e) };
      }
    }),
  };
}

readline.createInterface({ input: process.stdin }).on('line', line => {
  let out;
  try { out = solve(JSON.parse(line)); } catch (e) { out = { type: 'error', error: String((e && e.stack) || e) }; }
  process.stdout.write(JSON.stringify(out) + '\n');
});

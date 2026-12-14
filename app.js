'use strict';
(() => {
const $ = id => document.getElementById(id);
const code = $('code'), highlight = $('highlight'), gutter = $('gutter'), popup = $('popup');
const STORAGE_KEY = 'minicopilot-editor-v1';
const SIDES = ['a', 'b'];
const EXAMPLES = {
 'Win percentage': 'def win_percentage(wins, games):\n    if games == 0:\n        return 0\n    return ',
 'Team total': 'def team_total(scores):\n    total = 0\n    for score in scores:\n        total += score\n    ret',
 'Load games with pandas': 'import pandas as pd\n\n\ndef load_games(path):\n    df = pd.',
 'Player class': 'class Player:\n    def __init__(self, name, team):\n        self.name = name\n        self.',
 'Empty file': '',
};
const KEYWORDS = new Set('False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield'.split(' '));
const BUILTINS = new Set('print len range int str float list dict set tuple bool open isinstance super self cls enumerate zip sorted sum min max abs any all map filter round type object Exception ValueError TypeError KeyError'.split(' '));
const TOKEN = /(#[^\n]*)|("""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|(\b\d[\d_]*(?:\.\d*)?(?:[eE][+-]?\d+)?j?\b)|(^[ \t]*@[\w.]+)|([A-Za-z_À-￿][\wÀ-￿]*)/gm;

const state = {meta: null, ready: false, results: null, resultFor: null, active: 'a', index: 0,
               dismissed: false, popup: false, request: 0, timer: null, last: null,
               accepted: 0, characters: 0, tabLeaves: false, announced: ''};

// ---------- rendering ----------
const escapeHTML = text => text.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
function segments(text) {
 const parts = []; let previousWord = '';
 for (const match of text.matchAll(TOKEN)) {
  const [all, comment, string, number, decorator, name] = match;
  let cls = comment ? 'tok-com' : string ? 'tok-str' : number ? 'tok-num' : decorator ? 'tok-dec' : '';
  if (name) {
   cls = KEYWORDS.has(name) ? 'tok-kw' : (previousWord === 'def' || previousWord === 'class') ? 'tok-def' : BUILTINS.has(name) ? 'tok-builtin' : '';
   previousWord = name;
  } else previousWord = '';
  if (cls) parts.push([match.index, match.index + all.length, cls]);
 }
 return parts;
}
function renderHighlight(text, cursor, ghost) {
 let html = '', position = 0;
 const emit = (from, to, cls) => {
  if (to <= from) return;
  const piece = escapeHTML(text.slice(from, to));
  html += cls ? `<span class="${cls}">${piece}</span>` : piece;
 };
 const caret = () => {
  html += '<span class="caret-anchor" id="caret-anchor"></span>';
  if (ghost) html += `<span class="ghost">${escapeHTML(ghost)}</span>`;
 };
 let caretDone = false;
 for (const [start, end, cls] of segments(text)) {
  if (!caretDone && cursor < start) { emit(position, cursor); caret(); caretDone = true; position = cursor; }
  emit(position, start);
  if (!caretDone && cursor > start && cursor < end) { emit(start, cursor, cls); caret(); emit(cursor, end, cls); caretDone = true; }
  else emit(start, end, cls);
  position = end;
 }
 if (!caretDone && cursor >= position) { emit(position, cursor); caret(); position = cursor; caretDone = true; }
 emit(position, text.length);
 highlight.innerHTML = html + '\n';
}
function renderGutter(text, cursor) {
 const lines = text.split('\n').length, current = text.slice(0, cursor).split('\n').length;
 if (gutter.childElementCount !== lines) {
  const fragment = document.createDocumentFragment();
  for (let i = 1; i <= lines; i++) { const row = document.createElement('div'); row.textContent = i; fragment.append(row); }
  gutter.replaceChildren(fragment);
 }
 [...gutter.children].forEach((row, i) => row.classList.toggle('is-current', i + 1 === current));
 const column = cursor - text.lastIndexOf('\n', cursor - 1);
 $('cursor-position').textContent = `Ln ${current}, Col ${column}`;
}
function syncScroll() {
 highlight.style.transform = `translate(${-code.scrollLeft}px, ${-code.scrollTop}px)`;
 gutter.style.transform = `translateY(${-code.scrollTop}px)`;
 placePopup();
}

// ---------- suggestions ----------
const label = id => id === 'ast' ? 'AST · syntax tree' : (id.startsWith('word') ? 'Word n-gram' : 'Letter n-gram') + ' · n = ' + id.split('-')[1];
const sideIndex = side => SIDES.indexOf(side);
const inSync = () => state.results && state.resultFor && state.resultFor.source === code.value &&
 state.resultFor.cursor === code.selectionStart && code.selectionStart === code.selectionEnd;
function activeResult() { return inSync() ? state.results[sideIndex(state.active)] : null; }
function currentSuggestion() {
 const result = activeResult();
 if (!result || state.dismissed || !result.suggestions.length) return null;
 return result.suggestions[Math.min(state.index, result.suggestions.length - 1)];
}
const visible = text => text.replace(/\n/g, '↵').replace(/^ +/, '');
const percent = p => p >= 0.1 ? (p * 100).toFixed(0) + '%' : p >= 0.001 ? (p * 100).toFixed(1) + '%' : p.toExponential(1);

function render() {
 const text = code.value, cursor = code.selectionStart, suggestion = currentSuggestion();
 renderHighlight(text, cursor, suggestion ? suggestion.insert : '');
 renderGutter(text, cursor);
 syncScroll();
 renderCards();
 renderPopup();
 renderStatus(suggestion);
}
function renderStatus(suggestion) {
 const result = activeResult(), side = state.active.toUpperCase();
 let message;
 if (!state.ready) message = state.meta && !state.meta.model_ready ? 'The models are not trained yet. Run python -m copilot.train, then restart the editor.' : 'Loading models…';
 else if (code.selectionStart !== code.selectionEnd) message = 'Text selected. Suggestions resume when you type.';
 else if (!result) message = 'Thinking…';
 else if (!result.suggestions.length) message = `Model ${side}: ${result.reason || 'no suggestion here.'}`;
 else if (state.dismissed) message = `Model ${side}: suggestion dismissed. Keep typing, or press Ctrl+Space.`;
 else message = `Model ${side}: ${result.reason} Tab accepts “${visible(suggestion.insert)}”.`;
 $('status-reason').textContent = message;
 $('accepted-count').textContent = state.accepted ? `${state.accepted} accepted · ${state.characters} characters written for you` : '';
 const announcement = suggestion && !state.dismissed ? 'Suggestion: ' + visible(suggestion.insert) : '';
 if (announcement !== state.announced) { state.announced = announcement; $('live').textContent = announcement; }
}
function chip(side, suggestion, index, mode) {
 const button = document.createElement('button'); button.type = 'button'; button.className = 'chip';
 if (side === state.active && index === state.index && !state.dismissed) button.classList.add('is-current');
 const text = document.createElement('span');
 text.textContent = mode === 'word' ? suggestion.token : visible(suggestion.insert) || suggestion.label;
 const probability = document.createElement('small'); probability.textContent = percent(suggestion.score ?? suggestion.probability);
 button.append(text, probability);
 if (suggestion.from_file) { const note = document.createElement('span'); note.className = 'from-file'; note.textContent = 'in file'; button.append(note); }
 button.title = `Insert ${JSON.stringify(suggestion.insert)} · model probability ${percent(suggestion.probability)}` + (suggestion.score !== undefined ? ` · ranking score ${percent(suggestion.score)}` : '');
 button.addEventListener('mousedown', event => event.preventDefault());
 button.addEventListener('click', () => accept(suggestion));
 return button;
}
function row(list, term, value) {
 const dt = document.createElement('dt'); dt.textContent = term;
 const dd = document.createElement('dd');
 if (value instanceof Node) dd.append(value); else dd.textContent = value;
 list.append(dt, dd);
}
function codeText(text) { const element = document.createElement('code'); element.textContent = text; return element; }
function badge(text, kind) { const element = document.createElement('span'); element.className = 'badge badge-' + kind; element.textContent = text; return element; }
function contextText(info, key) {
 const value = info[key];
 if (Array.isArray(value)) return value.length ? value.join(' ') : '(start of file)';
 return value ? value.replace(/ /g, '␣') : '(nothing)';
}
function renderInspector(list, result, modelId) {
 list.replaceChildren();
 if (!result) return;
 const info = result.inspector || {};
 row(list, 'Model ID', codeText(modelId));
 row(list, 'Task', result.reason || '—');
 if (info.family === 'word' || info.family === 'letter') {
  const unit = info.family === 'word' ? 'tokens' : 'characters';
  row(list, 'Wanted context', codeText(contextText(info, 'requested_context')));
  row(list, 'Matched context', codeText(contextText(info, 'matched_context')));
  const used = info.matched_order - 1, wanted = (info.requested_context || []).length;
  row(list, 'Backoff', info.backoff ? badge(`yes: used ${used} of ${wanted} ${unit}`, 'warn') : badge('no: full context seen in training', 'ok'));
  if (info.first_char !== undefined) {
   const token = result.suggestions[0]?.token || '', literal = {'<STR>': 'a string literal', '<NUM>': 'a number'}[token];
   row(list, 'First character', `“${info.first_char === ' ' ? '␣' : info.first_char}”${literal ? ` (start of ${token}, ${literal})` : ''} · p = ${percent(info.first_char_probability)}`);
  }
  if (info.top_probability !== undefined) row(list, info.family === 'letter' ? 'P(whole token)' : 'P(top token)', percent(info.top_probability));
 } else if (info.family === 'ast') {
  const path = (info.syntax_path || []).map(type => type.endsWith('~') ? type.slice(0, -1) + ' (recovered)' : type);
  row(list, 'Syntax path', codeText(path.join(' ← ') || '—'));
  const [outcome, ...detail] = (info.recovery || '').split(': ');
  const kind = info.slot === 'unparsed' ? 'bad' : info.slot === 'recovered' ? 'warn' : 'ok';
  const sentence = detail.join(': ') || outcome;
  const recovery = document.createElement('span'); recovery.append(badge('slot ' + info.slot, kind), document.createTextNode(' ' + sentence.charAt(0).toUpperCase() + sentence.slice(1) + '.'));
  row(list, 'Grammar recovery', recovery);
  row(list, 'Parse errors', String(info.parse_errors ?? 0));
  row(list, 'Context used', info.context_level || '—');
  if (info.syntax_check) row(list, 'Syntax check', `${info.syntax_check.passed} of ${info.syntax_check.checked} top candidates keep the parse error count`);
  if (info.top_probability !== undefined) row(list, 'P(top token)', percent(info.top_probability));
 }
 if (info.file_names) {
  const {names, name_share} = info.file_names;
  row(list, 'Names in file', names && name_share ? `${names} usable here; the model gives ${percent(name_share)} of its top candidates to names, half of which is shared among them` : names ? `${names}, but the model expects no name here` : 'none usable at this position');
 }
 row(list, 'Latency', `${result.latency_ms.toFixed(1)} ms`);
 const editorScore = state.meta?.editor_results?.[modelId], identifierScore = state.meta?.identifier_results?.[modelId];
 if (editorScore) row(list, 'Held-out score', `next token ${percent(editorScore.next_token_accuracy)} · typed completion ${percent(editorScore.typed_completion_accuracy)}` + (identifierScore ? ` · identifier ${percent(identifierScore.accuracy)}` : ''));
}
function renderCards() {
 const synced = inSync();
 SIDES.forEach((side, i) => {
  $('card-' + side).classList.toggle('is-active', side === state.active);
  const list = $('list-' + side); list.replaceChildren();
  const result = synced ? state.results[i] : null, modelId = $('model-' + side).value;
  if (result && result.suggestions.length) result.suggestions.forEach((s, index) => list.append(chip(side, s, index, result.mode)));
  else { const note = document.createElement('p'); note.className = 'empty-note'; note.textContent = !state.ready ? 'Waiting for the models…' : result ? result.reason : 'Thinking…'; list.append(note); }
  renderInspector($('inspect-' + side), result, modelId);
 });
}
function renderPopup() {
 const result = activeResult();
 if (!state.popup || !result || !result.suggestions.length || state.dismissed) { popup.hidden = true; return; }
 popup.replaceChildren();
 result.suggestions.forEach((s, index) => {
  const item = document.createElement('button'); item.type = 'button'; item.className = 'popup-item'; item.setAttribute('role', 'option');
  item.setAttribute('aria-selected', index === state.index);
  const text = document.createElement('span'); text.className = 'label'; text.textContent = result.mode === 'word' ? s.token : visible(s.insert);
  const probability = document.createElement('span'); probability.className = 'prob'; probability.textContent = percent(s.score ?? s.probability);
  item.append(text, probability);
  item.addEventListener('mousedown', event => event.preventDefault());
  item.addEventListener('click', () => accept(s));
  popup.append(item);
 });
 const foot = document.createElement('div'); foot.className = 'popup-foot';
 foot.append(Object.assign(document.createElement('span'), {textContent: label($('model-' + state.active).value)}),
             Object.assign(document.createElement('span'), {textContent: 'Tab accept · Alt+↓ next'}));
 popup.append(foot); popup.hidden = false; placePopup();
}
function placePopup() {
 if (popup.hidden) return;
 const anchor = $('caret-anchor'); if (!anchor) return;
 const area = code.parentElement.getBoundingClientRect(), caret = anchor.getBoundingClientRect();
 const lineHeight = parseFloat(getComputedStyle(code).lineHeight) || 22;
 let top = caret.top - area.top + lineHeight + 2;
 if (top + popup.offsetHeight > area.height) top = caret.top - area.top - popup.offsetHeight - 4;
 popup.style.top = Math.max(0, top) + 'px';
 popup.style.left = Math.max(0, Math.min(caret.left - area.left, area.width - popup.offsetWidth - 8)) + 'px';
}

async function api(path, data) {
 const response = await fetch(path, data === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
 let payload;
 try { payload = await response.json(); } catch { throw new Error('The editor could not reach the local Python server.'); }
 if (!response.ok) throw new Error(payload.error || 'Something went wrong.');
 return payload;
}
function schedule(delay = 90) {
 clearTimeout(state.timer);
 state.timer = setTimeout(requestSuggestions, delay);
}
async function requestSuggestions() {
 if (!state.ready || code.selectionStart !== code.selectionEnd) { render(); return; }
 const source = code.value, cursor = code.selectionStart, token = ++state.request;
 try {
  const data = await api('/complete', {source, cursor, models: [$('model-a').value, $('model-b').value], max_tokens: Number($('length-select').value)});
  if (token !== state.request) return;
  state.results = data.results; state.resultFor = {source, cursor}; state.index = 0; state.dismissed = false;
  render();
 } catch (error) {
  if (token !== state.request) return;
  $('status-reason').textContent = error.message;
 }
}
function changed() {
 const now = {source: code.value, cursor: code.selectionStart, end: code.selectionEnd};
 const last = state.last;
 if (last && last.source === now.source && last.cursor === now.cursor && last.end === now.end) return;
 state.last = now; state.popup = false;
 if (!inSync()) state.dismissed = false;
 render(); save();
 if (last?.source !== now.source || last?.cursor !== now.cursor) schedule();
}
function insertText(text) {
 code.focus();
 // execCommand keeps the browser's undo history; fall back where it is unavailable.
 if (!document.execCommand('insertText', false, text)) {
  code.setRangeText(text, code.selectionStart, code.selectionEnd, 'end');
  code.dispatchEvent(new Event('input'));
 }
}
function accept(suggestion) {
 if (!suggestion) return;
 const start = code.selectionStart;
 state.accepted += 1; state.characters += suggestion.insert.length;
 insertText(suggestion.insert);
 if (suggestion.select) code.setSelectionRange(start + suggestion.select[0], start + suggestion.select[1]);
 changed(); render(); schedule(0);
}
function cycle(step) {
 const result = activeResult();
 if (!result || !result.suggestions.length) { schedule(0); return; }
 state.dismissed = false; state.popup = true;
 state.index = (state.index + step + result.suggestions.length) % result.suggestions.length;
 render();
}
function setActive(side) {
 state.active = side; state.index = 0; state.dismissed = false;
 document.querySelector(`input[name=active][value=${side}]`).checked = true;
 render(); save();
}
function newline() {
 const before = code.value.slice(0, code.selectionStart);
 const line = before.slice(before.lastIndexOf('\n') + 1);
 let indent = line.match(/^[ \t]*/)[0];
 if (/:\s*(#.*)?$/.test(line)) indent += '    ';
 insertText('\n' + indent);
}

code.addEventListener('keydown', event => {
 const suggestion = currentSuggestion();
 const leave = state.tabLeaves; state.tabLeaves = false;
 if (event.key === 'Tab' && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
  if (leave) return; // Esc then Tab moves focus out of the editor
  event.preventDefault();
  if (suggestion) accept(suggestion); else insertText('    ');
 } else if (event.key === 'Escape') {
  if (suggestion || state.popup) { event.preventDefault(); state.dismissed = true; state.popup = false; render(); }
  else state.tabLeaves = true;
 } else if (event.altKey && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
  event.preventDefault(); cycle(event.key === 'ArrowDown' ? 1 : -1);
 } else if (event.ctrlKey && (event.code === 'Space' || event.key === ' ')) {
  event.preventDefault(); state.dismissed = false; state.popup = true; state.resultFor = null; requestSuggestions();
 } else if (event.altKey && (event.code === 'Digit1' || event.code === 'Digit2')) {
  event.preventDefault(); setActive(event.code === 'Digit1' ? 'a' : 'b');
 } else if (event.key === 'Enter' && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey && !event.isComposing) {
  event.preventDefault(); newline();
 }
});
code.addEventListener('input', changed);
for (const type of ['keyup', 'mouseup', 'focus', 'select']) code.addEventListener(type, changed);
code.addEventListener('scroll', syncScroll);
code.addEventListener('blur', () => { state.popup = false; renderPopup(); });
window.addEventListener('resize', placePopup);

// ---------- files, examples, persistence ----------
function save() {
 try { localStorage.setItem(STORAGE_KEY, JSON.stringify({source: code.value, cursor: code.selectionStart, name: $('file-name').value, a: $('model-a').value, b: $('model-b').value, active: state.active, length: $('length-select').value})); } catch {}
}
function load(text, name) {
 code.value = text; if (name) $('file-name').value = name;
 code.focus(); code.setSelectionRange(text.length, text.length);
 state.results = null; state.last = null; changed();
}
$('open-button').addEventListener('click', () => $('file-input').click());
$('file-input').addEventListener('change', async () => {
 const file = $('file-input').files[0]; $('file-input').value = '';
 if (!file) return;
 if (file.size > 100000) { $('status-reason').textContent = 'That file is larger than 100,000 characters.'; return; }
 load(await file.text(), file.name);
});
$('save-button').addEventListener('click', () => {
 const url = URL.createObjectURL(new Blob([code.value], {type: 'text/x-python'}));
 const link = Object.assign(document.createElement('a'), {href: url, download: $('file-name').value.trim() || 'code.py'});
 document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
});
$('file-name').addEventListener('change', save);
for (const name of Object.keys(EXAMPLES)) $('example-select').append(new Option(name, name));
$('example-select').addEventListener('change', event => {
 const name = event.target.value; event.target.value = '';
 if (name in EXAMPLES) load(EXAMPLES[name], name === 'Empty file' ? 'untitled.py' : name.toLowerCase().replace(/[^a-z]+/g, '_') + '.py');
});
$('length-select').addEventListener('change', () => { save(); state.resultFor = null; schedule(0); code.focus(); });
for (const side of SIDES) {
 $('model-' + side).addEventListener('change', () => { save(); state.resultFor = null; render(); schedule(0); });
 document.querySelector(`input[name=active][value=${side}]`).addEventListener('change', () => { setActive(side); code.focus(); });
}

// ---------- dialogs ----------
for (const [button, dialog] of [['help-button', 'help-dialog'], ['about-button', 'about-dialog']]) $(button).addEventListener('click', () => $(dialog).showModal());
document.querySelectorAll('[data-close]').forEach(button => button.addEventListener('click', () => button.closest('dialog').close()));
document.querySelectorAll('dialog').forEach(dialog => dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); }));
function buildAbout(meta) {
 for (const project of meta.projects || []) {
  const row = document.createElement('div'); row.className = 'project-row';
  const link = Object.assign(document.createElement('a'), {href: project.url, target: '_blank', rel: 'noopener', textContent: project.repository});
  row.append(link, Object.assign(document.createElement('span'), {textContent: (project.split === 'train' ? 'Training' : 'Test') + ' · ' + project.license}));
  $('project-list').append(row);
 }
 if (!meta.editor_results && !meta.identifier_results) { $('benchmark-results').textContent = 'Run python -m copilot.evaluate to measure the models.'; return; }
 const table = document.createElement('table'), head = document.createElement('tr');
 for (const text of ['Model', 'Next token', 'Next token top 3', 'Typed completion', 'Identifier']) head.append(Object.assign(document.createElement('th'), {scope: 'col', textContent: text}));
 table.append(Object.assign(document.createElement('caption'), {className: 'sr-only', textContent: 'Held-out results for every model'}), head);
 for (const id of meta.models) {
  const tr = document.createElement('tr'), editor = meta.editor_results?.[id], identifier = meta.identifier_results?.[id];
  if (meta.defaults.includes(id)) tr.className = 'is-default';
  for (const value of [label(id), editor ? percent(editor.next_token_accuracy) : '—', editor ? percent(editor.next_token_top3) : '—',
                       editor ? percent(editor.typed_completion_accuracy) : '—', identifier ? percent(identifier.accuracy) : '—'])
   tr.append(Object.assign(document.createElement('td'), {textContent: value}));
  table.append(tr);
 }
 $('benchmark-results').append(table);
}

async function init() {
 let saved = null;
 try { saved = JSON.parse(localStorage.getItem(STORAGE_KEY)); } catch {}
 const source = typeof saved?.source === 'string' && saved.source.length <= 100000 ? saved.source : EXAMPLES['Win percentage'];
 code.value = source;
 if (typeof saved?.name === 'string') $('file-name').value = saved.name;
 if (['1', '4', '8'].includes(saved?.length)) $('length-select').value = saved.length;
 const cursor = Number.isInteger(saved?.cursor) && saved.cursor <= source.length ? saved.cursor : source.length;
 code.focus(); code.setSelectionRange(cursor, cursor);
 render();
 try {
  const meta = await api('/meta'); state.meta = meta;
  for (const [index, side] of SIDES.entries()) {
   for (const id of meta.models) $('model-' + side).append(new Option(label(id), id));
   $('model-' + side).value = meta.models.includes(saved?.[side]) ? saved[side] : meta.defaults[index];
  }
  if (SIDES.includes(saved?.active)) setActive(saved.active);
  buildAbout(meta);
  state.ready = meta.model_ready;
  render(); schedule(0);
 } catch (error) {
  $('load-error').hidden = false;
  $('load-error').textContent = error.message + ' Start it with python editor.py, then refresh this page.';
 }
}
init();
})();

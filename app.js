'use strict';
(() => {
const $ = id => document.getElementById(id);
const screens = ['welcome-screen', 'game-screen', 'finish-screen'];
const STORAGE_KEY = 'codequest-progress-v1';
const state = {missions: [], meta: null, current: 0, codes: {}, completed: new Set(), predictions: [], gamePredictions: [], result: null, request: 0, checkRequest: 0, checking: false, editing: false, lastInsertion: null, activeLine: -1};
let page = 'welcome';
const icon = name => { const svg = document.createElementNS('http://www.w3.org/2000/svg','svg'); svg.setAttribute('class','icon'); svg.setAttribute('aria-hidden','true'); const use = document.createElementNS('http://www.w3.org/2000/svg','use'); use.setAttribute('href','#i-' + name); svg.append(use); return svg; };
const mission = () => state.missions[state.current];
const code = () => state.codes[mission().id] ?? mission().starter_code;
const WORD_PATTERN = /^[_\p{ID_Start}][\p{ID_Continue}]*$/u;
const isWord = word => WORD_PATTERN.test(word) && WORD_PATTERN.test(word.normalize('NFKC'));
function recoverInsertion(source) {
 const parts = mission().starter_code.split('___');
 if (parts.length !== 2) return null;
 const [before, after] = parts;
 if (!source.startsWith(before) || !source.endsWith(after)) return null;
 const end = source.length - after.length;
 if (end <= before.length) return null;
 const word = source.slice(before.length, end);
 if (word === '___' || !isWord(word)) return null;
 // Recover only a single-word edit; never replace a player's changed function body.
 return {index: before.length, word};
}
const label = id => id === 'ast' ? 'Syntax model (AST)' : (id.startsWith('word') ? 'Word' : 'Letter') + ' model · n = ' + id.split('-')[1];
function status(message, error = false) { $('action-status').textContent = message; $('action-status').classList.toggle('is-error', error); }
async function api(path, data) {
 const response = await fetch(path, data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 let payload;
 try { payload = await response.json(); } catch { throw new Error('The game could not reach the local server. Please try again.'); }
 if (!response.ok) throw new Error(payload.error || payload.message || 'Something went wrong. Please try again.');
 return payload;
}
function save() {
 try { localStorage.setItem(STORAGE_KEY,JSON.stringify({version:1,current:mission()?.id,completed:[...state.completed],codes:state.codes})); } catch {}
 updateProgress();
}
function load() {
 try {
  const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
  if (saved?.version !== 1) return;
  const ids = state.missions.map(m => m.id);
  state.completed = new Set(Array.isArray(saved.completed) ? saved.completed.filter(id => ids.includes(id)) : []);
  for (const id of ids) if (typeof saved.codes?.[id] === 'string' && saved.codes[id].length <= 4000) state.codes[id] = saved.codes[id];
  const current = ids.indexOf(saved.current); if (current >= 0) state.current = current;
 } catch {}
}
function showScreen(name) {
 page = name; screens.forEach(id => $(id).hidden = id !== name + '-screen');
 document.title = name === 'game' ? 'Code Quest · ' + mission().title : 'Code Quest · Python exercises';
 window.scrollTo({top:0,behavior:'instant'});
}
function updateProgress() {
 const count = state.completed.size, total = state.missions.length;
 $('progress-label').textContent = count + ' of ' + total + ' exercises complete';
 $('progress-fill').style.width = (total ? count / total * 100 : 0) + '%';
 $('progress-meter').setAttribute('aria-valuenow',count);
 $('progress-meter').setAttribute('aria-valuemax',total);
 const start = $('start-game').querySelector('span');
 start.textContent = count === total && total ? 'Start again' : count > 0 || Object.keys(state.codes).length ? 'Continue' : 'Start exercises';
 $('welcome-progress').textContent = count > 0 ? count + ' of ' + total + ' exercises complete. Your progress is saved here.' : total + ' exercises. One missing keyword in each.';
 const nav = $('mission-nav'); nav.replaceChildren();
 state.missions.forEach((m,index) => {
  const button = document.createElement('button'); button.className = 'mission-pill'; button.type = 'button';
  if (index === state.current) button.setAttribute('aria-current','step');
  if (state.completed.has(m.id)) { button.classList.add('is-complete'); button.append(icon('check')); }
  else { const number = document.createElement('span'); number.className = 'pill-number'; number.textContent = index + 1; button.append(number); }
  const name = document.createElement('span'); name.textContent = m.title; button.append(name);
  button.addEventListener('click', () => selectMission(index)); nav.append(button);
 });
}
function syntaxLine(text) {
 const fragment = document.createDocumentFragment();
 const pattern = /___|\b(?:def|return|if|elif|else|for|in|True|False|None|and|or|not)\b|\b\d+(?:\.\d+)?\b|#[^\n]*/g;
 let end = 0;
 for (const match of text.matchAll(pattern)) {
  fragment.append(document.createTextNode(text.slice(end, match.index)));
  if (match[0] === '___') {
   const blank = document.createElement('button'); blank.type = 'button'; blank.className = 'blank-word'; blank.textContent = '___'; blank.setAttribute('aria-label','Enter the missing word'); blank.addEventListener('click', focusAnswer); fragment.append(blank);
  } else {
   const span = document.createElement('span'); span.className = /^\d/.test(match[0]) ? 'code-number' : match[0].startsWith('#') ? 'code-comment' : 'code-keyword'; span.textContent = match[0]; fragment.append(span);
  }
  end = match.index + match[0].length;
 }
 fragment.append(document.createTextNode(text.slice(end))); return fragment;
}
function renderCode() {
 const source = code(), preview = $('code-preview'); preview.replaceChildren();
 source.split('\n').forEach((line, index) => {
  const row = document.createElement('span'); row.className = 'code-line' + (index === state.activeLine ? ' is-highlighted' : '');
  const number = document.createElement('span'); number.className = 'line-number'; number.textContent = index + 1; number.setAttribute('aria-hidden','true');
  const text = document.createElement('span'); text.className = 'line-code'; text.append(syntaxLine(line || ' ')); row.append(number,text); preview.append(row);
 });
 if ($('code-input').value !== source) $('code-input').value = source;
 const blanks = source.split('___').length - 1;
 $('editor-state').textContent = blanks === 1 ? 'One word is missing' : blanks === 0 ? 'Ready to check your code' : 'Keep just one ___ gap';
 const hasPendingAnswer = $('custom-word').value.length > 0;
 $('check-code').disabled = state.checking || (!hasPendingAnswer && (source.includes('___') || !source.trim()));
 $('code-preview').hidden = state.editing; $('code-input').hidden = !state.editing;
 $('toggle-editor').textContent = state.editing ? 'Done editing' : 'Edit code'; $('toggle-editor').setAttribute('aria-expanded',state.editing);
}
function focusAnswer() {
 const input = $('custom-word'); input.focus(); input.select();
 status('Type a word, then select Check code.');
}
function answerChanged() {
 state.checkRequest++; state.checking = false; state.completed.delete(mission().id);
 clearResult(); renderCode(); save();
 const word = $('custom-word').value.trim();
 status(word && isWord(word) ? 'Check code will use “' + word + '”.' : word ? 'Use one Python word, such as a keyword or a name.' : 'Type a word or choose a suggestion.');
}
function toggleEditor(force) {
 state.editing = typeof force === 'boolean' ? force : !state.editing; renderCode();
 if (state.editing) {
  const input = $('code-input'), index = input.value.indexOf('___'); input.focus();
  if (index >= 0) input.setSelectionRange(index,index + 3);
 }
}
function clearResult() {
 state.result = null; $('success-message').hidden = true; $('next-mission').hidden = true; $('check-code').hidden = false;
 $('check-code').replaceChildren(icon('play'),document.createTextNode('Check code'));
 $('checks-summary').textContent = 'Run checks to see the results.';
 const empty = document.createElement('div'); empty.className = 'checks-empty'; const text = document.createElement('p'); text.textContent = 'Choose a word, then select Check code.'; empty.append(icon('play'),text); $('test-results').replaceChildren(empty);
}
function edited(source) {
 state.request++; state.checkRequest++; state.checking = false; state.codes[mission().id] = source;
 $('custom-word').value = '';
 state.completed.delete(mission().id); state.activeLine = -1; state.lastInsertion = recoverInsertion(source); clearResult(); renderCode(); save();
 status(source.includes('___') ? 'Choose a suggestion, type a word, or open a hint.' : 'Code updated. Run the checks to test it.');
 if (source.includes('___')) requestSuggestions(); else { state.predictions = []; state.gamePredictions = []; renderSuggestions(); }
}
function wordButton(word) {
 const button = document.createElement('button'); button.type = 'button'; button.className = 'word-button'; button.textContent = word; button.addEventListener('click', () => insert(word)); return button;
}
function renderSuggestions() {
 const container = $('suggestions'); container.replaceChildren();
 const words = [...new Set(state.gamePredictions.flatMap(result => result.predictions))];
 words.forEach(word => container.append(wordButton(word)));
 ['a','b'].forEach((side,index) => {
  const part = $('compare-' + side); part.replaceChildren();
  for (const word of state.predictions[index]?.predictions || []) {
   const prediction = document.createElement('span'); prediction.className = 'raw-prediction'; prediction.textContent = word; part.append(prediction);
  }
 });
 if (!words.length) {
  const note = document.createElement('p'); note.className = 'suggestion-empty'; note.textContent = code().includes('___') ? 'You can always type your own word or open a hint.' : 'Word added. Check your code, or edit it to try another idea.'; container.append(note);
 }
}
async function requestSuggestions() {
 const token = ++state.request, id = mission().id, source = code(); state.predictions = []; state.gamePredictions = []; renderSuggestions();
 let prompt = source;
 if (!prompt.includes('___') && state.lastInsertion) {
  const {index,word} = state.lastInsertion;
  if (prompt.slice(index,index + word.length) === word) prompt = prompt.slice(0,index) + '___' + prompt.slice(index + word.length);
 }
 if (prompt.split('___').length !== 2) { $('suggestion-instruction').textContent = source.includes('___') ? 'Keep one gap to ask your copilots for a word.' : 'Your saved code is ready to check.'; return; }
 if (state.meta?.model_ready === false) { $('suggestion-instruction').textContent = 'The copilot hasn’t been set up yet.'; status('You can type a word, use a hint, and check your code.'); return; }
 $('suggestion-instruction').textContent = 'Your copilots are looking at the code…';
 try {
  const data = await api('/suggest',{mission_id:id,code:prompt,models:[$('model-a').value,$('model-b').value]});
  if (token !== state.request || id !== mission().id || source !== code()) return;
  state.predictions = data.results; state.gamePredictions = data.game_results || []; renderSuggestions();
  $('suggestion-instruction').textContent = state.gamePredictions.some(result => result.predictions.length) ? 'Choose a word that fits the code, then run the checks.' : 'Type your answer or select Hint for help.';
 } catch (error) {
  if (token !== state.request) return;
  $('suggestion-instruction').textContent = 'Suggestions aren’t available right now.';
  status(error.message + ' You can still type a word and check your code.',true);
 }
}
function insert(word) {
 if (!isWord(word)) { status('Use one Python word, such as a keyword or a name.',true); return false; }
 const source = code(); let index = source.indexOf('___'), length = 3;
 const previous = state.lastInsertion || recoverInsertion(source);
 if (index < 0 && previous && source.slice(previous.index,previous.index + previous.word.length) === previous.word) { index = previous.index; length = previous.word.length; }
 if (index < 0) { status('Use Edit code or Reset exercise to try another word.',true); return false; }
 state.request++; state.checkRequest++; state.checking = false; state.codes[mission().id] = source.slice(0,index) + word + source.slice(index + length); state.lastInsertion = {index,word};
 state.activeLine = source.slice(0,index).split('\n').length - 1; state.completed.delete(mission().id); $('custom-word').value = ''; clearResult(); renderCode(); save();
 status('Added “' + word + '”. Check the code.');
 $('suggestion-instruction').textContent = 'Want to try another word? You can change your choice.';
 return true;
}
function selectMission(index) {
 state.request++; state.checkRequest++; state.checking = false; state.current = index; state.editing = false; state.lastInsertion = null; state.activeLine = -1; state.predictions = []; state.gamePredictions = [];
 const current = mission();
 state.lastInsertion = recoverInsertion(code());
 $('mission-concept').textContent = current.concept || 'Python basics'; $('mission-index').textContent = 'EXERCISE ' + (index + 1) + ' / ' + state.missions.length;
 $('mission-title').textContent = current.title; $('mission-description').textContent = current.instruction || current.description;
 $('code-filename').textContent = current.id.replaceAll('-','_') + '.py'; $('hint-text').textContent = current.hint; $('hint-content').hidden = true; $('hint-button').setAttribute('aria-expanded','false');
 $('custom-word').value = ''; $('example-strip').replaceChildren();
 const example = current.examples?.[0];
 if (example) { const label = document.createElement('span'); label.textContent = 'For example'; const input = document.createElement('code'); input.textContent = example.input; const expected = document.createElement('span'); expected.className = 'example-output'; expected.textContent = 'returns ' + example.expected; $('example-strip').append(label,input,expected); }
 clearResult(); renderCode(); save(); showScreen('game');
 status(code().includes('___') ? 'Choose a word to fill the gap.' : 'Your saved code is ready to check.');
 requestSuggestions();
 $('mission-title').focus({preventScroll:true});
}
function displayResult(result) {
 const target = $('test-results'); target.replaceChildren();
 const notRun = result.tests?.length && result.tests.every(test => test.actual === 'Not run');
 $('checks-summary').textContent = notRun ? 'Your code needs a small fix.' : result.passed_count + ' of ' + result.total + ' checks passed';
 if (!result.tests?.length || notRun) { const note = document.createElement('p'); note.className = 'check-error'; note.textContent = result.message; target.append(note); }
 for (const test of notRun ? [] : (result.tests || [])) {
  const row = document.createElement('div'); row.className = 'test-row ' + (test.passed ? 'is-pass' : 'is-fail');
  const symbol = document.createElement('span'); symbol.className = 'test-state'; symbol.append(test.passed ? icon('check') : document.createTextNode('×'));
  const text = document.createElement('div'), title = document.createElement('span'); title.textContent = test.label;
  const detail = document.createElement('p'); detail.textContent = 'Expected ' + test.expected + ' · Got ' + test.actual; text.append(title,detail);
  const badge = document.createElement('span'); badge.className = 'test-status-label test-state'; badge.textContent = test.passed ? 'Passed' : 'Try again'; row.append(symbol,text,badge); target.append(row);
 }
 if (result.passed) {
  state.completed.add(mission().id); $('success-message').hidden = false; $('mission-explanation').textContent = mission().explanation;
  $('check-code').hidden = true; $('next-mission').hidden = false;
  $('next-mission').textContent = state.completed.size === state.missions.length ? 'Finish exercises' : 'Next exercise';
  status('All checks passed.'); save();
 } else { status(result.message || 'A check failed. Try a hint or a different word.',true); }
}
async function checkCode() {
 if (state.checking) return;
 const pending = $('custom-word').value;
 if (pending.length && !insert(pending.trim())) return;
 const id = mission().id, source = code(), token = ++state.checkRequest;
 if (source.includes('___')) { status('Fill the gap before checking your code.',true); return; }
 state.checking = true; renderCode(); $('check-code').textContent = 'Checking your code…'; status('Running the Python checks…');
 try {
  const data = await api('/check',{mission_id:id,code:source});
  if (token !== state.checkRequest || id !== mission().id || source !== code()) return;
  state.result = data; displayResult(data);
 } catch(error) { if (token === state.checkRequest) status(error.message,true); }
 finally { if (token === state.checkRequest) { state.checking = false; renderCode(); $('check-code').replaceChildren(icon('play'),document.createTextNode('Check code')); } }
}
function finish() {
 $('finish-missions').replaceChildren(); state.missions.forEach(m => {const badge = document.createElement('span'); badge.className = 'finish-mission'; badge.append(icon('check'),document.createTextNode(m.title)); $('finish-missions').append(badge);});
 location.hash = 'finish'; showScreen('finish'); $('finish-title').focus({preventScroll:true});
}
function restart() { state.completed.clear(); state.codes = {}; state.current = 0; save(); location.hash = 'play'; selectMission(0); }
function showAbout() { $('about-dialog').showModal(); }
function buildAbout() {
 for (const project of state.meta.projects || []) { const row = document.createElement('div'); row.className = 'project-row'; const a = document.createElement('a'); a.href = project.url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = project.repository; const split = document.createElement('span'); split.textContent = (project.split === 'train' ? 'Training' : 'Test') + ' · ' + project.license; row.append(a,split); $('project-list').append(row); }
 const rows = state.meta.results;
 if (!rows) { $('benchmark-results').textContent = 'Run the evaluation command in README.md to generate model results.'; return; }
 const table = document.createElement('table'); const caption = document.createElement('caption'); caption.className = 'sr-only'; caption.textContent = 'Held-out model evaluation on ' + state.meta.case_count + ' completion positions'; table.append(caption);
 const head = document.createElement('tr'); for (const text of ['Model','Accuracy','Mean edit distance']) { const th = document.createElement('th'); th.scope = 'col'; th.textContent = text; head.append(th); } const thead = document.createElement('thead'); thead.append(head); table.append(thead); const body = document.createElement('tbody');
 for (const row of rows) {const tr = document.createElement('tr'); for (const value of [label(row.model),(row.accuracy * 100).toFixed(1) + '%',row.mean_edit_distance.toFixed(3)]) { const td = document.createElement('td'); td.textContent = value; tr.append(td); } body.append(tr); } table.append(body); $('benchmark-results').append(table);
}
$('start-game').addEventListener('click', () => { if (state.completed.size === state.missions.length) restart(); else { location.hash = 'play'; selectMission(state.current); } });
$('how-to-play').addEventListener('click', () => { location.hash = 'welcome'; showScreen('welcome'); $('how-it-works').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',block:'start'}); });
$('about-button').addEventListener('click',showAbout); $('close-about').addEventListener('click', () => $('about-dialog').close());
$('about-dialog').addEventListener('click', event => { if (event.target === $('about-dialog')) { const box = $('about-dialog').getBoundingClientRect(); if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) $('about-dialog').close(); } });
$('toggle-editor').addEventListener('click', () => toggleEditor());
$('code-input').addEventListener('input',event => edited(event.target.value));
$('code-input').addEventListener('keydown',event => { if (event.key === 'Tab') {event.preventDefault(); event.target.setRangeText('    ',event.target.selectionStart,event.target.selectionEnd,'end'); edited(event.target.value);} });
$('reset-mission').addEventListener('click', () => { edited(mission().starter_code); state.editing = false; renderCode(); });
$('custom-word').addEventListener('input',answerChanged);
$('custom-word-form').addEventListener('submit',event => {event.preventDefault(); const word = $('custom-word').value.trim(); if (word) insert(word); else {$('custom-word').focus();status('Type the word you want to try.');} });
$('hint-button').addEventListener('click', () => { const open = $('hint-content').hidden; $('hint-content').hidden = !open; $('hint-button').setAttribute('aria-expanded',open); });
$('check-code').addEventListener('click',checkCode);
$('next-mission').addEventListener('click', () => { if (!state.result?.passed) return; if (state.completed.size === state.missions.length) finish(); else { const later = state.missions.findIndex((m,index) => index > state.current && !state.completed.has(m.id)); selectMission(later >= 0 ? later : state.missions.findIndex(m => !state.completed.has(m.id))); } });
for (const side of ['a','b']) $('model-' + side).addEventListener('change', () => { requestSuggestions(); });
$('play-again').addEventListener('click',restart); $('review-missions').addEventListener('click', () => { location.hash = 'play'; selectMission(0); });
window.addEventListener('hashchange', () => { if (!state.missions.length) return; if (location.hash === '#play') {if (page !== 'game') selectMission(state.current);} else if (location.hash === '#finish' && state.completed.size === state.missions.length) { if (page !== 'finish') finish(); } else if (page !== 'welcome') {state.request++;state.checkRequest++;state.checking = false;showScreen('welcome');} });
async function init() {
 try {
  const [meta,data] = await Promise.all([api('/meta'),api('/missions')]); state.meta = meta; state.missions = data.missions;
  if (!state.missions.length) throw new Error('No exercises are available yet.');
  for (const [index,side] of ['a','b'].entries()) { for (const id of meta.models) { const option = document.createElement('option'); option.value = id; option.textContent = label(id); $('model-' + side).append(option); } $('model-' + side).value = meta.defaults[index]; }
  load(); updateProgress(); buildAbout(); $('start-game').disabled = false;
  if (location.hash === '#play') selectMission(state.current); else if (location.hash === '#finish' && state.completed.size === state.missions.length) finish();
 } catch(error) { $('start-game').querySelector('span').textContent = 'Exercises unavailable'; $('load-error').hidden = false; $('load-error').textContent = error.message + ' Keep the Python server running and refresh this page.'; }
}
init();
})();

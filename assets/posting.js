/* Posting page (posting.html?id=<posting_id>): one posting with its match score, your
   application, the job description and a check of which skills it asks for that your
   resume does not mention. Your application and resume stay in this browser. */
App.boot('posting', function (root, data) {
  const el = App.el;
  const store = App.store;
  const id = new URLSearchParams(location.search).get('id') || '';
  const row = data.byId[id];
  const saved = store.apps[id];

  if (!row && !saved) {
    root.append(el('header', { class: 'page-head' }, el('h1', { text: 'Not found' })),
      el('p', { class: 'notice' }, 'This posting is not in the history and not in My search. ', el('a', { href: 'browse.html', text: 'Browse open postings' })));
    return;
  }
  // a saved posting can outlive the history row; fall back to the copy in the tracker
  const r = row || { posting_id: id, title: saved.title, employer: saved.employer, location: saved.location, url: saved.url,
    source: saved.source, source_id: saved.source_id, status: 'removed', removed_date: '', first_seen: saved.saved, in_role: false };
  const app = function () { return store.apps[id]; };

  document.title = 'Job Watcher: ' + r.title;
  const statusText = r.status === 'open' ? 'Open · first seen ' + r.first_seen
    : 'Removed from the job board' + (r.removed_date ? ' on ' + r.removed_date : '');
  root.append(el('header', { class: 'page-head posting-head' },
    el('h1', { text: r.title || '(untitled)' }),
    el('p', { class: 'muted', text: [r.employer, r.location, statusText].filter(Boolean).join(' · ') }),
    App.postingTags(r),
    el('div', { class: 'posting-actions' },
      r.url ? el('a', { class: 'btn primary', href: r.url, target: '_blank', rel: 'noopener noreferrer' }, r.status === 'open' ? 'Apply on the employer site' : 'Open the original posting') : null,
      App.saveButton(r, function () { drawApp(); }))));

  // ---- match ----
  const m = Tracker.matchScore(r, store.prefs, data.lastRun);
  root.append(el('section', { class: 'card' }, el('h2', { text: 'How well it matches you' }),
    el('p', null, App.matchBadge(m)),
    el('ul', { class: 'reasons' }, m.reasons.map(function (x) { return el('li', { text: x }); })),
    el('p', { class: 'muted' }, 'The score uses your preferences on ', el('a', { href: 'search.html#preferences', text: 'My search' }), '.')));

  // ---- your application ----
  const appBox = el('section', { class: 'card' });
  root.append(appBox);
  function drawApp() {
    const a = app();
    appBox.replaceChildren(el('h2', { text: 'Your application' }));
    if (!a) {
      const quick = function (stage, label) {
        return el('button', { class: 'btn', type: 'button', onclick: function () {
          Tracker.add(store, r, null, stage); App.saveStore(); location.reload();
        } }, label);
      };
      appBox.append(el('p', { class: 'muted', text: 'Not in My search yet.' }),
        el('div', { class: 'posting-actions' }, quick('saved', 'Save it'), quick('applied', 'I applied today')));
      return;
    }
    appBox.append(el('p', { class: 'muted', text: 'Saved ' + a.saved + '. Changes save as you type, in this browser only.' }),
      App.appEditor(a, function (kind) { if (kind === 'removed') location.reload(); }));
  }
  drawApp();

  // ---- description and the resume check ----
  const descBox = el('section', { class: 'card' }, el('h2', { text: 'Job description and your resume' }), el('p', { class: 'muted', text: 'Loading the description…' }));
  root.append(descBox);

  function resumeEditor(after) {
    const t = el('textarea', { rows: '8', placeholder: 'Paste the text of your resume here (open your resume, select all, copy, paste).' });
    t.value = store.resume || '';
    const b = el('button', { class: 'btn primary', type: 'button', onclick: function () {
      store.resume = t.value.trim(); App.saveStore(); after();
    } }, 'Save resume text');
    return el('div', { class: 'stack' }, t, b, el('p', { class: 'muted', text: 'Saved only in this browser. It is never uploaded.' }));
  }

  function pasteBox(message) {
    const t = el('textarea', { rows: '8', placeholder: 'Paste the job description from the employer site here.' });
    const b = el('button', { class: 'btn primary', type: 'button', onclick: function () {
      const text = t.value.trim();
      if (!text) return;
      const a = app() || Tracker.add(store, r);
      a.description = text;
      App.saveStore();
      drawDesc({ text: text, from: 'pasted' });
    } }, 'Use this description');
    return el('div', { class: 'stack' }, el('p', { text: message }), t, b,
      app() ? null : el('p', { class: 'muted', text: 'Using a description saves this posting to My search, so the text is kept.' }));
  }

  function drawDesc(d) {
    descBox.replaceChildren(el('h2', { text: 'Job description and your resume' }));
    if (!d) {
      descBox.append(pasteBox(r.url ? 'This employer’s job board does not share descriptions, or this one has not been saved yet. Open the posting, copy its description and paste it here.'
        : 'No description saved. Paste one here.'));
      return;
    }
    const resume = store.resume || '';
    if (!resume) {
      descBox.append(el('p', { class: 'notice', text: 'Add your resume text to see which skills this job asks for that your resume does not mention.' }),
        resumeEditor(function () { drawDesc(d); }));
    } else {
      const gap = Tracker.keywordGap(d.text, resume);
      const total = gap.matched.length + gap.missing.length;
      const chip = function (k, cls) { return el('li', { class: 'kw ' + cls, title: 'Mentioned ' + k.count + (k.count === 1 ? ' time' : ' times') + ' in the job' }, k.label + (k.count > 1 ? ' ×' + k.count : '')); };
      descBox.append(
        el('p', { class: 'kw-summary' }, total
          ? el('strong', { text: 'Your resume mentions ' + gap.matched.length + ' of the ' + total + ' skills this job asks for.' })
          : el('strong', { text: 'No skills from the keyword list appear in this description.' })),
        gap.missing.length ? el('div', null, el('h3', { class: 'kw-head', text: 'Missing from your resume (most mentioned first)' }),
          el('ul', { class: 'kws' }, gap.missing.map(function (k) { return chip(k, 'miss'); })),
          el('p', { class: 'muted', text: 'Add the ones you really have, in the words the posting uses. Leave out anything you could not talk about in an interview.' })) : null,
        gap.matched.length ? el('div', null, el('h3', { class: 'kw-head', text: 'Already on your resume' }),
          el('ul', { class: 'kws' }, gap.matched.map(function (k) { return chip(k, 'have'); }))) : null,
        el('details', { class: 'resume-edit' }, el('summary', { text: 'Update resume text' }), resumeEditor(function () { drawDesc(d); })));
    }
    const parts = Tracker.highlight(d.text, resume);
    descBox.append(
      el('h3', { class: 'kw-head', text: 'Full description' }),
      resume ? el('p', { class: 'muted legend-line' }, el('mark', { class: 'have', text: 'on your resume' }), ' ', el('mark', { class: 'miss', text: 'missing from your resume' })) : null,
      el('div', { class: 'desc' }, parts.map(function (p) {
        return p.label ? el('mark', { class: resume ? (p.have ? 'have' : 'miss') : 'plain', title: p.label }, p.text) : p.text;
      })),
      el('p', { class: 'muted' }, d.from === 'pasted' ? 'Description you pasted. ' : 'Saved from the employer’s job board on ' + d.fetched + '. ',
        el('button', { class: 'link-btn', type: 'button', onclick: function () { drawDesc(null); } }, 'Paste a different description')));
  }

  const pasted = app() && app().description;
  fetch('data/details/' + encodeURIComponent(r.source || '') + '.json', { cache: 'no-store' })
    .then(function (res) { return res.ok ? res.json() : null; })
    .catch(function () { return null; })
    .then(function (json) {
      const hit = json && json.postings && json.postings[r.source_id];
      if (pasted) drawDesc({ text: pasted, from: 'pasted' });
      else if (hit && hit.text) drawDesc({ text: hit.text, from: 'board', fetched: hit.fetched });
      else drawDesc(null);
    });
});

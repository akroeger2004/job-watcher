/* Shared by every page: navigation bar, data loading, the tracker store, small helpers,
   install button, service worker registration. Needs assets/calc.js and assets/tracker.js
   loaded first. */
(function () {
  'use strict';

  const PAGES = [
    { href: 'index.html', label: 'Today', key: 'today' },
    { href: 'browse.html', label: 'Browse', key: 'browse' },
    { href: 'search.html', label: 'My search', key: 'search' },
    { href: 'market.html', label: 'Market', key: 'market' }
  ];

  /* el('a', {href: '...'}, 'text', childNode) builds DOM without innerHTML. */
  function el(tag, attrs) {
    const node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      const v = attrs[k];
      if (v === false || v == null) return;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k.slice(0, 2) === 'on') node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : v);
    });
    (function add(list) {
      for (let i = 0; i < list.length; i++) {
        const c = list[i];
        if (c == null || c === false) continue;
        if (Array.isArray(c)) add(c);   // .map() results are passed as one array
        else node.appendChild(typeof c === 'string' || typeof c === 'number' ? document.createTextNode(String(c)) : c);
      }
    })(Array.prototype.slice.call(arguments, 2));
    return node;
  }

  const fmtInt = function (n) { return Number(n).toLocaleString('en-US'); };
  const fmtShortDate = function (s) {
    const p = s.split('-');
    return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
  };
  const fmtPct = function (x) { return (x * 100).toFixed(x > 0 && x < 0.1 ? 1 : 0) + '%'; };

  /* A row of toggle buttons: switcher([{value, label}], current, onChange) */
  function switcher(options, current, onChange, label) {
    const box = el('div', { class: 'seg-switch', role: 'group', 'aria-label': label || 'Choose a view' });
    options.forEach(function (o) {
      const b = el('button', { type: 'button', 'aria-pressed': String(o.value === current) }, o.label);
      b.addEventListener('click', function () {
        box.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', 'false'); });
        b.setAttribute('aria-pressed', 'true');
        onChange(o.value);
      });
      box.appendChild(b);
    });
    return box;
  }

  function renderNav(active) {
    const nav = el('nav', { class: 'nav', 'aria-label': 'Main' },
      el('div', { class: 'nav-inner' },
        el('a', { class: 'brand', href: 'index.html' }, el('span', { class: 'brand-mark', 'aria-hidden': 'true' }), 'Job Watcher',
          el('span', { class: 'brand-sub', text: 'Daily board' })),
        el('ul', { class: 'nav-links' }, PAGES.map(function (p) {
          return el('li', null, el('a', { href: p.href, 'aria-current': p.key === active ? 'page' : false }, p.label));
        })),
        el('button', { class: 'install', id: 'install', type: 'button', hidden: true }, 'Install app')));
    document.body.insertBefore(nav, document.body.firstChild);
  }

  function fetchText(url) {
    return fetch(url, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(url + ' returned ' + r.status);
      return r.text().then(function (text) {
        return { text: text, offline: r.headers.get('X-Served-From') === 'cache' };
      });
    });
  }

  /* Loads both data files. When the network is down the service worker answers from
     its cache and marks the response, so the pages can say they show older data. */
  function loadData() {
    // pay ranges read from job descriptions; optional, so a missing file never blocks a page
    const pay = fetchText('data/details/pay.json').then(function (r) { return JSON.parse(r.text); }, function () { return {}; });
    return Promise.all([fetchText('data/history.csv'), fetchText('data/status.json'), pay]).then(function (r) {
      const rows = Calc.parseHistory(r[0].text);
      rows.forEach(function (row) { row.pay = r[2][row.posting_id] || null; });
      return { rows: rows, status: JSON.parse(r[1].text), offline: r[0].offline || r[1].offline };
    });
  }

  function banner(root, data) {
    if (data.offline) {
      root.prepend(el('p', { class: 'notice', role: 'status' },
        'You are offline. Showing the data from the last run that loaded (' + data.status.run_time + ').'));
    }
  }

  function fail(root, err) {
    root.replaceChildren(el('p', { class: 'notice error', role: 'alert' },
      'Could not load the data files (' + err.message + '). Check your connection and reload.'));
  }

  function boot(active, main) {
    renderNav(active);
    const root = document.getElementById('app');
    loadData().then(function (data) {
      data.byId = {};
      data.rows.forEach(function (r) { data.byId[r.posting_id] = r; });
      data.lastRun = Calc.lastRunDate(data.rows);
      App.store = Tracker.load();
      Tracker.migrateShortlist(App.store, null, data.byId);
      root.replaceChildren(); banner(root, data); main(root, data);
    }, function (err) { fail(root, err); });
  }

  // ---- the tracker: everything here is saved only in this browser ----
  function saveStore() {
    if (!Tracker.save(App.store)) {
      console.warn('Could not save to this browser (storage is blocked or full).');
    }
  }

  function postingHref(id) { return 'posting.html?id=' + encodeURIComponent(id); }

  /* A star that saves a posting to My search. Once you have applied, the star becomes a
     chip showing the stage, linking to the posting page (so a click can never delete an
     application). */
  function saveButton(row, onChange) {
    const box = el('span', { class: 'save-box' });
    function draw() {
      const app = App.store.apps[row.posting_id];
      box.replaceChildren();
      if (app && app.stage !== 'saved') {
        box.append(el('a', { class: 'stage-chip stage-' + app.stage, href: postingHref(row.posting_id), title: 'Open this application' },
          Tracker.STAGE_LABEL[app.stage]));
        return;
      }
      const on = !!app;
      const b = el('button', { class: 'star', type: 'button', 'aria-pressed': String(on),
        'aria-label': (on ? 'Saved, click to unsave: ' : 'Save to My search: ') + (row.title || ''),
        title: on ? 'Saved to My search (click to unsave)' : 'Save to My search' }, on ? '★' : '☆');
      b.addEventListener('click', function () {
        if (App.store.apps[row.posting_id]) Tracker.remove(App.store, row.posting_id);
        else Tracker.add(App.store, row);
        saveStore();
        draw();
        if (onChange) onChange();
      });
      box.append(b);
    }
    draw();
    return box;
  }

  /* Small tags for a posting: Internship, and the pay its description states. */
  function postingTags(row) {
    const tags = [];
    if (Tracker.isInternship(row.title)) tags.push(el('span', { class: 'tag intern', text: 'Internship' }));
    if (row.pay) tags.push(el('span', { class: 'tag pay', title: 'From the job description', text: Tracker.payText(row.pay) }));
    return tags.length ? el('span', { class: 'tags' }, tags) : null;
  }

  function matchBadge(m) {
    const cls = m.score >= 75 ? 'hi' : m.score >= 50 ? 'mid' : 'lo';
    return el('span', { class: 'match ' + cls, title: m.reasons.join(' · ') }, m.score + '% match');
  }

  /* The editable fields of one application. Every change is saved at once.
     onChange(kind) is called after a save; kind is 'removed' when it was deleted. */
  function appEditor(app, onChange) {
    const done = function (kind) { saveStore(); if (onChange) onChange(kind || 'changed'); };
    const field = function (label, input, wide) { return el('label', { class: wide ? 'wide' : null }, label, input); };
    const applied = el('input', { type: 'date', value: app.applied || '' });
    const followUp = el('input', { type: 'date', value: app.followUp || '' });
    const stage = el('select', null, Tracker.STAGES.map(function (s) {
      return el('option', { value: s.key, text: s.label, selected: s.key === app.stage });
    }));
    stage.addEventListener('change', function () {
      Tracker.setStage(App.store, app.id, stage.value);
      applied.value = app.applied || '';
      followUp.value = app.followUp || '';
      done();
    });
    applied.addEventListener('change', function () { app.applied = applied.value; done(); });
    followUp.addEventListener('change', function () { app.followUp = followUp.value; done(); });
    const textInput = function (key, placeholder) {
      const i = el('input', { type: 'text', value: app[key] || '', placeholder: placeholder });
      let t;
      i.addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { app[key] = i.value; done('typing'); }, 300); });
      return i;
    };
    const notes = el('textarea', { rows: '3', placeholder: 'Interview dates, who you talked to, what to prepare...' });
    notes.value = app.notes || '';
    let nt;
    notes.addEventListener('input', function () { clearTimeout(nt); nt = setTimeout(function () { app.notes = notes.value; done('typing'); }, 300); });
    let armed = false;
    const del = el('button', { class: 'link-btn danger', type: 'button' }, 'Remove from My search');
    del.addEventListener('click', function () {
      if (!armed) { armed = true; del.textContent = 'Click again to remove for good'; return; }
      Tracker.remove(App.store, app.id);
      done('removed');
    });
    del.addEventListener('blur', function () { armed = false; del.textContent = 'Remove from My search'; });
    return el('div', { class: 'editor' },
      field('Stage', stage), field('Applied on', applied), field('Follow up on', followUp),
      field('Contact', textInput('contact', 'Recruiter or referral')),
      field('Resume version', textInput('resumeVersion', 'e.g. FP&A v3')),
      field('Notes', notes, true),
      el('div', { class: 'editor-actions' }, del));
  }

  // "Install app" button, shown when the browser offers installation.
  let deferred = null;
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferred = e;
    const b = document.getElementById('install');
    if (b) { b.hidden = false; }
  });
  document.addEventListener('click', function (e) {
    if (e.target && e.target.id === 'install' && deferred) {
      deferred.prompt();
      deferred = null;
      e.target.hidden = true;
    }
  });

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () { navigator.serviceWorker.register('sw.js').catch(function () {}); });
  }

  window.App = { el: el, boot: boot, switcher: switcher, fmtInt: fmtInt, fmtShortDate: fmtShortDate, fmtPct: fmtPct,
    store: null, saveStore: saveStore, saveButton: saveButton, matchBadge: matchBadge, appEditor: appEditor, postingHref: postingHref,
    postingTags: postingTags };
})();

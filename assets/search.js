/* My search: your applications, what to do next, a dashboard of how the search is going,
   and settings (match preferences, resume text, backup). Everything here is saved only in
   this browser: the site and its repository are public, so nothing personal is uploaded. */
App.boot('search', function (root, data) {
  const el = App.el, fmt = App.fmtInt;
  const store = App.store;
  const day = Tracker.today();

  root.append(el('header', { class: 'page-head' }, el('h1', { text: 'My search' }),
    el('p', { class: 'muted', text: 'Your applications, reminders and progress. Everything on this page is saved only in this browser on this device. It is never sent to GitHub or anywhere else, so use Backup at the bottom to keep a copy or move it to your phone.' })));

  const todoBox = el('section', { class: 'card', id: 'todo' });
  const dashBox = el('section', { id: 'dashboard' });
  const appsBox = el('section', { id: 'applications' });
  const settingsBox = el('section', { id: 'preferences' });
  root.append(todoBox, dashBox, appsBox, settingsBox);

  const titleLink = function (a) { return el('a', { href: App.postingHref(a.id), text: a.title || '(untitled)' }); };

  // ---------------------------------------------------------------- to do
  function drawTodo() {
    const items = Tracker.todo(store, day, data.byId);
    todoBox.replaceChildren(el('h2', { text: 'To do (' + items.length + ')' }));
    if (!items.length) {
      todoBox.append(el('p', { class: 'muted', text: 'Nothing due. A reminder appears ' + store.prefs.followUpDays + ' days after you apply with no response, on a follow-up date you set, when a posting you saved is removed, and when a saved posting has waited a week.' }));
      return;
    }
    const dismiss = function (it) {
      it.app.dismissed = it.app.dismissed || {};
      it.app.dismissed[it.kind] = it.due;
    };
    const act = function (label, fn) {
      return el('button', { class: 'btn small', type: 'button', onclick: function () { fn(); App.saveStore(); refresh(); } }, label);
    };
    todoBox.append(el('ul', { class: 'todo' }, items.map(function (it) {
      const a = it.app;
      const actions = [];
      if (it.kind === 'followup') {
        actions.push(act('I followed up', function () {
          a.notes = (a.notes ? a.notes + '\n' : '') + 'Followed up ' + day + '.';
          a.followUp = Tracker.addDays(day, 7);
        }));
        actions.push(act('Dismiss', function () { dismiss(it); }));
      } else if (it.kind === 'stale') {
        actions.push(act('I applied', function () { Tracker.setStage(store, a.id, 'applied', day); }));
        actions.push(act('Remove', function () { Tracker.remove(store, a.id); }));
        actions.push(act('Remind me in a week', function () { a.followUp = Tracker.addDays(day, 7); }));
      } else {
        actions.push(act('Dismiss', function () { dismiss(it); }));
      }
      return el('li', { class: 'todo-' + it.kind },
        el('div', null, titleLink(a), el('span', { class: 'meta', text: (a.employer || '') + ' · ' + Tracker.STAGE_LABEL[a.stage] })),
        el('div', { class: 'todo-why', text: it.text }),
        el('div', { class: 'todo-actions' }, actions));
    })));
  }

  // ------------------------------------------------------------- dashboard
  let flapNo = 0;
  const tile = function (label, text) {
    return el('div', { class: 'tile' }, el('div', { class: 'label', text: label }),
      el('div', { class: 'value' }, el('span', { class: 'sr-only', text: text }),
        el('span', { class: 'flaps', 'aria-hidden': 'true' }, String(text).split('').map(function (ch) {
          return el('span', { class: /[0-9]/.test(ch) ? 'flap' : 'flap sep', style: '--i:' + (flapNo++), text: ch });
        }))));
  };
  function drawDash() {
    const s = Tracker.stats(store, day, 12);
    flapNo = 0;
    const rate = s.responseRate == null ? '-' : Math.round(s.responseRate * 100) + '%';
    dashBox.replaceChildren(
      el('section', { class: 'board-panel', 'aria-label': 'Your search in numbers' },
        el('div', { class: 'board-head' }, el('span', { text: 'Your search' }), el('span', { class: 'when', text: 'As of ' + day })),
        el('div', { class: 'tiles' },
          tile('Saved, not applied', fmt(s.byStage.saved)), tile('Applications', fmt(s.applied)),
          tile('Interviews', fmt(s.interviews)), tile('Offers', fmt(s.offers)), tile('Response rate', rate))));
    const words = s.applied
      ? 'You have applied to ' + fmt(s.applied) + ' posting' + (s.applied === 1 ? '' : 's') + ' and heard back from ' + fmt(s.responded) +
        (s.medianDaysToResponse == null ? '.' : ', typically ' + s.medianDaysToResponse + ' days after applying (median).') +
        ' A response is an interview, an offer or a rejection.'
      : 'Nothing applied yet. Star postings on Today or Browse, then set the stage to Applied here or on the posting page.';
    dashBox.append(el('section', { class: 'market-section' }, el('h2', { text: 'How your search is going' }), el('p', { text: words }),
      el('div', { class: 'charts-2' },
        Charts.columns({ title: 'Applications per week', subtitle: 'Last 12 weeks, by the Monday of the week you applied', days: s.perWeek.days, counts: s.perWeek.counts, color: 'role', unit: 'applications' }),
        Charts.bars({ title: 'From application to offer', subtitle: 'How many reached each step', items: s.funnel, color: 'all', valueHeader: 'Applications',
          tipText: function (it) { return it.name + ': ' + fmt(it.count) + (s.applied ? ' (' + App.fmtPct(it.count / s.applied) + ' of applications)' : ''); } })),
      Charts.bars({ title: 'Response rate by employer', subtitle: 'Share of your applications that got a response', items: s.byEmployer.slice(0, 12).map(function (e) {
        return { name: e.name, count: e.share, applied: e.applied, responded: e.responded };
      }), color: 'role', format: App.fmtPct, valueHeader: 'Response rate', emptyText: 'Appears once you have applied somewhere.',
      tipText: function (it) { return it.name + ': heard back on ' + it.responded + ' of ' + it.applied; } })));
  }

  // ---------------------------------------------------------- applications
  const VIEWS = [
    { value: 'active', label: 'Active', test: function (a) { return Tracker.ACTIVE[a.stage]; } },
    { value: 'saved', label: 'Saved', test: function (a) { return a.stage === 'saved'; } },
    { value: 'applied', label: 'Applied', test: function (a) { return a.stage === 'applied'; } },
    { value: 'interviewing', label: 'Interviewing', test: function (a) { return a.stage === 'interviewing'; } },
    { value: 'offer', label: 'Offer', test: function (a) { return a.stage === 'offer'; } },
    { value: 'closed', label: 'Closed', test: function (a) { return a.stage === 'rejected' || a.stage === 'withdrawn'; } },
    { value: 'all', label: 'All', test: function () { return true; } }
  ];
  let view = 'active';
  const order = {};
  Tracker.STAGES.forEach(function (s, i) { order[s.key] = i; });
  const appsList = el('div', { class: 'apps' });
  function drawApps() {
    const v = VIEWS.filter(function (x) { return x.value === view; })[0];
    const apps = Object.keys(store.apps).map(function (k) { return store.apps[k]; }).filter(v.test)
      .sort(function (a, b) {
        return order[b.stage] - order[a.stage] || ((b.applied || b.saved) < (a.applied || a.saved) ? -1 : 1);
      });
    appsList.replaceChildren();
    if (!apps.length) {
      appsList.append(el('p', { class: 'empty', text: Object.keys(store.apps).length ? 'Nothing in this view.' : 'No saved postings yet. Use the star on Today or Browse.' }));
      return;
    }
    apps.forEach(function (a) {
      const row = data.byId[a.id];
      const chip = el('span', { class: 'stage-chip stage-' + a.stage, text: Tracker.STAGE_LABEL[a.stage] });
      const removed = row && row.status === 'removed' ? el('span', { class: 'gone', text: 'Removed from board ' + row.removed_date }) : null;
      const m = row ? Tracker.matchScore(row, store.prefs, data.lastRun) : null;
      const editor = App.appEditor(a, function (kind) {
        if (kind === 'removed') { refresh(); return; }
        if (kind === 'typing') return;   // keep focus while typing
        chip.className = 'stage-chip stage-' + a.stage;
        chip.textContent = Tracker.STAGE_LABEL[a.stage];
        drawTodo(); drawDash();
      });
      appsList.append(el('article', { class: 'app-card' },
        el('div', { class: 'app-top' }, chip, m ? App.matchBadge(m) : null, row ? App.postingTags(row) : null, removed),
        el('h3', null, titleLink(a)),
        el('p', { class: 'meta', text: [a.employer, a.location, a.applied ? 'applied ' + a.applied : 'saved ' + a.saved].filter(Boolean).join(' · ') }),
        a.url ? el('a', { class: 'small-link', href: a.url, target: '_blank', rel: 'noopener noreferrer', text: 'Employer posting ↗' }) : null,
        el('details', null, el('summary', { text: 'Edit' }), editor)));
    });
  }
  appsBox.append(el('section', { class: 'pin-section' }, el('h2', { text: 'Applications' }),
    el('div', { class: 'scope' }, App.switcher(VIEWS.map(function (x) { return { value: x.value, label: x.label }; }), view,
      function (v) { view = v; drawApps(); }, 'Which applications')),
    appsList));

  // --------------------------------------------------------------- settings
  function drawSettings() {
    const p = store.prefs;
    const status = el('p', { class: 'muted', role: 'status' });
    const saved = function (msg) { App.saveStore(); status.textContent = msg || 'Saved. Match scores on Today and Browse use it next time you open them.'; };
    const check = function (label, on, fn) {
      const i = el('input', { type: 'checkbox', checked: on });
      i.addEventListener('change', function () { fn(i.checked); saved(); });
      return el('label', { class: 'check' }, i, label);
    };
    const region = function (key, label) {
      return check(label, p.regions.indexOf(key) >= 0, function (on) {
        p.regions = p.regions.filter(function (x) { return x !== key; });
        if (on) p.regions.push(key);
      });
    };
    const textPref = function (label, key, hint) {
      const i = el('input', { type: 'text', value: p[key] || '' });
      let t;
      i.addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { p[key] = i.value; saved(); }, 400); });
      return el('label', null, label, i, el('span', { class: 'hint', text: hint }));
    };
    const numPref = function (label, key, min, max, hint) {
      const i = el('input', { type: 'number', min: String(min), max: String(max), value: String(p[key]) });
      i.addEventListener('change', function () {
        const n = Math.max(min, Math.min(max, parseFloat(i.value) || 0));
        p[key] = n; i.value = n; saved();
      });
      return el('label', null, label, i, el('span', { class: 'hint', text: hint }));
    };
    const days = el('input', { type: 'number', min: '3', max: '60', value: String(p.followUpDays) });
    days.addEventListener('change', function () { const n = Math.max(3, Math.min(60, parseInt(days.value, 10) || 10)); p.followUpDays = n; days.value = n; saved(); refresh(); });

    const resume = el('textarea', { rows: '8', placeholder: 'Paste the text of your resume here. It is used to find the skills each posting asks for that your resume does not mention.' });
    resume.value = store.resume || '';
    let rt;
    resume.addEventListener('input', function () { clearTimeout(rt); rt = setTimeout(function () { store.resume = resume.value.trim(); saved('Resume text saved in this browser.'); }, 400); });

    const file = el('input', { type: 'file', accept: 'application/json,.json', class: 'sr-only', id: 'restore-file' });
    file.addEventListener('change', function () {
      const f = file.files && file.files[0];
      if (!f) return;
      f.text().then(function (text) {
        try {
          const n = Tracker.importJSON(store, text);
          App.saveStore();
          status.textContent = 'Restored ' + n + ' application' + (n === 1 ? '' : 's') + ' from the backup.';
          refresh(); drawSettings();
        } catch (e) { status.textContent = 'That file is not a Job Watcher backup.'; }
      });
    });
    const download = el('button', { class: 'btn', type: 'button', onclick: function () {
      const blob = new Blob([Tracker.exportJSON(store)], { type: 'application/json' });
      const a = el('a', { href: URL.createObjectURL(blob), download: 'job-search-backup-' + day + '.json' });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      status.textContent = 'Backup downloaded. Keep it somewhere private: it holds your notes.';
    } }, 'Download backup');
    let armed = false;
    const clear = el('button', { class: 'link-btn danger', type: 'button' }, 'Delete everything on this device');
    clear.addEventListener('click', function () {
      if (!armed) { armed = true; clear.textContent = 'Click again to delete all applications, preferences and resume text'; return; }
      Object.keys(store.apps).forEach(function (k) { delete store.apps[k]; });
      store.resume = ''; store.prefs = Object.assign({}, Tracker.DEFAULT_PREFS);
      App.saveStore(); refresh(); drawSettings();
    });
    clear.addEventListener('blur', function () { armed = false; clear.textContent = 'Delete everything on this device'; });

    settingsBox.replaceChildren(el('section', { class: 'card clipboard' },
      el('h2', { text: 'Preferences' }),
      el('p', { class: 'muted', text: 'These decide the match score: up to 55 points for the title, 30 for the place, 15 for how new the posting is. A senior title loses 30 points. An internship gains 10 when it pays your minimum or more and loses 25 when it pays less.' }),
      el('fieldset', { class: 'checks' }, el('legend', { text: 'Where you want to work' }),
        region('dfw', 'Dallas-Fort Worth'), region('nwa', 'Northwest Arkansas'), region('ar', 'Anywhere in Arkansas'),
        check('Remote', p.remote, function (on) { p.remote = on; }),
        check('Elsewhere in the US (fewer points)', p.anyUS, function (on) { p.anyUS = on; })),
      el('fieldset', { class: 'checks' }, el('legend', { text: 'Internships and pay' }),
        check('Include internships', p.internships, function (on) { p.internships = on; })),
      el('div', { class: 'controls' },
        textPref('Focus terms', 'focus', 'Comma-separated. A title with one of these scores higher.'),
        textPref('Exclude terms', 'exclude', 'Comma-separated. A title with one of these scores 0.'),
        el('label', null, 'Follow up after (days)', days, el('span', { class: 'hint', text: 'Reminder when an application has had no response.' })),
        numPref('Internship pay at least ($/hour)', 'minInternPay', 0, 200, 'Internships paying less lose 25 points; pay not listed loses 5.'),
        numPref('Full-time pay at least ($/year)', 'minSalary', 0, 500000, '0 means no minimum. Only used when the posting lists pay.')),
      el('h2', { text: 'Resume text', style: 'margin-top:22px' }),
      el('p', { class: 'muted', text: 'Used on each posting page to list the skills the job asks for that your resume does not mention.' }),
      resume,
      el('h2', { text: 'Backup', style: 'margin-top:22px' }),
      el('p', { class: 'muted', text: 'Your data lives in this browser only. Clearing browser data deletes it, and other devices do not see it. Download a backup now and then, and restore it on another device.' }),
      el('div', { class: 'posting-actions' }, download, el('label', { class: 'btn', for: 'restore-file' }, 'Restore from backup'), file),
      status,
      el('p', { style: 'margin-top:16px' }, clear)));
  }

  function refresh() { drawTodo(); drawDash(); drawApps(); }
  refresh();
  drawSettings();
});

/* Browse page: open postings with a role switch, filters, title search, sort (best
   match or first seen), apply links, and a star that saves a posting to My search
   (kept in the browser only). */
App.boot('browse', function (root, data) {
  const el = App.el;
  const lastRun = Calc.lastRunDate(data.rows);
  const open = data.rows.filter(function (r) { return r.status === 'open'; });
  const byId = {};
  data.rows.forEach(function (r) { byId[r.posting_id] = r; r.days_open = lastRun ? Calc.diffDays(r.first_seen, lastRun) : 0; });

  // match scores against your preferences on My search
  const prefs = App.store.prefs;
  const score = {};
  data.rows.forEach(function (r) { score[r.posting_id] = Tracker.matchScore(r, prefs, lastRun); });
  const savedIds = function () { return Object.keys(App.store.apps); };

  const state = { role: 'mine', region: 'all', employer: '', location: '', days: '', type: '', q: '', sort: 'match', starred: false, limit: 100 };
  const DAY_BANDS = { '': null, '0-1': [0, 1], '2-7': [2, 7], '8-14': [8, 14], '15-30': [15, 30], '31+': [31, Infinity] };

  function matches(r, ignoreRegion) {
    if (state.role === 'mine' && !r.in_role) return false;
    if (!ignoreRegion && !Calc.inRegion(r.location, state.region)) return false;
    if (state.employer && r.employer !== state.employer) return false;
    if (state.type && (state.type === 'intern') !== Tracker.isInternship(r.title)) return false;
    if (state.location && r.location.toLowerCase().indexOf(state.location.toLowerCase()) < 0) return false;
    const band = DAY_BANDS[state.days];
    if (band && (r.days_open < band[0] || r.days_open > band[1])) return false;
    if (state.q && r.title.toLowerCase().indexOf(state.q.toLowerCase()) < 0) return false;
    return true;
  }

  function visible() {
    let list;
    if (state.starred) {
      // a saved posting missing from the history still shows, from the copy in the tracker
      list = savedIds().map(function (id) {
        const a = App.store.apps[id];
        return byId[id] || { posting_id: id, title: a.title, employer: a.employer, location: a.location, url: a.url,
          status: 'removed', removed_date: '', first_seen: a.saved || '', days_open: 0, in_role: false };
      })
        .filter(function (r) { return !state.q || r.title.toLowerCase().indexOf(state.q.toLowerCase()) >= 0; });
    } else {
      // wrap the call: filter() would otherwise pass the array index as ignoreRegion
      list = open.filter(function (r) { return matches(r, false); });
    }
    const dir = state.sort === 'old' ? 1 : -1;
    const ms = function (r) { return score[r.posting_id] ? score[r.posting_id].score : 0; };
    return list.sort(function (a, b) {
      return (state.sort === 'match' ? ms(b) - ms(a) : 0) ||
        dir * (a.first_seen < b.first_seen ? -1 : a.first_seen > b.first_seen ? 1 : 0) ||
        (a.employer < b.employer ? -1 : a.employer > b.employer ? 1 : 0) || (a.title < b.title ? -1 : a.title > b.title ? 1 : 0) ||
        (a.posting_id < b.posting_id ? -1 : 1);
    });
  }

  // ---- controls ----
  const employers = Array.from(new Set(open.map(function (r) { return r.employer; }))).sort();
  const topPlaces = Calc.topLocations(open, { n: 60, group: true }).map(function (l) { return l.name; });
  const results = el('div', { class: 'pinboard', 'aria-live': 'polite' });
  const count = el('p', { class: 'result-count' });
  const note = el('p', { class: 'muted', style: 'margin:-4px 0 8px;font-size:.875rem' });

  function render() {
    const list = visible();
    const shown = list.slice(0, state.limit);
    count.textContent = state.starred
      ? App.fmtInt(list.length) + ' saved in My search (all filters except search are ignored here)'
      : App.fmtInt(list.length) + ' open posting' + (list.length === 1 ? '' : 's') + (state.role === 'mine' ? ' in your role' : '') + (state.region === 'us' ? ' in the United States' : '');
    // postings whose board gives no usable location are not shown as US; say how many are left out
    const unclear = state.region === 'us' && !state.starred ? open.filter(function (r) { return matches(r, true) && !Calc.isUS(r.location) && Calc.isUnclearLocation(r.location); }).length : 0;
    note.textContent = unclear ? App.fmtInt(unclear) + ' more ' + (unclear === 1 ? 'posting has' : 'postings have') + ' no clear location and ' + (unclear === 1 ? 'is' : 'are') + ' left out. Choose Worldwide to see ' + (unclear === 1 ? 'it' : 'them') + '.' : '';
    results.replaceChildren();
    if (!list.length) {
      results.append(el('p', { class: 'empty', text: state.starred ? 'Star a posting to save it to My search.' : 'No postings match. Try switching to All postings or clearing a filter.' }));
      return;
    }
    shown.forEach(function (r) { results.append(jobRow(r)); });
    if (list.length > shown.length) {
      results.append(el('button', { class: 'link-btn', type: 'button', onclick: function () { state.limit += 100; render(); } },
        'Show 100 more (' + App.fmtInt(list.length - shown.length) + ' left)'));
    }
  }

  function jobRow(r) {
    const star = App.saveButton(r, function () {
      starCount.textContent = savedIds().length;
      if (state.starred) render();
    });
    const m = score[r.posting_id];
    // first-run postings were already open when watching began, so only a minimum is known
    const days = r.status === 'removed' ? 'removed ' + r.removed_date
      : r.first_run ? 'open before tracking began'
      : 'open ' + r.days_open + ' day' + (r.days_open === 1 ? '' : 's');
    return el('div', { class: 'job' },
      el('div', { class: 'title' }, el('a', { href: App.postingHref(r.posting_id), class: 'title-link' }, r.title || '(untitled)'),
        r.in_role ? el('span', { class: 'role-tag', text: 'Your role' }) : null),
      m ? el('div', { class: 'match-row' }, App.matchBadge(m), App.postingTags(r)) : null,
      el('div', { class: 'actions' }, star,
        r.status === 'open' ? el('a', { class: 'apply', href: r.url, target: '_blank', rel: 'noopener noreferrer' }, 'Apply') : el('span', { class: 'muted', text: 'Closed' })),
      el('div', { class: 'meta', text: [r.employer, r.location, 'first seen ' + r.first_seen, days].filter(Boolean).join(' · ') }));
  }

  const changed = function () { state.limit = 100; render(); };
  const select = function (label, options, key) {
    const s = el('select', null, options.map(function (o) { return el('option', { value: o[0], text: o[1] }); }));
    s.addEventListener('change', function () { state[key] = s.value; changed(); });
    return el('label', null, label, s);
  };
  let timer;
  const text = function (label, key, attrs) {
    const i = el('input', Object.assign({ type: 'search', autocomplete: 'off' }, attrs));
    i.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { state[key] = i.value.trim(); changed(); }, 150); });
    return el('label', null, label, i);
  };

  const starCount = el('span', { text: savedIds().length });
  const starBtn = el('button', { class: 'seg-switch', type: 'button', 'aria-pressed': 'false',
    style: 'font:inherit;padding:8px 14px;background:var(--surface);color:var(--ink);cursor:pointer;min-height:40px' }, '\u2605 Saved (', starCount, ')');
  starBtn.addEventListener('click', function () {
    state.starred = !state.starred;
    starBtn.setAttribute('aria-pressed', String(state.starred));
    starBtn.style.background = state.starred ? 'var(--accent)' : 'var(--surface)';
    starBtn.style.color = state.starred ? 'var(--accent-ink)' : 'var(--ink)';
    changed();
  });

  const locList = el('datalist', { id: 'places' }, topPlaces.map(function (p) { return el('option', { value: p }); }));
  root.append(
    el('header', { class: 'page-head' }, el('h1', { text: 'Browse' }),
      el('p', { class: 'muted', text: 'Open postings as of ' + lastRun + '. Your role means entry-level FP&A and wealth management titles. Best match ranks postings by your preferences on My search. Star a posting to save it there.' })),
    el('section', { class: 'card clipboard' },
      el('div', { class: 'chips' },
        App.switcher([{ value: 'mine', label: 'My role' }, { value: 'all', label: 'All postings' }], state.role, function (v) { state.role = v; changed(); }, 'Which postings'),
        App.switcher([{ value: 'all', label: 'Worldwide' }, { value: 'us', label: 'United States' }, { value: 'dfw', label: 'DFW' }, { value: 'nwa', label: 'NW Arkansas' }, { value: 'ar', label: 'All Arkansas' }],
          state.region, function (v) { state.region = v; changed(); }, 'Region'),
        starBtn),
      el('div', { class: 'controls' },
        text('Search titles', 'q', { placeholder: 'e.g. FP&A, wealth, analyst', 'aria-label': 'Search titles' }),
        select('Employer', [['', 'All employers']].concat(employers.map(function (e) { return [e, e]; })), 'employer'),
        el('label', null, 'Location', (function () {
          const i = el('input', { type: 'search', list: 'places', placeholder: 'City or state', autocomplete: 'off' });
          i.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { state.location = i.value.trim(); changed(); }, 150); });
          return i;
        })(), locList),
        select('Type', [['', 'Full-time and internships'], ['full', 'Full-time only'], ['intern', 'Internships only']], 'type'),
        select('Days open', [['', 'Any'], ['0-1', '0 to 1 day'], ['2-7', '2 to 7 days'], ['8-14', '8 to 14 days'], ['15-30', '15 to 30 days'], ['31+', '31 days or more']], 'days'),
        select('Sort', [['match', 'Best match'], ['new', 'Newest first'], ['old', 'Oldest first']], 'sort'))),
    count, note, results);
  render();
});

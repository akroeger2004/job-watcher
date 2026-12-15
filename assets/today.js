/* Today page: last run, source status, the four counts, new and removed postings. */
App.boot('today', function (root, data) {
  const el = App.el;
  const rows = data.rows, status = data.status;
  const runDate = status.run_time.slice(0, 10);
  const newRows = rows.filter(function (r) { return r.first_seen === runDate && !r.first_run; });
  const removedRows = rows.filter(function (r) { return r.removed_date === runDate; });
  const employerOf = {};
  rows.forEach(function (r) { employerOf[r.source] = r.employer; });

  const when = new Date(status.run_time);
  root.append(el('header', { class: 'page-head' },
    el('h1', { text: 'Today' }),
    el('p', { class: 'muted' }, 'Last run ',
      el('strong', { text: when.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) }),
      ' (' + status.run_time.replace('T', ' ').replace('Z', ' UTC') + ')')));

  // things to do from My search (follow-ups due, saved postings that were removed)
  const due = Tracker.todo(App.store, Tracker.today(), data.byId);
  if (due.length) {
    root.append(el('p', { class: 'notice' }, el('strong', { text: due.length + (due.length === 1 ? ' thing' : ' things') + ' to do in your search. ' }),
      due[0].app.title + ' (' + due[0].app.employer + '): ' + due[0].text + '. ', el('a', { href: 'search.html', text: 'Open My search' })));
  }

  // best matches for you: open postings ranked by your preferences on My search
  const best = Tracker.bestMatches(rows, App.store.prefs, data.lastRun, { n: 12, min: 60 });
  root.append(el('section', { class: 'pin-section best' },
    el('h2', { text: 'Best matches for you (' + best.length + ')' }),
    el('p', { class: 'muted', text: 'Open postings ranked by role, level, location and how new they are. Change what counts on My search, under Preferences.' }),
    best.length ? el('ul', { class: 'postings' }, best.map(function (m) {
      const r = m.row;
      return el('li', null,
        el('a', { href: App.postingHref(r.posting_id), text: r.title || '(untitled)' }),
        el('span', { class: 'meta', text: r.employer + (r.location ? ' · ' + r.location : '') + ' · first seen ' + r.first_seen }),
        App.postingTags(r),
        el('span', { class: 'best-foot' }, App.matchBadge(m), App.saveButton(r)));
    })) : el('p', { class: 'notice', text: 'No open posting scores 60 or more right now. Loosen your preferences on My search or check Browse.' })));

  // each count is shown on a split-flap board: one flap per digit (screen readers get the number)
  let flapNo = 0;
  const tile = function (label, value) {
    const text = App.fmtInt(value);
    return el('div', { class: 'tile' }, el('div', { class: 'label', text: label }),
      el('div', { class: 'value' },
        el('span', { class: 'sr-only', text: text }),
        el('span', { class: 'flaps', 'aria-hidden': 'true' }, text.split('').map(function (ch) {
          return el('span', { class: ch === ',' ? 'flap sep' : 'flap', style: '--i:' + (flapNo++), text: ch });
        }))));
  };
  root.append(el('section', { class: 'board-panel', 'aria-label': 'Counts from the latest run' },
    el('div', { class: 'board-head' }, el('span', { text: 'Today’s board' }),
      el('span', { class: 'when', text: 'Run ' + status.run_time.replace('T', ' ').replace(/:\d\dZ$/, ' UTC') })),
    el('div', { class: 'tiles' },
      tile('Days with a successful run', status.days_with_success),
      tile('Open postings', status.open),
      tile('New today', status.new_today),
      tile('Removed today', status.removed_today))));

  if (status.days_with_success === 1) {
    root.append(el('p', { class: 'notice' },
      'This is the first run. Postings already open when watching began are the baseline, so nothing counts as new or removed until tomorrow.'));
  }

  // source status: failed sources first so a problem is the first thing you see
  const sources = status.sources.slice().sort(function (a, b) {
    return (a.ok - b.ok) || (a.name < b.name ? -1 : 1);
  });
  const failed = sources.filter(function (s) { return !s.ok; }).length;
  root.append(el('section', { class: 'card board' },
    el('h2', { text: 'Sources' }),
    el('p', { class: 'muted', text: failed ? failed + ' of ' + sources.length + ' sources failed in the latest run. Their postings are left unchanged for today.'
      : 'All ' + sources.length + ' sources answered in the latest run.' }),
    el('div', { style: 'overflow-x:auto' }, el('table', null,
      el('thead', null, el('tr', null, el('th', { scope: 'col', text: 'Employer' }), el('th', { scope: 'col', text: 'Source' }),
        el('th', { scope: 'col', text: 'Status' }), el('th', { scope: 'col', class: 'num', text: 'Postings' }))),
      el('tbody', null, sources.map(function (s) {
        return el('tr', null,
          el('td', { text: employerOf[s.name] || s.name }),
          el('td', { class: 'muted', text: s.name }),
          el('td', null, el('span', { class: 'badge ' + (s.ok ? 'ok' : 'fail') }, s.ok ? '✓ Working' : '✕ Failed')),
          el('td', { class: 'num', text: s.ok ? App.fmtInt(s.count) : '-' }));
      }))))));

  function postingList(list) {
    const sorted = list.slice().sort(function (a, b) {
      return (b.in_role - a.in_role) || (a.employer < b.employer ? -1 : a.employer > b.employer ? 1 : 0) || (a.title < b.title ? -1 : 1);
    });
    const item = function (r) {
      return el('li', null,
        el('a', { href: r.url, target: '_blank', rel: 'noopener noreferrer', text: r.title || '(untitled)' }),
        r.in_role ? el('span', { class: 'role-tag', text: 'Your role' }) : null,
        el('span', { class: 'meta', text: r.employer + (r.location ? ' · ' + r.location : '') }));
    };
    const shown = sorted.slice(0, 40), rest = sorted.slice(40);
    const box = el('div', null, el('ul', { class: 'postings' }, shown.map(item)));
    if (rest.length) {
      box.append(el('details', null, el('summary', { text: 'Show the other ' + App.fmtInt(rest.length) }),
        el('ul', { class: 'postings' }, rest.map(item))));
    }
    return box;
  }

  // the lists show every new and removed posting by default, matching the counts above;
  // the switch narrows them to postings located in the United States
  let where = 'all';
  const lists = el('div');
  const section = function (title, all, none, kind) {
    const list = all.filter(function (r) { return Calc.inRegion(r.location, where); });
    const heading = title + ' (' + App.fmtInt(list.length) + (where === 'us' ? ' in the US of ' + App.fmtInt(all.length) : '') + ')';
    return el('section', { class: 'pin-section ' + kind }, el('h2', { text: heading }),
      list.length ? postingList(list) : el('p', { class: 'notice', text: none }));
  };
  const drawLists = function () {
    lists.replaceChildren(section('New postings', newRows, 'No postings first seen in the latest run.', 'new'),
      section('Removed postings', removedRows, 'No postings removed in the latest run.', 'removed'));
  };
  root.append(el('div', { class: 'scope' }, App.switcher([{ value: 'all', label: 'Worldwide' }, { value: 'us', label: 'United States' }], where, function (v) { where = v; drawLists(); }, 'Where the postings are')), lists);
  drawLists();
});

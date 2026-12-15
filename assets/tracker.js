/* My search: the application tracker, match scores, the resume keyword check and the
   dashboard numbers. Everything you enter is stored only in this browser (localStorage)
   and never sent anywhere: the site and its repository are public.
   No DOM access here, so the same file runs under Node (tests/test_tracker_js.py). */
(function (root) {
  'use strict';
  const Calc = root.Calc || (typeof require !== 'undefined' ? require('./calc.js') : null);

  const KEY = 'jobwatcher.tracker';
  const OLD_SHORTLIST = 'jobwatcher.shortlist';

  const STAGES = [
    { key: 'saved', label: 'Saved' },
    { key: 'applied', label: 'Applied' },
    { key: 'interviewing', label: 'Interviewing' },
    { key: 'offer', label: 'Offer' },
    { key: 'rejected', label: 'Rejected' },
    { key: 'withdrawn', label: 'Withdrawn' }
  ];
  const STAGE_LABEL = {};
  STAGES.forEach(function (s) { STAGE_LABEL[s.key] = s.label; });
  const ACTIVE = { saved: true, applied: true, interviewing: true, offer: true };
  const RESPONDED = { interviewing: true, offer: true, rejected: true };

  const DEFAULT_PREFS = {
    regions: ['dfw', 'nwa'],      // preferred metro areas (Calc.REGIONS keys)
    anyUS: true,                  // other US places still score some points
    remote: true,                 // remote postings score well
    focus: 'fp&a, financial planning, financial analyst, wealth',
    exclude: '',
    followUpDays: 10,             // remind to follow up this many days after applying
    internships: true,            // include internships in matches
    minInternPay: 25,             // $ per hour an internship should pay
    minSalary: 0                  // $ per year a full-time job should pay (0 = no minimum)
  };

  // ------------------------------------------------------------ internships and pay
  // the same test as jobwatcher/role.py is_internship
  const INTERN = /\bintern\b|\binterns\b|\binternship|\bsummer analyst\b|\bco-?op\b/i;
  function isInternship(title) { return INTERN.test(title || ''); }

  /* pay: {min, max, unit: 'hour'|'year'} from data/details/pay.json, read from the description */
  function payHourly(pay) {
    if (!pay) return null;
    const mid = (pay.min + pay.max) / 2;
    return pay.unit === 'hour' ? mid : mid / 2080;
  }
  function payYearly(pay) {
    if (!pay) return null;
    const mid = (pay.min + pay.max) / 2;
    return pay.unit === 'year' ? mid : mid * 2080;
  }
  function payText(pay) {
    if (!pay) return '';
    const money = function (v) {
      if (pay.unit === 'hour') return '$' + (Math.round(v * 100) / 100).toFixed(v % 1 ? 2 : 0);
      return '$' + Math.round(v / 1000) + 'k';
    };
    const range = pay.min === pay.max ? money(pay.min) : money(pay.min) + '\u2013' + money(pay.max);
    return range + (pay.unit === 'hour' ? '/hr' : '/yr');
  }

  // ------------------------------------------------------------------ dates (local)
  function today() {
    const d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }
  function dayNum(s) { const p = s.split('-'); return Date.UTC(+p[0], +p[1] - 1, +p[2]) / 864e5; }
  function addDays(s, n) { return new Date((dayNum(s) + n) * 864e5).toISOString().slice(0, 10); }
  function diffDays(a, b) { return dayNum(b) - dayNum(a); }
  function weekStart(s) {   // Monday of that week
    const dow = (new Date(dayNum(s) * 864e5).getUTCDay() + 6) % 7;
    return addDays(s, -dow);
  }

  // ------------------------------------------------------------------- the store
  function newStore() { return { version: 1, apps: {}, prefs: Object.assign({}, DEFAULT_PREFS), resume: '' }; }

  function normalize(obj) {
    const s = newStore();
    if (!obj || typeof obj !== 'object') return s;
    s.apps = obj.apps && typeof obj.apps === 'object' ? obj.apps : {};
    s.prefs = Object.assign({}, DEFAULT_PREFS, obj.prefs || {});
    s.resume = typeof obj.resume === 'string' ? obj.resume : '';
    Object.keys(s.apps).forEach(function (id) {
      const a = s.apps[id];
      a.id = id;
      if (!STAGE_LABEL[a.stage]) a.stage = 'saved';
      if (!Array.isArray(a.history)) a.history = [];
    });
    return s;
  }

  function storageOrNull() {
    try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch (e) { return null; }
  }

  function load(storage) {
    storage = storage || storageOrNull();
    if (!storage) return newStore();
    try { return normalize(JSON.parse(storage.getItem(KEY) || 'null')); } catch (e) { return newStore(); }
  }

  function save(store, storage) {
    storage = storage || storageOrNull();
    if (!storage) return false;
    try { storage.setItem(KEY, JSON.stringify(store)); return true; } catch (e) { return false; }
  }

  /* Facts about a posting copied into the tracker, so an application still shows its
     title and employer after the posting leaves the job board. */
  function snapshot(row) {
    return { title: row.title || '', employer: row.employer || '', location: row.location || '',
      url: row.url || '', source: row.source || '', source_id: row.source_id || '' };
  }

  function add(store, row, day, stage) {
    day = day || today();
    const id = row.posting_id;
    if (store.apps[id]) return store.apps[id];
    const app = Object.assign({ id: id, stage: 'saved', saved: day, applied: '', followUp: '', contact: '',
      resumeVersion: '', notes: '', description: '', history: [{ stage: 'saved', date: day }] }, snapshot(row));
    store.apps[id] = app;
    if (stage && stage !== 'saved') setStage(store, id, stage, day);
    return app;
  }

  function remove(store, id) { delete store.apps[id]; }

  function setStage(store, id, stage, day) {
    const app = store.apps[id];
    if (!app || !STAGE_LABEL[stage] || app.stage === stage) return app;
    day = day || today();
    app.stage = stage;
    app.history.push({ stage: stage, date: day });
    // any stage past Saved means you applied; keep the first date you gave
    if (stage !== 'saved' && stage !== 'withdrawn' && !app.applied) app.applied = day;
    if (stage === 'applied') app.followUp = '';
    return app;
  }

  /* The old Browse page kept a starred shortlist (a list of ids). Bring the stars in as
     Saved applications, once. */
  function migrateShortlist(store, storage, rowsById, day) {
    storage = storage || storageOrNull();
    if (!storage) return 0;
    let ids = [];
    try { ids = JSON.parse(storage.getItem(OLD_SHORTLIST) || '[]'); } catch (e) { return 0; }
    if (!Array.isArray(ids) || !ids.length) return 0;
    let n = 0;
    ids.forEach(function (id) {
      if (store.apps[id]) return;
      const row = rowsById[id] || { posting_id: id, title: id };
      add(store, row, day);
      n++;
    });
    save(store, storage);
    try { storage.removeItem(OLD_SHORTLIST); } catch (e) { /* ignore */ }
    return n;
  }

  function exportJSON(store) {
    return JSON.stringify({ app: 'Job Watcher', exported: new Date().toISOString(), data: store }, null, 1);
  }

  /* Merge a backup into the store: applications in the backup replace ones with the
     same id; preferences and resume come from the backup when it has them. */
  function importJSON(store, text) {
    const parsed = JSON.parse(text);
    const incoming = normalize(parsed && parsed.data ? parsed.data : parsed);
    let n = 0;
    Object.keys(incoming.apps).forEach(function (id) { store.apps[id] = incoming.apps[id]; n++; });
    if (parsed && (parsed.data || parsed).prefs) store.prefs = incoming.prefs;
    if (incoming.resume) store.resume = incoming.resume;
    return n;
  }

  // -------------------------------------------------------------- match scoring
  function terms(list) {
    return String(list || '').split(',').map(function (t) { return t.trim().toLowerCase(); }).filter(Boolean);
  }
  const SENIOR = /\b(senior|sr|principal|director|vp|svp|avp|vice president|manager|head|lead|chief|managing)\b/i;
  const JUNIOR = /\b(analyst|associate|entry[- ]level|graduate|program|rotational|trainee|junior|early career)\b/i;
  const FINANCE = /\b(finance|financial|investment|wealth|treasury|accounting|fp&a|portfolio|banking|credit)\b/i;

  /* How well a posting fits you, 0 to 100, with the reasons.
       title (45): your-role title 45, else a focus term 25, else a finance word 10
       focus (10): a your-role title that also names one of your focus terms
       level: an entry-level signal +10 (when not already a your-role title); senior -30
       place (30): a preferred metro 30, remote 20, elsewhere in the US 12, unclear 5
       pay: an internship paying at least prefs.minInternPay +10, less -25, not listed -5;
            a full-time job listing pay under prefs.minSalary -20
       fresh (15): first seen in the last 3 days 15, 7 days 10, 14 days 5
     An exclude term in the title makes the score 0, and so does an internship when
     prefs.internships is off. */
  function matchScore(row, prefs, lastRun) {
    prefs = prefs || DEFAULT_PREFS;
    const title = (row.title || '').toLowerCase();
    const reasons = [];
    const excluded = terms(prefs.exclude).filter(function (t) { return title.indexOf(t) >= 0; });
    if (excluded.length) return { score: 0, reasons: ['Title has "' + excluded[0] + '", which you exclude'] };

    let score = 0;
    const focus = terms(prefs.focus).filter(function (t) { return title.indexOf(t) >= 0; });
    if (row.in_role) {
      score += 45; reasons.push('Entry-level FP&A or wealth title');
      if (focus.length) { score += 10; reasons.push('Mentions ' + focus[0]); }
    } else if (focus.length) {
      score += 25; reasons.push('Mentions ' + focus[0]);
    } else if (FINANCE.test(title)) {
      score += 10; reasons.push('Finance title');
    }
    if (SENIOR.test(title)) { score -= 30; reasons.push('Senior title'); }
    else if (!row.in_role && JUNIOR.test(title)) { score += 10; reasons.push('Entry-level signal'); }

    const loc = row.location || '';
    const regions = prefs.regions || [];
    const region = regions.filter(function (k) { return Calc.REGIONS[k] && Calc.REGIONS[k].test(loc); })[0];
    if (region) { score += 30; reasons.push(region === 'dfw' ? 'In Dallas-Fort Worth' : region === 'nwa' ? 'In Northwest Arkansas' : 'In Arkansas'); }
    else if (prefs.remote && /\bremote\b/i.test(loc + ' ' + title)) { score += 20; reasons.push('Remote'); }
    else if (prefs.anyUS && Calc.isUS(loc)) { score += 12; reasons.push('In the US'); }
    else if (Calc.isUnclearLocation(loc)) { score += 5; reasons.push('Location not given'); }
    else reasons.push('Outside your areas');

    // internships count only when they pay what you ask; full-time pay is checked when known
    if (isInternship(row.title)) {
      if (prefs.internships === false) return { score: 0, reasons: ['Internship (you hide internships)'] };
      reasons.push('Internship');
      const hr = payHourly(row.pay), floor = Number(prefs.minInternPay) || 0;
      if (hr == null) { score -= 5; reasons.push('Pay not listed'); }
      else if (hr >= floor) { score += 10; reasons.push('Pays ' + payText(row.pay) + (floor ? ', above your $' + floor + '/hr' : '')); }
      else { score -= 25; reasons.push('Pays ' + payText(row.pay) + ', under your $' + floor + '/hr'); }
    } else if (row.pay) {
      const yr = payYearly(row.pay), floor = Number(prefs.minSalary) || 0;
      if (floor && yr < floor) { score -= 20; reasons.push('Pays ' + payText(row.pay) + ', under your $' + Math.round(floor / 1000) + 'k'); }
      else reasons.push('Pays ' + payText(row.pay));
    }

    if (row.status === 'open' && lastRun && row.first_seen && !row.first_run) {
      const age = diffDays(row.first_seen, lastRun);
      if (age <= 2) { score += 15; reasons.push('New in the last 3 days'); }
      else if (age <= 7) { score += 10; reasons.push('New this week'); }
      else if (age <= 14) { score += 5; reasons.push('New in the last 2 weeks'); }
    }
    return { score: Math.max(0, Math.min(100, score)), reasons: reasons };
  }

  /* Open postings ranked by match score (ties: newest first). */
  function bestMatches(rows, prefs, lastRun, opts) {
    opts = opts || {};
    const min = opts.min == null ? 60 : opts.min;
    return rows.filter(function (r) { return r.status === 'open'; })
      .map(function (r) { const m = matchScore(r, prefs, lastRun); return { row: r, score: m.score, reasons: m.reasons }; })
      .filter(function (m) { return m.score >= min; })
      .sort(function (a, b) {
        return b.score - a.score || (a.row.first_seen < b.row.first_seen ? 1 : a.row.first_seen > b.row.first_seen ? -1 : 0) ||
          (a.row.posting_id < b.row.posting_id ? -1 : 1);
      })
      .slice(0, opts.n || 12);
  }

  // ------------------------------------------------------ resume keyword check
  /* Skills and qualifications that entry-level finance postings ask for. Each has a
     label and a pattern; a pattern counts in the job description and in your resume. */
  const K = function (label, pattern) { return { label: label, re: new RegExp(pattern, 'i') }; };
  const KEYWORDS = [
    K('Excel', '\\b(ms |microsoft )?excel\\b'), K('VBA', '\\bvba\\b|\\bmacros?\\b'), K('PowerPoint', '\\bpower ?point\\b'),
    K('Python', '\\bpython\\b'), K('SQL', '\\bsql\\b'), K('Power BI', '\\bpower ?bi\\b'), K('Tableau', '\\btableau\\b'),
    K('Alteryx', '\\balteryx\\b'), K('Salesforce', '\\bsalesforce\\b'), K('CRM', '\\bcrm\\b'),
    K('Bloomberg', '\\bbloomberg\\b'), K('FactSet', '\\bfactset\\b'), K('Capital IQ', '\\bcapital ?iq\\b|\\bcapiq\\b'),
    K('SAP', '\\bsap\\b'), K('Oracle', '\\boracle\\b'), K('Hyperion / Essbase', '\\bhyperion\\b|\\bessbase\\b'),
    K('Anaplan', '\\banaplan\\b'), K('Adaptive Planning', '\\badaptive (insights|planning)\\b'),
    K('Financial modeling', '\\bfinancial model(l)?(ing|s)?\\b|\\bmodel(l)?ing\\b'),
    K('Forecasting', '\\bforecast(s|ing|ed)?\\b'), K('Budgeting', '\\bbudget(s|ing|ed)?\\b'),
    K('Variance analysis', '\\bvariance(s| analysis)?\\b'), K('FP&A', '\\bfp\\s*&\\s*a\\b|financial planning (&|and) analysis'),
    K('DCF / valuation', '\\bdcf\\b|discounted cash flow|\\bvaluations?\\b'),
    K('Three-statement model', '\\bthree[- ]statement\\b|\\b3[- ]statement\\b|\\b3sm\\b'),
    K('Scenario / sensitivity analysis', '\\b(scenario|sensitivity) analys[ie]s\\b'),
    K('KPIs', '\\bkpis?\\b|key performance indicators?'), K('P&L', '\\bp\\s*&\\s*l\\b|profit and loss'),
    K('Financial statements', '\\bfinancial statements?\\b|\\bbalance sheets?\\b|\\bincome statements?\\b'),
    K('Financial reporting', '\\bfinancial reporting\\b|\\bmanagement reporting\\b'),
    K('Accounting / GAAP', '\\baccounting\\b|\\bgaap\\b'), K('Reconciliations', '\\breconcil(e|es|ed|ing|iation|iations)\\b'),
    K('Month-end close', '\\b(month|quarter)[- ]end\\b|\\bclose process\\b'), K('Cash flow', '\\bcash flows?\\b'),
    K('Capital budgeting', '\\bcapital (budgeting|allocation|planning)\\b'), K('Treasury', '\\btreasury\\b'),
    K('Ad hoc analysis', '\\bad[- ]hoc\\b'), K('Dashboards', '\\bdashboards?\\b'),
    K('Data analysis', '\\bdata analy(sis|tics|ze|zing)\\b|\\banalyz(e|ing) data\\b'),
    K('Data visualization', '\\bdata visuali[sz]ation\\b|\\bvisuali[sz](e|ing|ation)\\b'),
    K('Automation', '\\bautomat(e|ed|ing|ion)\\b'), K('M&A', '\\bm\\s*&\\s*a\\b|mergers? (and|&) acquisitions?'),
    K('Due diligence', '\\bdue diligence\\b'), K('Credit analysis', '\\bcredit (analysis|risk|underwriting)\\b'),
    K('Underwriting', '\\bunderwrit(e|ing|er)\\b'), K('Risk management', '\\brisk management\\b|\\bmanag(e|ing) risk\\b'),
    K('Portfolio management', '\\bportfolio (management|analysis|construction)\\b'), K('Asset allocation', '\\basset allocation\\b'),
    K('Investment research', '\\b(investment|equity|market) research\\b'), K('Wealth management', '\\bwealth management\\b'),
    K('Financial planning', '\\bfinancial planning\\b'), K('Client service', '\\bclient (service|relationships?|experience)\\b|\\bcustomer service\\b'),
    K('Series 7', '\\bseries ?7\\b'), K('Series 63 / 65 / 66', '\\bseries ?6[356]\\b'), K('SIE', '\\bsie\\b'),
    K('CFA', '\\bcfa\\b'), K('CFP', '\\bcfp\\b'), K('CPA', '\\bcpa\\b'),
    K('Communication', '\\bcommunicat(e|ion|ions|ing)\\b'), K('Presentations', '\\bpresentations?\\b|\\bpresenting\\b'),
    K('Teamwork', '\\bteam player\\b|\\bcollaborat(e|ive|ion|ing)\\b|\\bteamwork\\b'),
    K('Attention to detail', '\\b(attention to detail|detail[- ]oriented)\\b'), K('Problem solving', '\\bproblem[- ]solv(ing|er)\\b'),
    K('Stakeholders', '\\bstakeholders?\\b|\\bbusiness partners?\\b'), K('Time management', '\\btime management\\b|\\bprioritiz(e|ing|ation)\\b|\\bmultiple deadlines\\b'),
    K('Leadership', '\\bleadership\\b')
  ];

  function countIn(text, re) {
    const g = new RegExp(re.source, 'gi');
    const m = String(text || '').match(g);
    return m ? m.length : 0;
  }

  /* Which keywords the job description uses, split into those your resume has and those
     it is missing. Each list is ordered by how often the job mentions the term. */
  function keywordGap(description, resume) {
    const matched = [], missing = [];
    KEYWORDS.forEach(function (k) {
      const n = countIn(description, k.re);
      if (!n) return;
      (countIn(resume, k.re) ? matched : missing).push({ label: k.label, count: n });
    });
    const byCount = function (a, b) { return b.count - a.count || (a.label < b.label ? -1 : 1); };
    matched.sort(byCount); missing.sort(byCount);
    const total = matched.length + missing.length;
    return { matched: matched, missing: missing, share: total ? matched.length / total : null };
  }

  /* Split a description into plain and keyword pieces for highlighting:
     [{text}, {text, label, have: true|false}, ...] */
  const ALL = new RegExp(KEYWORDS.map(function (k) { return '(?:' + k.re.source + ')'; }).join('|'), 'gi');
  function highlight(description, resume) {
    const text = String(description || '');
    const parts = [];
    let last = 0, m;
    ALL.lastIndex = 0;
    while ((m = ALL.exec(text)) !== null) {
      if (!m[0]) { ALL.lastIndex++; continue; }
      const k = KEYWORDS.filter(function (x) { return x.re.test(m[0]); })[0];
      if (m.index > last) parts.push({ text: text.slice(last, m.index) });
      parts.push({ text: m[0], label: k ? k.label : m[0], have: k ? countIn(resume, k.re) > 0 : false });
      last = m.index + m[0].length;
    }
    if (last < text.length) parts.push({ text: text.slice(last) });
    return parts;
  }

  // ------------------------------------------------------------ dashboard numbers
  function list(store) { return Object.keys(store.apps).map(function (id) { return store.apps[id]; }); }
  function everReached(app, stage) {
    return app.stage === stage || app.history.some(function (h) { return h.stage === stage; });
  }
  function firstResponse(app) {
    const h = app.history.filter(function (x) { return RESPONDED[x.stage]; }).map(function (x) { return x.date; }).sort();
    return h[0] || '';
  }

  /* Counts, response rate, days to a response, applications per week (last `weeks`
     weeks, Monday starts) and response rate by employer.
     A response is an interview, an offer or a rejection. */
  function stats(store, day, weeks) {
    day = day || today();
    weeks = weeks || 12;
    const apps = list(store);
    const byStage = {};
    STAGES.forEach(function (s) { byStage[s.key] = 0; });
    apps.forEach(function (a) { byStage[a.stage]++; });
    const applied = apps.filter(function (a) { return a.applied; });
    const responded = applied.filter(function (a) { return firstResponse(a); });
    const interviews = applied.filter(function (a) { return everReached(a, 'interviewing') || everReached(a, 'offer'); });
    const offers = applied.filter(function (a) { return everReached(a, 'offer'); });
    const waits = responded.map(function (a) { return Math.max(0, diffDays(a.applied, firstResponse(a))); });

    const start = addDays(weekStart(day), -7 * (weeks - 1));
    const weekDays = [], weekCounts = [];
    for (let w = 0; w < weeks; w++) { weekDays.push(addDays(start, 7 * w)); weekCounts.push(0); }
    applied.forEach(function (a) {
      const i = diffDays(start, weekStart(a.applied)) / 7;
      if (i >= 0 && i < weeks) weekCounts[i]++;
    });

    const emp = new Map();
    applied.forEach(function (a) {
      const e = emp.get(a.employer) || { name: a.employer || '(unknown)', applied: 0, responded: 0 };
      e.applied++;
      if (firstResponse(a)) e.responded++;
      emp.set(a.employer, e);
    });
    const byEmployer = Array.from(emp.values()).map(function (e) { e.share = e.responded / e.applied; return e; })
      .sort(function (a, b) { return b.applied - a.applied || b.share - a.share || (a.name < b.name ? -1 : 1); });

    return {
      total: apps.length, byStage: byStage,
      applied: applied.length, responded: responded.length, interviews: interviews.length, offers: offers.length,
      responseRate: applied.length ? responded.length / applied.length : null,
      interviewRate: applied.length ? interviews.length / applied.length : null,
      medianDaysToResponse: Calc.median(waits),
      perWeek: { days: weekDays, counts: weekCounts },
      funnel: [
        { name: 'Applied', count: applied.length },
        { name: 'Heard back', count: responded.length },
        { name: 'Interviewed', count: interviews.length },
        { name: 'Offer', count: offers.length }
      ],
      byEmployer: byEmployer
    };
  }

  /* Things to do today, most urgent first:
       a follow-up date you set has come,
       no response N days (prefs.followUpDays) after applying,
       a posting you saved or applied to was removed from the job board,
       a posting saved a week ago that you have not applied to yet. */
  function todo(store, day, rowsById) {
    day = day || today();
    rowsById = rowsById || {};
    const n = store.prefs.followUpDays || DEFAULT_PREFS.followUpDays;
    const out = [];
    list(store).forEach(function (a) {
      if (!ACTIVE[a.stage]) return;
      const row = rowsById[a.id];
      // a reminder you dismissed stays hidden until its due date changes
      const push = function (item) {
        if (!(a.dismissed && a.dismissed[item.kind] === item.due)) out.push(item);
      };
      if (a.followUp && a.followUp <= day) {
        push({ app: a, kind: 'followup', rank: 0, due: a.followUp, text: 'Follow-up date ' + (a.followUp === day ? 'is today' : 'was ' + a.followUp) });
      } else if (a.stage === 'applied' && a.applied && !a.followUp && diffDays(a.applied, day) >= n) {
        push({ app: a, kind: 'followup', rank: 1, due: addDays(a.applied, n), text: 'No response ' + diffDays(a.applied, day) + ' days after applying: follow up' });
      }
      if (row && row.status === 'removed' && (a.stage === 'saved' || a.stage === 'applied')) {
        push({ app: a, kind: 'removed', rank: 2, due: row.removed_date,
          text: a.stage === 'saved' ? 'Removed from the job board on ' + row.removed_date + ' before you applied'
            : 'Removed from the job board on ' + row.removed_date + ': it may be filled' });
      }
      if (a.stage === 'saved' && (!row || row.status === 'open') && a.saved && diffDays(a.saved, day) >= 7 && !a.followUp) {
        push({ app: a, kind: 'stale', rank: 3, due: addDays(a.saved, 7), text: 'Saved ' + diffDays(a.saved, day) + ' days ago: apply or remove it' });
      }
    });
    return out.sort(function (x, y) { return x.rank - y.rank || (x.due < y.due ? -1 : x.due > y.due ? 1 : 0); });
  }

  const api = {
    KEY: KEY, STAGES: STAGES, STAGE_LABEL: STAGE_LABEL, ACTIVE: ACTIVE, DEFAULT_PREFS: DEFAULT_PREFS, KEYWORDS: KEYWORDS,
    today: today, addDays: addDays, diffDays: diffDays, weekStart: weekStart,
    newStore: newStore, normalize: normalize, load: load, save: save, add: add, remove: remove, setStage: setStage,
    snapshot: snapshot, migrateShortlist: migrateShortlist, exportJSON: exportJSON, importJSON: importJSON,
    matchScore: matchScore, bestMatches: bestMatches, keywordGap: keywordGap, highlight: highlight,
    isInternship: isInternship, payText: payText, payHourly: payHourly, payYearly: payYearly,
    stats: stats, todo: todo
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Tracker = api;
})(typeof self !== 'undefined' ? self : this);

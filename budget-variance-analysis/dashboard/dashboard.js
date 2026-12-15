// Budget vs. actual dashboard. Everything on the page is calculated here from data.js,
// with the same rules as the Excel workbook and the Power BI measures.
(function () {
  var D = window.BVA;
  if (!D) return;
  // Column positions in each data row
  var YEAR = 0, MONTH = 1, CC = 2, CAT = 3, BUDGET = 4, ACTUAL = 5, FORECAST = 6;
  var $ = function (id) { return document.getElementById(id); };
  var tip = $('tip');
  var usd0 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });

  // ---- formatting ----
  function usd(v) { return Math.round(v) < 0 ? '(' + usd0.format(Math.round(-v)) + ')' : usd0.format(Math.abs(Math.round(v))); }
  function pct(v) { return v === null ? 'n/a' : v < -0.00005 ? '(' + (-v * 100).toFixed(1) + '%)' : (Math.abs(v) * 100).toFixed(1) + '%'; }
  function short(v) { if (Math.abs(v) < 500) return '$0'; return (v < 0 ? '−' : '') + '$' + (Math.abs(v) >= 999500 ? (Math.abs(v) / 1e6).toFixed(1) + 'M' : Math.round(Math.abs(v) / 1000) + 'K'); }
  function tone(v) { return v > 0.5 ? 'over' : v < -0.5 ? 'under' : ''; }

  // ---- the rules ----
  function isClosed(y, m) { return y < D.asOf[0] || (y === D.asOf[0] && m <= D.asOf[1]); }
  function variancePct(t) { return t.budget === 0 ? (t.actual === 0 ? 0 : null) : (t.actual - t.budget) / t.budget; }
  function status(t) {
    var v = t.actual - t.budget;
    if (Math.abs(v) < D.minDollars) return 'On track';
    if (t.budget === 0) return 'Over: no budget';
    if (Math.abs(v / t.budget) < D.minPct) return 'On track';
    return v > 0 ? 'Over' : 'Under';
  }
  // Adds up rows. `budget` counts closed months only; `full` counts them all.
  function total(rows) {
    var t = { budget: 0, actual: 0, full: 0, forecast: 0 };
    rows.forEach(function (r) {
      t.full += r[BUDGET];
      if (isClosed(r[YEAR], r[MONTH])) { t.budget += r[BUDGET]; t.actual += r[ACTUAL] || 0; } else { t.forecast += r[FORECAST] || 0; }
    });
    t.variance = t.actual - t.budget;
    t.outlook = t.actual + t.forecast;
    return t;
  }

  // ---- filters ----
  var F = { year: $('f-year'), quarter: $('f-quarter'), month: $('f-month'), dept: $('f-dept'), cat: $('f-cat') };
  function addOptions(sel, items) { items.forEach(function (it) { var o = document.createElement('option'); o.value = it[0]; o.textContent = it[1]; sel.appendChild(o); }); }
  addOptions(F.month, D.months.map(function (m, i) { return [i + 1, m]; }));
  addOptions(F.dept, D.departments.map(function (d) { return [d, d]; }));
  addOptions(F.cat, D.categories.map(function (c, i) { return [i, c]; }));
  function deptOf(r) { return D.costCenters[r[CC]].dept; }
  function filtered(skip) {
    return D.rows.filter(function (r) {
      return r[YEAR] === +F.year.value &&
        (!F.quarter.value || 'Q' + Math.ceil(r[MONTH] / 3) === F.quarter.value) &&
        (!F.month.value || r[MONTH] === +F.month.value) &&
        (skip === 'dept' || !F.dept.value || deptOf(r) === F.dept.value) &&
        (skip === 'cat' || F.cat.value === '' || r[CAT] === +F.cat.value);
    });
  }

  // ---- drawing ----
  function el(name, attrs, text) {
    var e = document.createElementNS('http://www.w3.org/2000/svg', name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }
  function widthOf(id) { return Math.max(280, Math.round($(id).clientWidth)); }
  function hover(node, text) {
    node.addEventListener('pointermove', function (e) {
      tip.textContent = text; tip.hidden = false;
      tip.style.left = Math.max(8, Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8)) + 'px';
      tip.style.top = Math.min(e.clientY + 14, window.innerHeight - tip.offsetHeight - 8) + 'px';
    });
    node.addEventListener('pointerleave', function () { tip.hidden = true; });
  }
  function niceStep(span, n) {
    var p = Math.pow(10, Math.floor(Math.log10(span / n))), s = span / n / p;
    return (s <= 1 ? 1 : s <= 2 ? 2 : s <= 5 ? 5 : 10) * p;
  }

  function drawMonths() {
    var rows = filtered(), W = widthOf('c-month'), H = 280, L = 52, R = 8, T = 10, B = 26;
    var months = D.months.map(function (name, i) {
      var mine = rows.filter(function (r) { return r[MONTH] === i + 1; });
      return { name: name, m: i + 1, n: mine.length, t: total(mine), closed: isClosed(+F.year.value, i + 1) };
    }).filter(function (d) { return d.n; });
    var vals = months.map(function (d) { return d.closed ? [d.t.budget, d.t.actual] : [d.t.full, d.t.forecast]; });
    var flat = [].concat.apply([0], vals), hi = Math.max.apply(null, flat), lo = Math.min.apply(null, flat);
    if (hi === lo) hi = lo + 1;
    var step = niceStep(hi - lo, 4);
    hi = Math.ceil(hi / step) * step; lo = Math.floor(lo / step) * step;
    var y = function (v) { return T + (hi - v) / (hi - lo) * (H - T - B); };
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'Budget, actual, and forecast spending by month' });
    for (var v = lo; v <= hi + step / 2; v += step) {
      svg.appendChild(el('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: Math.abs(v) < 1e-6 ? 'zero' : 'grid-line' }));
      svg.appendChild(el('text', { x: L - 8, y: y(v) + 4, 'text-anchor': 'end', class: 'axis' }, short(v)));
    }
    var slot = (W - L - R) / months.length, bw = Math.min(26, slot * 0.34);
    months.forEach(function (d, i) {
      var cx = L + slot * (i + 0.5), g = el('g', {});
      g.appendChild(el('rect', { x: L + slot * i, y: T, width: slot, height: H - T - B, fill: 'transparent' }));
      [['var(--budget)', vals[i][0], -bw - 1], [d.closed ? 'var(--actual)' : 'var(--forecast)', vals[i][1], 1]].forEach(function (b) {
        g.appendChild(el('rect', { x: cx + b[2], width: bw, y: Math.min(y(b[1]), y(0)), height: Math.max(0.5, Math.abs(y(b[1]) - y(0))), rx: 2, fill: b[0] }));
      });
      svg.appendChild(g);
      svg.appendChild(el('text', { x: cx, y: H - 8, 'text-anchor': 'middle', class: 'axis' }, slot < 30 ? d.name[0] : d.name));
      hover(g, d.name + ' ' + F.year.value + '\nBudget ' + usd(vals[i][0]) + '\n' + (d.closed ? 'Actual ' : 'Forecast ') + usd(vals[i][1]) +
        (d.closed ? '\nVariance ' + usd(d.t.variance) + ' (' + pct(variancePct(d.t)).replace(/[()]/g, '').replace(/^/, d.t.variance < -0.5 ? '−' : '') + ')' : ''));
    });
    $('c-month').replaceChildren(svg);
  }

  // Bars to the left and right of zero. items: [{label, key, t}]
  function drawVariance(id, items, select, label) {
    var W = widthOf(id), rowH = 30, L = Math.min(178, W * 0.42), pad = 58;
    items.sort(function (a, b) { return b.t.variance - a.t.variance; });
    var vs = items.map(function (d) { return d.t.variance; });
    var hi = Math.max.apply(null, vs.concat(0)), lo = Math.min.apply(null, vs.concat(0));
    if (hi === lo) hi = 1;
    var left = L + (lo < 0 ? pad : 4), right = W - (hi > 0 ? pad : 4);
    var x = function (v) { return left + (v - lo) / (hi - lo) * (right - left); };
    var H = items.length * rowH + 4, svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': label });
    items.forEach(function (d, i) {
      var y = i * rowH + 2, v = d.t.variance, g = el('g', { class: 'row' });
      g.appendChild(el('rect', { x: 0, y: y, width: W, height: rowH, class: 'hit' }));
      g.appendChild(el('text', { x: 0, y: y + rowH / 2 + 4 }, d.label));
      g.appendChild(el('rect', { x: Math.min(x(0), x(v)), y: y + 6, width: Math.max(1, Math.abs(x(v) - x(0))), height: rowH - 12, rx: 2, fill: v >= 0 ? 'var(--actual)' : 'var(--budget)' }));
      g.appendChild(el('text', { x: x(v) + (v >= 0 ? 6 : -6), y: y + rowH / 2 + 4, 'text-anchor': v >= 0 ? 'start' : 'end', 'font-weight': 700 }, (v > 500 ? '+' : '') + short(v)));
      hover(g, d.label + '\nBudget ' + usd(d.t.budget) + '\nActual ' + usd(d.t.actual) + '\nVariance ' + usd(v) + '\n' + status(d.t));
      g.addEventListener('click', function () { select.value = select.value === String(d.key) ? '' : d.key; tip.hidden = true; render(); });
      svg.appendChild(g);
    });
    svg.appendChild(el('line', { x1: x(0), x2: x(0), y1: 0, y2: H, class: 'zero' }));
    $(id).replaceChildren(svg);
  }

  function row(cells) {
    var tr = document.createElement('tr');
    cells.forEach(function (c) {
      var td = document.createElement('td');
      td.textContent = c[0]; if (c[1]) td.className = c[1];
      tr.appendChild(td);
    });
    return tr;
  }
  function statusTone(s) { return s.indexOf('Over') === 0 ? ' over' : s === 'Under' ? ' under' : ''; }

  function render() {
    var rows = filtered(), t = total(rows), anyClosed = rows.some(function (r) { return isClosed(r[YEAR], r[MONTH]); });
    $('k-budget').textContent = usd(t.budget);
    $('k-actual').textContent = usd(t.actual);
    $('k-var').textContent = usd(Math.abs(t.variance));
    $('k-var').className = tone(t.variance);
    $('k-var-note').textContent = !anyClosed ? 'no closed months in this view' : (t.variance >= 0 ? 'over' : 'under') + ' budget (' + (variancePct(t) === null ? 'no budget' : (Math.abs(variancePct(t)) * 100).toFixed(1) + '%') + ')';
    $('k-used').textContent = t.full === 0 ? 'n/a' : (t.actual / t.full * 100).toFixed(1) + '%';
    $('k-outlook').textContent = usd(t.outlook);
    var gap = t.outlook - t.full;
    $('k-outlook-note').textContent = (t.forecast ? 'full outlook, ' : 'final, ') + usd(Math.abs(gap)) + (gap >= 0 ? ' over' : ' under');

    drawMonths();
    var byDept = filtered('dept'), byCat = filtered('cat');
    var deptItems = D.departments.map(function (d) { return { label: d, key: d, t: total(byDept.filter(function (r) { return deptOf(r) === d; })) }; });
    var catItems = D.categories.map(function (c, i) { return { label: c, key: i, t: total(byCat.filter(function (r) { return r[CAT] === i; })) }; });
    drawVariance('c-dept', deptItems.filter(function (d) { return !F.dept.value || d.key === F.dept.value; }), F.dept, 'Variance by department');
    drawVariance('c-cat', catItems.filter(function (d) { return F.cat.value === '' || d.key === +F.cat.value; }), F.cat, 'Variance by expense category');

    // Flagged lines
    var groups = {};
    rows.forEach(function (r) { var k = r[CC] + '|' + r[CAT]; (groups[k] = groups[k] || []).push(r); });
    var flagged = Object.keys(groups).map(function (k) {
      var p = k.split('|'); return { cc: D.costCenters[p[0]].name, cat: D.categories[+p[1]], t: total(groups[k]) };
    }).filter(function (g) { return status(g.t) !== 'On track'; }).sort(function (a, b) { return b.t.variance - a.t.variance; });
    $('lines').tBodies[0].replaceChildren.apply($('lines').tBodies[0], flagged.length ? flagged.map(function (g) {
      var s = status(g.t);
      return row([[g.cc], [g.cat], [usd(g.t.budget), 'n'], [usd(g.t.actual), 'n'], [usd(g.t.variance), 'n' + statusTone(s)], [pct(variancePct(g.t)), 'n' + statusTone(s)], [s, 'tag' + statusTone(s)]]);
    }) : [row([['Nothing in this view passes both tests.']])]);

    // Scorecard
    var shown = deptItems.filter(function (d) { return !F.dept.value || d.key === F.dept.value; }).sort(function (a, b) { return b.t.variance - a.t.variance; });
    function cells(name, q) {
      var s = status(q), g = q.outlook - q.full;
      return row([[name], [usd(q.budget), 'n'], [usd(q.actual), 'n'], [usd(q.variance), 'n' + statusTone(s)], [pct(variancePct(q)), 'n' + statusTone(s)], [s, 'tag' + statusTone(s)], [usd(q.full), 'n'], [usd(q.outlook), 'n'], [usd(g), 'n']]);
    }
    $('scorecard').tBodies[0].replaceChildren.apply($('scorecard').tBodies[0], shown.map(function (d) { return cells(d.label, d.t); }));
    $('scorecard').tFoot.replaceChildren(cells('Total', t));
  }

  // Quarter and month can contradict each other, so choosing one clears the other
  F.quarter.addEventListener('change', function () { F.month.value = ''; });
  F.month.addEventListener('change', function () { F.quarter.value = ''; });
  $('filters').addEventListener('change', render);
  $('filters').addEventListener('reset', function () { setTimeout(render, 0); });
  $('filters').addEventListener('submit', function (e) { e.preventDefault(); });
  var lastW = window.innerWidth;
  window.addEventListener('resize', function () { if (window.innerWidth !== lastW) { lastW = window.innerWidth; render(); } });
  render();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(render);
})();

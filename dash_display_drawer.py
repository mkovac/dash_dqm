"""ECAL run dashboard with the details in a side drawer.

Data loading, criteria and shared callbacks come from dash_display.py (the base); this file has its
own style (it started as a copy of Indigo's) and layout, and does not depend on any other skin. Clicking a matrix cell opens a
drawer on the right with the details, so the matrix stays in view. Bad messages get their own tab.
Same command-line options as every skin:

    python3 dash_display_drawer.py -f fake_test.db

Keys while the drawer is open:  Esc closes it;  up / down = previous / next run (same test);
left / right = previous / next test (same run).
"""
import json

from dash import html, dcc, Input, Output, clientside_callback

import dash_display as base       # parses the command line and opens the database

# Base style: a copy of Indigo's, kept here so the two skins can change independently
CSS = '''
:root { --bg:#f6f7f9; --panel:#fff; --border:#e8ebef; --text:#151b23; --muted:#6b7480;
        --accent:#4f46e5; --ok:#16a34a; --bad:#dc2626; --warn:#d97706;
        --radius:8px; --shadow:0 1px 2px rgba(16,24,40,.04), 0 1px 3px rgba(16,24,40,.06); }
:root[data-theme="dark"] { --bg:#0d1117; --panel:#161b22; --border:#232a33; --text:#e6edf3;
        --muted:#8b949e; --accent:#818cf8; --ok:#4ade80; --bad:#f87171; --warn:#fbbf24;
        --shadow:0 1px 2px rgba(0,0,0,.3); }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text); font-size:13px; line-height:1.45;
       font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
       font-variant-numeric:tabular-nums; -webkit-font-smoothing:antialiased; }
/* sticky header, slightly translucent */
.topbar { position:sticky; top:0; z-index:50; display:flex; align-items:center; gap:12px; flex-wrap:wrap;
          padding:12px 32px; border-bottom:1px solid var(--border);
          background:color-mix(in srgb, var(--panel) 85%, transparent); backdrop-filter:blur(8px); }
.topbar h1 { font-size:16px; font-weight:650; letter-spacing:-.01em; margin:0; }
.live { display:inline-flex; align-items:center; gap:6px; }
.live-dot { width:8px; height:8px; border-radius:50%; background:var(--ok);
            box-shadow:0 0 0 0 color-mix(in srgb, var(--ok) 60%, transparent); animation:pulse 2s infinite; }
@keyframes pulse { 70% { box-shadow:0 0 0 6px transparent; } 100% { box-shadow:0 0 0 0 transparent; } }
.badge { font-size:11px; color:var(--muted); border:1px solid var(--border);
         border-radius:999px; padding:3px 10px; }
.spacer { flex:1; }
.updated, .hint { font-size:11px; color:var(--muted); }
.btn { font:inherit; font-weight:500; color:var(--text); background:var(--panel); border:1px solid var(--border);
       border-radius:var(--radius); padding:6px 14px; cursor:pointer; transition:border-color .15s, background .15s; }
.btn:hover { border-color:var(--accent); }
.btn.primary { background:var(--accent); border-color:var(--accent); color:#fff; }
.btn.primary:hover { background:color-mix(in srgb, var(--accent) 88%, #000); }
.content { padding:28px 32px; max-width:1900px; margin:0 auto; }
.kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:16px; margin-bottom:24px; }
.kpi, .card { background:var(--panel); border:1px solid var(--border); border-radius:var(--radius); box-shadow:var(--shadow); }
.kpi { padding:14px 18px; }
.kpi-label { font-size:11px; font-weight:500; color:var(--muted); }
.kpi-value { font-size:24px; font-weight:650; letter-spacing:-.02em; margin-top:2px; }
.card { padding:20px 22px; }
.card-head { display:flex; align-items:center; gap:12px; margin-bottom:16px; flex-wrap:wrap; }
.card-head h2 { font-size:14px; font-weight:650; margin:0; }
.search { font:inherit; color:var(--text); background:var(--bg); border:1px solid var(--border);
          border-radius:var(--radius); padding:6px 12px; width:220px; transition:border-color .15s, box-shadow .15s; }
.search:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 3px color-mix(in srgb, var(--accent) 20%, transparent); }
.cell-ok { color:var(--ok); font-weight:600; }
.cell-bad { color:var(--bad); font-weight:600; }
.legend { display:flex; gap:6px; flex-wrap:wrap; font-size:11px; font-weight:500; }
.legend span { padding:2px 10px; border-radius:0; }   /* square, like the matrix cells */
/* matrix cells: tinted background per verdict */
.ag-cell.m-cell { text-align:center; font-weight:600; font-size:11px; letter-spacing:.03em; }
.m-good       { color:var(--ok);   background:color-mix(in srgb, var(--ok) 14%, transparent); }
.m-bad        { color:var(--bad);  background:color-mix(in srgb, var(--bad) 14%, transparent); }
.m-running    { color:var(--accent); background:color-mix(in srgb, var(--accent) 14%, transparent); }
.m-incomplete { color:var(--warn); background:color-mix(in srgb, var(--warn) 14%, transparent); }
.m-done       { color:var(--muted); background:color-mix(in srgb, var(--muted) 12%, transparent); }
.ag-root-wrapper { border-radius:var(--radius); }
/* tabs */
.tabs { margin-bottom:16px; border-bottom:1px solid var(--border); }
.tabs .tab { flex:0 0 auto !important; width:auto !important; background:transparent !important; color:var(--muted) !important; border:0 !important;
             border-bottom:2px solid transparent !important; padding:8px 18px !important; font-weight:600; }
.tabs .tab--selected { color:var(--accent) !important; border-bottom:2px solid var(--accent) !important; }
.tabs .tab:hover { color:var(--text) !important; }
.mb { margin-bottom:24px; }
.entry { margin-bottom:16px; }
.details { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
.details th, .details td { text-align:left; padding:6px 12px; border-bottom:1px solid var(--border); }
.details th { color:var(--muted); font-weight:500; font-size:11px; }
.details tbody tr:hover { background:var(--bg); }
.raw { background:var(--bg); border:1px solid var(--border); border-radius:var(--radius); padding:10px; font-size:11px;
       white-space:pre-wrap; word-break:break-all; max-height:300px; overflow:auto; margin:0; }
.card [class*="ag-theme"], .card .ag-root-wrapper { color-scheme:light;   /* grid colours follow the page theme */
    --ag-font-family:inherit; --ag-font-size:12px; --ag-row-height:32px; --ag-header-height:36px; --ag-grid-size:5px;
    --ag-header-column-separator-display:none; --ag-wrapper-border-radius:var(--radius);
    --ag-background-color:var(--panel); --ag-header-background-color:var(--bg);
    --ag-odd-row-background-color:var(--panel); --ag-row-hover-color:var(--bg);
    --ag-foreground-color:var(--text); --ag-text-color:var(--text); --ag-data-color:var(--text);
    --ag-header-foreground-color:var(--muted); --ag-header-text-color:var(--muted);
    --ag-secondary-foreground-color:var(--muted); --ag-border-color:var(--border);
    --ag-row-border-color:var(--border); --ag-menu-background-color:var(--panel);
    --ag-control-panel-background-color:var(--panel); --ag-input-border-color:var(--border);
    --ag-selected-row-background-color:color-mix(in srgb, var(--accent) 18%, var(--panel)); }
:root[data-theme="dark"] .card [class*="ag-theme"], :root[data-theme="dark"] .card .ag-root-wrapper { color-scheme:dark; }
'''

# Drawer additions
DRAWER_CSS = '''
:root { --drawer-w:min(640px, 42vw); }
/* the drawer pushes the page aside instead of covering the matrix */
.content, .topbar { transition:margin-right .22s ease; }
body:has(.drawer.open) .content, body:has(.drawer.open) .topbar { margin-right:var(--drawer-w); }
.drawer { position:fixed; top:0; right:0; z-index:100; height:100vh; width:var(--drawer-w);
          display:flex; flex-direction:column; background:var(--panel); border-left:1px solid var(--border);
          box-shadow:-12px 0 32px rgba(16,24,40,.14); transform:translateX(105%);
          transition:transform .22s ease; }
.drawer.open { transform:none; }
@media (max-width:1100px) { :root { --drawer-w:92vw; }   /* narrow screen: cover the page instead */
  body:has(.drawer.open) .content, body:has(.drawer.open) .topbar { margin-right:0; } }
.drawer-head { display:flex; align-items:flex-start; gap:12px; padding:18px 22px 14px;
               border-bottom:1px solid var(--border); }
.drawer-head h2 { font-size:15px; font-weight:650; margin:0; flex:1; line-height:1.35; }
.drawer-close { font:inherit; font-size:18px; line-height:1; color:var(--muted); background:transparent;
                border:0; border-radius:var(--radius); padding:4px 8px; cursor:pointer; }
.drawer-close:hover { color:var(--text); background:var(--bg); }
.drawer-body { flex:1; overflow:auto; padding:18px 22px; }
.drawer-foot { padding:10px 22px; border-top:1px solid var(--border); font-size:11px; color:var(--muted); }
.drawer-foot kbd { font:inherit; font-size:10px; border:1px solid var(--border); border-bottom-width:2px;
                   border-radius:4px; padding:0 5px; margin:0 2px; background:var(--bg); }
/* one entry in the drawer */
.d-entry { margin-bottom:22px; }
.d-meta { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:6px; }
.d-sub { color:var(--muted); font-size:12px; }
.d-summary { margin:0 0 12px; }
.d-section { margin-top:10px; }
.d-section > summary { cursor:pointer; color:var(--muted); font-size:12px; font-weight:500; padding:4px 0;
                       list-style:none; display:flex; align-items:center; gap:8px; }
.d-section > summary::before { content:'▸'; transition:transform .15s; }
.d-section[open] > summary::before { transform:rotate(90deg); }
.d-section > summary::-webkit-details-marker { display:none; }
.drawer .details td { padding:6px 8px; }
.drawer .details td:last-child { overflow-wrap:anywhere; }   /* long results wrap instead of widening the table */
.copy { cursor:pointer; color:var(--muted); }
.copy:hover { color:var(--accent); }
/* run overview: verdicts are squares like the matrix cells; those of matrix tests open that test */
.v-sq { display:inline-block; min-width:62px; padding:4px 8px; text-align:center; font:inherit; font-size:11px;
        font-weight:600; letter-spacing:.03em; border:0; border-radius:0; }
.v-link { cursor:pointer; transition:filter .12s, box-shadow .12s; }
.v-link:hover { filter:brightness(.94); box-shadow:inset 0 0 0 1px currentColor; }
.v-link:active { transform:scale(.96); }
.drawer-run { font:inherit; font-size:12px; color:var(--muted); background:transparent; border:1px solid var(--border);
              border-radius:var(--radius); padding:3px 10px; cursor:pointer; white-space:nowrap; }
.drawer-run:hover { color:var(--text); border-color:var(--accent); }
/* click feedback: a matrix cell dips slightly while the mouse button is held */
#matrix-grid .ag-cell { transition:transform .08s ease-out; }
#matrix-grid .ag-cell:active { transform:scale(.96); }
@media (prefers-reduced-motion: reduce) { #matrix-grid .ag-cell, #matrix-grid .ag-cell:active { transition:none; transform:none; } }
'''

# Keyboard handling: Esc closes the drawer; arrows step through the matrix and show that cell.
DRAWER_JS = '''
<script>
(function () {
  const TESTS = %s;
  window.__drawerCell = null;
  async function step(dRow, dCol) {
    const cur = window.__drawerCell;
    if (!cur || !window.dash_ag_grid) return;
    const api = await dash_ag_grid.getApiAsync('matrix-grid');
    const node = api.getRowNode(String(cur.rowId));
    if (!node || node.rowIndex == null) return;
    let ri = node.rowIndex + dRow, colId = cur.colId;
    if (dCol) {
      let ti = TESTS.indexOf(colId);
      ti = ti < 0 ? (dCol > 0 ? 0 : TESTS.length - 1) : ti + dCol;
      if (ti < 0 || ti >= TESTS.length) return;
      colId = TESTS[ti];
    }
    if (ri < 0 || ri >= api.getDisplayedRowCount()) return;
    show(api, ri, colId);
  }
  // move the grid to row index ri, column colId and "click" that cell, so the drawer shows it
  function show(api, ri, colId) {
    const n = api.getDisplayedRowAtIndex(ri);
    const size = api.paginationGetPageSize();
    if (size) api.paginationGoToPage(Math.floor(ri / size));
    api.ensureIndexVisible(ri); api.ensureColumnVisible(colId); api.setFocusedCell(ri, colId);
    dash_clientside.set_props('matrix-grid',
      {cellClicked: {colId: colId, rowId: n.id, rowIndex: ri, value: n.data[colId], timestamp: Date.now()}});
  }
  async function showCell(rowId, colId) {
    if (!window.dash_ag_grid) return;
    const api = await dash_ag_grid.getApiAsync('matrix-grid');
    const node = api.getRowNode(String(rowId));
    if (node && node.rowIndex != null) { show(api, node.rowIndex, colId); return; }
    // the run is hidden by the search filter: show its details without moving the grid
    dash_clientside.set_props('matrix-grid',
      {cellClicked: {colId: colId, rowId: String(rowId), rowIndex: null, value: null, timestamp: Date.now()}});
  }
  // verdict squares in the run overview open that test; the header button goes back to the run
  document.addEventListener('click', function (ev) {
    const link = ev.target.closest('.v-link');
    if (link) { showCell(link.dataset.run, link.dataset.test); return; }
    if (ev.target.closest('#drawer-run') && window.__drawerCell) showCell(window.__drawerCell.rowId, 'run_number');
  });
  document.addEventListener('keydown', function (ev) {
    const drawer = document.getElementById('drawer');
    if (!drawer || !drawer.classList.contains('open')) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) return;
    const moves = {ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]};
    if (ev.key === 'Escape') {
      dash_clientside.set_props('drawer', {className: 'drawer'});
    } else if (moves[ev.key]) {
      step(...moves[ev.key]);
    } else return;
    ev.preventDefault(); ev.stopPropagation();          // keep the grid from moving its own focus
  }, true);
})();
</script>
''' % json.dumps(base.MATRIX_TESTS)


# ------------------------------------------------------------- details view

def rows_table(rows):
    """Details table for check rows (PRBS links, or tower / item / value)."""
    if 'link' in rows[0]:
        cols, keys = ['Tower', 'Link', 'Errors', 'End time', 'Status', 'Note'], ['tower', 'link', 'errors', 'end_time']
    else:
        cols, keys = ['Tower', 'Item', 'Value', 'Status', 'Note'], ['tower', 'item', 'value']
    shown = lambda v: '' if v is None else '(empty)' if v == '' else str(v)
    body = [html.Tr([html.Td(shown(r[k])) for k in keys] +
                    [html.Td(r['status'], className='cell-ok' if r['status'] == 'GOOD' else 'cell-bad'),
                     html.Td(r['note'])])
            for r in rows]
    return html.Table([html.Thead(html.Tr([html.Th(c) for c in cols])), html.Tbody(body)], className='details')


PILL = {'GOOD': 'm-good', 'BAD': 'm-bad'}


def details_view(e):
    """One test entry in the drawer: verdict and summary, failing rows first, good rows and raw result folded."""
    verdict = e['verdict'] or 'DONE'
    parts = [html.Div(className='d-meta', children=[
                 html.Span(verdict, className='v-sq ' + PILL.get(e['verdict'], 'm-done')),
                 html.Span(f"{e['func_name']} · entry {e['entry_id']} · {e['timestamp']}", className='d-sub')]),
             html.P(e['summary'], className='d-summary')]
    rows = e['links'] or []
    bad = [r for r in rows if r['status'] != 'GOOD']
    good = [r for r in rows if r['status'] == 'GOOD']
    if bad:
        parts.append(rows_table(bad))
    if good:
        parts.append(html.Details(className='d-section', open=not bad, children=[
            html.Summary(f'{len(good)} good row(s)'), rows_table(good)]))
    parts.append(html.Details(className='d-section', open=not rows, children=[
        html.Summary(['Raw result', dcc.Clipboard(content=e['raw'], className='copy', title='Copy raw result')]),
        html.Pre(e['raw'], className='raw')]))
    return html.Div(parts, className='d-entry')


base.details_view = details_view        # the base's show_details callback looks it up at call time


def run_overview(run, entries):
    """Run overview in the drawer: one line per entry, newest first. The verdict of a matrix test is a
    button that opens that test's details, as a click on its matrix cell would."""
    if not entries:
        return html.P(f'Run {run} has no test entries.', className='hint')

    def verdict(e):
        v = e['verdict'] or 'DONE'
        cls = 'v-sq ' + PILL.get(e['verdict'], 'm-done')
        if e['key'] not in base.MATRIX_TESTS:          # not a matrix column: nothing to open
            return html.Span(v, className=cls)
        return html.Button(v, className=cls + ' v-link', title=f"Show the {base.test_label(e['key'])} details",
                           **{'data-run': str(run), 'data-test': e['key']})

    rows = [html.Tr([html.Td(e['entry_id']), html.Td(e['timestamp']), html.Td(e['func_name']),
                     html.Td(base.test_label(e['test_name']), title=base.test_tooltip(e['test_name'])),
                     html.Td(verdict(e)), html.Td(e['summary'][:160])])
            for e in sorted(entries, key=lambda e: (e['timestamp'], e['entry_id']), reverse=True)]
    cols = ['Entry', 'Timestamp', 'Function', 'Test', 'Verdict', 'Result']
    return [html.P(f'Run {run}  ·  {len(entries)} entries  ·  click a verdict for that test\'s details', className='d-sub'),
            html.Table([html.Thead(html.Tr([html.Th(c) for c in cols])), html.Tbody(rows)], className='details')]


base.run_overview = run_overview


# ------------------------------------------------------------------ layout

card, grid, kpi = base.card, base.grid, base.kpi

layout = html.Div([
    dcc.Store(id='entries-store'),
    dcc.Store(id='theme-pref', storage_type='local', data='auto'),
    dcc.Store(id='theme-store', data='light'),
    dcc.Interval(id='auto-refresh', interval=base.AUTO_REFRESH_S * 1000),

    html.Div(className='topbar', children=[
        html.H1('ECAL Run DB'),
        html.Span(base.sourceLabel, className='badge'),
        html.Div(className='spacer'),
        html.Span(className='live', title=f'Reloads from the database every {base.AUTO_REFRESH_S} s',
                  children=[html.Span(className='live-dot'), html.Span(id='last-updated', className='updated')]),
        html.Button('Dark mode', id='theme-btn', className='btn'),
        html.Button('Refresh', id='refresh-btn', className='btn primary'),
        base.refresh_bar(),
    ]),

    html.Div(className='content', children=[
        html.Div(className='kpis', children=[
            kpi('Runs', 'kpi-runs'), kpi('Good runs', 'kpi-good'), kpi('Bad runs', 'kpi-badruns'),
            kpi('Running / incomplete', 'kpi-open'), kpi('Latest run', 'kpi-latest'),
            kpi('Bad messages', 'kpi-bad'),
        ]),
        dcc.Tabs(id='tabs', value='tests', persistence=True, className='tabs', children=[
            dcc.Tab(label='Test runs', value='tests', className='tab', selected_className='tab--selected', children=[
                card([html.H2('Run Matrix'),
                      html.Div(className='legend', children=[
                          html.Span('GOOD', className='m-good'), html.Span('BAD', className='m-bad'),
                          html.Span('DONE · no criterion yet', className='m-done'),
                          html.Span('RUNNING', className='m-running'),
                          html.Span('INCOMPLETE', className='m-incomplete')]),
                      html.Div(className='spacer'),
                      html.Span('Click a test cell for its results, a run cell for the whole run', className='hint'),
                      dcc.Input(id='search', type='text', placeholder='Search runs…', className='search')],
                     grid('matrix-grid', base.matrixColumns, height='calc(100vh - 330px)')),
            ]),
            dcc.Tab(label=' / '.join(t['title'] for t in base.dqm_config.RUN_TYPES.values()) + ' runs', value='calib',
                    className='tab', selected_className='tab--selected', children=[
                html.Div(className='mb', children=card(
                    [html.H2('Runs'),
                     html.Span('Bad channels = new problems; known problematic channels are counted separately. '
                               'Click a run for its quality map and plots.', className='hint'),
                     html.Div(className='spacer'),
                     dcc.Input(id='calib-search', type='text', placeholder='Search runs…', className='search')],
                    grid('calib-grid', base.calibColumns, height='360px'))),
                base.dqm_view.panel(grid, card),
            ]),
            dcc.Tab(label='Bad messages', value='bad', className='tab', selected_className='tab--selected', children=[
                card([html.H2('Bad Messages'),
                      html.Span('Messages the logger received but could not store' if base.hasBadMessages
                                else 'This database has no bad-messages table', className='hint')],
                     grid('bad-grid', base.badColumns, height='calc(100vh - 330px)')),
            ]),
        ]),
    ]),

    # the drawer: filled by the base's show_details callback (ids 'details-title' and 'details')
    html.Div(id='drawer', className='drawer', children=[
        html.Div(className='drawer-head', children=[
            html.H2('Details', id='details-title'),
            html.Button('Run overview', id='drawer-run', className='drawer-run', title='Back to the whole run'),
            html.Button('✕', id='drawer-close', className='drawer-close', title='Close (Esc)')]),
        html.Div(id='details', className='drawer-body'),
        html.Div(className='drawer-foot', children=[
            html.Kbd('Esc'), ' close   ', html.Kbd('↑'), html.Kbd('↓'), ' run   ',
            html.Kbd('←'), html.Kbd('→'), ' test']),
    ]),
])


# --------------------------------------------------------------- callbacks

# Open the drawer on a matrix click (and remember the cell for the arrow keys); close on ✕.
clientside_callback(
    """
    function(cell, closeClicks) {
        const ctx = dash_clientside.callback_context.triggered.map(t => t.prop_id);
        if (ctx.some(p => p.startsWith('drawer-close'))) return 'drawer';
        if (!cell || cell.rowId == null) return dash_clientside.no_update;
        window.__drawerCell = cell;
        // after the page has moved aside, scroll the grid so the clicked cell stays in view
        setTimeout(async () => {
            const api = await dash_ag_grid.getApiAsync('matrix-grid');
            if (cell.colId) api.ensureColumnVisible(cell.colId);
        }, 260);
        return 'drawer open';
    }
    """,
    Output('drawer', 'className'),
    Input('matrix-grid', 'cellClicked'),
    Input('drawer-close', 'n_clicks'),
    prevent_initial_call=True,
)


base.theme_button()          # dark/light button (callback in the base)
base.use_skin(CSS + DRAWER_CSS, layout, 'ECAL Run DB · Drawer', script=DRAWER_JS)

if __name__ == '__main__':
    base.run()

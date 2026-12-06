"""Indigo: the standard skin of the ECAL run DB dashboard (formerly dash_display_v2.py).

Light and dark theme (follows the system until the button is used), sticky top bar, summary tiles,
tabs for test runs and pedestal runs, details under the run matrix. Data and shared callbacks come
from dash_display.py.

    python3 dash_display_indigo.py -f fake_test.db
"""
from dash import html, dcc

import dash_display as base       # parses the command line and opens the database
from dash_display import (card, grid, kpi, refresh_bar, sourceLabel, AUTO_REFRESH_S, matrixColumns,
                          calibColumns, badColumns, hasBadMessages, dqm_view, dqm_config)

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
.legend span { padding:2px 10px; border-radius:999px; }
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


# ------------------------------------------------------------------ layout

layout = html.Div([
    dcc.Store(id='entries-store'),
    dcc.Store(id='theme-pref', storage_type='local', data='auto'),   # 'auto' follows the system setting
    dcc.Store(id='theme-store', data='light'),                        # theme in use: 'light' or 'dark'
    dcc.Interval(id='auto-refresh', interval=AUTO_REFRESH_S * 1000),

    html.Div(className='topbar', children=[
        html.H1('ECAL Run DB'),
        html.Span(sourceLabel, className='badge'),
        html.Div(className='spacer'),
        html.Span(className='live', title=f'Reloads from the database every {AUTO_REFRESH_S} s',
                  children=[html.Span(className='live-dot'), html.Span(id='last-updated', className='updated')]),
        html.Button('Dark mode', id='theme-btn', className='btn'),
        html.Button('Refresh', id='refresh-btn', className='btn primary'),
        refresh_bar(),
    ]),

    html.Div(className='content', children=[
        html.Div(className='kpis', children=[
            kpi('Runs', 'kpi-runs'),
            kpi('Good runs', 'kpi-good'),
            kpi('Bad runs', 'kpi-badruns'),
            kpi('Running / incomplete', 'kpi-open'),
            kpi('Latest run', 'kpi-latest'),
            kpi('Bad messages', 'kpi-bad'),
        ]),
        dcc.Tabs(id='tabs', value='tests', persistence=True, className='tabs', children=[
          dcc.Tab(label='Test runs', value='tests', className='tab', selected_className='tab--selected', children=[
        html.Div(className='mb', children=card(
            [html.H2('Run Matrix'),
             html.Div(className='legend', children=[
                 html.Span('GOOD', className='m-good'), html.Span('BAD', className='m-bad'),
                 html.Span('DONE · no criterion yet', className='m-done'),
                 html.Span('RUNNING', className='m-running'), html.Span('INCOMPLETE', className='m-incomplete')]),
             html.Div(className='spacer'),
             dcc.Input(id='search', type='text', placeholder='Search runs…', className='search')],
            grid('matrix-grid', matrixColumns, height='560px'))),
        html.Div(className='mb', children=card(
            [html.H2('Details', id='details-title'),
             html.Span('Click a test cell for its results, or any other cell for the whole run', className='hint')],
            html.Div(id='details', children='Nothing selected.', className='hint'))),
        card([html.H2('Bad Messages'),
              html.Span('Messages the logger received but could not store' if hasBadMessages
                        else 'This database has no bad-messages table', className='hint')],
             grid('bad-grid', badColumns, height='360px')),
          ]),
          dcc.Tab(label=' / '.join(t['title'] for t in dqm_config.RUN_TYPES.values()) + ' runs', value='calib',
                  className='tab', selected_className='tab--selected', children=[
        html.Div(className='mb', children=card(
            [html.H2('Runs'),
             html.Span('Bad channels = new problems; known problematic channels are counted separately. '
                       'Click a run for its quality map and plots.', className='hint'),
             html.Div(className='spacer'),
             dcc.Input(id='calib-search', type='text', placeholder='Search runs…', className='search')],
            grid('calib-grid', calibColumns, height='360px'))),
        dqm_view.panel(grid, card),
          ]),
        ]),
    ]),
])


# --------------------------------------------------------------- start

base.theme_button()          # dark/light button (callback in the base)

base.use_skin(CSS, layout, 'ECAL Run DB')

if __name__ == '__main__':
    base.run()

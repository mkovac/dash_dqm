"""LCARS-style skin for the ECAL run matrix dashboard (test / fun version).

Data loading, criteria and shared callbacks come from dash_display.py (the base); this file only
has the page layout and the CSS, with the component ids the callbacks use. Same command-line options:

    python3 dash_display_lcars.py -f fake_test.db
"""
import copy

from dash import html, dcc

import dash_display as base       # parses the command line and opens the database

# ------------------------------------------------------------------ colours
ORANGE, PEACH, LAVENDER, PURPLE = '#FF9900', '#FFCC99', '#CC99CC', '#9999FF'
TAN, RED, BLUE, GREEN = '#FFCC66', '#FF5555', '#99CCFF', '#99DD99'

CSS = f'''
:root {{ --orange:{ORANGE}; --peach:{PEACH}; --lavender:{LAVENDER}; --purple:{PURPLE};
         --tan:{TAN}; --red:{RED}; --blue:{BLUE}; --green:{GREEN}; --gap:6px; --side:150px; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:#000; color:var(--peach); font-size:13px; letter-spacing:.06em;
        font-family:Antonio,Oswald,"Arial Narrow","Helvetica Neue",Arial,sans-serif; font-stretch:condensed;
        text-transform:uppercase; }}
.lcars {{ padding:14px 18px 24px; min-height:100vh; }}

/* header: elbow from the side column into the top bar */
.head {{ position:relative; height:96px; }}
.elbow-v {{ position:absolute; left:0; top:0; width:var(--side); height:96px; background:var(--orange);
            border-top-left-radius:64px; }}
.elbow-in {{ position:absolute; left:var(--side); top:28px; width:34px; height:34px; background:var(--orange); }}
.elbow-in::after {{ content:''; position:absolute; inset:0; background:#000; border-top-left-radius:34px; }}
.elbow-h {{ position:absolute; left:var(--side); right:0; top:0; height:28px; display:flex; gap:var(--gap); }}
.seg {{ height:100%; }}
.seg.end {{ border-radius:0 14px 14px 0; }}
.title {{ position:absolute; right:4px; top:30px; margin:0; color:var(--orange); font-size:40px;
          font-weight:500; letter-spacing:.08em; line-height:1; }}
.subtitle {{ position:absolute; right:6px; top:74px; color:var(--lavender); font-size:12px; }}
.code {{ position:absolute; left:14px; bottom:8px; color:#000; font-size:13px; }}

/* body: side column of blocks + main area */
.body {{ display:grid; grid-template-columns:var(--side) minmax(0,1fr); gap:0 22px; margin-top:var(--gap); }}
.side {{ display:flex; flex-direction:column; gap:var(--gap); }}
.blk {{ color:#000; padding:6px 10px; min-height:52px; display:flex; flex-direction:column;
        justify-content:flex-end; align-items:flex-end; text-align:right; }}
.blk .lbl {{ font-size:11px; }}
.blk .val {{ font-size:22px; line-height:1.05; font-variant-numeric:tabular-nums; }}
.blk.grow {{ flex:1; min-height:80px; border-bottom-left-radius:64px; }}
button.blk {{ font:inherit; letter-spacing:inherit; text-transform:inherit; border:0; cursor:pointer;
              width:100%; font-size:15px; }}
button.blk:hover {{ filter:brightness(1.15); }}
button.blk:active {{ filter:brightness(.85); }}
.lc-prog {{ position:relative; height:6px; background:#2a2a4a; border-radius:3px; overflow:hidden; }}
.lc-prog .refresh-prog {{ bottom:0; height:6px; background:var(--orange); opacity:1; }}
.updated {{ color:var(--lavender); font-size:11px; text-align:right; padding:2px 4px; }}

/* section bars */
.sec {{ margin-bottom:22px; }}
.bar {{ display:flex; align-items:center; gap:var(--gap); height:24px; margin-bottom:10px; }}
.cap {{ width:24px; height:24px; }}
.cap.l {{ border-radius:12px 0 0 12px; }}
.cap.r {{ border-radius:0 12px 12px 0; }}
.bar .lbl {{ font-size:18px; padding:0 6px; line-height:24px; white-space:nowrap; }}
.bar .fill {{ flex:1; height:24px; }}
.tools {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:-4px 0 10px; }}
.search {{ font:inherit; letter-spacing:inherit; color:var(--peach); background:#000; text-transform:none;
           border:2px solid var(--purple); border-radius:999px; padding:4px 14px; width:220px; }}
.search:focus {{ outline:none; border-color:var(--orange); }}
.legend {{ display:flex; gap:6px; flex-wrap:wrap; font-size:11px; }}
.legend span {{ padding:2px 12px; border-radius:999px; }}
.hint {{ color:var(--lavender); font-size:11px; }}

/* verdict colours: black text on a colour pill */
.m-good       {{ background:var(--green) !important;  color:#000 !important; }}
.m-bad        {{ background:var(--red) !important;    color:#000 !important; }}
.m-running    {{ background:var(--tan) !important;    color:#000 !important; }}
.m-incomplete {{ background:var(--orange) !important; color:#000 !important; }}
.m-done       {{ background:#2a2a4a !important;       color:var(--purple) !important; }}
.ag-cell.m-cell {{ text-align:center; border:3px solid #000 !important; border-radius:14px; font-size:12px;
                   line-height:22px !important; }}
.cell-ok  {{ color:var(--green); }}
.cell-bad {{ color:var(--red); }}

/* grids */
.lcars .ag-theme-alpine, .lcars .ag-root-wrapper {{ color-scheme:dark;
    --ag-font-family:inherit; --ag-font-size:12px; --ag-row-height:30px; --ag-header-height:34px; --ag-grid-size:5px;
    --ag-background-color:#000; --ag-odd-row-background-color:#000; --ag-header-background-color:#000;
    --ag-foreground-color:var(--peach); --ag-data-color:var(--peach); --ag-text-color:var(--peach);
    --ag-header-foreground-color:var(--orange); --ag-header-text-color:var(--orange);
    --ag-secondary-foreground-color:var(--lavender); --ag-border-color:#000; --ag-row-border-color:#222;
    --ag-row-hover-color:#1a1410; --ag-selected-row-background-color:#2a1d0a;
    --ag-menu-background-color:#111; --ag-control-panel-background-color:#111; --ag-input-border-color:var(--purple);
    --ag-header-column-separator-color:#000; --ag-header-column-resize-handle-color:var(--purple); }}
.lcars .ag-header {{ border-bottom:3px solid var(--orange) !important; }}
.lcars .ag-header-cell-text {{ text-transform:uppercase; letter-spacing:.06em; }}
.lcars .ag-cell, .lcars .ag-header-cell, .lcars .ag-paging-panel {{ text-transform:none; }}
.lcars .ag-paging-panel {{ color:var(--lavender); border-top:2px solid var(--purple) !important; }}

/* details panel (content built by dash_display.py) */
#details > p, .entry > p {{ color:var(--peach); text-transform:none; }}
.entry {{ margin-bottom:16px; padding-left:12px; border-left:6px solid var(--lavender); }}
.details {{ border-collapse:collapse; width:100%; text-transform:none; font-variant-numeric:tabular-nums; }}
.details th, .details td {{ text-align:left; padding:4px 10px; border-bottom:1px solid #222; }}
.details th {{ color:var(--orange); font-size:11px; text-transform:uppercase; }}
.dqm-slot {{ border-radius:0 14px 14px 0 !important; }}
.dqm-slot, .js-plotly-plot, #dqm-bad-grid, #dqm-xtal, #dqm-bad-grid .ag-header-cell-text {{ text-transform:none !important; letter-spacing:0; }}   /* keep eta/phi symbols */
#dqm-title {{ color:var(--blue); font-size:16px; margin:0; display:inline; }}
.known-row {{ color:#cc6666 !important; }}
/* tabs: LCARS pills */
.lc-tabs {{ display:flex !important; gap:var(--gap); margin-bottom:14px; border:0 !important; }}
.lc-tabs .lc-tab {{ flex:0 0 auto !important; width:auto !important; border:0 !important; padding:6px 26px !important;
                    border-radius:999px !important; background:#2a2a4a !important; color:var(--purple) !important;
                    font-size:15px; text-align:right; }}
.lc-tabs .lc-tab--sel {{ background:var(--orange) !important; color:#000 !important; }}
.lc-tabs .lc-tab:hover {{ filter:brightness(1.2); }}
.raw {{ color:var(--blue); background:#0a0a14; border:2px solid var(--purple); border-radius:0 14px 14px 0;
        padding:10px; white-space:pre-wrap; word-break:break-all; max-height:300px; overflow:auto; margin:0;
        font-size:11px; text-transform:none; }}
'''


def bar(label, colour, fill):
    """LCARS section header: rounded cap, label, long bar, rounded cap."""
    return html.Div(className='bar', children=[
        html.Span(className='cap l', style={'background': colour}),
        html.Span(label, className='lbl', style={'color': colour}),
        html.Span(className='fill', style={'background': fill}),
        html.Span(className='cap r', style={'background': colour})])


def block(label, value_id, colour):
    """Side-column block holding one KPI."""
    return html.Div(className='blk', style={'background': colour}, children=[
        html.Span(label, className='lbl'), html.Span('–', id=value_id, className='val')])


# Uppercase headers are wider: give the narrow columns a little more room in this skin
matrixColumns = copy.deepcopy(base.matrixColumns)
calibColumns = copy.deepcopy(base.calibColumns)
for col in matrixColumns + calibColumns:
    if col['field'] in ('run_number', 'duration'):
        col['minWidth'], col['maxWidth'] = 125, 140
    elif col['field'] in ('n_bad', 'n_known') or col['field'].startswith('chk_'):
        col['minWidth'], col['maxWidth'] = 115, 150

SEGMENTS = [(ORANGE, 260), (PEACH, 90), (LAVENDER, 40), (PURPLE, None), (TAN, 70)]

layout = html.Div(className='lcars', children=[
    dcc.Store(id='entries-store'),
    dcc.Store(id='theme-store', data='dark'),                      # always dark here (read by the DQM panel)
    dcc.Interval(id='auto-refresh', interval=base.AUTO_REFRESH_S * 1000),

    html.Div(className='head', children=[
        html.Div(className='elbow-v', children=html.Span('ECAL 02-' + base.sourceLabel.split(' ')[0].upper(),
                                                          className='code')),
        html.Div(className='elbow-in'),
        html.Div(className='elbow-h', children=[
            html.Span(className='seg' + (' end' if i == len(SEGMENTS) - 1 else ''),
                      style={'background': c, **({'width': f'{w}px'} if w else {'flex': 1})})
            for i, (c, w) in enumerate(SEGMENTS)]),
        html.H1('ECAL Run Database', className='title'),
        html.Div(base.sourceLabel, className='subtitle'),
    ]),

    html.Div(className='body', children=[
        html.Div(className='side', children=[
            html.Button('Refresh', id='refresh-btn', className='blk', style={'background': ORANGE}),
            html.Div(id='last-updated', className='updated'),
            html.Div(className='lc-prog', children=base.refresh_bar()),
            block('Runs', 'kpi-runs', PEACH),
            block('Good runs', 'kpi-good', GREEN),
            block('Bad runs', 'kpi-badruns', RED),
            block('Running / incomplete', 'kpi-open', TAN),
            block('Latest run', 'kpi-latest', LAVENDER),
            block('Bad messages', 'kpi-bad', PURPLE),
            html.Div(className='blk grow', style={'background': BLUE},
                     children=html.Span('DQM 47-0261', className='lbl')),
        ]),

        dcc.Tabs(id='tabs', value='tests', persistence=True, className='lc-tabs', children=[
            dcc.Tab(label='Test runs', value='tests', className='lc-tab', selected_className='lc-tab--sel', children=[
                html.Div(className='sec', children=[
                    bar('Run matrix', ORANGE, PEACH),
                    html.Div(className='tools', children=[
                        dcc.Input(id='search', type='text', placeholder='Search runs…', className='search'),
                        html.Div(className='legend', children=[
                            html.Span('Good', className='m-good'), html.Span('Bad', className='m-bad'),
                            html.Span('Done · no criterion', className='m-done'),
                            html.Span('Running', className='m-running'),
                            html.Span('Incomplete', className='m-incomplete')]),
                    ]),
                    base.grid('matrix-grid', matrixColumns, height='600px'),
                ]),
                html.Div(className='sec', children=[
                    bar('Details', LAVENDER, PURPLE),
                    html.H2('Details', id='details-title', className='hint', style={'margin': '0 0 8px'}),
                    html.Div(id='details', children='Click a test cell for its results, or any other cell for the whole run.',
                             className='hint'),
                ]),
                html.Div(className='sec', children=[
                    bar('Bad messages', RED, TAN),
                    base.grid('bad-grid', base.badColumns, height='320px'),
                ]),
            ]),
            dcc.Tab(label='Pedestal runs', value='calib', className='lc-tab', selected_className='lc-tab--sel', children=[
                html.Div(className='sec', children=[
                    bar('Pedestal runs', BLUE, LAVENDER),
                    html.Div(className='tools', children=[
                        dcc.Input(id='calib-search', type='text', placeholder='Search runs…', className='search'),
                        html.Span('Click a run for its quality map and plots', className='hint')]),
                    base.grid('calib-grid', calibColumns, height='360px'),
                ]),
                html.Div(className='sec', children=[
                    bar('Run DQM', PURPLE, LAVENDER),
                    base.dqm_view.panel(base.grid, lambda head, body: html.Div([html.Div(head, className='hint'), body])),
                ]),
            ]),
        ]),
    ]),
])

base.use_skin(CSS, layout, 'ECAL Run DB · LCARS')

if __name__ == '__main__':
    base.run()

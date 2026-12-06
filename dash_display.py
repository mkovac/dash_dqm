"""Base of the ECAL run DB dashboard: database, data loading, criteria, grid columns, details views
and the callbacks every skin shares. No stylesheet and no page layout: those are in the skins.

Skins (run one of these, they all take the options below):
    dash_display_indigo.py   the standard dashboard (light/dark, details under the matrix)
    dash_display_drawer.py   details in a side drawer (same look as Indigo, own copy of the style)
    dash_display_lcars.py    LCARS look

    python3 dash_display_indigo.py                         # fake_test.db next to the scripts (default)
    python3 dash_display_indigo.py -f my.db                # another SQLite file
    python3 dash_display_indigo.py -o                      # Oracle (password from ECAL_DB_PASSWORD or prompt)
    python3 dash_display_indigo.py -f fake_test.db -p 8060 # other port (default 8050)

A skin imports this module, builds its layout and calls use_skin(css, layout). The layout must contain
every id the shared callbacks use:
    stores / timers   entries-store, theme-store ('light' or 'dark', read by the DQM panel), auto-refresh
    top bar           refresh-btn, last-updated, refresh_bar() (id refresh-prog)
    summary tiles     kpi-runs, kpi-good, kpi-badruns, kpi-open, kpi-latest, kpi-bad
    grids             matrix-grid, calib-grid, bad-grid (build them with grid()), search, calib-search
    details           details-title, details
    pedestal runs     tabs (dcc.Tabs, one tab value 'calib'), dqm_view.panel(grid, card)
A skin can change how details look by replacing details_view / run_overview in this module, and can
add a dark/light button with theme_button(). Skins import only this module, never each other.
"""
from logdb import *
from criteria import evaluate    # good / bad selection criteria live in criteria.py
import dqm_config                # PROTOTYPE: calibration-run DQM (pedestal, ...)
import dqm_view
from dqm_tables import DqmResult

from dash import Dash, html, dcc, Input, Output, State, Patch, callback, clientside_callback
import dash_ag_grid as dag
import datetime
from collections import defaultdict

import os
import pathlib
import argparse
import sys
import getpass

import sqlalchemy
from sqlalchemy import create_engine

HERE = pathlib.Path(__file__).resolve().parent       # the DQM folder: defaults work from any directory
DEFAULT_DB = HERE / 'fake_test.db'

parser = argparse.ArgumentParser('ECAL run DB dashboard')
parser.add_argument('-f', '--db', default=str(DEFAULT_DB), type=str,
                    help='SQLite database file (default: fake_test.db next to this script)')
parser.add_argument('-o', '--oracle', action='store_true', help='Connect to Oracle Database')
parser.add_argument('-p', '--port', default=8050, type=int, help='Port to serve the dashboard on')
parser.add_argument('--dqm-dir', default=str(HERE / dqm_config.DQM_DIR), type=str,
                    help=f'Folder with the DQM summary files (default: {dqm_config.DQM_DIR} next to this script)')
args = parser.parse_args()


# ---------------------------------------------------------------- database

try:
    if args.oracle:
        import oracledb
        oracledb.init_oracle_client()

        connectS = ("(DESCRIPTION = (ADDRESS=(PROTOCOL = TCP)(HOST = int2r-s.cern.ch)(PORT = 10121))"
                    "(CONNECT_DATA= (SERVICE_NAME = int2r_lb.cern.ch)(SERVER = DEDICATED)))")
        print(f'Trying to connect to oracle using {connectS}')
        dbEngine = create_engine("oracle+oracledb://", connect_args={
            "user": "ecal_p2ug_conf_dev",
            # password from ECAL_DB_PASSWORD if set, otherwise prompt
            "password": os.environ.get('ECAL_DB_PASSWORD') or getpass.getpass(),
            "dsn": connectS})
        session = Session(dbEngine)
        sourceLabel = 'Oracle · int2r_lb.cern.ch'
    else:
        path = pathlib.Path(args.db)
        if not path.exists():
            found = sorted({p.name if p.parent == HERE else str(p) for p in [*HERE.glob('*.db'), *pathlib.Path().glob('*.db')]})
            print(f'Error: database {path} does not exist.')
            if found:
                print('SQLite files here: ' + ', '.join(found) + '   (choose one with -f FILE)')
            if path == DEFAULT_DB:
                print('Make the test database with:  python3 make_fake_db.py && python3 make_fake_pedestal.py -f fake_test.db')
            print('Or use the CERN database with -o.')
            sys.exit(1)
        print(f'Opening {path.absolute()}')
        dbEngine = create_engine(f'sqlite:///{path.absolute()}', connect_args={'autocommit': True})
        session = Session(dbEngine)
        session.execute(sqlalchemy.text("PRAGMA foreign_keys=ON"))
        sourceLabel = f'SQLite · {path.name}'
    # Databases created before BadMessage was added to logdb do not have this table
    hasBadMessages = sqlalchemy.inspect(dbEngine).has_table(BadMessage.__tablename__)
    # PROTOTYPE DQM tables (dqm_tables.py) exist only where the DQM analysis has been run
    hasDqm = sqlalchemy.inspect(dbEngine).has_table(DqmResult.__tablename__)
except Exception as e:
    print(f'Error opening dB {e}')
    exit()


def to_dt(t):
    """Datetime or unix timestamp (s, ms, us or ns, as Entry.test_timestamp is an int) -> datetime, else None."""
    if isinstance(t, (int, float)) and not isinstance(t, bool):
        while abs(t) > 1e11:    # larger than any date in seconds: scale ms/us/ns down
            t /= 1000
        return datetime.datetime.fromtimestamp(t)
    return t if isinstance(t, datetime.datetime) else None


def fmt_time(t):
    """Datetime or unix timestamp -> readable string."""
    d = to_dt(t)
    return d.strftime('%Y-%m-%d %H:%M:%S') if d else str(t or '')


# ------------------------------------------------------------------ matrix
# Tests shown as matrix columns, in this order. An entry belongs to a column by its test name
# (Entry.test.name, case ignored), or by its func_name if the test name is not a column.
# One test can run several functions (aligndtus -> getbitslips, optimizepedestals -> calibrateadcs +
# optimize_ped_rogue), each stored as its own entry. A cell combines the latest entry of every function:
#   BAD          - any function is BAD by its check in criteria.py
#   GOOD         - every function is GOOD
#   DONE         - the test ran, but some function has no selection criterion yet
#   (empty)      - the test did not run in this run
MATRIX_TESTS = ['configuremlpgbt', 'configureslpgbts', 'resetvfes',
                'aligndtus', 'optimizevrefs', 'optimizepedestals', 'launchprbstest']

# Display names for the tests: (column header, longer description for the tooltip).
# Only for showing; matching, criteria and the DB keep the real test names.
TEST_LABELS = {
    'configuremlpgbt':   ('Master lpGBT', 'Configure master lpGBT'),
    'configureslpgbts':  ('Slave lpGBTs', 'Configure slave lpGBTs'),
    'resetvfes':         ('VFE reset',    'Reset VFEs'),
    'aligndtus':         ('DTU align',    'Align DTUs (bit slips)'),
    'optimizevrefs':     ('Vref tuning',  'Optimise VFE reference voltages'),
    'optimizepedestals': ('Pedestals',    'Calibrate ADCs and optimise pedestals'),
    'launchprbstest':    ('PRBS test',    'PRBS link test'),
}


def test_label(test):
    """Short display name of a test (the real name if it has none)."""
    return TEST_LABELS.get((test or '').lower(), (test,))[0]


def test_tooltip(test):
    """'Long description (real_name)' for tooltips."""
    label = TEST_LABELS.get((test or '').lower())
    return f'{label[1]} ({test})' if label else (test or '')


def fmt_duration(delta):
    """timedelta -> zero-padded HH:MM:SS, so it also sorts correctly as text."""
    h, rest = divmod(int(delta.total_seconds()), 3600)
    return f'{h:02d}:{rest // 60:02d}:{rest % 60:02d}'


def run_status(running, verdicts):
    """Overall run verdict from the matrix cells. BAD wins over everything else."""
    if 'BAD' in verdicts:
        return 'BAD'
    if running:
        return 'RUNNING'
    if 'MISSING' in verdicts:
        return 'INCOMPLETE'
    if all(v == 'GOOD' for v in verdicts):
        return 'GOOD'
    return 'DONE'    # every test ran, but some have no selection criterion yet


def matrix_key(test_name, func_name):
    """Matrix column an entry belongs to: its test name if that is a column, else its func_name."""
    test = (test_name or '').lower()
    return test if test in MATRIX_TESTS else (func_name or '').lower()


def combine(entries):
    """Entries of one test in one run, oldest first -> (verdict, repeats, tooltip)."""
    byFunc = defaultdict(list)
    for e in entries:
        byFunc[e['func_name']].append(e)
    latest = [done[-1] for done in byFunc.values()]
    verdicts = [e['verdict'] or 'DONE' for e in latest]
    verdict = 'BAD' if 'BAD' in verdicts else 'GOOD' if all(v == 'GOOD' for v in verdicts) else 'DONE'
    repeats = max(len(done) for done in byFunc.values())
    tip = ' · '.join(f"{e['func_name']}: {v} ({e['summary'][:80]})" for e, v in zip(latest, verdicts))
    return verdict, repeats, f"latest {latest[-1]['timestamp']} · {tip}"


def load_data():
    """Read runs (one matrix row each), entries and bad messages. 'id' is the (unique, string) grid row id."""
    session.expire_all()
    entries = []
    for e in session.execute(select(Entry)).scalars():
        verdict, summary, links = evaluate(e.func_name, e.result)
        entries.append({'id': f'{e.run_number}-{e.entry_id}', 'run_number': e.run_number,
                        'entry_id': e.entry_id, 'test_name': e.test.name,
                        'test_description': e.test.description, 'func_name': e.func_name,
                        'key': matrix_key(e.test.name, e.func_name),
                        'verdict': verdict, 'summary': summary, 'links': links, 'raw': e.result,
                        'timestamp': fmt_time(e.test_timestamp)})

    byRun = defaultdict(lambda: defaultdict(list))    # run -> matrix column -> entries, oldest first
    for e in sorted(entries, key=lambda e: (e['timestamp'], e['entry_id'])):
        byRun[e['run_number']][e['key']].append(e)

    runTypes = {k.run_key_id: k.tag for k in session.execute(select(RunKey)).scalars()}
    dqm = dqm_view.load_results()          # run -> calibration-run DQM result (PROTOTYPE)

    runs, calibRuns = [], []      # test runs (Test runs tab) and calibration runs (Pedestal runs tab)
    for r in session.execute(select(RunInfo)).scalars():
        start, stop = to_dt(r.starttime), to_dt(r.endtime)
        row = {'id': str(r.run_number), 'run_number': r.run_number, 'supermodule': r.sm,
               'location': r.location, 'starttime': fmt_time(r.starttime), 'endtime': fmt_time(r.endtime),
               'duration': fmt_duration(stop - start) if start and stop else '',
               'runtype': runTypes.get(r.run_key_id, '')}
        if row['runtype'] in dqm_config.RUN_TYPES:
            calibRuns.append(calib_row(row, dqm.get(r.run_number), stop is None))
            continue
        verdicts = {}
        for test in MATRIX_TESTS:
            done = byRun[r.run_number][test]
            if not done:
                verdicts[test] = 'MISSING'
                row[test], row[f'{test}__v'], row[f'{test}__tip'] = '', 'MISSING', 'Not run'
                continue
            v, repeats, tip = combine(done)
            verdicts[test] = v
            row[test] = v + (f' ×{repeats}' if repeats > 1 else '')
            row[f'{test}__v'] = v
            row[f'{test}__tip'] = tip
        row['status'] = run_status(stop is None, list(verdicts.values()))
        runs.append(row)

    nTests = len(session.execute(select(Test)).scalars().all())
    bad = [{'id': str(m.bad_message_id), 'received_at': fmt_time(m.received_at), 'topic': m.topic,
            'reason': m.reason, 'exception': m.exception, 'payload': m.payload}
           for m in session.execute(select(BadMessage)).scalars()] if hasBadMessages else []
    return runs, calibRuns, entries, nTests, bad


# Per-check columns of the calibration-run table: every (quantity, gain) of every calibration run type
CALIB_CHECKS = list(dict.fromkeys((q, g) for t in dqm_config.RUN_TYPES.values()
                                  for q, c in t['quantities'].items() for g in c['limits']))


def calib_row(row, d, running):
    """Row of the calibration-run table: verdict and bad-channel counts from the DQM result."""
    if d:
        row['status'] = d['verdict']
        row['n_bad'], row['n_known'] = d['n_bad'], d['n_known']
        for q, g in CALIB_CHECKS:
            row[f'chk_{q}_{g}'] = d['checks'].get((q, g), 0)
    else:
        row['status'] = 'RUNNING' if running else 'INCOMPLETE'      # not analysed yet
    return row


# ------------------------------------------------- grids, tiles and details views (used by the skins)

STATUS_CLASSES = {f'm-{s.lower()}': f"params.value === '{s}'"
                  for s in ['GOOD', 'BAD', 'DONE', 'RUNNING', 'INCOMPLETE']}


def test_column(test, header=None):
    return {'headerName': header or test_label(test), 'headerTooltip': test_tooltip(test), 'field': test, 'tooltipField': f'{test}__tip', 'minWidth': 92,
            'cellClass': 'm-cell', 'cellClassRules': {
                f'm-{s.lower()}': f"params.data['{test}__v'] === '{s}'" for s in ['GOOD', 'BAD', 'DONE']}}


# Start / stop shown short ('04 Dec 11:56'); the full timestamp is in the tooltip, sorting and search
SHORT_TIME = {'function': "params.value ? d3.timeFormat('%d %b %H:%M')(d3.timeParse('%Y-%m-%d %H:%M:%S')(params.value)) : ''"}


def time_column(name, field):
    return {'headerName': name, 'field': field, 'valueFormatter': SHORT_TIME, 'tooltipField': field,
            'minWidth': 112, 'maxWidth': 130}


# Narrow columns: the matrix should fit a 1440 px wide window without scrolling sideways
RUN_COLUMNS = [
    {'headerName': 'Run #', 'field': 'run_number', 'sort': 'desc', 'pinned': 'left', 'minWidth': 76, 'maxWidth': 90},
    {'headerName': 'Run status', 'field': 'status', 'pinned': 'left', 'minWidth': 108, 'maxWidth': 120,
     'cellClass': 'm-cell', 'cellClassRules': STATUS_CLASSES},
    {'headerName': 'Run type', 'field': 'runtype', 'minWidth': 82, 'maxWidth': 110},
    {'headerName': 'SM', 'field': 'supermodule', 'minWidth': 56, 'maxWidth': 70},
    time_column('Start', 'starttime'),
    time_column('Stop', 'endtime'),
    {'headerName': 'Duration', 'field': 'duration', 'minWidth': 84, 'maxWidth': 100, 'type': 'rightAligned'},
]

matrixColumns = RUN_COLUMNS + [test_column(t) for t in MATRIX_TESTS]

calibColumns = [dict(c, headerName='Verdict') if c['field'] == 'status' else c for c in RUN_COLUMNS] + [
    {'headerName': 'Bad channels', 'field': 'n_bad', 'maxWidth': 130, 'type': 'rightAligned',
     'cellClassRules': {'cell-bad': 'params.value > 0'}},
    {'headerName': 'Known', 'field': 'n_known', 'maxWidth': 100, 'type': 'rightAligned'},
] + [{'headerName': f'{q} {g}', 'field': f'chk_{q}_{g}', 'maxWidth': 120, 'type': 'rightAligned',
      'headerTooltip': f'New bad channels failing the {q} {g} limits',
      'cellClassRules': {'cell-bad': 'params.value > 0'}} for q, g in CALIB_CHECKS]


# Messages the logger could not store; hover a cell to read long text in full
badColumns = [
    {'headerName': 'Received', 'field': 'received_at', 'sort': 'desc', 'minWidth': 170, 'maxWidth': 190},
    {'headerName': 'Topic', 'field': 'topic', 'tooltipField': 'topic'},
    {'headerName': 'Reason', 'field': 'reason', 'tooltipField': 'reason', 'flex': 2},
    {'headerName': 'Exception', 'field': 'exception', 'tooltipField': 'exception', 'flex': 2},
    {'headerName': 'Payload', 'field': 'payload', 'tooltipField': 'payload', 'flex': 3},
]


def grid(grid_id, columnDefs, height='520px', **options):
    return dag.AgGrid(
        id=grid_id, rowData=[], columnDefs=columnDefs, getRowId='params.data.id',
        defaultColDef={'sortable': True, 'filter': True, 'resizable': True, 'flex': 1, 'minWidth': 80,
                       'wrapHeaderText': True, 'autoHeaderHeight': True},
        dashGridOptions={'pagination': True, 'paginationPageSize': 25, 'animateRows': True,
                         'tooltipShowDelay': 300, **options},
        className='ag-theme-alpine', style={'height': height, 'width': '100%'})


def kpi(label, value_id):
    return html.Div(className='kpi', children=[
        html.Div(label, className='kpi-label'),
        html.Div('–', id=value_id, className='kpi-value')])


VERDICT_CLASS = {'GOOD': 'cell-ok', 'BAD': 'cell-bad'}


def details_view(e):
    """Panel for one test entry: verdict line plus per-link table or raw result."""
    head = html.P([html.Span(e['verdict'] or 'DONE', className=VERDICT_CLASS.get(e['verdict'], '')),
                   f"  ·  Run {e['run_number']}  ·  {e['func_name']}  ·  entry {e['entry_id']}  ·  {e['timestamp']}  ·  {e['summary']}"])
    if not e['links']:
        return html.Div([head, html.Pre(e['raw'], className='raw')], className='entry')
    # PRBS rows are per link; the other checks in criteria.py give tower / item / value rows
    if 'link' in e['links'][0]:
        cols, keys = ['Tower', 'Link', 'Errors', 'End time', 'Status', 'Note'], ['tower', 'link', 'errors', 'end_time']
    else:
        cols, keys = ['Tower', 'Item', 'Value', 'Status', 'Note'], ['tower', 'item', 'value']
    shown = lambda v: '' if v is None else '(empty)' if v == '' else str(v)
    rows = [html.Tr([html.Td(shown(l[k])) for k in keys] +
                    [html.Td(l['status'], className='cell-ok' if l['status'] == 'GOOD' else 'cell-bad'),
                     html.Td(l['note'])])
            for l in e['links']]
    return html.Div([head, html.Table([html.Thead(html.Tr([html.Th(c) for c in cols])), html.Tbody(rows)],
                                      className='details')], className='entry')


def run_overview(run, entries):
    """Panel for a whole run: one line per entry, newest first (all tests, also those not in the matrix)."""
    if not entries:
        return html.P(f'Run {run} has no test entries.', className='hint')
    cols = ['Entry', 'Timestamp', 'Function', 'Test', 'Verdict', 'Result']
    rows = [html.Tr([html.Td(e['entry_id']), html.Td(e['timestamp']), html.Td(e['func_name']),
                     html.Td(test_label(e['test_name']), title=test_tooltip(e['test_name'])),
                     html.Td(e['verdict'] or 'DONE', className=VERDICT_CLASS.get(e['verdict'], '')),
                     html.Td(e['summary'][:160])])
            for e in sorted(entries, key=lambda e: (e['timestamp'], e['entry_id']), reverse=True)]
    return [html.P(f'Run {run}  ·  {len(entries)} entries  ·  click a test cell for its full results'),
            html.Table([html.Thead(html.Tr([html.Th(c) for c in cols])), html.Tbody(rows)], className='details')]


def card(head, body):
    return html.Div(className='card', children=[html.Div(head, className='card-head'), body])


AUTO_REFRESH_S = 15             # the page reloads the data from the database this often (seconds)

# Style of the refresh progress bar; use_skin adds it to every skin (skins may restyle it)
REFRESH_CSS = '''
/* refresh progress: thin bar along the bottom of the top bar, fills until the next reload */
.refresh-prog { position:absolute; left:0; bottom:-1px; height:2px; width:100%; background:var(--accent);
                opacity:.75; transform-origin:left; transform:scaleX(0); pointer-events:none; }
.refresh-prog.a { animation:refresh-a var(--refresh) linear forwards; }
.refresh-prog.b { animation:refresh-b var(--refresh) linear forwards; }
@keyframes refresh-a { from { transform:scaleX(0); } to { transform:scaleX(1); } }
@keyframes refresh-b { from { transform:scaleX(0); } to { transform:scaleX(1); } }   /* same; switching names restarts it */
'''


def refresh_bar():
    """Progress bar of the time left to the next automatic reload (put it inside the top bar)."""
    return html.Div(id='refresh-prog', className='refresh-prog', style={'--refresh': f'{AUTO_REFRESH_S}s'},
                    title=f'Next reload from the database (every {AUTO_REFRESH_S} s)')



# ----------------------------------------------------------------- the app

dashApp = Dash(__name__, title='ECAL Run DB')
dqm_view.init(dashApp, session, args.dqm_dir, hasDqm)
_INDEX = dashApp.index_string         # Dash's page template, before any skin touches it


def use_skin(css, layout, title='ECAL Run DB', script=''):
    """Put a skin on the app: its stylesheet, its layout and optional <script> html (added before Dash's config)."""
    dashApp.title = title
    dashApp.index_string = (_INDEX.replace('{%css%}', '{%css%}<style>' + css + '</style><style>' + REFRESH_CSS
                                           + '</style>' + dqm_view.HEAD)
                            .replace('{%config%}', script + '{%config%}'))
    dashApp.layout = layout


_theme = {'on': False}


def theme_button():
    """Opt-in dark/light theme for a skin. Call it once from the skin; its layout then needs
    dcc.Store(id='theme-pref', storage_type='local', data='auto'), the theme-store and a button id='theme-btn'.
    Follows the system setting ('auto') until the button is clicked; then the choice is remembered in the
    browser. Sets data-theme='light'/'dark' on <html>, for the skin's CSS."""
    if _theme['on']:
        return
    _theme['on'] = True
    clientside_callback(
        """
        function(n, pref) {
            const clicked = dash_clientside.callback_context.triggered.some(t => t.prop_id.startsWith('theme-btn'));
            const system = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
            let theme = (pref === 'dark' || pref === 'light') ? pref : system;
            if (clicked) { theme = theme === 'dark' ? 'light' : 'dark'; pref = theme; }
            document.documentElement.setAttribute('data-theme', theme);
            return [pref || 'auto', theme, theme === 'dark' ? 'Light mode' : 'Dark mode'];
        }
        """,
        Output('theme-pref', 'data'),
        Output('theme-store', 'data'),
        Output('theme-btn', 'children'),
        Input('theme-btn', 'n_clicks'),
        Input('theme-pref', 'data'),
    )


def run(debug=True):
    dashApp.run(debug=debug, use_reloader=False, port=args.port)


# --------------------------------------------------------------- callbacks

@callback(
    Output('matrix-grid', 'rowData'),
    Output('calib-grid', 'rowData'),
    Output('entries-store', 'data'),
    Output('kpi-runs', 'children'),
    Output('kpi-good', 'children'),
    Output('kpi-badruns', 'children'),
    Output('kpi-open', 'children'),
    Output('kpi-latest', 'children'),
    Output('bad-grid', 'rowData'),
    Output('kpi-bad', 'children'),
    Output('last-updated', 'children'),
    Input('refresh-btn', 'n_clicks'),
    Input('auto-refresh', 'n_intervals'),
)
def refresh(*_):
    """Runs on page load, on every Refresh click and every AUTO_REFRESH_S seconds."""
    runs, calibRuns, entries, nTests, bad = load_data()
    allRuns = runs + calibRuns
    count = lambda *s: sum(r['status'] in s for r in allRuns)
    latest = max((r['run_number'] for r in allRuns), default='–')
    stamp = datetime.datetime.now().strftime('Updated %H:%M:%S')
    return (runs, calibRuns, entries, len(allRuns), count('GOOD'), count('BAD'), count('RUNNING', 'INCOMPLETE'),
            latest, bad, len(bad), stamp)


@callback(
    Output('details', 'children'),
    Output('details-title', 'children'),
    Input('matrix-grid', 'cellClicked'),
    State('entries-store', 'data'),
    prevent_initial_call=True,
)
def show_details(cell, entries):
    """Test cell -> every entry of that test in the run (newest first); other cell -> run overview."""
    if not cell or cell.get('rowId') is None:
        return 'Nothing selected.', 'Details'
    run = int(cell['rowId'])
    inRun = [e for e in entries or [] if e['run_number'] == run]
    test = cell.get('colId')
    if test not in MATRIX_TESTS:
        return run_overview(run, inRun), f'Details · Run {run}'
    done = sorted((e for e in inRun if e['key'] == test),
                  key=lambda e: (e['timestamp'], e['entry_id']), reverse=True)
    title = f'Details · Run {run} · {test_label(test)} ({test})'
    if not done:
        return html.P(f'{test} did not run in run {run}.', className='hint'), title
    return [details_view(e) for e in done], title


@callback(Output('matrix-grid', 'dashGridOptions'), Input('search', 'value'), prevent_initial_call=True)
def search_runs(text):
    options = Patch()
    options['quickFilterText'] = text or ''
    return options


@callback(Output('calib-grid', 'dashGridOptions'), Input('calib-search', 'value'), prevent_initial_call=True)
def search_calib_runs(text):
    options = Patch()
    options['quickFilterText'] = text or ''
    return options


# Refresh progress bar, in the browser. It restarts on every automatic reload; the Refresh button also
# restarts the timer (changing the interval by 1 ms makes dcc.Interval start counting again).
clientside_callback(
    """
    function(n, clicks, interval) {
        const clicked = dash_clientside.callback_context.triggered.some(t => t.prop_id.startsWith('refresh-btn'));
        window.__refreshFlip = !window.__refreshFlip;
        const cls = 'refresh-prog ' + (window.__refreshFlip ? 'a' : 'b');
        return [cls, clicked ? (interval %% 2 ? interval - 1 : interval + 1) : dash_clientside.no_update];
    }
    """.replace('%%', '%'),
    Output('refresh-prog', 'className'),
    Output('auto-refresh', 'interval'),
    Input('auto-refresh', 'n_intervals'),
    Input('refresh-btn', 'n_clicks'),
    State('auto-refresh', 'interval'),
)


if __name__ == '__main__':
    print('dash_display.py is the base of the dashboard and has no page of its own. Run a skin instead:\n'
          '    python3 dash_display_indigo.py   (standard)\n'
          '    python3 dash_display_drawer.py   (details in a side drawer)\n'
          '    python3 dash_display_lcars.py    (LCARS look)')

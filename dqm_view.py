"""PROTOTYPE DQM view for calibration runs (pedestal now; test pulse, laser, cosmic later).

Shown in the calibration-run tab, under the run table, when a run with a DQM result is clicked:
  - header with verdict and bad / known channel counts
  - quality map (eta x phi; green good, red bad, dark red known problematic), click a crystal for its values
  - bad-channel table
  - per quantity and gain: 1D distribution over crystals and 2D eta-phi map, drawn with JSROOT

Plot data comes from the run's summary file (dqm_analysis.write_summary), served at /dqm/<run>/summary.json.
JSROOT is loaded in the browser from JSROOT_URL (set ECAL_JSROOT_URL to use a local copy).
"""
import json
import os
import pathlib

import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, callback, clientside_callback, no_update
from flask import abort, send_from_directory
from sqlalchemy import select, func

import dqm_config as cfg
from dqm_tables import DqmResult, DqmBadChannel

JSROOT_URL = os.environ.get('ECAL_JSROOT_URL', 'https://root.cern/js/latest/modules/main.mjs')

# Plot slots: 1D + 2D for every (quantity, gain) of the largest run type
N_SLOTS = 2 * max(len(t['quantities']) * len(cfg.GAINS) for t in cfg.RUN_TYPES.values())

_state = {'session': None, 'dir': pathlib.Path(cfg.DQM_DIR), 'enabled': False, 'cache': {}}

HEAD = f'''
<script type="module">
  import * as JSROOT from '{JSROOT_URL}';
  window.JSROOT = JSROOT;
</script>
<style>
.dqm-top {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:14px; margin-bottom:12px; }}
@media (max-width:1200px) {{ .dqm-top {{ grid-template-columns:minmax(0,1fr); }} }}
.dqm-plots {{ display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; }}
@media (max-width:1200px) {{ .dqm-plots {{ grid-template-columns:repeat(2, minmax(0,1fr)); }} }}
.dqm-slot {{ height:250px; background:#fff; border-radius:6px; overflow:hidden; }}
.dqm-xtal {{ margin:6px 0 12px; }}
.known-row {{ color:#7f1d1d; }}
</style>
'''


def init(app, session, dqm_dir, enabled):
    """Connect the view to the dashboard: database session, summary-file folder, data route."""
    _state.update(session=session, dir=pathlib.Path(dqm_dir), enabled=enabled)

    @app.server.route('/dqm/<int:run>/summary.json')
    def dqm_summary(run):
        res = _state['session'].get(DqmResult, run) if _state['enabled'] else None
        if res is None:
            abort(404)
        return send_from_directory(_state['dir'].absolute(), res.summary_file, max_age=0)


def load_results():
    """run_number -> DQM result with new-bad-channel counts per (quantity, gain), for the run table."""
    if not _state['enabled']:
        return {}
    s = _state['session']
    checks = {}
    for run, q, g, n in s.execute(select(DqmBadChannel.run_number, DqmBadChannel.quantity, DqmBadChannel.gain,
                                         func.count()).where(DqmBadChannel.known == False)   # noqa: E712
                                  .group_by(DqmBadChannel.run_number, DqmBadChannel.quantity, DqmBadChannel.gain)):
        checks.setdefault(run, {})[(q, g)] = n
    return {r.run_number: {'run_type': r.run_type, 'verdict': r.verdict, 'n_bad': r.n_bad, 'n_known': r.n_known,
                           'checks': checks.get(r.run_number, {})}
            for r in s.execute(select(DqmResult)).scalars()}


def _summary(res):
    """Parsed summary file of a result, cached until the file changes."""
    path = _state['dir'] / res.summary_file
    mtime = path.stat().st_mtime
    cached = _state['cache'].get(path)
    if cached is None or cached[0] != mtime:
        cached = (mtime, json.loads(path.read_text()))
        _state['cache'][path] = cached
    return cached[1]


# ------------------------------------------------------------------ layout

badChannelColumns = [
    {'headerName': 'Xtal', 'field': 'xtal', 'maxWidth': 80},
    {'headerName': 'TT', 'field': 'tower', 'maxWidth': 70},
    {'headerName': 'iη', 'field': 'ieta', 'maxWidth': 70},
    {'headerName': 'iφ', 'field': 'iphi', 'maxWidth': 70},
    {'headerName': 'Gain', 'field': 'gain', 'maxWidth': 80},
    {'headerName': 'Qty', 'field': 'quantity', 'maxWidth': 80},
    {'headerName': 'Value', 'field': 'value', 'maxWidth': 90, 'type': 'rightAligned'},
    {'headerName': 'Reason', 'field': 'reason', 'tooltipField': 'reason'},
    {'headerName': 'Known', 'field': 'known_txt', 'maxWidth': 85,
     'cellClassRules': {'cell-bad': "params.value === 'no'"}},
]


def _bad_grid(grid):
    """Bad-channel table. Fixed one-line headers: auto header heights are measured wrongly while the
    panel is still hidden, which pushes the first row under the header."""
    g = grid('dqm-bad-grid', badChannelColumns, height='300px', rowClassRules={'known-row': 'params.data.known'})
    g.defaultColDef = {**g.defaultColDef, 'wrapHeaderText': False, 'autoHeaderHeight': False, 'minWidth': 60}
    return g


def panel(grid, card):
    """The DQM panel; grid() and card() are the dashboard's own builders, so it matches its style."""
    return html.Div(id='dqm-panel', className='mb', style={'display': 'none'}, children=card(
        [html.H2('Run DQM', id='dqm-title'),
         html.Span('Click a crystal in the quality map for its values', className='hint')],
        html.Div([
            dcc.Store(id='dqm-request'), dcc.Store(id='dqm-drawn'),
            html.Div(className='dqm-top', children=[
                dcc.Graph(id='dqm-quality', config={'displayModeBar': False}, style={'height': '300px'}),
                _bad_grid(grid),
            ]),
            html.Div(id='dqm-xtal', className='hint dqm-xtal'),
            html.Div(className='dqm-plots', children=[
                html.Div(id=f'dqm-slot-{i}', className='dqm-slot') for i in range(N_SLOTS)]),
        ])))


def quality_figure(summary, dark=False):
    nEta, nPhi = summary['geometry']['n_eta'], summary['geometry']['n_phi']
    q = summary['quality']
    z = [[q[cfg.xtal_index(ieta, iphi)] for ieta in range(1, nEta + 1)] for iphi in range(1, nPhi + 1)]
    custom = [[[cfg.xtal_index(ieta, iphi), cfg.tower_of(cfg.xtal_index(ieta, iphi))]
               for ieta in range(1, nEta + 1)] for iphi in range(1, nPhi + 1)]
    fig = go.Figure(go.Heatmap(
        z=z, x=list(range(1, nEta + 1)), y=list(range(1, nPhi + 1)), customdata=custom, zmin=-0.5, zmax=2.5,
        colorscale=[[0, '#16a34a'], [1 / 3, '#16a34a'], [1 / 3, '#dc2626'], [2 / 3, '#dc2626'],
                    [2 / 3, '#7f1d1d'], [1, '#7f1d1d']], xgap=1, ygap=1,
        colorbar={'tickvals': [0, 1, 2], 'ticktext': ['Good', 'Bad', 'Known'], 'thickness': 12, 'len': 0.9},
        hovertemplate='iη %{x}, iφ %{y}<br>crystal %{customdata[0]}, TT %{customdata[1]}<extra></extra>'))
    size = summary['geometry']['tower_size']
    for xb in range(size, nEta, size):               # trigger-tower boundaries
        fig.add_vline(x=xb + 0.5, line_width=1, line_color='#94a3b8')
    for yb in range(size, nPhi, size):
        fig.add_hline(y=yb + 0.5, line_width=1, line_color='#94a3b8')
    fig.update_layout(margin={'l': 40, 'r': 10, 't': 30, 'b': 35}, title={'text': 'Quality map', 'font': {'size': 13}},
                      xaxis={'title': 'iη', 'dtick': 5}, yaxis={'title': 'iφ', 'dtick': 5},
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      font={'size': 11, 'color': '#e6eaf0' if dark else '#1b2430'})
    return fig


# --------------------------------------------------------------- callbacks

HIDDEN = {'display': 'none'}


@callback(
    Output('dqm-panel', 'style'),
    Output('dqm-title', 'children'),
    Output('dqm-quality', 'figure'),
    Output('dqm-bad-grid', 'rowData'),
    Output('dqm-request', 'data'),
    Output('dqm-xtal', 'children'),
    Input('calib-grid', 'cellClicked'),
    State('theme-store', 'data'),
    prevent_initial_call=True,
)
def show_dqm(cell, theme):
    """Clicked run has a DQM result -> fill the panel; otherwise hide it."""
    if not _state['enabled'] or not cell or cell.get('rowId') is None:
        return HIDDEN, no_update, no_update, no_update, no_update, no_update
    run = int(cell['rowId'])
    res = _state['session'].get(DqmResult, run)
    if res is None:
        return HIDDEN, no_update, no_update, no_update, no_update, no_update
    summary = _summary(res)
    bad = [{'id': str(b.id), 'xtal': b.xtal, 'tower': b.tower, 'ieta': b.ieta, 'iphi': b.iphi, 'gain': b.gain,
            'quantity': b.quantity, 'value': b.value, 'reason': b.reason, 'known': b.known,
            'known_txt': 'yes' if b.known else 'no'}
           for b in _state['session'].execute(select(DqmBadChannel).where(DqmBadChannel.run_number == run)).scalars()]
    bad.sort(key=lambda b: (b['known'], b['tower'], b['xtal']))      # new problems first
    title = (f"{cfg.RUN_TYPES.get(res.run_type, {}).get('title', res.run_type)} run {run} · SM {summary['sm']} · "
             f"{res.verdict} · {res.n_bad} bad, {res.n_known} known of {cfg.N_XTAL} crystals")
    request = {'run': run, 'url': f'/dqm/{run}/summary.json', 'slots': N_SLOTS,
               'titles': {q: c['title'] for q, c in cfg.RUN_TYPES[res.run_type]['quantities'].items()},
               'units': {q: c['unit'] for q, c in cfg.RUN_TYPES[res.run_type]['quantities'].items()}}
    return {}, title, quality_figure(summary, theme == 'dark'), bad, request, ''


@callback(
    Output('dqm-xtal', 'children', allow_duplicate=True),
    Input('dqm-quality', 'clickData'),
    State('dqm-request', 'data'),
    prevent_initial_call=True,
)
def show_crystal(click, request):
    """Values of the clicked crystal in every quantity and gain."""
    if not click or not request:
        return no_update
    summary = _summary(_state['session'].get(DqmResult, request['run']))
    p = click['points'][0]
    ieta, iphi = int(p['x']), int(p['y'])
    x = cfg.xtal_index(ieta, iphi)
    parts = [f'{q} {g} = {vals[x]}' for q, gains in summary['values'].items() for g, vals in gains.items()]
    known = summary['known'].get(str(x))
    status = ['Good', 'Bad', 'Known problematic'][summary['quality'][x]] + (f' ({known})' if known else '')
    sm = str(summary['sm'])
    dbId = f' · id_crystal {cfg.crystal_id(sm, x)}' if sm.isdigit() else ''    # as in the CERN crystal table
    return f'Crystal {x}{dbId} · TT {cfg.tower_of(x)} · iη {ieta}, iφ {iphi} · {status} · ' + ' · '.join(parts)


# Draw the 1D and 2D JSROOT plots in the browser from the run's summary file
clientside_callback(
    """
    function(req, tab) {
        // Plots live in the calibration tab: draw when a run is picked, and again when the tab is shown
        // (switching tabs removes the plot elements, the request stays)
        if (!req || tab !== 'calib') return window.dash_clientside.no_update;
        const draw = async () => {
            for (let i = 0; !window.JSROOT && i < 100; i++) await new Promise(r => setTimeout(r, 100));
            for (let i = 0; !document.getElementById('dqm-slot-0') && i < 50; i++) await new Promise(r => setTimeout(r, 100));
            const J = window.JSROOT;
            const info = document.getElementById('dqm-xtal');
            if (!J) { info.innerText = 'JSROOT could not be loaded - check the network or ECAL_JSROOT_URL'; return; }
            const data = await (await fetch(req.url)).json();
            const nEta = data.geometry.n_eta, nPhi = data.geometry.n_phi;
            let slot = 0;
            for (const q of Object.keys(data.values)) {
                for (const g of Object.keys(data.values[q])) {
                    const vals = data.values[q][g], lim = data.limits[q][g];
                    const name = `${req.titles[q] || q} ${g}`, unit = req.units[q] || '';
                    // 1D: distribution over crystals, with the allowed range as dashed red lines
                    let lo = Math.min(lim[0], ...vals), hi = Math.max(lim[1], ...vals);
                    const pad = 0.05 * (hi - lo || 1); lo -= pad; hi += pad;
                    const nb = 100, h = J.createHistogram('TH1F', nb);
                    h.fName = `h_${q}_${g}`; h.fTitle = `${name} (allowed ${lim[0]} - ${lim[1]})`;
                    h.fXaxis.fXmin = lo; h.fXaxis.fXmax = hi; h.fXaxis.fTitle = unit;
                    h.fYaxis.fTitle = `Crystals / ${Number(((hi - lo) / nb).toPrecision(2))} ${unit}`.trim();  // per bin
                    for (const v of vals) h.fArray[Math.min(nb - 1, Math.max(0, Math.floor((v - lo) / (hi - lo) * nb))) + 1] += 1;
                    h.fEntries = vals.length; h.fLineColor = 4; h.fFillColor = 38;
                    const d1 = document.getElementById(`dqm-slot-${slot++}`);
                    d1.style.display = ''; J.cleanup(d1);
                    await J.draw(d1, h, 'hist;logy');
                    const top = Math.max(...h.fArray) * 2;
                    for (const x of lim) {
                        const l = J.create('TLine');
                        Object.assign(l, {fX1: x, fX2: x, fY1: 0.5, fY2: top, fLineColor: 2, fLineStyle: 2, fLineWidth: 2});
                        await J.draw(d1, l, '');
                    }
                    // 2D: eta-phi map, colour range = allowed range (outside values saturate or stay white)
                    const h2 = J.createHistogram('TH2F', nEta, nPhi);
                    h2.fName = `m_${q}_${g}`; h2.fTitle = `${name} [${unit}]`;
                    Object.assign(h2.fXaxis, {fXmin: 0.5, fXmax: nEta + 0.5, fTitle: 'i#eta'});
                    Object.assign(h2.fYaxis, {fXmin: 0.5, fXmax: nPhi + 0.5, fTitle: 'i#phi'});
                    vals.forEach((v, k) => { h2.fArray[(k % nEta + 1) + (nEta + 2) * (Math.floor(k / nEta) + 1)] = v; });  // k = (iphi-1)*nEta + (ieta-1)
                    h2.fEntries = vals.length; h2.fMinimum = lim[0]; h2.fMaximum = lim[1];
                    const d2 = document.getElementById(`dqm-slot-${slot++}`);
                    d2.style.display = ''; J.cleanup(d2);
                    await J.draw(d2, h2, 'colz');
                }
            }
            for (; slot < req.slots; slot++) {          // hide slots this run type does not use
                const d = document.getElementById(`dqm-slot-${slot}`);
                J.cleanup(d); d.style.display = 'none';
            }
        };
        draw().catch(e => { document.getElementById('dqm-xtal').innerText = 'Plot error: ' + e; });
        return Date.now();
    }
    """,
    Output('dqm-drawn', 'data'),
    Input('dqm-request', 'data'),
    Input('tabs', 'value'),
)

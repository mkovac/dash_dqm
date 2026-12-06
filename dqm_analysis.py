"""PROTOTYPE DQM analysis step: per-crystal values -> quality, bad-channel list, verdict, stored results.

The real job would first compute the per-crystal values from raw data (for a pedestal run: mean and RMS
over the 16 samples, per gain). Everything after that is here and is the same for every run type in
dqm_config.RUN_TYPES:

    values = {'mean': {'G1': [...1700], 'G10': [...]}, 'rms': {...}}
    analyse_and_store(session, run_number, 'pedestal', sm, values, known)
"""
import datetime
import json
import pathlib

from sqlalchemy import delete

import dqm_config as cfg
from dqm_tables import DqmResult, DqmBadChannel


def analyse(run_type, values, known):
    """-> (quality per crystal, list of failed checks, n_bad, n_known, verdict).

    known: {xtal: status} of known problematic channels in this supermodule.
    """
    quantities = cfg.RUN_TYPES[run_type]['quantities']
    quality = [cfg.KNOWN if x in known else cfg.GOOD for x in range(cfg.N_XTAL)]
    failed = []
    for q, qcfg in quantities.items():
        for gain, (lo, hi) in qcfg['limits'].items():
            for x, v in enumerate(values[q][gain]):
                if lo <= v <= hi:
                    continue
                if quality[x] == cfg.GOOD:
                    quality[x] = cfg.BAD
                ieta, iphi = cfg.xtal_position(x)
                failed.append({'xtal': x, 'tower': cfg.tower_of(x), 'ieta': ieta, 'iphi': iphi,
                               'gain': gain, 'quantity': q, 'value': round(v, 3),
                               'reason': f"{'below' if v < lo else 'above'} {lo if v < lo else hi}",
                               'known': x in known})
    nBad = sum(q == cfg.BAD for q in quality)
    nKnown = sum(q == cfg.KNOWN for q in quality)
    verdict = 'BAD' if nBad > cfg.MAX_NEW_BAD_CHANNELS else 'GOOD'
    return quality, failed, nBad, nKnown, verdict


def write_summary(run_number, run_type, sm, values, quality, known, out_dir=cfg.DQM_DIR):
    """Plot data for the dashboard: one JSON file per run. -> file name inside out_dir."""
    name = f'run_{run_number:06d}_{run_type}.json'
    limits = {q: c['limits'] for q, c in cfg.RUN_TYPES[run_type]['quantities'].items()}
    summary = {'run_number': run_number, 'run_type': run_type, 'sm': sm,
               'geometry': {'n_eta': cfg.N_ETA, 'n_phi': cfg.N_PHI, 'tower_size': cfg.TOWER_SIZE,
                            'numbering': 'xtal = (iphi-1)*n_eta + (ieta-1)'},
               'limits': limits,
               'values': {q: {g: [round(v, 3) for v in vs] for g, vs in gv.items()} for q, gv in values.items()},
               'quality': quality,
               'known': {str(x): s for x, s in known.items()}}
    path = pathlib.Path(out_dir)
    path.mkdir(parents=True, exist_ok=True)
    (path / name).write_text(json.dumps(summary, separators=(',', ':')))
    return name


def analyse_and_store(session, run_number, run_type, sm, values, known, out_dir=cfg.DQM_DIR):
    """Analyse one run, write its summary file and (re)place its rows in the DQM tables."""
    quality, failed, nBad, nKnown, verdict = analyse(run_type, values, known)
    name = write_summary(run_number, run_type, sm, values, quality, known, out_dir)
    session.execute(delete(DqmBadChannel).where(DqmBadChannel.run_number == run_number))
    session.execute(delete(DqmResult).where(DqmResult.run_number == run_number))
    session.add(DqmResult(run_number=run_number, run_type=run_type, verdict=verdict, n_bad=nBad,
                          n_known=nKnown, summary_file=name, analysed_at=datetime.datetime.now()))
    for f in failed:
        session.add(DqmBadChannel(run_number=run_number, **f))
    # known channels that passed every check are still listed, so the table shows all of them
    failedKnown = {f['xtal'] for f in failed if f['known']}
    for x, status in known.items():
        if x not in failedKnown:
            ieta, iphi = cfg.xtal_position(x)
            session.add(DqmBadChannel(run_number=run_number, xtal=x, tower=cfg.tower_of(x), ieta=ieta, iphi=iphi,
                                      gain='–', quantity='–', value=0.0, reason=f'known: {status}', known=True))
    return verdict, nBad, nKnown

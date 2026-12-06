"""PROTOTYPE: add fake pedestal runs to a fake database and analyse them with dqm_analysis.

Adds pedestal runs (run_keys.tag = 'pedestal') after the existing runs, known problematic channels
per supermodule, and for each run the per-crystal pedestal mean and RMS in G1 and G10. The values
stand in for what the real analysis computes from raw data (16 samples x N events per crystal).

    python3 make_fake_db.py                         # test runs (recreates fake_test.db)
    python3 make_fake_pedestal.py -f fake_test.db   # + pedestal runs, dqm_data/*.json
    python3 dash_display_indigo.py -f fake_test.db
"""
import argparse
import datetime
import random

from sqlalchemy import create_engine, select, func

from logdb import Base, Session, RunKey, RunInfo
from dqm_tables import ChannelStatus
import dqm_analysis
import dqm_config as cfg

parser = argparse.ArgumentParser('Add fake pedestal runs to a fake database')
parser.add_argument('-f', '--db', default='fake_test.db', type=str, help='SQLite database to add to')
parser.add_argument('-n', '--runs', default=12, type=int, help='Number of pedestal runs')
parser.add_argument('-s', '--seed', default=2, type=int, help='Random seed')
args = parser.parse_args()
rng = random.Random(args.seed)

SMS = ['1', '2', '3']      # supermodules the pedestal runs are taken on
# Typical values per gain: (mean, spread of the means, typical RMS, spread of the RMS)
TYPICAL = {'G1': (20.0, 1.0, 0.9, 0.12), 'G10': (20.0, 1.5, 1.6, 0.2)}


def known_channels(sm):
    """A few problematic channels per supermodule that stay bad in every run."""
    r = random.Random(f'known-{sm}')
    return {x: r.choice(['dead', 'noisy']) for x in r.sample(range(cfg.N_XTAL), r.randint(2, 5))}


def tower_xtals(tower):
    return [x for x in range(cfg.N_XTAL) if cfg.tower_of(x) == tower]


def fake_values(sm, known):
    """Per-crystal pedestal mean and RMS for both gains, with a random selection of problems."""
    values = {'mean': {}, 'rms': {}}
    for g, (m, dm, r, dr) in TYPICAL.items():
        values['mean'][g] = [rng.gauss(m, dm) for _ in range(cfg.N_XTAL)]
        values['rms'][g] = [max(0.05, rng.gauss(r, dr)) for _ in range(cfg.N_XTAL)]

    def set_(x, q, g, v):
        values[q][g][x] = v

    for x, status in known.items():                    # known channels misbehave as before
        for g in cfg.GAINS:
            if status == 'dead':
                set_(x, 'mean', g, rng.uniform(0, 2)); set_(x, 'rms', g, rng.uniform(0, 0.1))
            else:
                set_(x, 'rms', g, values['rms'][g][x] * rng.uniform(2.5, 4))
    problem = rng.random()
    if problem < 0.25:                                   # one noisy crystal in G10
        set_(rng.randrange(cfg.N_XTAL), 'rms', 'G10', rng.uniform(3.5, 8))
    elif problem < 0.40:                                 # a whole noisy tower
        for x in tower_xtals(rng.randint(1, 68)):
            for g in cfg.GAINS:
                values['rms'][g][x] *= rng.uniform(1.8, 2.6)
    elif problem < 0.50:                                 # one VFE (5 crystals along phi, one eta row) shifted up
        ieta, iphi0 = rng.randint(1, cfg.N_ETA), rng.randrange(0, cfg.N_PHI, 5) + 1
        for iphi in range(iphi0, iphi0 + 5):
            for g in cfg.GAINS:
                values['mean'][g][cfg.xtal_index(ieta, iphi)] += rng.uniform(11, 15)
    elif problem < 0.58:                                 # a newly dead crystal
        x = rng.randrange(cfg.N_XTAL)
        for g in cfg.GAINS:
            set_(x, 'mean', g, rng.uniform(0, 2)); set_(x, 'rms', g, rng.uniform(0, 0.1))
    return values                                        # otherwise: a clean run


engine = create_engine(f'sqlite:///{args.db}')
Base.metadata.create_all(engine)       # adds the DQM tables if missing

with Session(engine) as s:
    key = s.execute(select(RunKey).where(RunKey.tag == 'pedestal')).scalar_one_or_none()
    if key is None:
        key = RunKey(run_key_id=(s.execute(select(func.max(RunKey.run_key_id))).scalar() or 0) + 1,
                     tag='pedestal', sequence='["pedestal"]', id_daq_config=2, db_time=datetime.datetime.now())
        s.add(key)
    for sm in SMS:
        if not s.execute(select(ChannelStatus).where(ChannelStatus.sm == sm)).first():
            for x, status in known_channels(sm).items():
                s.add(ChannelStatus(sm=sm, xtal=x, status=status, comment='fake known channel',
                                    since=datetime.datetime(2026, 1, 1)))
    s.flush()

    run = (s.execute(select(func.max(RunInfo.run_number))).scalar() or 0) + 1
    start = datetime.datetime.now().replace(microsecond=0) - datetime.timedelta(days=args.runs)
    for i in range(args.runs):
        sm = rng.choice(SMS)
        known = {c.xtal: c.status for c in s.execute(select(ChannelStatus).where(ChannelStatus.sm == sm)).scalars()}
        begin = start + datetime.timedelta(days=i, hours=rng.uniform(0, 8))
        s.add(RunInfo(run_number=run, run_key_id=key.run_key_id, id_daq_config=2, sm=sm, location='p5',
                      starttime=begin, endtime=begin + datetime.timedelta(minutes=rng.uniform(3, 9))))
        s.flush()
        verdict, nBad, nKnown = dqm_analysis.analyse_and_store(s, run, 'pedestal', sm, fake_values(sm, known), known)
        print(f'run {run}  SM {sm}  {verdict:4}  {nBad} bad, {nKnown} known')
        run += 1
    s.commit()

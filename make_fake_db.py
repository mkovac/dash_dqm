"""Create and fill a fake SQLite run database for testing the dashboards locally.

Uses the real table definitions from logdb.py and stores data the way the logger (logmsgHandler.py)
does: one entry per item in a message's results list, Entry.result = json.dumps(result), the test
looked up by name. Result formats follow the real BCP messages in sample_messages/. Values are random;
the failure variants marked GUESS below are invented, since no real failed message has been seen yet.
run_info rows are made up too: the logger does not create them (they must already exist).

    python3 make_fake_db.py                    # -> fake_test.db, 40 runs
    python3 make_fake_db.py -o my.db -n 100 -s 7
    python3 dash_display_indigo.py -f fake_test.db
"""
import argparse
import datetime
import json
import pathlib
import random

from sqlalchemy import create_engine

from logdb import Base, Session, Test, RunKey, RunInfo, Entry, BadMessage

parser = argparse.ArgumentParser('Fill a fake run database for local tests')
parser.add_argument('-o', '--out', default='fake_test.db', type=str, help='SQLite file to create (overwritten)')
parser.add_argument('-n', '--runs', default=40, type=int, help='Number of runs')
parser.add_argument('-s', '--seed', default=1, type=int, help='Random seed (same seed = same database)')
args = parser.parse_args()
rng = random.Random(args.seed)

# test_id -> (description, functions it sends, in order). Taken from the sample messages.
TESTS = {
    'configuremlpgbt':   ('Configure the master lpGBT',            ['configuremlpgbt']),
    'configureslpgbts':  ('Configure the slave lpGBTs',            ['configureslpgbts']),
    'resetvfes':         ('Reset the VFE boards',                  ['resetvfes']),
    'aligndtus':         ('Align the DTUs (bit slips)',            ['getbitslips']),
    'optimizevrefs':     ('Optimise the VFE reference voltages',   ['optimizevrefs']),      # from msggen.py; description GUESS
    'optimizepedestals': ('Calibrate ADCs and optimise pedestals', ['calibrateadcs', 'optimize_ped_rogue']),
    'launchprbstest':    ('PRBS test on all optical links',        ['launchprbstest']),
}
LOCATIONS = ['p5', '904']
TOWERS = [1, 2, 3, 4]          # towers a run can include (the sample run has [1])
N_BITSLIPS = 25                # getbitslips values per tower
N_VREFS = 25                   # optimizevrefs values per tower (msggen.py sends 25 x 9)
PUSM_READY = 19                # lpGBT PUSM status seen in the samples

# Share of runs with each kind of problem (the rest are clean)
P_ABORTED = 0.10      # sequence stops early (tests missing -> INCOMPLETE)
P_FAILURE = 0.25      # one function returns a failure variant
P_RETRY = 0.10        # one test is run twice (-> "×2" in the cell)


def chip_id(sm, tower, which):
    """Stable fake chip id per (SM, tower, chip), so the same hardware keeps its id across runs."""
    return format(random.Random(f'{sm}-{tower}-{which}').getrandbits(32), 'x')


def result_for(func, sm, towers, t, fail):
    """Result dict/str for one function, in the real format. fail=True gives a failure variant."""
    bad = rng.choice(towers) if fail else None     # the tower that fails
    
    if func == 'configuremlpgbt':
        # Criteria: good only if master_chip_id is a hex string that is not 0 or empty,
        # master_pusm_status is 19 and master_tclink_status is exactly 'TCLink status: 15,'.
        out = {}
        for tw in towers:
            r = {'master_chip_id': chip_id(sm, tw, 'master'), 'master_pusm_status': PUSM_READY,
                 'master_tclink_status': 'TCLink status: 15,'}
            if tw == bad:                                   # break one thing; the values used are GUESSES
                what = rng.choice(['chip_id', 'status', 'tclink'])
                if what == 'chip_id':
                    r['master_chip_id'] = rng.choice(['0', ''])
                elif what == 'status':
                    r['master_pusm_status'] = rng.choice([10, 18])
                else:
                    r['master_tclink_status'] = 'TCLink status: 0,'
            out[str(tw)] = r
        return out
    if func == 'configureslpgbts':
        # Criteria: good only if lpgbts_tclink_status is exactly 'TCLink status: 15,14,14,14,',
        # every slave[1-3]_chip_id is a hex string that is not 0 or empty, and every slave[1-3]_status is 19.
        out = {}
        for tw in towers:
            r = {'lpgbts_tclink_status': 'TCLink status: 15,14,14,14,'}
            for n in (1, 2, 3):
                r[f'slave{n}_chip_id'] = chip_id(sm, tw, f'slave{n}')
                r[f'slave{n}_status'] = PUSM_READY
            if tw == bad:                                   # break one thing; the values used are GUESSES
                n = rng.randint(1, 3)
                what = rng.choice(['tclink', 'chip_id', 'status'])
                if what == 'tclink':
                    r['lpgbts_tclink_status'] = 'TCLink status: 15,' + ','.join(
                        '0' if k == n else '14' for k in (1, 2, 3)) + ','
                elif what == 'chip_id':
                    r[f'slave{n}_chip_id'] = rng.choice(['0', ''])
                else:
                    r[f'slave{n}_status'] = rng.choice([10, 18])
            out[str(tw)] = r
        return out
    if func == 'resetvfes':
        # Criteria: 'success' is the only value written at the moment; anything else is an error.
        return {str(tw): rng.choice(['failed', 'error', '']) if tw == bad else 'success'          # failures GUESS
                for tw in towers}
    if func == 'calibrateadcs':
        # Criteria: per tower, 'success' is the only value written at the moment; anything else is an error.
        return {str(tw): rng.choice(['failed', 'error', '']) if tw == bad else 'success'          # failures GUESS
                for tw in towers}
    if func == 'getbitslips':
        # Criteria: a list of N_BITSLIPS (25) numbers, each 0..32. Particularly bad values:
        #   -1  words are not constant, possibly the PLL is not locked
        #   -9  words are constant, but no bit alignment found
        out = {}
        for tw in towers:
            v = [rng.randint(0, 32) for _ in range(N_BITSLIPS)]
            if tw == bad:
                what = rng.choice(['pll', 'align', 'align', 'length'])
                if what == 'pll':                           # PLL not locked: usually the whole tower (GUESS)
                    v = [-1] * N_BITSLIPS
                elif what == 'align':                       # one or a few channels without alignment (GUESS)
                    for i in rng.sample(range(N_BITSLIPS), rng.randint(1, 3)):
                        v[i] = -9
                else:                                       # wrong number of values (GUESS)
                    v = v[:N_BITSLIPS - 3]
            out[str(tw)] = v
        return out
    if func == 'optimizevrefs':
        # MADE-UP criteria (none given yet): a list of N_VREFS (25) numbers, each 1..14.
        # 0 or 15 is the end of the 4-bit range: the optimisation did not converge for that channel.
        # A negative value or a wrong number of values is also an error.
        out = {}
        for tw in towers:
            v = [min(14, max(1, round(rng.gauss(9, 0.8)))) for _ in range(N_VREFS)]
            if tw == bad:
                what = rng.choice(['edge', 'edge', 'negative', 'length'])
                if what == 'edge':                              # one channel stuck at the end of the range
                    v[rng.randrange(N_VREFS)] = rng.choice([0, 15])
                elif what == 'negative':                        # one channel not read back
                    v[rng.randrange(N_VREFS)] = -1
                else:                                           # wrong number of values
                    v = v[:N_VREFS - 3]
            out[str(tw)] = v
        return out
    if func == 'optimize_ped_rogue':
        # Criteria: per tower, 'DONE' is the only value written at the moment; anything else is an error.
        return {str(tw): rng.choice(['FAILED', 'ERROR', '']) if tw == bad else 'DONE'           # failures GUESS
                for tw in towers}
    if func == 'launchprbstest':
        # Criteria: per tower, a 'links' object with exactly the 4 sublinks '0'..'3', each with "errors": 0.
        # Anything else is an error.
        tws = {}
        for tw in towers:
            links, end = {}, t * 10**9 + rng.randint(0, 10**8)
            for link in range(4):
                end += rng.randint(195, 205) * 10**6          # links end ~0.2 s apart, in ns
                links[str(link)] = {'endTime': end, 'errors': 0}
            if tw == bad:                                     # break one thing; the values used are GUESSES
                link = str(rng.randint(0, 3))
                what = rng.choice(['errors', 'errors', 'errors', 'missing'])
                if what == 'errors':                          # bit errors on one sublink
                    links[link]['errors'] = rng.choice([1, 3, 17, 250])
                else:                                         # one sublink missing from the result
                    del links[link]
            tws[str(tw)] = {'links': links}
        return {'towers': tws}
    raise ValueError(func)



def stored(result):
    """Entry.result text, as logmsgHandler._store_entry writes it: json.dumps of the result (so "DONE" -> '"DONE"')."""
    return json.dumps(result)


def envelope(run, test, results, **changes):
    """A BCP message envelope like the samples, with optional changes (value None = key removed)."""
    m = {'location': 'p5', 'msg_id': 'BCP1', 'results': results, 'run_number': run, 'sm_id': 1,
         'test_id': test, 'tgid': 'test_tt', 'timestamp': 1784729395, 'towers': [1]}
    m.update(changes)
    return json.dumps({k: v for k, v in m.items() if v is not None})


def bad_message(run, unknown_run):
    """(payload, reason, run in the MQTT topic) for one way a message is rejected, with the reason text logmsgHandler produces."""
    item = {'func_name': 'resetvfes', 'result': {'1': 'success'}, 'timestamp': 1784729444}
    good = envelope(run, 'resetvfes', [item])
    cut = good[:rng.randint(40, len(good) - 10)]                                     # cut off in transit
    try:
        json.loads(cut)
    except json.JSONDecodeError as exc:
        cutReason = f'ValueError: Invalid JSON: {exc}'                               # as _parse_payload words it
    cases = [
        (cut, cutReason),
        (envelope(run, 'resetvfes', [item], towers=None),
         "ValueError: Missing envelope keys: ['towers']"),
        (envelope(run, 'resetvfes', item),
         "ValueError: 'results' must be a list"),
        (envelope(run, 'resetvfes', [{'func_name': 'resetvfes', 'result': {'1': 'success'}}]),
         "ValueError: Result at index 0 missing keys: ['timestamp']"),
        (envelope(run, 'getbitslips', [item]),                                       # func_name sent as test_id
         'ValueError: Unknown test_id: getbitslips'),
        (envelope(unknown_run, 'resetvfes', [item]),                                 # run not in run_info
         'IntegrityError: (oracledb.exceptions.IntegrityError) ORA-02291: integrity constraint '
         '(ECAL_P2UG_CONF_DEV.SYS_C00123456) violated - parent key not found'),      # GUESS at the exact text
    ]
    payload, reason = rng.choice(cases)
    return payload, reason, unknown_run if payload is cases[-1][0] else run


def fake_traceback(reason):
    """Stand-in for traceback.format_exc() as stored in BadMessage.exception."""
    return ('Traceback (most recent call last):\n'
            '  File "logmsgHandler.py", line 52, in handle_payload\n'
            '    self._process_message(message)\n'
            f'{reason}\n')


out = pathlib.Path(args.out)
if out.exists():
    out.unlink()
engine = create_engine(f'sqlite:///{out.absolute()}')
Base.metadata.create_all(engine)

with Session(engine) as s:
    
    testIds = {}
    for i, (name, (desc, _)) in enumerate(TESTS.items(), 1):
        testIds[name] = i
        s.add(Test(id=i, name=name, description=desc))

    t0 = datetime.datetime.now().replace(microsecond=0) - datetime.timedelta(days=args.runs // 3 + 1)
    s.add(RunKey(run_key_id=1, tag='test_tt', sequence=json.dumps(list(TESTS)), id_daq_config=1, db_time=t0))
    
    start = t0
    funcs = [f for _, fs in TESTS.values() for f in fs]
    for run in range(201, 201 + args.runs):
        start += datetime.timedelta(hours=rng.uniform(2, 14))
        sm = rng.randint(1, 36)
        towers = sorted(rng.sample(TOWERS, rng.randint(1, len(TOWERS))))
        failing = rng.choice(funcs) if rng.random() < P_FAILURE else None
        sequence = list(TESTS)
        if rng.random() < P_ABORTED:
            sequence = sequence[:rng.randint(1, len(sequence) - 1)]
        retry = rng.choice(sequence) if rng.random() < P_RETRY else None

        t = int(start.timestamp())
        for test in sequence:
            for attempt in range(2 if test == retry else 1):
                t += rng.randint(2, 20)                      # message timestamp; functions follow it
                for func in TESTS[test][1]:
                    t += rng.randint(5, 60) * len(towers)
                    fail = func == failing and attempt == 0  # a retry succeeds
                    s.add(Entry(test_id=testIds[test], run_number=run, func_name=func,
                                result=stored(result_for(func, sm, towers, t, fail)), test_timestamp=t))
                    
        end = datetime.datetime.fromtimestamp(t + rng.randint(5, 60))
        s.add(RunInfo(run_number=run, run_key_id=1, id_daq_config=1, sm=str(sm),
                      location=rng.choice(LOCATIONS), starttime=start, endtime=end))


    # Rejected messages, stored the way logmsgHandler._store_bad_message does (UTC time, MQTT topic,
    # raw payload, "<Exception>: <message>" reason, full traceback)
    for i in range(rng.randint(3, 8)):
        payload, reason, run = bad_message(rng.randint(201, 200 + args.runs), 200 + args.runs + rng.randint(1, 50))
        s.add(BadMessage(received_at=(t0 + datetime.timedelta(hours=rng.uniform(0, 24 * (args.runs // 3))))
                                     .astimezone(datetime.timezone.utc),
                         topic=f'runs/{run}/test_tt',   # sender publishes to runs/<run>/<test group>
                         payload=payload, reason=reason, exception=fake_traceback(reason)))
    s.commit()

print(f'Wrote {out} with {args.runs} runs')

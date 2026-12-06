"""Good / bad selection criteria for ECAL logger test results.

Used by dash_display.py (the dashboard base, so by every skin), which only calls evaluate(func_name, result_text).

To add a criterion for a test:
  1. write a check_<test>(result) function that takes the parsed result (a dict) and returns
     (verdict, summary, rows): verdict 'GOOD' or 'BAD', a one-line summary, and a list of rows for
     the details table. PRBS rows have tower/link/errors/end_time/status/note; all other checks use
     tower/item/value/status/note (see row());
  2. register it in CHECKS under the test's func_name in lower case.

The criteria come from the ECAL electronics experts (2026-12-05), except optimizevrefs, which is
MADE UP until real criteria exist.
Tests without a check are GOOD / BAD only if their plain-text result is one of the OK / BAD words,
otherwise they show as DONE (ran, no criterion yet).
"""
import datetime
import json
import ast


def fmt_ns(ns):
    """Nanosecond unix timestamp (as in PRBS endTime) -> readable string with milliseconds."""
    if not isinstance(ns, (int, float)):
        return ''
    return datetime.datetime.fromtimestamp(ns / 1e9).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]


# ----------------------------------------------------------- result checks
# A check takes the parsed result of one entry and returns (verdict, summary, links).
# To add a test, write a check_... function and register it in CHECKS by func_name.

PRBS_LINKS = ['0', '1', '2', '3']    # PRBS: links every tower must have, each with "errors": 0

# Plain-text results (tests without a check) that count as GOOD / BAD, lower case
OK = ['pass', 'passed', 'ok', 'good', 'true', 'success', '1']
BAD = ['fail', 'failed', 'error', 'bad', 'false', '0']


def check_prbs(result):
    """GOOD if every tower has exactly the links in PRBS_LINKS, each with "errors": 0. Anything else is BAD."""
    towers = result.get('towers')
    if not isinstance(towers, dict) or not towers:
        return 'BAD', 'No towers in result', []
    links = []
    for tower, t in towers.items():
        found = t.get('links') if isinstance(t, dict) else None
        if not isinstance(found, dict):
            links.append({'tower': str(tower), 'link': '—', 'errors': None, 'end_time': '',
                          'status': 'BAD', 'note': 'no links object'})
            continue
        found = {str(k): v for k, v in found.items()}
        for link in PRBS_LINKS + sorted(set(found) - set(PRBS_LINKS)):
            l = found.get(link)
            errors = l.get('errors') if isinstance(l, dict) else None
            if l is None:
                note = 'missing link'
            elif link not in PRBS_LINKS:
                note = 'unexpected link'
            elif type(errors) is not int:
                note = 'no error count'
            elif errors != 0:
                note = 'errors'
            else:
                note = ''
            links.append({'tower': str(tower), 'link': link, 'errors': errors,
                          'end_time': fmt_ns(l.get('endTime')) if isinstance(l, dict) else '',
                          'status': 'BAD' if note else 'GOOD', 'note': note})
    nGood = sum(l['status'] == 'GOOD' for l in links)
    nErrors = sum(l['errors'] for l in links if type(l['errors']) is int)
    verdict = 'GOOD' if nGood == len(links) else 'BAD'
    return verdict, f'{len(towers)} tower(s), {nGood}/{len(links)} links OK, {nErrors} errors', links


# ----------------------------------------------------------- per-tower checks for the other tests

PUSM_READY = 19                                  # lpGBT PUSM status when ready; anything else is wrong
MASTER_TCLINK = 'TCLink status: 15,'             # configuremlpgbt: the only good master_tclink_status
SLAVES_TCLINK = 'TCLink status: 15,14,14,14,'    # configureslpgbts: the only good lpgbts_tclink_status
N_CHANNELS = 25                                  # values per tower in getbitslips / optimizevrefs
BITSLIP_RANGE = (0, 32)                          # getbitslips: accepted values
BITSLIP_CODES = {-1: 'words not constant, PLL possibly not locked',
                 -9: 'words constant, but no bit alignment found'}
VREF_RANGE = (1, 14)                             # optimizevrefs: MADE UP; 0 / 15 = end of the 4-bit range


def row(tower, item, value, note):
    """One details-table row; an empty note means GOOD."""
    return {'tower': str(tower), 'item': item, 'value': value, 'status': 'BAD' if note else 'GOOD', 'note': note}


def summarise(result, rows, what='tower(s)'):
    """(verdict, summary, rows) from per-tower rows: BAD if any row is BAD."""
    bad_towers = sorted({r['tower'] for r in rows if r['status'] == 'BAD'}, key=lambda t: (len(t), t))
    verdict = 'BAD' if bad_towers or not rows else 'GOOD'
    summary = f'{len(result)} {what}, {len(result) - len(bad_towers)} OK'
    if bad_towers:
        summary += ' · BAD: ' + ', '.join(f'tower {t}' for t in bad_towers)
    return verdict, summary, rows


def is_chip_id(value):
    """A chip id is a hexadecimal string that is not empty and not 0 (length not known)."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        return int(value, 16) != 0
    except ValueError:
        return False


def check_fields(result, expected):
    """For lpGBT results: every tower is a dict and each field in `expected` passes its test.
    expected: {field: (test(value) -> bool, what is expected)}."""
    rows = []
    for tower, r in result.items():
        if not isinstance(r, dict):
            rows.append(row(tower, '—', r, 'not a fields object'))
            continue
        for field, (test, want) in expected.items():
            value = r.get(field)
            note = 'missing' if field not in r else '' if test(value) else f'expected {want}'
            rows.append(row(tower, field, value, note))
    return summarise(result, rows)


def check_mlpgbt(result):
    """configuremlpgbt: hex master_chip_id (not 0/empty), master_pusm_status 19, master_tclink_status 'TCLink status: 15,'."""
    return check_fields(result, {
        'master_chip_id': (is_chip_id, 'a hex chip id, not 0 or empty'),
        'master_pusm_status': (lambda v: v == PUSM_READY, PUSM_READY),
        'master_tclink_status': (lambda v: v == MASTER_TCLINK, repr(MASTER_TCLINK))})


def check_slpgbts(result):
    """configureslpgbts: lpgbts_tclink_status 'TCLink status: 15,14,14,14,', and for slave 1-3 a hex chip id
    (not 0/empty) and status 19."""
    expected = {'lpgbts_tclink_status': (lambda v: v == SLAVES_TCLINK, repr(SLAVES_TCLINK))}
    for n in (1, 2, 3):
        expected[f'slave{n}_chip_id'] = (is_chip_id, 'a hex chip id, not 0 or empty')
        expected[f'slave{n}_status'] = (lambda v: v == PUSM_READY, PUSM_READY)
    return check_fields(result, expected)


def check_word(word):
    """Check for results that are one word per tower: `word` is the only good value, anything else is an error."""
    def check(result):
        return summarise(result, [row(tower, 'result', v, '' if v == word else f'expected {word!r}')
                                  for tower, v in result.items()])
    check.__doc__ = f'Per tower, {word!r} is the only good value; anything else is an error.'
    return check


def check_channels(result, lo, hi, codes={}):
    """Per tower a list of N_CHANNELS integers in lo..hi. codes: known bad values -> meaning."""
    rows = []
    for tower, values in result.items():
        if not isinstance(values, list):
            rows.append(row(tower, 'values', values, 'not a list'))
            continue
        problems = []
        if len(values) != N_CHANNELS:
            problems.append(f'{len(values)} values, expected {N_CHANNELS}')
        for ch, v in enumerate(values):
            if type(v) is not int:
                problems.append(f'ch {ch}: {v!r} not a number')
            elif v in codes:
                problems.append(f'ch {ch}: {v} ({codes[v]})')
            elif not lo <= v <= hi:
                problems.append(f'ch {ch}: {v} outside {lo}..{hi}')
        rows.append(row(tower, 'values', ' '.join(map(str, values)), '; '.join(problems)))
    return summarise(result, rows)


def check_bitslips(result):
    """getbitslips (aligndtus): per tower 25 values in 0..32; -1 = PLL possibly not locked, -9 = no alignment."""
    return check_channels(result, *BITSLIP_RANGE, codes=BITSLIP_CODES)


def check_vrefs(result):
    """optimizevrefs (MADE-UP criterion): per tower 25 values in 1..14."""
    return check_channels(result, *VREF_RANGE)


CHECKS = {'configuremlpgbt': check_mlpgbt,
          'configureslpgbts': check_slpgbts,
          'resetvfes': check_word('success'),
          'getbitslips': check_bitslips,
          'optimizevrefs': check_vrefs,
          'calibrateadcs': check_word('success'),
          'optimize_ped_rogue': check_word('DONE'),
          'launchprbstest': check_prbs}


def parse_result(text):
    """Entry.result as stored by the logger (JSON, or a Python dict repr) -> dict, else None."""
    for loader in (json.loads, ast.literal_eval):
        try:
            value = loader(text)
        except Exception:
            continue
        if isinstance(value, dict):
            # accept the whole {"func_name": ..., "result": {...}} element as well
            return value['result'] if isinstance(value.get('result'), dict) else value
    return None


def evaluate(func_name, text):
    """-> (verdict 'GOOD'/'BAD'/'', summary, links)"""
    check = CHECKS.get((func_name or '').lower())
    result = parse_result(text) if check else None
    if check:
        if result is None:
            return 'BAD', 'Result could not be read', []
        try:
            return check(result)
        except Exception as e:
            return 'BAD', f'Could not evaluate result: {e}', []
    # The logger stores json.dumps(result), so a plain-string result arrives as '"success"': unwrap it
    try:
        value = json.loads(text)
    except Exception:
        value = text
    shown = value if isinstance(value, str) else str(text)
    word = shown.strip().lower()
    return ('GOOD' if word in OK else 'BAD' if word in BAD else ''), shown, []

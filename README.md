<h1 align="center">ECAL DQM Logger &amp; Dashboard</h1>

<p align="center"><em>BCP test results, from MQTT to Oracle to your browser.</em></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3-blue" alt="Python 3">
  <img src="https://img.shields.io/badge/dash-4.5.2-blue" alt="Dash 4.5.2">
  <img src="https://img.shields.io/badge/database-Oracle%20INT2R-red" alt="Oracle INT2R">
  <a href="docs/ecal_logdb.pdf"><img src="https://img.shields.io/badge/docs-PDF-blue" alt="Docs"></a>
  <img src="https://img.shields.io/badge/DQM-prototype-orange" alt="DQM prototype">
</p>

---

<p align="center"><img src="docs/figures/dash_v2_matrix.png" alt="Run matrix of the Indigo dashboard" width="900"></p>

---

> **[Documentation](docs/ecal_logdb.pdf)** · **[Schema](docs/ecal_logdb_schema.pdf)** · **[Schema with DQM tables](docs/ecal_logdb_schema_dqm.pdf)** · **[Base code (CERN GitLab)](https://gitlab.cern.ch/tanderso/dash_dqm/-/tree/cleanup?ref_type=heads)**

## Why this project?

The ECAL Phase-2 back-end control processors (BCPs) run tests on the front-end electronics and publish their results as MQTT messages. This project collects those messages, stores them in the CMS integration database (Oracle INT2R) and shows them in a web dashboard: one row per run, one column per test, GOOD / BAD at a glance, with the details one click away. A prototype DQM adds per-crystal quality maps for calibration (pedestal) runs.

```
publishers → NanoMQ broker (MQTT) → mqttClientOracle.py → Oracle (INT2R) → dash_display.py + skin
```

## Installation

On lxplus, or another AlmaLinux 9 machine with CVMFS:

| Step | Command |
|---|---|
| Environment (compiler, CMake, Ninja, Python) | `source /cvmfs/sw.hsf.org/key4hep/setup.sh` |
| Python packages, once | `python -m venv venv && source venv/bin/activate && python -m pip install -r requirements.txt` |
| Every new shell | `source /cvmfs/sw.hsf.org/key4hep/setup.sh && source venv/bin/activate` |

`requirements.txt` pins dash 4.5.2 and dash-ag-grid 35.3.0 (tested together); the rest are minimum versions. A `ModuleNotFoundError` means the venv is not active or a package is missing: `python -m pip install <name>`.

> Reading Oracle with `-o` uses oracledb thick mode, which needs Oracle Instant Client on the machine. Check it with `python -c "import oracledb; oracledb.init_oracle_client(); print('Instant Client OK')"`.

### NanoMQ broker

Only needed if you run the logger. NanoMQ is an off-the-shelf MQTT broker; this project does not modify it.

```bash
git clone https://github.com/nanomq/nanomq
cd nanomq
git submodule update --init --recursive --depth 1
mkdir build && cd build
cmake -G Ninja ..
ninja
```

The full build is about 700 MB with external modules; the broker and library alone are about 120 MB.

## Quick Start

```bash
python dash_display_indigo.py                    # dashboard on the bundled fake_test.db
python dash_display_indigo.py -o                 # dashboard on Oracle INT2R
python dash_display_drawer.py -o -p 8051         # another skin on another port
python scan_ecal_db.py -s                        # list every table in the database
```

> The Oracle password is read from `ECAL_DB_PASSWORD` if set, otherwise prompted for. Never commit it.

`dash_display.py` is the base (data, criteria, callbacks); you start a skin:

| Skin | What it does |
|---|---|
| `dash_display_indigo.py` | The standard dashboard: run matrix, calibration runs, details panel, dark / light |
| `dash_display_drawer.py` | Details in a slide-in drawer, run overview, keyboard navigation |
| `dash_display_lcars.py` | The same data in an LCARS-style look |
| `dash_display_original.py` | The original single-file dashboard, kept as a reference |

The page refreshes every 15 s and serves on `http://127.0.0.1:<port>/` of the machine it runs on. From your laptop:

```bash
ssh -L 8050:localhost:8050 <user>@<exact-lxplus-node>.cern.ch     # then open http://localhost:8050
```

### Dashboard options

| Option | Meaning |
|---|---|
| `-o` | Read from Oracle (INT2R, account `ecal_p2ug_conf_dev`) |
| `-f FILE` | Read from a SQLite file (default `fake_test.db`) |
| `-p PORT` | Port to serve on (default 8050) |
| `--dqm-dir DIR` | Folder with the DQM summary files (default `dqm_data/`) |

The DQM view loads JSROOT from the web; on a machine without internet access set `ECAL_JSROOT_URL` to a local copy.

### Run the logger

Start the broker, then the logger:

```bash
cd nanomq/build/nanomq && nohup ./nanomq start > nanomq.log 2>&1 &   # listens on port 1883
python mqttClientOracle.py                                           # broker on localhost
python mqttClientOracle.py --host <host>                             # broker elsewhere
```

| Broker command | Purpose |
|---|---|
| `pgrep -a nanomq` | Is it running? |
| `ss -ltn \| grep 1883` | Is it listening? |
| `tail -f nanomq.log` | Follow its output |
| `pkill nanomq` | Stop it |

A "config file not found" line in `nanomq.log` is harmless (defaults are used); pass `--conf ../../etc/nanomq.conf` to use one. On lxplus each login may land on a different node, so note the `hostname` where the broker runs.

The logger prompts for the Oracle password of `ecal_p2ug_conf_dev` (ask the project maintainers). A healthy start ends with `Ready`, `Subscribing to runs/# and control/#` and two `Broker granted QoS 0` lines. To background it after the password: `Ctrl-Z`, then `bg` (`jobs`, `fg`, `kill %1` to manage it). A message containing `stop` on a `control/...` topic shuts it down.

### Test without Oracle

`fake_test.db` is included. To rebuild it:

```bash
python make_fake_db.py                        # test runs -> fake_test.db (overwritten)
python make_fake_pedestal.py -f fake_test.db  # + pedestal runs and dqm_data/*.json
```

### Inspect the database

`scan_ecal_db.py` shows every table of the schema, including the CERN detector and configuration tables, with columns, keys, row counts and the newest rows:

```bash
python scan_ecal_db.py                                       # all tables, newest 20 rows each
python scan_ecal_db.py run_info -n 0                         # one table, all rows
python scan_ecal_db.py ecal_logger_entries -n 0 -w 0 > entries.txt   # all stored entries, full results
python scan_ecal_db.py --csv dump/                           # also write every row to dump/<table>.csv
python scan_ecal_db.py --url sqlite:///fake_test.db          # any SQLAlchemy URL instead of Oracle
```

> `--thin` runs without Oracle Instant Client. `--csv` writes real data and can be large (`bcp_errors` has millions of rows): `dump/` is in `.gitignore`, so use that folder or one outside the repo.

## Components

| Component | Role |
|---|---|
| NanoMQ | MQTT broker; forwards messages |
| `mqttClientOracle.py` | Subscribes to `runs/#` and `control/#`, queues incoming messages |
| `logmsgHandler.py` | Validates messages and writes them to the database (worker thread) |
| `message_handlers.py` | Per-function processing of each result, selected by `func_name` |
| `logdb.py` | SQLAlchemy table definitions |
| `dash_display.py` + skins | Dashboard (see Quick Start) |
| `criteria.py` | GOOD / BAD criteria per test function |
| `dqm_config.py`, `dqm_analysis.py`, `dqm_tables.py`, `dqm_view.py` | PROTOTYPE calibration-run DQM (pedestal): settings, analysis, result tables, view |
| `make_fake_db.py`, `make_fake_pedestal.py` | Build the fake SQLite database `fake_test.db` |
| `scan_ecal_db.py` | Read-only scan of every table in the database |
| `sample_messages/` | Real BCP messages, templates for `make_fake_db.py` |
| `dqm_data/` | Per-run DQM summary files read by the DQM view |

```
.
├── README.md  requirements.txt  .gitignore
├── mqttClientOracle.py  logmsgHandler.py  message_handlers.py   logger
├── logdb.py                                       table definitions
├── scan_ecal_db.py                                read-only scan of the whole database
├── dash_display.py                                dashboard base
├── dash_display_indigo.py  dash_display_drawer.py  dash_display_lcars.py   skins
├── dash_display_original.py                       reference
├── criteria.py                                    good / bad criteria
├── dqm_config.py  dqm_analysis.py  dqm_tables.py  dqm_view.py   DQM prototype
├── make_fake_db.py  make_fake_pedestal.py  fake_test.db   local tests
├── sample_messages/     real BCP messages
├── dqm_data/            DQM summary files
└── docs/                ecal_logdb.tex/.pdf, ecal_logdb_schema.pdf (logger), ecal_logdb_schema_dqm.pdf (+ DQM),
                         render_schema.py (draws both from the table definitions), figures/, make_dashboard_figures.py
```

The Python files stay in the top folder on purpose: they import each other by name (`from logdb import *`, `import dash_display`), which works only when they are in the same folder as the script you run.

## Message format

Messages on `runs/...` must be JSON. An example from `configuremlpgbt` (also in `sample_messages/`):

```json
{
   "location":"p5",
   "msg_id":"BCP1",
   "results":[
      {
         "func_name":"configuremlpgbt",
         "result":{
            "1":{
               "master_chip_id":"42faddc",
               "master_pusm_status":19,
               "master_tclink_status":"TCLink status: 15,"
            }
         },
         "timestamp":1784729396
      }
   ],
   "run_number":261,
   "sm_id":1,
   "test_id":"configuremlpgbt",
   "tgid":"test_tt",
   "timestamp":1784729395,
   "towers":[
      1
   ]
}
```

A message is stored only if:

- all nine envelope keys are present and `results` is a list;
- each result has `func_name`, `timestamp` and `result`;
- `test_id` matches a `name` in `ecal_logger_tests`;
- `run_number` exists in `run_info`;
- `func_name` is at most 30 characters.

Otherwise the whole message goes to `ecal_logger_bad_messages` with the reason and traceback. Storage is all-or-nothing per message. Only `run_number`, `test_id` and the results are stored; the other envelope fields are validated but not saved.

## Database

Oracle INT2R (CMS integration database), schema `ecal_p2ug_conf_dev`.

| Table | Contents | Written by logger |
|---|---|---|
| `ecal_logger_entries` | One row per result (run, test, function, result JSON, timestamp) | yes |
| `ecal_logger_tests` | Catalogue of known tests | no |
| `ecal_logger_bad_messages` | Rejected payloads | yes |
| `run_info`, `run_keys` | Runs and their configurations | no |
| `towers`, `supermodules`, `sm_tower_mapping` | Detector geometry | no |

The prototype DQM tables are defined in `dqm_tables.py` (same `Base`, so `logdb.py` stays unchanged). For local experiments without Oracle, `python logdb.py` creates all tables in a SQLite file (`junk.db`). Schema diagrams: [logger tables](docs/ecal_logdb_schema.pdf), [with DQM tables](docs/ecal_logdb_schema_dqm.pdf); `python3 docs/render_schema.py` redraws both from the table definitions.

## Development

New data usually requires changes in this order: publisher sends the field → `logmsgHandler.py` / `message_handlers.py` parse and store it → table column added in `logdb.py` and the database → `dash_display.py` loads it and a skin displays it. NanoMQ needs no changes.

New GOOD / BAD criteria go in `criteria.py` (see its docstring). A new skin imports only `dash_display.py`, builds its layout and calls `use_skin(css, layout)`; the docstring of `dash_display.py` lists the required component ids.

## Known issues

- Handling of malformed messages is still being fixed.
- `mqttClientOracle.py` shutdown: `stop_event.set()` is called before `msg_queue.join()`, which can hang if messages remain queued. Join first, then set the event.
- "Ready" does not confirm the database login; a wrong password shows up only when the first message is processed.
- `logdb.py`: `Test.run` should be `Mapped[List["Entry"]]`; `towers.id_supermodule` references only part of the composite primary key of `supermodules`.
- Dashboard: runs without an end time show as RUNNING, so in the real database most runs may appear running until `endtime` is filled.
- Dashboard: runs on the Dash development server (the "do not use in production" warning); for a permanent service use gunicorn.

## Credits

The base code is taken from the `cleanup` branch of [tanderso/dash_dqm](https://gitlab.cern.ch/tanderso/dash_dqm/-/tree/cleanup?ref_type=heads) on CERN GitLab.

# ECAL DQM logger and dashboard

Test setup for collecting BCP log messages over MQTT, storing them in Oracle, and displaying them in a web dashboard, plus a prototype DQM for calibration runs.

The base code is taken from the `cleanup` branch of [tanderso/dash_dqm](https://gitlab.cern.ch/tanderso/dash_dqm/-/tree/cleanup?ref_type=heads) on CERN GitLab.

```
publishers → NanoMQ broker (MQTT) → mqttClientOracle.py → Oracle (INT2R) → dash_display.py + skin
```

Full documentation: `docs/ecal_logdb.tex` (built as `docs/ecal_logdb.pdf`).

| Component | Role |
|---|---|
| NanoMQ | Off-the-shelf MQTT broker. Forwards messages; not modified by this project. |
| `mqttClientOracle.py` | Subscribes to `runs/#` and `control/#`, queues incoming messages. |
| `logmsgHandler.py` | Validates messages and writes them to the database (worker thread). |
| `message_handlers.py` | Per-function processing of each result, selected by `func_name`. |
| `logdb.py` | SQLAlchemy table definitions. |
| `dash_display.py` | Dashboard base: database, data loading, columns, callbacks. Run a skin, not this file. |
| `dash_display_indigo.py` | Skin "Indigo": the main dashboard (run matrix, calibration runs, details panel, dark/light). |
| `dash_display_drawer.py` | Skin with a slide-in details drawer, run overview, keyboard navigation. |
| `dash_display_lcars.py` | Skin with an LCARS-style look. |
| `dash_display_original.py` | The original single-file dashboard, kept as a reference. |
| `criteria.py` | Good / bad selection criteria per test function. |
| `dqm_config.py`, `dqm_analysis.py`, `dqm_tables.py`, `dqm_view.py` | PROTOTYPE calibration-run DQM (pedestal): config, analysis, result tables, view. |
| `make_fake_db.py`, `make_fake_pedestal.py` | Build a fake SQLite database (`fake_test.db`) for local tests. |
| `sample_messages/` | Real BCP messages, used as templates by `make_fake_db.py`. |
| `dqm_data/` | Per-run DQM summary files (JSON) read by the DQM view. |
| `show_entries.py` | Read-only script that prints stored entries. |
| `scan_ecal_db.py` | Read-only scan of every table in the schema: structure, row counts, newest rows, optional CSV dump. |

## Folder structure

```
.
├── README.md  requirements.txt  .gitignore
├── mqttClientOracle.py  logmsgHandler.py  message_handlers.py  show_entries.py   logger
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

## 1. Environment

On lxplus (or another AlmaLinux 9 machine with CVMFS):

```bash
source /cvmfs/sw.hsf.org/key4hep/setup.sh
```

This provides the compiler, CMake, Ninja and Python.

## 2. Build the NanoMQ broker

```bash
git clone https://github.com/nanomq/nanomq
cd nanomq
git submodule update --init --recursive --depth 1
mkdir build && cd build
cmake -G Ninja ..
ninja
```

The full build is about 700 MB with external modules; the broker and library alone are about 120 MB.

## 3. Run the broker

```bash
cd nanomq/build/nanomq
nohup ./nanomq start > nanomq.log 2>&1 &
```

This runs it in the background and writes its output to `nanomq.log`. It listens on port 1883. A "config file not found" error in the log is harmless; the defaults are used. To use a config file:

```bash
nohup ./nanomq start --conf ../../etc/nanomq.conf > nanomq.log 2>&1 &
```

Useful commands:

```bash
pgrep -a nanomq            # is it running?
ss -ltn | grep 1883        # is it listening?
tail -f nanomq.log         # follow its output
pkill nanomq               # stop it
```

On lxplus, each login may land on a different node. Note the `hostname` where the broker runs.

## 4. Python environment

Create once:

```bash
python -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

`requirements.txt` pins dash 4.5.2 and dash-ag-grid 35.3.0 (tested together); the rest are minimum versions.

In every new shell:

```bash
source /cvmfs/sw.hsf.org/key4hep/setup.sh
source venv/bin/activate
```

If you get `ModuleNotFoundError`, the venv is not active or a package is missing; install it with `python -m pip install <name>`.

## 5. Run the logger

```bash
python mqttClientOracle.py                 # broker on localhost
python mqttClientOracle.py --host <host>   # broker elsewhere
```

It prompts for the Oracle password of account `ecal_p2ug_conf_dev` (ask the project maintainers; never commit it). A healthy startup ends with:

```
INFO:__main__:Ready
INFO:__main__:Subscribing to runs/# and control/#
INFO:__main__:Broker granted QoS 0
INFO:__main__:Broker granted QoS 0
```

To run it in the background after entering the password: press `Ctrl-Z`, then type `bg`. Use `jobs`, `fg` and `kill %1` to manage it.

Sending a message containing `stop` to a `control/...` topic shuts the logger down.

## 6. Run the dashboard

`dash_display.py` is the base; start one of the skins:

```bash
python dash_display_indigo.py -o                 # read from Oracle
python dash_display_indigo.py -f fake_test.db    # read from a SQLite file (default: fake_test.db)
python dash_display_drawer.py -o -p 8051         # another skin on another port
```

| Option | Meaning |
|---|---|
| `-o` | Read from Oracle (INT2R, account `ecal_p2ug_conf_dev`). |
| `-f FILE` | Read from a SQLite file instead. |
| `-p PORT` | Port to serve on (default 8050). |
| `--dqm-dir DIR` | Folder with the DQM summary files (default `dqm_data/`). |

The Oracle password is taken from `ECAL_DB_PASSWORD` if set, otherwise prompted for. `-o` uses oracledb thick mode, which needs Oracle Instant Client on the machine. Check with:

```bash
python -c "import oracledb; oracledb.init_oracle_client(); print('Instant Client OK')"
```

The page refreshes every 15 s. It serves on `http://127.0.0.1:<port>/` of the remote machine. To view it from your laptop:

```bash
ssh -L 8050:localhost:8050 <user>@<exact-lxplus-node>.cern.ch
```

then open `http://localhost:8050`.

The DQM view loads JSROOT from the web; on a machine without internet access set `ECAL_JSROOT_URL` to a local copy.

## 7. Test without Oracle

`fake_test.db` is included. To rebuild it:

```bash
python make_fake_db.py                        # test runs -> fake_test.db (overwritten)
python make_fake_pedestal.py -f fake_test.db  # + pedestal runs and dqm_data/*.json
python dash_display_indigo.py -f fake_test.db
```

## 8. Inspect the database

```bash
python show_entries.py           # all entries, newest first
python show_entries.py 344       # only run 344
python show_entries.py > entries.txt
```

To see every table of the schema (including the CERN detector and configuration tables), with columns, keys, row counts and the newest rows:

```bash
python scan_ecal_db.py                    # all tables, newest 20 rows each
python scan_ecal_db.py run_info -n 0      # one table, all rows
python scan_ecal_db.py -s                 # structure only
python scan_ecal_db.py --csv dump/        # also write every row to dump/<table>.csv
python scan_ecal_db.py --url sqlite:///fake_test.db   # any SQLAlchemy URL instead of Oracle
```

The password comes from `ECAL_DB_PASSWORD` or a prompt; `--thin` runs without Oracle Instant Client. `--csv` writes real data and can be large (`bcp_errors` has millions of rows): `dump/` is in `.gitignore`, so use that folder or one outside the repo.

## Message format

Messages on `runs/...` must be JSON:

```json
{
  "location": "...", "msg_id": "...", "run_number": 344,
  "sm_id": "...", "test_id": "launchprbstest",
  "tgid": "...", "towers": "...", "timestamp": "...",
  "results": [
    {"func_name": "launchprbstest", "timestamp": 1790865865, "result": {...}}
  ]
}
```

A message is stored only if:

- all nine envelope keys are present and `results` is a list;
- each result has `func_name`, `timestamp` and `result`;
- `test_id` matches a `name` in `ecal_logger_tests`;
- `run_number` exists in `run_info`;
- `func_name` is at most 30 characters.

Otherwise the whole message goes to `ecal_logger_bad_messages` with the reason and traceback. Storage is all-or-nothing per message.

Only `run_number`, `test_id` and the results are stored; the other envelope fields are validated but not saved.

## Database

Oracle INT2R (CMS integration database), schema `ecal_p2ug_conf_dev`.

| Table | Contents | Written by logger |
|---|---|---|
| `ecal_logger_entries` | One row per result (run, test, function, result JSON, timestamp) | yes |
| `ecal_logger_tests` | Catalogue of known tests | no |
| `ecal_logger_bad_messages` | Rejected payloads | yes |
| `run_info`, `run_keys` | Runs and their configurations | no |
| `towers`, `supermodules`, `sm_tower_mapping` | Detector geometry | no |

The prototype DQM tables are defined in `dqm_tables.py` (same `Base`, so `logdb.py` stays unchanged).

For local experiments without Oracle, `python logdb.py` creates all tables in a SQLite file (`junk.db`).

## Development

New data usually requires changes in this order: publisher sends the field → `logmsgHandler.py` / `message_handlers.py` parse and store it → table column added in `logdb.py` and the database → `dash_display.py` loads it and a skin displays it. NanoMQ needs no changes.

New good / bad criteria go in `criteria.py` (see its docstring). A new skin imports only `dash_display.py`, builds its layout and calls `use_skin(css, layout)` (see the docstring of `dash_display.py` for the required component ids).

## Known issues

- Handling of malformed messages is still being fixed.
- `mqttClientOracle.py` shutdown: `stop_event.set()` is called before `msg_queue.join()`, which can hang if messages remain queued. Join first, then set the event.
- "Ready" does not confirm the database login; a wrong password shows up only when the first message is processed.
- `logdb.py`: `Test.run` should be `Mapped[List["Entry"]]`; `towers.id_supermodule` references only part of the composite primary key of `supermodules`.
- Dashboard: runs without an end time show as RUNNING, so in the real database most runs may appear running until `endtime` is filled.
- Dashboard: runs on the Dash development server (the "do not use in production" warning); for a permanent service use gunicorn.

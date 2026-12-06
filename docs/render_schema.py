"""Draw the schema diagrams of the documentation from the table definitions.

    ecal_logdb_schema.pdf       logger tables (logdb.py)
    ecal_logdb_schema_dqm.pdf   logger tables + prototype DQM tables (dqm_tables.py)

The tables, columns, keys and links are read from the SQLAlchemy definitions, so the diagrams always
match the code; only the drawing order is set here (ORDER). Links carry no labels: the FK marks and
the line ends say what they are. The diagrams are written in Mermaid and drawn to PDF by the installed Google
Chrome in headless mode; Mermaid is loaded from the jsDelivr CDN, so this needs internet access.

    python3 docs/render_schema.py           # both PDFs
    python3 docs/render_schema.py --print   # only print the Mermaid text
"""
import pathlib
import subprocess
import sys
import tempfile

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import logdb                                    # noqa: E402
LOGGER_TABLES = set(logdb.Base.metadata.tables)
import dqm_tables                               # noqa: E402,F401  (adds the DQM tables to the same Base)

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
MERMAID = 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js'

# Drawing order (it steers the layout); tables not listed are added at the end.
ORDER = ['run_keys', 'run_info', 'ecal_logger_tests', 'ecal_logger_entries', 'ecal_logger_bad_messages',
         'supermodules', 'towers', 'sm_tower_mapping',
         'ecal_dqm_results', 'ecal_dqm_bad_channels', 'ecal_channel_status']

def type_name(col):
    for cls, name in ((Boolean, 'bool'), (Integer, 'int'), (Float, 'float'), (DateTime, 'timestamp'),
                      (Text, 'text'), (String, 'string')):    # Text before String: Text is a String
        if isinstance(col.type, cls):
            return name
    return type(col.type).__name__.lower()


def rank(name):
    return ORDER.index(name) if name in ORDER else len(ORDER)


def mermaid(title, names):
    """Mermaid ER diagram of the tables in names."""
    tables = sorted((logdb.Base.metadata.tables[n] for n in names), key=lambda t: (rank(t.name), t.name))
    lines = ['---', f'title: {title}', '---', 'erDiagram']
    links = []
    for t in tables:
        lines.append(f'    {t.name} {{')
        for c in t.columns:
            keys = [k for k, on in (('PK', c.primary_key), ('FK', c.foreign_keys)) if on]
            lines.append(f'        {type_name(c)} {c.name}' + (f' {", ".join(keys)}' if keys else ''))
        lines.append('    }')
        for fk in t.foreign_keys:
            parent, col = fk.column.table.name, fk.parent
            if parent not in names:
                continue
            # a foreign key that is the whole primary key (or unique) allows one row per parent row
            many = '|' if list(t.primary_key.columns) == [col] or col.unique else '{'
            links.append((rank(t.name), f'    {parent} ||--o{many} {t.name} : ""'))
    return '\n'.join(lines + [''] + [l for _, l in sorted(links)]) + '\n'


def render(src, out):
    """Draw Mermaid text to a PDF sized to the diagram."""
    src = src.replace('&', '&amp;').replace('<', '&lt;')
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>html,body{{margin:0;background:#fff}} #d{{display:inline-block;padding:12px}}</style>
<script src="{MERMAID}"></script></head><body><pre id="d" class="mermaid">{src}</pre>
<script>
mermaid.initialize({{startOnLoad:false, theme:'neutral', er:{{layoutDirection:'TB', useMaxWidth:false}}}});
mermaid.run().then(() => {{
  const r = document.getElementById('d').getBoundingClientRect();
  const s = document.createElement('style');
  s.textContent = `@page {{ size: ${{Math.ceil(r.width)}}px ${{Math.ceil(r.height)}}px; margin: 0 }}`;
  document.head.appendChild(s);
}});
</script></body></html>"""
    with tempfile.TemporaryDirectory() as tmp:
        page = pathlib.Path(tmp) / 'schema.html'
        page.write_text(html)
        subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
                        f'--user-data-dir={tmp}/profile', '--virtual-time-budget=15000',
                        f'--print-to-pdf={out}', page.as_uri()], check=True, capture_output=True)
    print('wrote', out)


DIAGRAMS = [
    ('ECAL logdb schema', LOGGER_TABLES, HERE / 'ecal_logdb_schema.pdf'),
    ('ECAL logdb schema with prototype DQM tables', set(logdb.Base.metadata.tables),
     HERE / 'ecal_logdb_schema_dqm.pdf'),
]

if __name__ == '__main__':
    for title, names, out in DIAGRAMS:
        text = mermaid(title, names)
        if '--print' in sys.argv:
            print(text)
        else:
            render(text, out)

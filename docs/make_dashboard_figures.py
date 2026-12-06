"""Regenerate the dashboard pictures of ecal_logdb.tex (docs/figures/*.png).

Uses the installed Google Chrome in headless mode over the DevTools protocol; Python standard
library only. Start the two dashboards on the fake database first (from the DQM folder):

    python3 dash_display_indigo.py -f fake_test.db -p 8061
    python3 dash_display_drawer.py -f fake_test.db -p 8062
    python3 docs/make_dashboard_figures.py docs/figures
"""
import base64, json, os, socket, struct, subprocess, sys, time, urllib.request

OUT = sys.argv[1]
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
PORT = 9333
W, H, SCALE = 1500, 950, 2


class WS:
    """Minimal websocket client (text frames, client masking), enough for CDP."""
    def __init__(self, url):
        host, rest = url[len('ws://'):].split('/', 1)
        h, p = host.split(':')
        self.s = socket.create_connection((h, int(p)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f'GET /{rest} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        buf = b''
        while b'\r\n\r\n' not in buf:
            buf += self.s.recv(4096)
        self.buf = buf.split(b'\r\n\r\n', 1)[1]
        self.n = 0

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(1 << 20)
            if not chunk:
                raise EOFError
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, obj):
        data = json.dumps(obj).encode()
        hdr = bytearray([0x81])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack('>H', n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack('>Q', n)
        mask = os.urandom(4)
        self.s.sendall(bytes(hdr) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b''
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7f
            if n == 126:
                n = struct.unpack('>H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._read(8))[0]
            msg += self._read(n)
            if b0 & 0x80:
                return json.loads(msg)

    def call(self, method, **params):
        self.n += 1
        self.send({'id': self.n, 'method': method, 'params': params})
        while True:
            m = self.recv()
            if m.get('id') == self.n:
                if 'error' in m:
                    raise RuntimeError(m['error'])
                return m.get('result', {})


def js(ws, code):
    r = ws.call('Runtime.evaluate', expression=code, awaitPromise=True, returnByValue=True)
    return r.get('result', {}).get('value')


def shot(ws, name, clip=None):
    params = {'format': 'png', 'captureBeyondViewport': False}
    if clip:
        params['clip'] = {**clip, 'scale': 1}
    data = ws.call('Page.captureScreenshot', **params)['data']
    with open(os.path.join(OUT, name), 'wb') as f:
        f.write(base64.b64decode(data))
    print('wrote', name)


def load(ws, url, scheme='light'):
    ws.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-color-scheme', 'value': scheme}])
    ws.call('Page.navigate', url=url)
    for _ in range(60):
        time.sleep(0.5)
        if js(ws, "document.querySelectorAll('#matrix-grid .ag-row').length") or 0:
            break
    # hide Dash's debug menu (debug=True) in the pictures
    js(ws, "const st=document.createElement('style'); st.textContent='[class*=dash-debug],[class*=dash-fe-error]{display:none!important}'; document.head.appendChild(st); true")
    time.sleep(1.5)


def wait(s):
    time.sleep(s)


CLICK = """dash_clientside.set_props('%s', {cellClicked: {colId: '%s', rowId: '%s', rowIndex: 0, value: '', timestamp: Date.now()}}); true"""

os.makedirs(OUT, exist_ok=True)
prof = os.path.join(OUT, '.chrome-profile')
chrome = subprocess.Popen([CHROME, '--headless=new', f'--remote-debugging-port={PORT}', f'--user-data-dir={prof}',
                           '--no-first-run', '--hide-scrollbars', f'--window-size={W},{H}', 'about:blank'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(40):
        try:
            tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json'))
            page = next(t for t in tabs if t['type'] == 'page')
            break
        except Exception:
            time.sleep(0.25)
    ws = WS(page['webSocketDebuggerUrl'])
    ws.call('Page.enable')
    ws.call('Emulation.setDeviceMetricsOverride', width=W, height=H, deviceScaleFactor=SCALE, mobile=False)

    # 1. Indigo, Test runs tab
    load(ws, 'http://127.0.0.1:8061/')
    js(ws, "localStorage.clear(); true")
    load(ws, 'http://127.0.0.1:8061/')
    shot(ws, 'dash_v2_matrix.png')

    # 2. Indigo details panel for a BAD configuremlpgbt entry (run 220), scrolled into view
    js(ws, CLICK % ('matrix-grid', 'configuremlpgbt', '220'))
    wait(2)
    js(ws, "document.getElementById('details-title').scrollIntoView({block:'start'}); window.scrollBy(0,-80); true")
    wait(1)
    shot(ws, 'dash_v2_details.png')

    # 3. Indigo pedestal tab with the DQM panel (run 245)
    js(ws, "window.scrollTo(0,0); dash_clientside.set_props('tabs', {value: 'calib'}); true")
    wait(2)
    js(ws, CLICK % ('calib-grid', 'run_number', '245'))
    wait(5)
    js(ws, "const p=document.getElementById('dqm-panel'); p.scrollIntoView({block:'start'}); window.scrollBy(0,-70); true")
    wait(2)
    shot(ws, 'dash_v2_dqm.png')
    js(ws, "dash_clientside.set_props('tabs', {value: 'tests'}); true")

    # 4. drawer variant, light: a BAD PRBS entry (run 234)
    load(ws, 'http://127.0.0.1:8062/')
    js(ws, CLICK % ('matrix-grid', 'launchprbstest', '234'))
    wait(2.5)
    shot(ws, 'dash_drawer_test.png')

    # 5. drawer variant, dark: run overview (run 230)
    load(ws, 'http://127.0.0.1:8062/', scheme='dark')
    js(ws, CLICK % ('matrix-grid', 'run_number', '230'))
    wait(2.5)
    shot(ws, 'dash_drawer_run_dark.png')
finally:
    chrome.terminate()

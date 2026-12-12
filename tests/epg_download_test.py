"""The guide is downloaded completely, then processed, so a slow device does not
keep the server's connection open. A lost connection is tried once more.

Run from the repo root: python3 tests/epg_download_test.py
"""
import errno, gzip, os, sqlite3, sys, tempfile
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon
# truncate: how many next requests to cut off; status: answer every request with this error
MODE = {'gz': True, 'chunked': False, 'truncate': 0, 'status': 0}
REQUESTS = []
orig_send = fake_server.H.send
def send(self, body, gz=False, ctype='application/json'):
    if ctype != 'application/xml':
        return orig_send(self, body, gz, ctype)
    REQUESTS.append(1)
    if MODE['status']:
        self.send_response(MODE['status']); self.send_header('Content-Length', '0'); self.end_headers()
        return
    body = gzip.compress(body) if MODE['gz'] else body
    cut = MODE['truncate'] > 0
    MODE['truncate'] -= cut
    self.protocol_version = 'HTTP/1.1'
    self.send_response(200); self.send_header('Content-Type', ctype)
    if MODE['chunked']:
        self.send_header('Transfer-Encoding', 'chunked')
        part = body[:len(body) // 2] if cut else body
        data = b'%x\r\n%s\r\n' % (len(part), part) + (b'' if cut else b'0\r\n\r\n')
    else:
        self.send_header('Content-Length', str(len(body)))
        data = body[:len(body) // 2] if cut else body
    self.end_headers(); self.wfile.write(data); self.wfile.flush()
    self.close_connection = True
fake_server.H.send = send
srv = fake_server.start()
xbmcaddon.SETTINGS.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
                          epg_enable='true', epg_past_days='1')
from resources.lib import common, epg, sync, xtream
# every response opened, to check it is closed before processing starts
OPENED = []
real_open = xtream.XtreamClient._open
def spy_open(self, *a, **k):
    r = real_open(self, *a, **k); OPENED.append(r); return r
xtream.XtreamClient._open = spy_open
STILL_OPEN = []
real_build = epg.build_db
def spy_build(src, *a, **k):
    STILL_OPEN.append(any(not r.closed for r in OPENED)); return real_build(src, *a, **k)
epg.build_db = spy_build

def programmes():
    con = sqlite3.connect(common.epg_path()); n = con.execute('SELECT COUNT(*) FROM programmes').fetchone()[0]; con.close(); return n
def leftovers():
    return sorted(f for f in os.listdir(common.PROFILE) if 'xmltv' in f or f.endswith('.tmp'))
def run(**mode):
    MODE.update(gz=True, chunked=False, truncate=0, status=0); MODE.update(mode); REQUESTS.clear()
    try:
        return sync.run_sync('epg'), None
    except Exception as e:
        return None, e
fails = 0
def check(name, ok):
    global fails
    fails += not ok; print('%s %s' % ('PASS' if ok else 'FAIL', name))

r, err = run()
want = r['programmes'] if r else 0
check('gzip guide loaded with one request: %d programmes (%r)' % (want, err), want > 0 and len(REQUESTS) == 1)
check('connection closed before processing starts', STILL_OPEN == [False])
check('nothing left on storage (%s)' % leftovers(), leftovers() == [])

for gz in (True, False):
    for chunked in (True, False):
        kind = '%s, %s' % ('gzip' if gz else 'plain', 'chunked' if chunked else 'with length')
        r, err = run(gz=gz, chunked=chunked)
        check('%s: complete (%r)' % (kind, err), bool(r) and r['programmes'] == want and len(REQUESTS) == 1)
        r, err = run(gz=gz, chunked=chunked, truncate=1)
        check('%s: cut off once -> second try, complete (%r)' % (kind, err),
              bool(r) and r['programmes'] == want and len(REQUESTS) == 2)
        r, err = run(gz=gz, chunked=chunked, truncate=9)
        check('%s: always cut off -> gives up after two tries (%r)' % (kind, err),
              isinstance(err, xtream.XtreamError) and len(REQUESTS) == 2)
        check('  old guide kept, temp files cleaned up (%s)' % leftovers(), programmes() == want and leftovers() == [])

for status in (401, 404):
    r, err = run(status=status)
    check('HTTP %d (a wrong login): asked only once (%r)' % (status, err),
          isinstance(err, xtream.XtreamError) and len(REQUESTS) == 1)

# storage failure is not a network problem: no second download
real_replace = common.atomic_replace
def read_only(src, dst, tries=10):
    raise OSError(errno.EROFS, 'Read-only file system')
common.atomic_replace = read_only
r, err = run()
common.atomic_replace = real_replace
check('read-only storage: error reported, no second download (%r)' % err, isinstance(err, OSError) and len(REQUESTS) == 1)
check('  temp files cleaned up (%s)' % leftovers(), leftovers() == [])

check('times: offsets still right with the cache', [epg.parse_time(v) for v in
      ('20240101100000 +0100', '20240101100000 -0130', '20240101100000', '202401011000', 'x', None, '20240101100000 +0100')]
      == [1704099600, 1704108600, 1704103200, 1704103200, None, None, 1704099600])
srv.shutdown()
sys.exit(1 if fails else 0)

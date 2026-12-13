"""Opening a channel: the check's final address goes to Kodi, HEAD is asked once, keys come first."""
import http.server, os, sys, tempfile, threading, time, types
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import xbmc
from resources.lib import playback, tvwindow


def check(name, ok):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        check.bad = True
check.bad = False

hits = []


class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        hits.append('HEAD'); self.send_response(405); self.end_headers()

    def do_GET(self):
        hits.append('GET')
        if self.path.startswith('/live/'):
            self.send_response(302); self.send_header('Location', '/final/token'); self.end_headers()
        else:
            self.send_response(200); self.end_headers(); self.wfile.write(b'\x47' * 1880)

    def log_message(self, *a): pass


hs = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=hs.serve_forever, daemon=True).start()
base = 'http://127.0.0.1:%d' % hs.server_address[1]
ours, led = base + '/live/u/p/1.ts', base + '/final/token'

check('the stream answers', playback.probe(ours, 3) == (True, ''))
check('HEAD is tried first', hits[0] == 'HEAD')
del hits[:]
playback.probe(ours, 3)
check('HEAD is not asked again after a 405', 'HEAD' not in hits)

check('another channel keeps its own address', playback._direct(base + '/live/u/p/2.ts') == base + '/live/u/p/2.ts')
playback.probe(ours, 3)
check('the checked channel gets the final address', playback._direct(ours) == led)
check('...once only', playback._direct(ours) == ours)
playback.probe(ours, 3)
playback._DIRECT[0] -= playback.DIRECT_FOR + 1
check('...and not when the check is old', playback._direct(ours) == ours)

player = types.SimpleNamespace(getPlayingFile=lambda: led + '|User-Agent=x')
check('a stream at the final address is known as ours', playback.playing_file(player) == ours)
other = types.SimpleNamespace(getPlayingFile=lambda: 'smb://nas/film.mkv')
check("somebody else's file is left alone", playback.playing_file(other) == 'smb://nas/film.mkv')

win = types.SimpleNamespace(_stop=threading.Event(), _key_at=time.time())
t0 = time.time()
check('autoplay waits for the keys to rest', tvwindow.TVWindow._quiet(win) and time.time() - t0 >= 0.6)
win._key_at = 0
t0 = time.time()
check('...and not at all when none was pressed', tvwindow.TVWindow._quiet(win) and time.time() - t0 < 0.1)
win._stop.set()
check('...and does not start once the viewer left', tvwindow.TVWindow._quiet(win) is False)
sys.exit(1 if check.bad else 0)

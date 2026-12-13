"""A channel that drops while being watched is opened again, with the reason.

Run from the repo root: python3 tests/reconnect_test.py
"""
import os
import sys
import tempfile
import time

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server_live as server   # noqa: E402
import xbmc, xbmcaddon, xbmcgui   # noqa: E402

server.DEAD.clear()
srv = server.start()
xbmcaddon.SETTINGS.update(
    server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
    epg_enable='false', hide_adult='true', check_stream='true', check_timeout='2',
    zap_recover='true', show_logos='false', live_format='0')
from resources.lib import common, playback, sync   # noqa: E402

sync.run_sync('full')
P = xbmc.Player
fails = 0


def check(name, ok):
    global fails
    fails += not ok
    print('%s  %s' % ('PASS' if ok else 'FAIL', name))


def watch(rec, sid='101', ago=600, full=True):
    """Channel `sid` has been playing for `ago` seconds."""
    playback.remember_zap('1', sid, row={'adult': 0})
    P.FILE = playback.client().base + '/live/u/p@ss/%s.ts' % sid
    xbmc.FULLSCREEN.on = full
    rec.onPlayBackStarted(); rec.onAVStarted(); rec.tick()
    st = playback.zap_state(); st['t'] = time.time() - ago
    xbmcgui.Window(10000).setProperty(common.PROP_ZAP, common.json.dumps(st))
    P.PLAYED.clear(); xbmcgui.DIALOGS.clear()


def drop(rec, how='onPlayBackEnded'):
    P.FILE = ''; xbmc.FULLSCREEN.on = False
    getattr(rec, how)()


def notices():
    return [d[1:3] for d in xbmcgui.DIALOGS if d[0] == 'notify']


real_probe = playback.probe
rec = playback.LiveRecovery()
watch(rec); drop(rec)
check('a dropped channel is opened again', len(P.PLAYED) == 1 and '/101.ts' in P.PLAYED[0][0])
check('in fullscreen, as it was', P.PLAYED[0][2] is False)
check('the message gives the reason', notices() == [(
    'Stream unexpectedly disconnected',
    'Reason: the server ended the stream. Reconnecting automatically...')])
check('the group is kept', playback.zap_state()['cat'] == '1')

n = len(P.PLAYED); rec._acted = 0
watch(rec, ago=60); drop(rec)
check('dropping again soon after: not opened again', not P.PLAYED and 'dropped twice' in notices()[0][1])

rec = playback.LiveRecovery()
watch(rec, full=False); drop(rec)
check('behind the menu it stays there', len(P.PLAYED) == 1 and P.PLAYED[0][2] is True)

rec = playback.LiveRecovery()
watch(rec); drop(rec, 'onPlayBackStopped')
check('stopped by the viewer: left alone', not P.PLAYED and not notices())

watch(rec); drop(rec, 'onPlayBackError'); rec.onPlayBackEnded()
check('error and ended for one drop: opened once', len(P.PLAYED) == 1 and len(notices()) == 1)

rec = playback.LiveRecovery()
watch(rec); P.FILE = '/storage/film.mkv'; rec.onPlayBackStarted(); rec.onAVStarted(); drop(rec)
check('a film ending does not bring a channel back', not P.PLAYED and not notices())
watch(rec); rec.onPlayBackStarted(); drop(rec, 'onPlayBackError')
check('nor does a film that fails to start', not P.PLAYED and not notices())

server.DEAD.add('101')
watch(rec); drop(rec)
check('offline: says so, and is not opened', not P.PLAYED and 'HTTP 404' in notices()[0][1]
      and 'Not reconnecting' in notices()[0][1])
server.DEAD.clear()

asked = []


def answers(*replies):
    left = list(replies); asked.clear()

    def fake(url, timeout):
        asked.append(url)
        return left.pop(0) if len(left) > 1 else left[0]
    playback.probe = fake


answers((False, 'HTTP 403'))
watch(rec); drop(rec)
check('refused: the server is asked only once', len(asked) == 1 and not P.PLAYED)
answers((False, '[Errno 101] Network is unreachable'), (False, 'timed out'), (True, ''))
watch(rec); drop(rec)
check('no internet: waits for it, then reconnects', len(asked) == 3 and len(P.PLAYED) == 1
      and [m for _, m in notices()] == ['Reason: no internet connection. Reconnecting automatically...'])
rec = playback.LiveRecovery()
answers((False, 'timed out'))
watch(rec); drop(rec)
check('never comes back: gives up and says so', not P.PLAYED and notices()[-1][0] == 'Could not reconnect')


def zapped(url, timeout):       # the viewer picks another channel meanwhile
    playback.remember_zap('1', '102', row={'adult': 0})
    return True, ''


playback.probe = zapped
watch(rec); drop(rec)
check('the viewer chose another channel: left alone', not P.PLAYED and not notices())


def left(url, timeout):
    xbmcgui.Window(10000).clearProperty(common.PROP_UI_OPEN)
    return True, ''


playback.probe = left
xbmcgui.Window(10000).setProperty(common.PROP_UI_OPEN, '1')
watch(rec); drop(rec)
check('the viewer left the add-on: left alone', not P.PLAYED and not notices())

playback.probe = real_probe
xbmcaddon.SETTINGS['zap_recover'] = 'false'
watch(rec); drop(rec)
check('switched off in settings: left alone', not P.PLAYED and not notices())
sys.exit(1 if fails else 0)

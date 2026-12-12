"""Guide search: sections (on now / coming up / catch-up), OK = live when on now,
and the FFmpeg Direct engine falls back to Kodi's player when it cannot play.

Run from the repo root: python3 tests/epg_search_test.py
"""
import os, re, sys, tempfile, runpy, time, urllib.parse
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon, xbmcplugin, xbmcgui, xbmc
srv = fake_server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
         epg_enable='true', epg_past_days='7', check_stream='false', zap_recover='true')
from resources.lib import sync, playback
sync.run_sync('full')
fails = 0
def check(name, ok):
    global fails
    fails += not ok; print('%s %s' % ('PASS' if ok else 'FAIL', name))
def run(q):
    sys.argv = ['plugin://plugin.video.xtreamteam/', '1', q]
    runpy.run_path(os.path.join(ADDON, 'main.py'), run_name='__main__')

xbmcplugin.ITEMS.clear(); run('?action=search_epg&q=show')
folders = [(re.sub(r'\[[^\]]*\]', '', li.label), u) for u, li, f in xbmcplugin.ITEMS]
names = [re.sub(r'\s+', ' ', n).strip() for n, _ in folders]
check('first screen: sections with counts, catch-up before coming up: %s' % names,
      len(names) == 3 and names[0].startswith('On now (2') and names[1].startswith('Catch-up (')
      and names[2].startswith('Coming up ('))
def section(key):
    xbmcplugin.ITEMS.clear(); run('?action=search_epg&q=show&section=%s' % key)
    return list(xbmcplugin.ITEMS)
now_items = section('now'); next_items = section('next'); past_items = section('past')
check('on now: both channels (%d)' % len(now_items), len(now_items) == 2)
starts = [int(dict(urllib.parse.parse_qsl(u.split('?', 1)[1]))['start']) for u, _, _ in past_items]
check('catch-up: %d items, newest first' % len(starts), starts and starts == sorted(starts, reverse=True))
check('catch-up only from the archive channel', all('News One' in li.label for _, li, _ in past_items))
check('rows lead with the channel: %s' % now_items[0][1].label, now_items[0][1].label.startswith('1  News One') or now_items[0][1].label.split('  ')[0].isdigit())
check('catch-up rows carry the programme length (Kodi shows it)', past_items[0][1].tag.d.get('duration') and past_items[0][1].tag.d['duration'] > 0)
check('info says what OK does', now_items[0][1].tag.d.get('plot', '').startswith('[B]OK: watch live'))
ctx = dict(now_items[0][1].ctx)
check('context menu has restart for the archive channel', any('Watch from the beginning' in k for k, _ in now_items[0][1].ctx + now_items[1][1].ctx))
xbmcplugin.ITEMS.clear(); run('?action=search_epg&q=zzznothing')
check('nothing found: says so', len(xbmcplugin.ITEMS) >= 1 and 'Nothing found' in xbmcplugin.ITEMS[0][1].label)

# OK on a programme on now: plays live straight away, no popup
url = [u for u, li, _ in now_items if 'News One' in li.label][0]
xbmcgui.DIALOGS.clear(); n = len(xbmc.Player.PLAYED)
run(url[url.index('?'):])
check('OK on "on now" plays live without a question', len(xbmc.Player.PLAYED) == n + 1 and '/live/' in xbmc.Player.PLAYED[-1][0]
      and not [d for d in xbmcgui.DIALOGS if d[0] == 'contextmenu'])

# OK on an upcoming programme asks; "watch now" plays the channel with its number
url = [u for u, li, _ in next_items if 'News One' in li.label][0]
xbmcgui.DIALOGS.clear(); xbmcgui.Dialog.CTX = 1; n = len(xbmc.Player.PLAYED)
run(url[url.index('?'):])
asked = [d[1] for d in xbmcgui.DIALOGS if d[0] == 'ctx']
check('upcoming: asks %s' % (asked[:1],), asked and asked[0][0].startswith('Set reminder') and asked[0][1] == 'Watch 1  News One now')
check('upcoming -> "watch now" plays the channel, labelled "1  News One"',
      len(xbmc.Player.PLAYED) == n + 1 and xbmc.Player.PLAYED[-1][1] == '1  News One')
xbmcgui.Dialog.CTX = 0
from resources.lib import reminders
run(url[url.index('?'):])
check('upcoming -> "set reminder" sets it', len(reminders.load()) == 1)
xbmcgui.Dialog.CTX = -1; n = len(xbmc.Player.PLAYED)
run(url[url.index('?'):])
check('upcoming -> cancel does nothing', len(xbmc.Player.PLAYED) == n and len(reminders.load()) == 1)

# a recording from search: labelled with channel; Info and Guide work while it plays
url = past_items[0][0]
n = len(xbmc.Player.PLAYED); run(url[url.index('?'):])
played = xbmc.Player.PLAYED[-1]
check('recording labelled "%s"' % played[1], len(xbmc.Player.PLAYED) == n + 1 and played[1].startswith('1  News One: ') and '/timeshift/' in played[0])
from resources.lib import zapper, overlay
banners = []
overlay.show_banner = lambda row, extra='', during=None: banners.append((row['name'], extra))
xbmc.BUILTINS.clear(); zapper.handle('info')
check('Info during the recording: channel banner %s' % banners, banners and banners[-1][0] == 'News One' and banners[-1][1].startswith('Recording: '))
import resources.lib.guide as guide_mod
opened = []
guide_mod.open_guide = lambda cat='*', sid=None, before_show=None: opened.append(sid)
zapper.handle('guide')
check('Guide during the recording opens the add-on grid at the channel (%s)' % opened, opened == ['101'] and not xbmc.BUILTINS)
xbmc.Player.FILE = ''

# FFmpeg Direct cannot load: first failure switches to Kodi's player for the session
S['live_engine'] = '1'
xbmc.getCondVisibility = lambda c: 'inputstream.ffmpegdirect' in c
from resources.lib.catalog import Catalog
c = Catalog(playback.common.catalog_path()); row = c.get('live', '101'); c.close()
_, li = playback.live_item(row)
check('ffmpegdirect used when selected', li.props.get('inputstream') == 'inputstream.ffmpegdirect' and 'inputstreamaddon' not in li.props)
xbmc.Player.isPlayingVideo = lambda self: False   # FFmpeg Direct never shows a picture
playback.start_live(row, '1')
# from the grid guide: only the catch-up section
xbmcplugin.ITEMS.clear(); run('?action=search_epg&q=show&section=past')
check('section=past lists just catch-up', xbmcplugin.ITEMS and all('action=epg_pick' in u for u, _, _ in xbmcplugin.ITEMS))
# grid guide context menu: "Search catch-up for this show" opens that list
from resources.lib import guide
g = guide.GuideWindow('x', ADDON, 'default', '1080i'); g.setup('*', None); g.onInit()
asked = []
def pick(self, o):
    asked.append(o); return [i for i, x in enumerate(o) if 'catch-up' in x][0] if any('catch-up' in x for x in o) else -1
xbmcgui.Dialog.contextmenu = pick
xbmc.BUILTINS.clear() if hasattr(xbmc, 'BUILTINS') else None
now = time.time(); g._menu(0, {'start': now - 60, 'stop': now + 600, 'title': 'Show A'})
check('guide menu offers catch-up search', any('Search catch-up for this show' in x for x in asked[0]))
check('guide menu: no entry for a "no information" cell',
      not any('catch-up' in x for x in (asked.clear() or g._menu(0, {'start': now, 'stop': now + 60, 'title': 'No programme information', 'noinfo': True}) or asked[0])))
rec = playback.LiveRecovery(); n = len(xbmc.Player.PLAYED); xbmcgui.DIALOGS.clear()
rec.onPlayBackError()
retried = xbmc.Player.PLAYED[n:]
check('after it fails: retried once (%d)' % len(retried), len(retried) == 1)
_, li = playback.live_item(row)
check('ffmpegdirect no longer used this session', 'inputstream' not in li.props)
check('viewer told', any('FFmpeg Direct' in str(d) for d in xbmcgui.DIALOGS))
import threading
for t in [t for t in threading.enumerate() if t.name == 'ffd-watch']:
    t.join(20)
srv.shutdown()
sys.exit(1 if fails else 0)

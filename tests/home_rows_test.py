"""Rows of channels on a skin's home screen: recent channels, and reading a list again."""
import os, runpy, sys, tempfile
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon, xbmcgui, xbmcplugin
srv = fake_server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
         epg_enable='true', epg_past_days='2', hide_adult='true', check_stream='false')
from resources.lib import common, playback, sync
from resources.lib.catalog import Catalog
bad = False


def check(name, ok):
    global bad
    bad = bad or not ok
    print(('PASS ' if ok else 'FAIL ') + name)


def stamp(value=None):
    win = xbmcgui.Window(10000)
    if value is not None:
        win.setProperty(common.PROP_LISTS, value)
    return win.getProperty(common.PROP_LISTS)


sync.run_sync('full')
catalog = Catalog(common.catalog_path())
rows = [r for r in catalog.items('live', None) if not r['adult']][:2]
catalog.close()
stamp('old')
for r in rows:
    playback.remember_zap('1', r['stream_id'], row=r)
check('watching a channel has the rows read again', stamp() not in ('', 'old'))
stamp('old')
common.toggle_fav(rows[0]['stream_id'])
check('so does a favourite', stamp() not in ('', 'old'))

xbmcplugin.ITEMS.clear()
sys.argv = ['plugin://plugin.video.xtreamteam/', '1', '?action=live_list&cat=recent&t=123']
runpy.run_path(ADDON + '/main.py', run_name='__main__')
urls = [u for u, _, _ in xbmcplugin.ITEMS]
check('recent channels, newest first', [('id=%s&' % r['stream_id']) in u + '&' for r, u in zip(rows[::-1], urls)] == [True, True])
check("each goes on in its own group, not in 'recent'",
      all('cat=%s' % playback.own_group(r) in u for r, u in zip(rows[::-1], urls)))
sys.exit(1 if bad else 0)

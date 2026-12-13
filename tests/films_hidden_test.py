"""The add-on's own menu has films, series and search only when the setting says so."""
import os, runpy, sys, tempfile
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon, xbmcplugin
srv = fake_server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss', epg_enable='true')
FILMS = {'Movies', 'Series', 'Discover (ratings, trending, popular)', 'Search', 'Continue watching'}
bad = False


def check(name, ok):
    global bad
    bad = bad or not ok
    print(('PASS ' if ok else 'FAIL ') + name)


def menu():
    xbmcplugin.ITEMS.clear()
    sys.argv = ['plugin://plugin.video.xtreamteam/', '1', '?']
    runpy.run_path(ADDON + '/main.py', run_name='__main__')
    return {li.label for _, li, _ in xbmcplugin.ITEMS}


from resources.lib import watching
watching.load = lambda: {'x': {}}
off = menu()
check('hidden unless asked for', not off & FILMS)
check('live TV, catch-up and the guide search stay',
      {'Live TV', 'Catch-up (TV archive)', 'Search the TV guide', 'Settings'} <= off)
S['show_films'] = 'true'
check('all shown with the setting on', menu() - off == FILMS)
sys.exit(1 if bad else 0)

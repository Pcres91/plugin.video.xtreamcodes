"""The living room look: menu, channel list, OK to fullscreen, and the channel panel.

Run from the repo root: python3 tests/living_test.py
"""
import os
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
userdata = tempfile.mkdtemp()
import fake_server_skin as server   # noqa: E402
server.LIVE += [                        # versions of News One, and a timeshift channel
    dict(server.LIVE[0], num=5, name='News One HD', stream_id=105, epg_channel_id='', tv_archive=0),
    dict(server.LIVE[0], num=6, name='News One HEVC HB (1080p)', stream_id=106, epg_channel_id='', tv_archive=0),
    dict(server.LIVE[0], num=7, name='News One +1', stream_id=107, epg_channel_id='', tv_archive=0)]
import xbmcaddon, xbmcgui, xbmc, xbmcvfs   # noqa: E402
xbmcvfs.translatePath = lambda p: p.replace('special://userdata', userdata)

srv = server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
         epg_enable='true', epg_past_days='2', hide_adult='true', page_size='0',
         check_stream='false', check_timeout='3', mark_offline='true', live_format='0',
         skin='2', merge_versions='true', compact_rows='false', panel_key='true', zap_enable='false', zap_fast='true', show_logos='false',
         tv_autoplay='false', zap_debounce='0', show_films='true')

from resources.lib import searchpage, common, keymap, living, livingguide, livingpanel   # noqa: E402
from resources.lib import logocheck, overlay, playback, sync, theme, zapper   # noqa: E402
from resources.lib.epg import EPG   # noqa: E402

fails = 0


def check(name, ok):
    global fails
    fails += not ok
    print('%s %s' % ('PASS' if ok else 'FAIL', name))


sync.run_sync('full')
check('setting 2 is the living room look', theme.name() == 'living' and theme.skin_dir() == 'living')

# ------------------------------------------------------------------ names
for name, want in (('Harbour One', 'HO'), ('UK: BBC 1 HD', 'BBC1'), ('ITV', 'ITV'), ('Kids', 'KI'),
                   ('', '?'), ('!!!', '?'), ('Sky Sports Main Event', 'SSM')):
    check('initials of %r: %s' % (name, living.initials(name)), living.initials(name) == want)
check('time left', living.left_text({'stop': 1060}, 1000) == '1 minute left'
      and living.left_text({'stop': 1000 + 5400}, 1000) == '1 h 30 min left')
key = living.version_key
check('versions of a channel have one key', len({key(n) for n in (
    'Sky News', 'Sky News HD', 'Sky News SD', 'Sky News UHD', 'Sky News HEVC HB (1080p)',
    'Sky News (Backup)', 'Sky News \u1d34\u1d30')}) == 1)
check('different channels do not', len({key(n) for n in (
    'ITV', 'ITV +1', 'ITV 2', 'UK: ITV', 'ES: ITV', 'ITV (West)', '4K', 'HD')}) == 8)
check('spacing around + does not matter', key('ITV+1 HD') == key('ITV +1'))

# ------------------------------------------------------------------- menu
w = living.LivingWindow(theme.TV_XML, ADDON, 'living', '1080i')
w.onInit()
time.sleep(0.4)
g, c, s, b = w.getControl(100), w.getControl(200), w.getControl(500), w.getControl(110)


def labels(ctl):
    return [i.label for i in ctl.items]


check('menu: sections first, then groups: %s' % labels(g),
      labels(g) == ['Films', 'Series', 'Search', 'Settings', 'Find a channel',
                    'Favourites', 'Recent', 'News', 'Sport', 'All groups'])
check('opens on the first group, one row per channel: %s' % labels(c),
      w.cat_id == '1' and labels(c) == ['News One', 'Movie Box', 'News One +1'])
check('header and position: %s, %s' % (w._props['header'], w._props['position']),
      w._props['header'] == 'News' and w._props['position'] == '1 of 3')


def press(gid, win=w):
    win.getControl(100).sel = [x['id'] for x in win.groups].index(gid)
    win.onClick(100)


for shown in ('false', 'true'):
    xbmcgui.Dialog.ANSWERS[:] = [2]      # 'Hide' or 'Show Films, Series and Search'
    press('#settings')
    first = ['Settings', 'Find a channel'] if shown == 'false' else ['Films', 'Series', 'Search', 'Settings']
    check('Films, Series and Search go and come back together: %s' % labels(g)[:4],
          S['show_films'] == shown and labels(g)[:len(first)] == first
          and w.groups[g.sel]['id'] == '#settings' and g.items[0].getProperty('section') == '1')


for value, want in (('', 'CC1B2A2A'), ('100', 'FF1B2A2A'), ('0', '001B2A2A')):
    S['background'] = value
    living.background()
    got = xbmcgui.Window(10000).getProperty('xtreamteam.background')
    check('background %s%%: %s' % (value or 'not set', got), got == want)
xbmcgui.Dialog.ANSWERS[:] = [3, 5]      # 'Menu background', '50%'
press('#settings')
check('background chosen in the menu: %s' % S['background'], S['background'] == '50'
      and xbmcgui.Window(10000).getProperty('xtreamteam.background') == '7F1B2A2A')

press('2')
check('OK on a group shows it', labels(c) == ['Sport HD', 'Kids'] and w._focus == 200)
asked, stopped = [], []
real_open, real_stop = searchpage.open_search, living.playback.stop_playback
living.playback.stop_playback = lambda reason='': stopped.append(reason)
for section, kind in (('#films', 'vod'), ('#series', 'series'), ('#search', 'vod')):
    searchpage.open_search = lambda kind='vod': asked.append(kind)
    press(section)
    check('%s opens the search page, and the channel plays on' % section,
          asked[-1:] == [kind] and not w.closed and not stopped)
searchpage.open_search = lambda kind='vod': 'action=vod_cats'
other = living.LivingWindow(theme.TV_XML, ADDON, 'living', '1080i')
other.onInit()
press('#films', other)
check('a list chosen there closes TV mode first: %s' % other.then, other.closed and stopped
      and other.then == 'ActivateWindow(Videos,"plugin://%s/?action=vod_cats")' % common.ADDON_ID)
searchpage.open_search, living.playback.stop_playback = real_open, real_stop
press('fav')
check('empty favourites say how to add one', 'Press Right' in w._props['empty'] and not c.items
      and w._props['title'] == '')
w.onClick(200); w.onClick(401); w.onClick(402)      # nothing there: must not fail
w._page(1)

xbmcgui.Dialog.ANSWERS[:] = ['movie']
press('#find')
check('find a channel: %s' % labels(c), labels(c) == ['Movie Box'] and w._props['header'] == 'Matches for "movie"')
xbmcgui.Dialog.ANSWERS[:] = ['zzz']
press('#find')
check('nothing found says so', w._props['empty'] == 'No channel matches.')
typed = []
for n in (59, 60, 67, 142, 149):
    w.onAction(xbmcgui.Action(n))
    typed.append(w._digits)
    w._clear_digits()
check('number keys work from a keyboard or a remote: %s' % typed, typed == ['1', '2', '9', '2', '9'])

# ------------------------------------------------------------ all groups
press('#groups')
check('the menu marks All groups while it is open',
      [i.label for i in g.items if i.props.get('active')] == ['All groups'])
check('all groups with counts, versions as one: %s' % [(i.label, i.l2) for i in b.items],
      [(i.label, i.l2) for i in b.items] == [('All channels', ''), ('News', '3'), ('Sport', '2')]
      and w._focus == 110 and w._props['browse'] == '1')


def option(pos, pick):
    b.sel = pos
    xbmcgui.Dialog.CTX = pick
    w.onAction(xbmcgui.Action(2))           # Right
    return xbmcgui.DIALOGS[-1][1]


opened = []
import resources.lib.guide as guide_module   # noqa: E402
real_guide, guide_module.open_guide = guide_module.open_guide, lambda cat, sel=None: opened.append(cat)
opts = option(1, 0)
check('the first is that group\'s guide', opened == ['1'])
option(1, 1)
check('Right offers the options: %s' % opts, opts[:3] == ['Guide for this group', 'Remove from the menu', 'Hide this group'])
check('taken off the menu', common.load_json('menu_groups.json', None) == ['2'] and 'News' not in labels(g)
      and b.sel == 1 and w._props['browse'] == '1')
option(1, 1)
check('and put back', 'News' in labels(g))
option(2, 2)
check('hidden: gone from the list and the menu', 'Sport' not in labels(b) and 'Sport' not in labels(g))
common.save_hidden({})
w.catalog.hidden = {}
w.load_groups()
w._browse()
w.onAction(xbmcgui.Action(92))
check('and the open group again after Back', [i.label for i in g.items if i.props.get('active')]
      == [x['name'] for x in w.groups if x['id'] == w.cat_id])
check('Back returns to the menu, not out', not w.closed and w._focus == 100 and not w._props['browse'])
press('#groups')
b.sel = 0
w.onClick(110)
check('OK opens a group: all channels', w.cat_id == '*' and len(c.items) == 5 and 'All channels' in labels(g)
      and not w._props['browse'])

real_rows, during = w._live_rows, {}
w._live_rows = lambda cat: (during.update(header=w._props['header'], rows=len(c.items), browse=w._props['browse']),
                            real_rows(cat))[1]
press('#groups')
b.sel = 2
w.onClick(110)
check('choosing a group shows its name and no old channels while it is read: %s' % during,
      during == {'header': 'Sport', 'rows': 0, 'browse': ''} and labels(c) == ['Sport HD', 'Kids'])
w._live_rows = real_rows
w.load_channels('*')

# the guide of a group: Left on it in the menu, once it is open
w.load_channels('2')
opened[:] = []
w.setFocusId(200)
w.onAction(xbmcgui.Action(1))
w.setFocusId(100)           # Kodi moves the highlight, then tells us
g.sel = [x['id'] for x in w.groups].index('2')
w._was_on = 200
w.onAction(xbmcgui.Action(1))
check('Left from the channels only reaches the menu', not opened)
w.onAction(xbmcgui.Action(1))
check('Left again opens the guide of the group that is open', opened == ['2'])
guide_module.open_guide = lambda cat, sel=None: (opened.append(cat), w.setFocusId(200))     # as Kodi does
w.onAction(xbmcgui.Action(1))
check('and the highlight is back on the group afterwards', opened.pop() == '2' and w._focus == 100)
g.sel = [x['id'] for x in w.groups].index('1')
w.onAction(xbmcgui.Action(1))
check('not on a group that is not open', opened == ['2'])
xbmcgui.Dialog.CTX = 0
w.onAction(xbmcgui.Action(117))
check('the menu key offers the guide of any group', opened == ['2', '1'])
xbmcgui.Dialog.CTX = -1
w.onAction(xbmcgui.Action(117))
check('closing that menu does nothing', opened == ['2', '1'] and not w.browsing)
guide_module.open_guide = real_guide
w.setFocusId(200)
w.load_channels('*')

# --------------------------------------------------------------- channels
w._last_pos = -1
time.sleep(0.4)
first = c.items[0]
check('a channel without a logo gets a coloured tile with initials',
      re.match('^[0-9A-F]{8}$', first.props['tile']) and 'NO' in first.props['initials'])
check('number, programme, end time and progress: %s' % first.props,
      first.props['num'] == '1' and first.l2 and first.props['until'].startswith('until ')
      and 0 <= int(first.props['percent']) <= 100)
check('highlighted channel: %s' % w._props['when'], w._props['title'].lower().startswith('news1.uk'))
check('News One has catch-up: earlier programmes are listed too',
      any('watch again' in i.label for i in s.items) and len(s.items) == len(w.sched))
check('More says how many versions there are', w._props['more_button'] == 'More (3 versions)')
w.onAction(xbmcgui.Action(185))
check('CH- goes a page down', c.sel == 4 and not xbmc.Player.PLAYED)
w.onAction(xbmcgui.Action(184))
check('CH+ goes a page up', c.sel == 0)
c.sel = 1
w._last_pos = -1
time.sleep(0.4)
check('without catch-up only what is later is listed',
      all(p['start'] > time.time() for p in w.sched) and len(w.sched) > 3)
c.sel = 0
w.onAction(xbmcgui.Action(3))
time.sleep(0.3)
check('a key press brings the details of the new channel: %s' % w._props['position'],
      w._props['position'] == '1 of 5')
shown, w._show_channel = [], lambda guide, row, keep_selection=False: shown.append(row['name'])
for n in (1, 2, 3):
    c.sel = n
    w.onAction(xbmcgui.Action(4))
    time.sleep(0.06)
check('not for channels passed on the way: %s' % shown, not shown)
time.sleep(0.4)
check('only where the cursor rests: %s' % shown, shown == ['Kids'])
del w._show_channel
c.sel = 1
w._last_pos = -1
time.sleep(0.4)
guide = EPG(common.epg_path())
drawn = list(s.items)
w._show_channel(guide, w.rows[1], keep_selection=True)
check('the minute refresh leaves the schedule alone', all(x is y for x, y in zip(s.items, drawn)))
w._focus, s.sel = 500, 2
at = w.sched[2]['start']
living.reminders.toggle(w.rows[1], w.sched[3])
w._show_channel(guide, w.rows[1])
check('a reminder shows, and the cursor stays: %s' % labels(s)[3], 'reminder set' in labels(s)[3]
      and w.sched[s.sel]['start'] == at)
living.reminders.toggle(w.rows[1], w.sched[3])
w._focus = 200
w._last_pos = -1
guide.close()
time.sleep(0.4)
check('position follows the cursor', w._props['position'] == '2 of 5')

w.onClick(200)
check('OK goes straight to fullscreen: %s' % (xbmc.Player.PLAYED,),
      xbmc.Player.PLAYED and xbmc.Player.PLAYED[-1][2] is False)
check('the picture is labelled', w._props['playing_name'] == 'Movie Box')
xbmc.BUILTINS.clear()
w.onClick(200)
check('OK on the channel playing goes back to it', xbmc.BUILTINS == ['ActivateWindow(fullscreenvideo)'])

w.onClick(401)
check('the button adds a favourite', common.load_favs() == ['102'] and w._props['fav_button'] == 'Remove favourite'
      and c.items[1].label == 'Movie Box  *')
w.onClick(401)
check('and removes it', common.load_favs() == [] and c.items[1].label == 'Movie Box')

# versions
c.sel = 0
xbmcgui.Dialog.CTX = 0
xbmcgui.Dialog.ANSWERS[:] = [2]
w.onClick(402)
check('choosing a version plays it and keeps it: %s' % (xbmc.Player.PLAYED[-1][1],),
      '/106.' in xbmc.Player.PLAYED[-1][0] and labels(c)[0] == 'News One HEVC HB (1080p)'
      and common.load_json('versions.json', {}) == {'news one': '106'})
rows, versions = living.merge(w.catalog.items('live', '1'), '105')
check('the version playing is the one shown', rows[0]['stream_id'] == '105' and len(versions['105']) == 3)
check('every version leads to its row', w.index['101'] == w.index['105'] == w.index['106'] == 0)
common.save_json('versions.json', {})

# recent
press('recent')
check('recent channels, newest first: %s' % labels(c), labels(c) == ['News One HEVC HB (1080p)', 'Movie Box'])
c.sel = 1
w.onClick(200)
check('from Recent, zapping continues in the own group', playback.zap_state()['cat'] == '1' and w.cat_id == 'recent')

# settings
for pick, name in ((1, 'merge_versions'), (0, 'compact_rows')):
    before = S[name]
    xbmcgui.Dialog.ANSWERS[:] = [pick]
    press('#settings')
    check('settings switch %s' % name, S[name] != before)
check('smaller rows reach the layout', w._props['compact'] == '1')
press('1')
check('every version listed when merging is off', len(c.items) == 5)
S.update(merge_versions='true', compact_rows='false')
press('*') if '*' in [x['id'] for x in w.groups] else w.load_channels('*')

playback.set_offline('103', True)
guide = EPG(common.epg_path())
at = labels(c).index('Sport HD')
w._fill_labels(guide, at, force=True)
check('offline channel says so, without colour markup',
      c.items[at].l2 == 'Offline' and '[' not in c.items[at].label and not c.items[at].props['until'])
playback.set_offline('103', False)
w._fill_labels(guide, at, force=True)
check('and recovers', c.items[at].l2 != 'Offline' and c.items[at].props['until'])
guide.close()

# ------------------------------------------------------------------ logos
bad = []
logocheck.WAIT = 0
base = S['server']
S['show_logos'] = 'true'
checker = logocheck.Checker(bad.append)
checker.look([base + '/nothing.png', '', base + '/live/a/b/c.ts'])
time.sleep(0.6)
check('a logo answered with no picture is found: %d' % len(bad), bad == [base + '/nothing.png']
      and logocheck.is_bad(bad[0]) and not logocheck.is_bad(base + '/live/a/b/c.ts'))
check('no answer is not held against the logo', logocheck.loads('http://127.0.0.1:1/x.png'))
check('remembered', bad[0] in common.load_json('bad_logos.json', {}))
S['show_logos'] = 'false'

# a logo host that does not answer must not hold up the window
import socket   # noqa: E402
asked_at, real_connect = [], socket.create_connection


def slow(at, timeout=None):
    asked_at.append(at)
    time.sleep(0.5)
    if at[0] == 'dead.example':
        raise OSError('no answer')
    return type('S', (), {'close': lambda self: None})()


socket.create_connection = slow
S['show_logos'] = 'true'
urls, told = ['http://dead.example/a.png', 'http://dead.example/b.png', 'http://up.example/c.png'], []
t0 = time.time()
first = common.logos_now(urls, lambda: told.append(1))
check('logos: no waiting, and none until the host is known', time.time() - t0 < 0.2 and not any(first.values()))
time.sleep(0.8)
check('each host is asked once: %s' % asked_at, sorted(asked_at) == [('dead.example', 80), ('up.example', 80)])
check('then the window is told, and shows what works', told == [1] and common.logos_now(urls)
      == {urls[0]: '', urls[1]: '', urls[2]: urls[2]})
hosts = common._logo_hosts()
for h in hosts.values():
    h[0] -= common.LOGO_TTL + 1
xbmcgui.Window(10000).setProperty(common.PROP_LOGO_HOSTS, __import__('json').dumps(hosts))
check('an old answer still counts while it is asked again',
      common.logos_now(urls, lambda: told.append(2))[urls[2]] == urls[2])
time.sleep(0.8)
check('asked again, nothing changed, nobody told', len(asked_at) == 4 and told == [1])
socket.create_connection, S['show_logos'] = real_connect, 'false'

# --------------------------------------------- coming back to the same group
xbmc.Player.FILE = ''
w.cat_id = '2'
xbmcgui.Window(10000).setProperty(living.PLACE, '2')
back = living.LivingWindow(theme.TV_XML, ADDON, 'living', '1080i')
S['tv_autoplay'] = 'true'
back.onInit()
time.sleep(0.4)
check('opens on the group left, not that of the channel watched last: %s' % back.cat_id, back.cat_id == '2')
check('and that channel keeps its own group for Up/Down', playback.zap_state()['id'] not in back.index
      and playback.zap_state()['cat'] == '1')
check('only once', not xbmcgui.Window(10000).getProperty(living.PLACE))
S['tv_autoplay'] = 'false'
back.close()
check('closing says so', back._props['tuning'] == 'Closing...')
xbmcgui.Window(10000).clearProperty(living.LEAVING)

# ------------------------------------------------------- 'Starting...'
xbmc.Player.FILE = ''
playback.UI['win'] = w
real_play, xbmc.Player.play = xbmc.Player.play, lambda self, *a, **k: None      # Kodi is still opening it
w.play_channel(w.rows[0])
sid = w.rows[0]['stream_id']
time.sleep(3)
check('Starting... stays while there is no picture', w._props['tuning'].startswith('Starting'))
xbmcgui.Window(10000).setProperty(playback.PROP_LIVE_OK, '%s|%f' % (sid, time.time()))
time.sleep(0.5)
check('and goes when there is', w._props['tuning'] == '')
w.play_channel(w.rows[0])
w.play_channel(w.rows[1])
time.sleep(0.5)
check('a second channel keeps its own note', w.rows[1]['name'] in w._props['tuning'])
playback.set_offline(w.rows[1]['stream_id'], True)
time.sleep(0.5)
check('a channel that fails ends it', w._props['tuning'] == '')
playback.set_offline(w.rows[1]['stream_id'], False)
xbmc.Player.play, playback.UI['win'] = real_play, None

# ------------------------------------------------------- programme titles
from resources.lib.epg import plain_title   # noqa: E402
for title, want in (('WSL: Palace v City \u1d38\u1da6\u1d5b\u1d49', 'WSL: Palace v City (Live)'),
                    ('Dr Who \u1d3a\u1d49\u02b7', 'Dr Who (New)'), ('News \u1d34\u1d30', 'News'),
                    ('Am\u00e9lie', 'Am\u00e9lie'), ('Alien\u00b3', 'Alien\u00b3'), ('', '')):
    check('title %r' % plain_title(title), plain_title(title) == want)

# ------------------------------------------------- opening the add-on's menu
import runpy   # noqa: E402
living.leave_menu()
cond = xbmc.getCondVisibility
for what, window, query, want in (
        ('the add-on', True, '', True), ('it for a widget', False, '', False),
        ('the full menu from Settings', True, '?action=menu', False)):
    xbmc.getCondVisibility = lambda c, on=window: on if 'videos' in c else cond(c)
    xbmc.BUILTINS.clear()
    sys.argv = ['plugin://%s/' % common.ADDON_ID, '1', query]
    runpy.run_path(os.path.join(ADDON, 'main.py'), run_name='__main__')
    check('opening %s: TV mode %s' % (what, 'opens' if want else 'does not open'),
          any('action=tv' in x for x in xbmc.BUILTINS) == want)
xbmc.getCondVisibility = lambda c: 'videos' in c
for path, want in (('plugin://%s/' % common.ADDON_ID, True), ('plugin://%s/?action=vod_cats' % common.ADDON_ID, False)):
    xbmc.WINDOWS['Container.FolderPath'] = path
    xbmc.BUILTINS.clear()
    living.leave_menu()
    check('leaving TV mode over %s' % path[-16:], (xbmc.BUILTINS == ['Action(Back)']) == want)
# Kodi crashes if the menu is left while its script is ending: wait until it is read
reads = [True] * 12
late = []


def reading(c):
    if 'IsUpdating' in c:
        if len(reads) > 1:
            late.extend(xbmc.BUILTINS)
        return reads.pop(0) if reads else False
    return 'videos' in c


xbmc.getCondVisibility = reading
for then in (None, 'ActivateWindow(Videos,x)'):
    xbmc.WINDOWS['Container.FolderPath'] = 'plugin://%s/' % common.ADDON_ID
    reads[:], late[:] = [True] * 12, []
    xbmc.BUILTINS.clear()
    living.leave_menu(then)
    check('leaving waits until the menu is read (%s)' % (then or 'Back'),
          not reads and not late and xbmc.BUILTINS == [then or 'Action(Back)'])
xbmc.getCondVisibility = lambda c: 'videos' in c
closing = living.LivingWindow('x', 'x', 'x')
playback.ui_opened()
closing.close()
xbmc.Player.PLAYED.clear()
check('a channel still connecting as TV mode closes does not start',
      closing.play_channel(w.rows[0]) is False and not xbmc.Player.PLAYED)
xbmc.BUILTINS.clear()
sys.argv = ['plugin://%s/' % common.ADDON_ID, '1', '']
runpy.run_path(os.path.join(ADDON, 'main.py'), run_name='__main__')
check('the menu read as TV mode closes does not open it again',
      living.leaving() and not any('action=tv' in x for x in xbmc.BUILTINS))
living.leave_menu()
check('and afterwards it does again', not living.leaving())
xbmc.getCondVisibility = cond

# ---------------------------------------------------------------- the keys
keymap.apply()
text = open(keymap._path()).read()
check('OK, CH+/- and numbers are mapped, Up/Down is not', '<return>' in text and '<select>' in text
      and '<pageup>' in text and '<five>' in text and '<up>' not in text and '<r>' not in text)
ET.fromstring(text)
check('the service understands them', keymap.resolve('zap.keyboard.return') == ('ok', '0', None)
      and keymap.resolve('zap.keyboard.five') == ('digit', '5', None))
S['zap_enable'] = 'true'
keymap.apply()
text = open(keymap._path()).read()
check('with Up/Down on, each key is mapped once per section', text.count('<five>') == 2 and '<up>' in text and '<return>' in text)
S.update(zap_enable='false', skin='0')
keymap.apply()
check('another look removes them', not os.path.exists(keymap._path()))
S['skin'] = '2'

# --------------------------------------------------------------- the panel
w.load_channels('*')
c.sel = 1
xbmc.Player.FILE = ''
w.onClick(200)
xbmc.Player.FILE = xbmc.Player.PLAYED[-1][0]
w.cat_id = '*'
playback.remember_zap('*', '102')
choice = {}


def modal(self):
    self.onInit()
    choice['props'] = dict(self._props)
    choice['focus'] = self._focus
    choice['win'] = self
    choice['act'](self)


livingpanel.Panel.doModal = modal
overlay.show_banner = lambda row, extra='', during=None: (
    choice.update(banner=row['name']), during and during())


def panel(act):
    choice['act'] = act
    xbmcgui.PROPS.pop(livingpanel.PROP_PANEL, None)
    xbmc.BUILTINS.clear()
    xbmc.Player.PLAYED.clear()
    zapper.handle('ok')


def pick(n):
    def act(win):
        choice['cards'] = labels(win.getControl(200))
        choice['sel'] = win.getControl(200).sel
        win.getControl(200).sel = n
        win.onClick(200)
    return act


def press_key(n):
    return lambda win: win.onAction(xbmcgui.Action(n))


panel(press_key(92))
check('OK: what is on, and the channels either side by name: %s' % choice['props']['line'],
      choice['focus'] == 200 and choice['props']['num'] == '2'
      and choice['props']['line'].startswith('Movie Box, then ') and 'left' in choice['props']['left'])
check('Back changes nothing', not xbmc.Player.PLAYED and not xbmc.BUILTINS)
panel(pick(1))
check('one per channel, starting on the one playing: %s' % choice['cards'],
      choice['cards'] == ['News One', 'Movie Box', 'Sport HD', 'Kids', 'News One +1'] and choice['sel'] == 1)
check('which is marked', [i.props['playing'] for i in choice['win'].getControl(200).items] == ['', '1', '', '', ''])
check('OK on the channel playing only closes it', not xbmc.Player.PLAYED)
panel(pick(3))
check('OK on another channel tunes it in fullscreen', xbmc.Player.PLAYED
      and xbmc.Player.PLAYED[-1][1] == '4  Kids' and xbmc.Player.PLAYED[-1][2] is False
      and choice['banner'] == 'Kids')
playback.remember_zap('*', '102')       # from Movie Box
panel(press_key(184))
check('CH+ works with the panel up: %s' % xbmc.Player.PLAYED[-1:], xbmc.Player.PLAYED
      and xbmc.Player.PLAYED[-1][1] == '3  Sport HD')
sent = []
real_digit, zapper.fullscreen_digit = zapper.fullscreen_digit, lambda state, d: sent.append(str(d))
for n in (58, 60, 67, 142, 149):
    panel(press_key(n))
zapper.fullscreen_digit = real_digit
check('number keys work with the bar up, from a keyboard or a remote: %s' % sent,
      sent == ['0', '2', '9', '2', '9'])
panel(press_key(4))
check('Down opens the player controls', xbmc.BUILTINS == ['Action(OSD)'])
panel(press_key(3))
check('Up goes back to TV mode', xbmc.BUILTINS == ['Action(Fullscreen)'])
played = xbmc.Player.FILE
w.close()
xbmc.Player.FILE = played
panel(press_key(3))
check('Up opens TV mode when it is not underneath', 'action=tv' in xbmc.BUILTINS[-1])
xbmc.Player.FILE = '/storage/film.mkv'
panel(lambda win: choice.update(opened=True))
check('any other video: OK does what Kodi does', xbmc.BUILTINS == ['Action(OSD)'] and 'opened' not in choice)

# --------------------------------------------------------------- the guide
xbmc.Player.FILE = ''
gw = livingguide.LivingGuide(theme.GUIDE_XML, ADDON, 'living', '1080i')
gw.setup('1', '107')
gw.onInit()
days = gw.getControl(400)
check('guide: group, channels and position', gw._props['group'] == 'News' and len(gw.rows) == 3
      and gw._props['position'] == '3 of 3')
check('three hours', gw.SPAN == 3 * 3600 and gw.getControl(206).label)
check('a channel with no guide shows one block', [p['title'] for _, p in gw.cells[2]] == ['No information'])
check('gaps are filled', [(p.get('noinfo', False), p['stop'] - p['start']) for p in gw._fill_gaps(
    [{'start': gw.start + 1800, 'stop': gw.start + 3600, 'title': 'x'}], gw.start + gw.SPAN)]
      == [(True, 1800), (False, 1800), (True, 7200)])
check('blocks stay inside the grid', all(gw.X0 <= x.x and x.x + x.w <= 1864 for x in gw.buttons))
check('days start with Now: %s' % labels(days)[:4], labels(days)[0] == 'Now' and 'Today' in labels(days))
gw.onAction(xbmcgui.Action(58))
check('0 reaches the days from anywhere', gw._focus == 400)
gw.onAction(xbmcgui.Action(4))
check('Down goes back to the programmes', gw._focus != 400)
gw.focus_cell(0, time.time())
gw.onAction(xbmcgui.Action(3))
check('Up from the first channel reaches the days', gw._focus == 400)
days.sel = len(days.items) - 1
gw.onClick(400)
check('a day opens at this time of day', gw.start > time.time() + 5 * 86400
      and time.localtime(gw.start).tm_hour == time.localtime().tm_hour and gw._focus != 400)
gw.onAction(xbmcgui.Action(92))
check('Back returns to now first', gw._at_now() and not gw.closed)
xbmc.Player.PLAYED.clear()
gw.focus_cell(1, time.time())
gw.onClick(gw._focus)
check('OK watches in fullscreen', xbmc.Player.PLAYED and xbmc.Player.PLAYED[-1][2] is False)
gw.onAction(xbmcgui.Action(92))
check('Back again closes the guide', gw.closed)

# ----------------------------------------------------------------- layouts
folder = os.path.join(ADDON, 'resources', 'skins', 'living')


def ids(f):
    return {int(c.get('id')) for c in ET.parse(os.path.join(folder, '1080i', f)).iter('control') if c.get('id')}


check('the layouts have the controls the code uses',
      {11, 200} <= ids(theme.PANEL_XML) and {110, 401, 402, 500} <= ids(theme.TV_XML)
      and {400, 300} | set(range(201, 207)) | {b + r for b in (110, 120, 130, 140, 150) for r in range(8)}
      <= ids(theme.GUIDE_XML))
for f in sorted(os.listdir(os.path.join(folder, '1080i'))):
    text = open(os.path.join(folder, '1080i', f)).read()
    missing = [m for m in set(re.findall(r'>(\w+\.png)<', text))
               if not os.path.exists(os.path.join(folder, 'media', m))]
    check('%s: its pictures exist %s' % (f, missing or ''), not missing)

srv.shutdown()
sys.exit(1 if fails else 0)

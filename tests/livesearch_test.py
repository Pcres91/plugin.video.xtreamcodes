"""The search page for live TV: channels and programmes, recent searches, what OK and Right do.

Run from the repo root: python3 tests/livesearch_test.py
"""
import os
import sqlite3
import sys
import tempfile
import time

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import xbmcaddon, xbmcgui   # noqa: E402
xbmcaddon.SETTINGS.update(hide_adult='true', skin='2')
from resources.lib import catalog, common, epg, guide, livesearch, programmes, reminders, searchpage, theme   # noqa: E402

fails = 0


def check(name, ok):
    global fails
    fails += not ok
    print('%s %s' % ('PASS' if ok else 'FAIL', name))


NOW = int(time.time())
H = 3600
# id, name, group, guide id, days of catch-up
LIVE = [(1, 'US: News World', 'us', 'news.us', 0), (2, 'BBC One HD', 'uk', 'bbc1.uk', 3), (3, 'BBC One', 'uk', 'bbc1.uk', 3),
        (4, 'BBC One Wales', 'uk2', 'wales.uk', 0), (5, 'Match TV', 'us', 'match.us', 0), (6, 'Secret', 'hid', 'hid.uk', 3),
        (7, 'Match XXX', 'uk', 'xxx.uk', 3), (8, 'Sky Match', 'uk', '', 0)]


class Client(object):
    def account(self): return {}
    def live_categories(self):
        return [{'category_id': i, 'category_name': n} for i, n in (
            ('us', 'US | News'), ('uk', 'UK | Entertainment'), ('uk2', 'UK | Regional'), ('hid', 'UK | Hidden'))]
    def live_streams(self):
        return [{'stream_id': i, 'num': i, 'name': n, 'category_id': c, 'epg_channel_id': e,
                 'tv_archive': 1 if d else 0, 'tv_archive_duration': d} for i, n, c, e, d in LIVE]
    def vod_categories(self): return []
    def vod_streams(self): return []
    def series_categories(self): return []
    def series(self): return []


def stamp(t): return time.strftime('%Y%m%d%H%M%S +0000', time.gmtime(t))


SHOWS = [('news.us', -H, H, 'News at Ten'), ('news.us', H, 2 * H, 'Match Point'),
         ('bbc1.uk', -H, H, 'The News'), ('wales.uk', -H, H, 'The News'),
         ('bbc1.uk', H, 2 * H, 'Match of the Day'), ('wales.uk', H, 2 * H, 'Match of the Day (Live)'),
         ('bbc1.uk', -30 * H, -29 * H, 'Match of the Day'), ('bbc1.uk', -5 * 24 * H, -5 * 24 * H + H, 'Match of the Day'),
         ('wales.uk', -30 * H, -29 * H, 'Match of the Day'), ('hid.uk', -H, H, 'News Secret'), ('xxx.uk', -H, H, 'News XXX'),
         ('gone.uk', -H, H, 'News Gone'), ('match.us', -H, H, 'Amélie'), ('match.us', 4 * H, 5 * H, 'Spider-Man & Friends')]
SHOWS += [('match.us', n * H, (n + 1) * H, 'Quiz %d' % n) for n in range(10, 40)]
xml = os.path.join(os.environ['PROFILE_DIR'], 'x.xml')
with open(xml, 'w', encoding='utf-8') as f:
    f.write('<tv>%s</tv>' % ''.join('<programme channel="%s" start="%s" stop="%s"><title>%s</title></programme>' % (
        c, stamp(NOW + a), stamp(NOW + b), t.replace('&', '&amp;')) for c, a, b, t in SHOWS))
catalog.build_catalog(Client(), common.catalog_path())
epg.build_db(xml, common.epg_path())
common.save_hidden({'live': ['hid']})
common.save_json('menu_groups.json', ['uk'])
cat = catalog.Catalog(common.catalog_path())

# ------------------------------------------------------------- programmes
for name, want in (('UK | Sky Sports', 'UK'), ('US: News', 'US'), ('|IE| Sport', 'IE'), ('Christmas 2026', ''), ('', '')):
    check('country of %r: %r' % (name, programmes.country(name)), programmes.country(name) == want)

for a, b, same in (('Match of the Day', 'Match of the Day : 19/12/2026', True), ('News', 'News (Live)', True),
                   ('Show [NEW] (New)', 'Show', True), ('News', 'News at Six', False), ('门', '前', False)):
    check('%r and %r are %s' % (a, b, 'one' if same else 'two'),
          (programmes.broadcast(a) == programmes.broadcast(b)) == same)


def find(typed, section):
    g = programmes.Programmes(cat)
    try:
        return [(p['title'], [r['name'] for r in p['rows']]) for p in g.find(typed)[section][0]]
    finally:
        g.close()


got = find('news', 'now')
check('on now: the viewer\'s country first, a broadcast once, hidden and adult channels left out: %s' % got,
      got == [('The News', ['BBC One', 'BBC One Wales']), ('News at Ten', ['US: News World'])])
check('coming up: %s' % find('match', 'next'), find('match', 'next') == [
    ('Match of the Day', ['BBC One', 'BBC One Wales']), ('Match Point', ['US: News World'])])
check('catch-up only where it can still be watched: %s' % find('match', 'past'),
      find('match', 'past') == [('Match of the Day', ['BBC One'])])
common.save_json('versions.json', {'bbc one': '2'})
check('the version chosen before is used', find('news', 'now')[0][1][0] == 'BBC One HD')
common.save_json('versions.json', {})
for typed in ('amelie', 'spiderman', 'spider man and', 'friends'):
    check('%r is found' % typed, find(typed, 'now') or find(typed, 'next'))
check('not the middle of a word, and nothing for nothing', not find('melie', 'now') and not find(' ', 'now'))

# --------------------------------------------------------------- the page
page = livesearch.LiveSearch(theme.SEARCH_XML, ADDON, 'living', '1080i')
page.onInit()
P = page._props
L, R = page.getControl(703), page.getControl(710)


def until(ready):
    for _ in range(150):
        if ready():
            return True
        time.sleep(0.02)
    return False


def keys(text):
    for ch in text:
        page._focus = 1036 if ch == ' ' else 1000 + searchpage.LETTERS.index(ch)
        page.onClick(page._focus)


def look(text, state='found'):
    page._clear()
    keys(text)
    page._focus = 1040
    page.onClick(1040)
    return until(lambda: P.get('state') == state and not page._filling.locked())


def press(i):
    page.onAction(xbmcgui.Action(i))


def shown(): return [(i.props.get('head', ''), i.label) for i in L.items]


check('opens ready to type, with no recent searches', P['mode'] == 'live' and page._focus == 1000 and P['recent'] == '')
keys('match')
check('typing never searches', not P.get('state') and not P.get('counts'))
check('a search: %s, %s' % (P.get('counts'), shown()), look('match') and P['counts'] == '2 channels, 3 programmes'
      and shown() == [('Channels', 'Sky Match'), ('', 'Match TV'), ('Coming up', 'Match of the Day'), ('', 'Match Point'),
                      ('Catch-up', 'Match of the Day')])
check('the highlight goes to the first result', until(lambda: page._focus == 703))
check('what a channel is showing: %r' % L.items[1].l2, L.items[1].l2 == 'On now: Amélie' and L.items[0].l2 == '')
check('when, and where: %r %r' % (L.items[2].l2, L.items[2].props['when']),
      L.items[2].l2 == 'BBC One and 1 other channel' and L.items[2].props['when'][-5:] == common.fmt_time(NOW + H))

# reminders
L.sel = 2
page.onClick(703)
check('OK on what is coming up sets a reminder', len(reminders.load()) == 1 and L.items[2].props['reminder'] == '1')
look('match')
check('which shows in the next search', L.items[2].props['reminder'] == '1')
L.sel = 2
page.onClick(703)
check('and OK again removes it', not reminders.load() and L.items[2].props['reminder'] == '')

# watching
calls = []
for name in ('start_live', 'play_programme', 'restart'):
    setattr(livesearch.playback, name, lambda row, x, name=name: calls.append((name, row['name'])))


def ok(i):
    calls.clear(); page._started = 0; L.sel = i
    page.onClick(703)
    until(lambda: calls)
    return calls[:1]


check('OK on a channel watches it', ok(0) == [('start_live', 'Sky Match')] and not page.closed)
page.onClick(703)
check('a second OK straight away does not start it twice', len(calls) == 1)
check('OK on catch-up plays it', ok(4) == [('play_programme', 'BBC One')])
look('news')
check('OK on what is on now watches it: %s' % shown(), ok(1) == [('start_live', 'BBC One')])


ASKED = []
xbmcgui.Dialog.select = lambda self, title, options: (ASKED.append(options), xbmcgui.Dialog.ANSWERS.pop(0))[1]


def right(i, pick, answers=()):
    calls.clear(); xbmcgui.DIALOGS.clear(); page._started = 0; L.sel = i
    ASKED.clear(); xbmcgui.Dialog.ANSWERS[:] = [pick] + list(answers)
    press(2)
    return ASKED[:1]


page.onFocus(1005); press(2); page._focus = 703; page.onFocus(703)      # Kodi: onFocus, then onAction
check('Right from the keyboard into the list opens nothing', right(1, 0) == [])
menu = right(1, 0)
check('Right on a result: %s' % menu, menu == [['Watch from the beginning', 'Watch BBC One now',
      'Choose another channel (1)...', 'Open the guide there']] and until(lambda: calls) and calls == [('restart', 'BBC One')])
right(1, 2, [0])
check('another channel', until(lambda: calls) and calls == [('start_live', 'BBC One Wales')])
opened = []
guide.open_guide = lambda cat_id, sid, at=None: opened.append((cat_id, sid, at))
right(1, 3)
look('match'); until(lambda: page._focus == 703)
right(2, 3)
check('the guide opens at the channel, and at the time: %s' % opened, opened == [('uk', '3', None), ('uk', '3', NOW + H)])

# a logo that does not load
row = page.lines[0][1]['rows'][0]
page.lines[0][1]['rows'][0] = dict(row, icon='http://x/y.png')
page._logo_failed('http://x/y.png')
check('a broken logo gives way to initials', L.items[0].props['logo'] == '' and 'SM' in L.items[0].props['initials'])

# long sections
look('quiz')
check('a long section is cut short: %s' % shown()[-1:], len(L.items) == 7 and L.items[6].label == 'Show all 30')
L.sel = 6
page.onClick(703)
check('until asked for, and the place is kept', until(lambda: len(L.items) == 30) and L.sel == 6)

# nothing found
check('nothing found says what does match: %s' % P.get('message'), look('matchzzz', 'none') and P['shorter'] == 'match'
      and 'first 5 letters do' in P['message'] and until(lambda: page._focus == 601))
page.onClick(601)
check('and shows it', until(lambda: P['state'] == 'found') and P['query'] == 'match')
check('nothing at all', look('zzz', 'none') and P['shorter'] == '' and until(lambda: page._focus == 602))

# recent searches
check('recent searches, newest first, only those that found something: %s' % page.recent,
      page.recent == ['match', 'quiz', 'news'] == [i.label for i in R.items] and P['recent'] == '1'
      and common.load_json('recent_searches.json', None) == page.recent)
page._clear(); page._focus = 710; R.sel = 2
page.onClick(710)
check('OK on one searches for it', until(lambda: P['state'] == 'found') and P['query'] == 'news'
      and until(lambda: page._focus == 703) and page.recent[0] == 'news')
page._clear(); page._focus = 710; page.onFocus(1005); press(2); page.onFocus(710); R.sel = 0
check('presses handled late: the Right that reaches the list does not open its menu', right(0, 0) == [])
right(0, 0)
check('Right removes it', page.recent == ['match', 'quiz'] and page._focus == 710)
right(0, 1)
check('or all of them', page.recent == [] and P['recent'] == '' and page._focus == 1000)

# an out-of-date answer, a guide from before this version, a failure
keys('news'); page.search(); page.onClick(1037)
time.sleep(0.5)
check('results of what is no longer typed do not show', P['state'] == '' and P['counts'] == '' and page.recent == [])
con = sqlite3.connect(common.epg_path()); con.execute('DROP TABLE shows'); con.commit(); con.close()
check('an older guide: channels are found, and it says so: %s' % P['counts'], look('match')
      and P['counts'] == 'Programmes: after the next guide update' and len(L.items) == 2)
os.remove(common.epg_path())
check('no guide: channels are found', look('match') and len(L.items) == 2)
livesearch.titles.find = lambda *a: 1 / 0
check('a failed search says so', look('match', 'none') and 'didn\'t work' in P['message'])
press(92); press(92)
check('Back clears, then closes', page.closed)
sys.exit(1 if fails else 0)

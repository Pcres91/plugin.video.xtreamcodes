"""The search page: titles as they are typed, ranking, the number keys, and the page itself.

Run from the repo root: python3 tests/searchpage_test.py
"""
import os
import sqlite3
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import xbmc, xbmcaddon, xbmcgui   # noqa: E402
xbmcaddon.SETTINGS.update(hide_adult='true', skin='2')
from resources.lib import catalog, common, searchpage, theme, titles   # noqa: E402

fails = 0


def check(name, ok):
    global fails
    fails += not ok
    print('%s %s' % ('PASS' if ok else 'FAIL', name))


# ------------------------------------------------------------------ titles
for name, want in (('Logan - 2017', ('Logan', '2017')), ('A Cat in Paris (2010)', ('A Cat in Paris', '2010')),
                   ('2012 - 2009', ('2012', '2009')), ('1917 (2019)', ('1917', '2019')), ('2012', ('2012', '')),
                   ('Blade Runner 2049 - 2017', ('Blade Runner 2049', '2017')), ('', ('', ''))):
    check('year taken off %r: %s' % (name, titles.clean(name)), titles.clean(name) == want)
for name, want in (('Amélie', 'amelie'), ("Ocean's Eleven", 'oceans eleven'), ('Spider-Man', 'spider man'),
                   ('Fast & Furious', 'fast and furious'), ('ITV +1', 'itv plus 1'), ('Smørrebrød', 'smorrebrod'),
                   ('门前宝地', '')):
    check('%r is typed %r' % (name, titles.normal(name)), titles.normal(name) == want)

FILMS = [('1', 'Night - 2017', 10), ('2', 'Nightcrawler - 2014', 10), ('3', 'The Night House - 2020', 10),
         ('4', 'One Good Night - 2019', 10), ('5', 'Longlegs - 2024', 10), ('6', 'Longlegs - 2024', 99),
         ('7', 'Longlegs - 1990', 50), ('8', 'The Green Mile - 1999', 10), ('9', 'Spider-Man - 2002', 10),
         ('10', 'Migration - 2023', 10), ('11', 'No Time To Die 007 - 2021', 10), ('12', 'Nightmare XXX - 2001', 10),
         ('13', '门前宝地 - 2001', 10), ('14', 'Nightjar - 2005', 10), ('15', 'Unnight - 2005', 10)]


class Client(object):
    def account(self): return {}
    def live_categories(self): return [{'category_id': '1', 'category_name': 'UK'}]
    def live_streams(self):
        return [{'stream_id': i, 'num': i, 'name': n, 'category_id': '1'} for i, n in enumerate(
            ('UK: Nightlife HD', 'UK: Nightlife SD', 'UK: Nightlife +1'), 100)]
    def vod_categories(self):
        return [{'category_id': '1', 'category_name': 'Drama'}, {'category_id': '2', 'category_name': 'Hidden'}]
    def vod_streams(self):
        return [{'stream_id': i, 'name': n, 'added': a, 'category_id': '2' if i == '14' else '1'}
                for i, n, a in FILMS]
    def series_categories(self): return [{'category_id': '1', 'category_name': 'Drama'}]
    def series(self): return [{'series_id': 1, 'name': 'Night Court (2023)', 'category_id': '1'},
                              {'series_id': 2, 'name': 'Night Court (1984)', 'category_id': '1'}]


catalog.build_catalog(Client(), common.catalog_path())
common.save_hidden({'vod': ['2']})
cat = catalog.Catalog(common.catalog_path())
check('the catalogue update makes the titles table', cat.exists())


def keys(text):
    """The number keys for a text."""
    return [next(g for d, g in titles.NUMBER_KEYS.items() if ch in g) for ch in text]


def films(parts, limit=20):
    rows, total = titles.find(cat, 'vod', parts, limit)
    return [r['title'] for r in rows], total


got, n = films(list('night'))
check('titles starting with it first, shortest first, "The" ignored: %s' % got,
      got == ['Night', 'The Night House', 'Nightcrawler', 'One Good Night'] and n == 4)
check('a hidden group and adult titles stay hidden, as does the middle of a word',
      not {'Nightjar', 'Nightmare XXX', 'Unnight'} & set(got))
got, n = films(keys('nig'))
check('6 4 4 finds Night, and Migration too: %s' % got, got[0] == 'Night' and 'Migration' in got)
rows, n = titles.find(cat, 'vod', keys('nig'), 20, 'mig')
check('the spelling in the box comes first, and nothing is lost', rows[0]['title'] == 'Migration' and n == len(got))
check('the total counts what is not listed', films(list('night'), 2) == (['Night', 'The Night House'], 4))
rows, n = titles.find(cat, 'vod', list('longlegs'))
check('copies of a film are one, the newest; another year is another film',
      [(r['stream_id'], r['title_year']) for r in rows] == [('6', '2024'), ('7', '1990')] and n == 2)
for text in ('green mi', 'the green m', 'greenmi'):
    check('%r finds The Green Mile' % text,
          films(list(text))[0] == films(keys(text))[0] == ['The Green Mile'])
check('spiderman finds Spider-Man', films(list('spiderman'))[0] == ['Spider-Man'])
check('0 is a nought as well as a space', films(keys('007'))[0] == ['No Time To Die 007'])
check('nothing typed finds nothing', films([]) == films([' ']) == films(keys('00')) == ([], 0))
rows, n = titles.find(cat, 'series', list('night'))
check('two series of the same name stay two', n == 2)
rows, n = titles.find(cat, 'live', list('night'))
check('versions of a channel are one, +1 stays apart: %s' % [r['name'] for r in rows], n == 2)
check('titles in other alphabets do not turn up in every search', '门前宝地' not in films(list('zzzz'))[0])

# ---------------------------------------------------------------- the page
speller = titles.Speller(cat)
for text in ('night', 'nightcrawler', 'the green mile', 'longlegs', 'spider man', 'night court'):
    check('the keys for %r read %r' % (text, speller.spell(titles.number_keys(text))),
          speller.spell(titles.number_keys(text)) == text)
check('a word from inside a title, after another: %r' % speller.spell(titles.number_keys('green house')),
      speller.spell(titles.number_keys('green house')) == 'green house')
check('keys that fit nothing stay numbers: %r' % speller.spell('64448111'), speller.spell('64448111') == 'night111')
check('it never shows a word that only adult titles have', 'xxx' not in speller.texts)
check('spelling copes with anything', all(len(speller.spell(q)) == len(q) for q in (
    '', '0', '00', '000000', '6000', '0640', '9' * 40, '60' * 20, '1234567890' * 4)))
t0 = time.time()
for _ in range(1000):
    speller.spell('60' * 20)
check('and takes no time: %.2f ms for the worst' % (time.time() - t0), time.time() - t0 < 2)
check('the part of a title that was typed', (titles.matched('6444', 'The Night House'), titles.matched('843064', 'The Night House'),
      titles.matched('4687', 'The Night House'), titles.matched('999', 'Night')) == ('nigh', 'the ni', 'hous', None))

page = searchpage.SearchPage(theme.SEARCH_XML, ADDON, 'living', '1080i')
page.onInit()
P = page._props
for _ in range(100):
    if page.speller:
        break
    time.sleep(0.02)
check('the highlight starts in the middle of the pad', page._focus == 1005)


def digits(text):
    for d in text:
        page.onAction(xbmcgui.Action(58 + int(d)))


def pad(text):
    for d in text:
        page._focus = 1000 + int(d)
        page.onClick(page._focus)


def until(ready):
    for _ in range(100):
        if ready():
            return True
        time.sleep(0.02)
    return False


def wait(state):
    return until(lambda: P.get('state') == state and not page._filling.locked())


def press_search():
    page._focus = 1040
    page.onClick(1040)


searches = []
real_find = titles.find
titles.find = lambda *a: searches.append(a[1]) or real_find(*a)
digits('644')
check('number keys are typed, and OK is ready to search: %r' % P['query'], P['query'] == 'nig' and page._focus == 1040)
page._clear()
for aid in (146, 144, 144):
    page.onAction(xbmcgui.Action(aid))
check('number keys of a remote (JumpSMS) count too', P['query'] == 'nig' and page._focus == 1040)
page._clear()
pad('644')
check('the pad on screen types the same, and the highlight stays there', P['query'] == 'nig' and page._focus == 1004)
digits('48')
check('typing alone never searches', not searches and not P.get('state'))
press_search()
check('OK searches: %s' % P.get('counts'), wait('found') and P['counts'] == '4 films, 2 series, 2 channels'
      and (P['films'], P['series'], P['channels']) == ('4', '2', '2'))
films_list = page.getControl(700)
check('results are lists: %s' % [i.label for i in films_list.items], films_list.items[0].label == 'Night (2017)'
      and len(page.getControl(701).items) == 2 and len(page.getControl(702).items) == 2)
check('the highlight moves to the first result', until(lambda: page._focus == 700))
page.onAction(xbmcgui.Action(92))
check('Back after results clears the whole search', not page.closed and P['query'] == '' and P['state'] == ''
      and P['counts'] == '' and page._focus == 1005)

digits('64448')
press_search(); wait('found')
pad('7')
check('typing on takes away results that no longer match', P['state'] == '' and P['counts'] == ''
      and page.typed == '644487' and page._focus == 1007)
page.onClick(1037)
check('Delete takes off one', P['query'] == 'night')
press_search()
page._focus = 1002
check('the highlight is left alone if the viewer has moved on', wait('found') and page._focus == 1002)
page._clear()
digits('64')
page.onAction(xbmcgui.Action(92))
check('Back while typing deletes one', len(P['query']) == 1 and not page.closed)
page._clear()
digits('644999')
press_search()
check('nothing found says what does match: %s' % P.get('message'), wait('none') and P['counts'] == 'Nothing found'
      and 'first 3 keys match' in P['message'] and P['shorter'] == 'nig' and until(lambda: page._focus == 601))
page.onClick(601)
check('and shows those results', wait('found') and P['query'] == 'nig')
page._clear()
for typed in ('', '00'):
    digits(typed)
    press_search()
    check('OK with %r typed does nothing' % typed, page.results is None and P['state'] == '')
page._clear()
late = page._asked
page._asked += 1
page._search('644', late)
check('the answer to an older search is dropped', P['state'] == '')

# a key pressed while the results are being filled in
real_item = searchpage.result_item
searchpage.result_item = lambda kind, r: time.sleep(0.15) or real_item(kind, r)
digits('64448')
press_search()
until(page._filling.locked)
t0 = time.time()
digits('7')
took = time.time() - t0
check('a press does not wait for results being shown: %.1f ms' % (took * 1000), took < 0.05 and page.typed == '644487')
until(lambda: not page._filling.locked())
check('and the results, now out of date, do not show', P['state'] == '' and P['counts'] == '' and page._focus == 1040)
searchpage.result_item = real_item

# ------------------------------------------------------- opening a result
page._clear()
digits('64448')
press_search(); wait('found')
xbmc.BUILTINS.clear()
page.getControl(700).sel = 1
freed = []
searchpage.playback.free_connection = lambda: freed.append(1)
page.onClick(700)
until(lambda: xbmc.BUILTINS)
check('OK on a film plays it, and the page stays: %s' % xbmc.BUILTINS, freed and len(xbmc.BUILTINS) == 1 and not page.closed
      and xbmc.BUILTINS[0].startswith('PlayMedia("plugin://') and 'action=play_vod&id=3&' in xbmc.BUILTINS[0]
      and 'title=The+Night+House+-+2020' in xbmc.BUILTINS[0])
page.onClick(700)
check('a second OK straight away does not start it twice', len(xbmc.BUILTINS) == 1)
page._started = 0
started = []
searchpage.playback.start_live = lambda row, cat_id, **kw: started.append((row['name'], cat_id))
page.onClick(702)
check('OK on a channel watches it: %s' % started, until(lambda: started) and started[0][0].startswith('UK: Nightlife')
      and started[0][1] == '1' and not page.closed)
page._started = 0
page.onClick(701)
check('OK on a series closes the page and opens its episodes: %s' % page.then,
      page.closed and page.then.startswith('action=seasons&id='))
page.closed = False
page.onClick(603)
check('Browse films opens the groups of films', page.closed and page.then == 'action=vod_cats')
page.closed = False
page._clear()
page.kind = 'series'
digits('64448')
press_search(); wait('found')
check('opened from Series, the highlight goes to the series', until(lambda: page._focus == 701))

# the box says what was found, not the likeliest word
page.speller.spell, page.known = (lambda typed: 'x' * len(typed)), ('', '')
page._clear()
digits('64448')
check('before: the likeliest word', P['query'] == 'xxxxx')
press_search(); wait('found')
check('after: the word in the first title', P['query'] == 'night')
page.onClick(1037)
check('and Delete keeps it', P['query'] == 'nigh')

page._clear()
digits('6' * 60)
check('the box does not overflow', len(page.typed) == searchpage.MAX_TYPED)
page._clear()
t0 = time.time()
for _ in range(1000):
    digits('6')
    page.onClick(1037)
check('1000 presses handled in %.0f ms' % ((time.time() - t0) * 1000), time.time() - t0 < 1)
page.onAction(xbmcgui.Action(92))
check('Back on an empty page closes it', page.closed)
titles.find = lambda *a: 1 / 0
digits('6')
press_search()
check('a failed search says so', wait('none') and 'didn\'t work' in P['message'])

# ------------------------------------------------------------------ layout
tree = ET.parse(os.path.join(ADDON, 'resources', 'skins', 'living', '1080i', theme.SEARCH_XML))
buttons = {int(c.get('id')): c for c in tree.iter('control') if c.get('id')}
check('every key and list is there', set(buttons) == set(range(1000, 1010)) | {1037, 1038, 1040, 601, 602, 603, 604, 700, 701, 702})
for n, letters in titles.NUMBER_KEYS.items():
    text = buttons[1000 + int(n)].find('label').text
    want = {'0': 'space', '1': '$NUMBER[1]'}.get(n, letters.strip('[]')[:-1])
    check('key %s says %s' % (n, text), text == want)
check('the highlight can move to what is only just appearing', all(
    buttons[i].find('visible').get('allowhiddenfocus') == 'true' for i in (601, 602, 603, 604)))
check('no label is a bare number: Kodi would show one of its own texts', not any(
    (e.text or '').isdigit() for e in tree.iter('label')))
ARROWS = ('onleft', 'onright', 'onup', 'ondown')
links = {i: [int(e.text) for e in c if e.tag in ARROWS] for i, c in buttons.items()}
check('the arrow keys lead to keys that exist', {x for v in links.values() for x in v} <= set(buttons))
reach, todo = set(), [1005]
while todo:
    i = todo.pop()
    if i not in reach:
        reach.add(i)
        todo += links[i]
check('and reach all of them', reach == set(buttons))
sys.exit(1 if fails else 0)

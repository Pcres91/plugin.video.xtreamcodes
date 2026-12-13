# -*- coding: utf-8 -*-
"""The living room look's search page: a phone's keypad, on screen or on the remote.

Each key is pressed once for a letter, as on an old phone: 6 4 4 finds 'Night'. The
on-screen pad has few keys so that the arrows have little way to go.

A key press must never wait for anything. Kodi moves around the page by itself, and a
press only adds a character and hides results that no longer match. The box shows the
likeliest word for the keys, from a list in memory (titles.Speller). The search runs
when OK is pressed on Search, on a thread of its own (titles.find), and starting what
was found has a thread too.
"""
import threading
import time
from urllib.parse import urlencode

import xbmc
import xbmcgui

from . import common, playback, theme, titles
from .catalog import Catalog

# Control ids; the layout is made by tools/living_skin.py
KEY, DELETE, CLEAR, SEARCH = 1000, 1037, 1038, 1040     # KEY + 0 to 9
START = KEY + 5                                         # the middle of the pad
SHORTER, NEW = 601, 602
BROWSE = {603: 'vod_cats', 604: 'series_cats'}          # the add-on's lists
# catalogue kind, window property, one, many, list of results
KINDS = (('vod', 'films', 'film', 'films', 700), ('series', 'series', 'series', 'series', 701),
         ('live', 'channels', 'channel', 'channels', 702))
SHOWN = 20
MAX_TYPED = 40
ACTION_CLOSE = (10, 92)
AGAIN = 3       # seconds in which a second OK does not start the same thing twice


def counts(totals):
    """'350 films, 84 series, 1 channel'"""
    return ', '.join('{:,} {}'.format(n, one if n == 1 else many)
                     for n, (_, _, one, many, _) in zip(totals, KINDS) if n)


def result_item(kind, r):
    name, year = (r['name'], '') if kind == 'live' else (r['title'], r['title_year'])
    li = xbmcgui.ListItem('%s (%s)' % (name, year) if year else name, offscreen=True)
    if kind == 'live':
        li.setProperty('num', str(r['num'] or ''))
    else:
        li.setArt({'poster': r['icon' if kind == 'vod' else 'cover'] or ''})
    return li


def query(**args):
    return urlencode({k: v for k, v in args.items() if v})


class SearchPage(xbmcgui.WindowXML):
    def __init__(self, *args, **kwargs):
        self.kind = 'vod'       # whose results the highlight goes to first
        self.typed = ''         # the number keys pressed
        self.known = ('', '')   # (keys, text) of the last search, spelled as what it found
        self.speller = None     # until it has loaded, the box shows the numbers
        self.results = None     # what was last searched for, while its results show
        self.shorter = 0        # presses that do find something, when all of them don't
        self.rows = {}          # list id: its rows
        self.then = None        # list of the add-on to open once the page has closed
        self._filling = threading.Lock()    # for the search threads: a key press never takes it
        self._asked = 0         # number of the latest search: older ones are dropped
        self._started = 0
        self._ready = False

    def onInit(self):
        if not self._ready:
            self._ready = True
            self.setFocusId(START)
            playback.ui_opened()
            thread = threading.Thread(target=self._load_speller)
            thread.daemon = True
            thread.start()

    def _load_speller(self):
        catalog = Catalog(common.catalog_path())
        try:
            self.speller = titles.Speller(catalog)
        except Exception as e:      # the numbers do work without it
            return common.log('Search page: no spelling: %s' % e)
        finally:
            catalog.close()
        typed = None
        while typed != self.typed:      # typed on while it was being shown
            typed = self.typed
            self.setProperty('query', self._text(typed))

    # ------------------------------------------------------------- typing
    def _text(self, typed):
        keys, text = self.known
        if typed and keys.startswith(typed):
            return text[:len(typed)]
        return self.speller.spell(typed) if self.speller else ' '.join(typed)

    def _typed(self, typed):
        """What is in the search box now. Results of something else go."""
        self.typed = typed
        self.setProperty('query', self._text(typed))
        if self.results is not None:
            self._asked += 1
            self.results = None
            self.setProperty('state', '')
            self.setProperty('counts', '')

    def _clear(self):
        """An empty page, ready to type."""
        self._typed('')
        self.setFocusId(START)

    def onAction(self, action):
        aid = action.getId()
        if aid in common.ACTION_DIGITS:
            self._typed((self.typed + str(common.ACTION_DIGITS[aid]))[:MAX_TYPED])
            if self.getFocusId() != SEARCH:
                self.setFocusId(SEARCH)         # so that OK searches
        elif aid in ACTION_CLOSE:
            if self.results is not None:
                self._clear()
            elif self.typed:
                self._typed(self.typed[:-1])
            else:
                self.close()

    def onClick(self, control_id):
        if KEY <= control_id < KEY + 10:
            self._typed((self.typed + str(control_id - KEY))[:MAX_TYPED])
        elif control_id == DELETE:
            self._typed(self.typed[:-1])
        elif control_id in (CLEAR, NEW):
            self._clear()
        elif control_id == SEARCH:
            self.search()
        elif control_id in BROWSE:
            self._leave_for('action=' + BROWSE[control_id])
        elif control_id == SHORTER:
            self._typed(self.typed[:self.shorter])
            self.setFocusId(SEARCH)
            self.search()
        else:
            for kind, _, _, _, list_id in KINDS:
                if control_id == list_id:
                    self._open(kind, list_id)

    # ---------------------------------------------------------- searching
    def search(self):
        if not self.typed.strip('0'):
            return None
        self._asked += 1
        self.results = self.typed
        thread = threading.Thread(target=self._search, args=(self.typed, self._asked, self._text(self.typed)))
        thread.daemon = True
        thread.start()
        return thread

    def _search(self, typed, number, text=''):
        t0 = time.time()
        parts = [titles.NUMBER_KEYS[n] for n in typed]
        catalog = Catalog(common.catalog_path())
        shorter, left = 0, 0
        try:
            found = [titles.find(catalog, k[0], parts, SHOWN, text) for k in KINDS]
            while not any(n for _, n in found) and len(parts) > 1 and not left and number == self._asked:
                parts.pop()
                left = sum(titles.find(catalog, k[0], parts, 1)[1] for k in KINDS)
                shorter = len(parts) if left else 0
        except Exception as e:          # say so, rather than leave the page as it was
            common.log('Search failed: %s' % e)
            found = None
        finally:
            catalog.close()
        with self._filling:
            if number != self._asked:
                return
            self._show_results(typed, found, shorter, left, lambda: number == self._asked)
            if number != self._asked:       # typed on meanwhile: they no longer match
                self.setProperty('state', '')
                self.setProperty('counts', '')
                self.setProperty('query', self._text(self.typed))
        common.log('Search page: %s found and shown in %d ms' % (
            [n for _, n in found] if found else 'nothing', (time.time() - t0) * 1000))

    def _show_results(self, typed, found, shorter, left, wanted):
        self.shorter = shorter
        if found is None:
            self.setProperty('message', 'The search didn\'t work. Try again, or update the channels '
                                        'and guide in Settings.')
            self.setProperty('shorter', '')
            self.setProperty('counts', '')
            self.setProperty('state', 'none')
            return
        totals = [n for _, n in found]
        first = None
        best = next((r for r in found[0][0] or found[1][0]), None)
        text = titles.matched(typed, best['title']) if best else None
        for (rows, total), (kind, prop, _, _, list_id) in zip(found, KINDS):
            control = self.getControl(list_id)
            control.reset()
            control.addItems([result_item(kind, r) for r in rows])
            self.rows[list_id] = rows
            self.setProperty(prop, '' if not total else '{:,}'.format(total) if total <= SHOWN
                             else 'best {} of {:,}'.format(SHOWN, total))
            if rows and (first is None or kind == self.kind):
                first = list_id
        if not wanted():
            return
        if text:
            self.known = (typed, text)
            self.setProperty('query', text)
        self.setProperty('counts', counts(totals) or 'Nothing found')
        if first is None:
            start = 'first key matches' if shorter == 1 else 'first %d keys match' % shorter
            self.setProperty('message', 'No film, series or channel matches all of it.' + (
                ' The {} {:,} title{}.'.format(start, left, '' if left == 1 else 's') if shorter else ''))
            self.setProperty('shorter', self._text(typed[:shorter]))
        self.setProperty('state', 'found' if first else 'none')
        if wanted() and self.getFocusId() == SEARCH:     # not if the viewer has already moved on
            self.setFocusId(first or (SHORTER if shorter else NEW))

    # ------------------------------------------------------------- opening
    def _leave_for(self, args):
        """Kodi forgets a window that a list opens over, so this one closes."""
        self.then = args
        self.close()

    def _open(self, kind, list_id):
        rows, pos = self.rows.get(list_id) or [], self.getControl(list_id).getSelectedPosition()
        if not 0 <= pos < len(rows) or time.time() - self._started < AGAIN:
            return
        self._started = time.time()
        r = rows[pos]
        if kind == 'series':
            return self._leave_for(query(action='seasons', id=r['series_id'], tmdb=r['tmdb']))
        # the page stays underneath, for afterwards
        thread = threading.Thread(target=self._watch, args=(kind, r))
        thread.daemon = True
        thread.start()

    @staticmethod
    def _watch(kind, r):
        try:
            if kind == 'live':
                return playback.start_live(r, playback.own_group(r))
            playback.free_connection()      # a channel may be playing in TV mode
            xbmc.executebuiltin('PlayMedia("plugin://%s/?%s")' % (common.ADDON_ID, query(
                action='play_vod', id=r['stream_id'], ext=r['ext'], title=r['name'], tmdb=r['tmdb'],
                year=r['year'], icon=r['icon'])))
        except Exception as e:
            common.log('Search page: could not start it: %s' % e, xbmc.LOGERROR)


def open_search(kind='vod'):
    """Show the page. Returns the list of the add-on to open next ('action=...'), if any:
    the caller does, after closing its own window."""
    win = SearchPage(theme.SEARCH_XML, common.ADDON_PATH, theme.SKIN_LIVING, '1080i')
    win.kind = kind
    try:
        win.doModal()
        return win.then
    finally:
        playback.ui_closed()
        del win

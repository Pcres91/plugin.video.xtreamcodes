# -*- coding: utf-8 -*-
"""The living room look's search page: an on-screen keyboard, and the results beside it.
This one finds films and series; livesearch.py, made from it, finds live TV.

A key press must never wait for anything. Kodi moves around the page by itself, and a
press only adds a character and hides results that no longer match. The search runs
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
KEY, SPACE, DELETE, CLEAR, SEARCH = 1000, 1036, 1037, 1038, 1040
LETTERS = 'abcdefghijklmnopqrstuvwxyz0123456789'         # KEY + 0 to 35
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
        self.typed = ''
        self.results = None     # what was last searched for, while its results show
        self.shorter = 0        # letters that do find something, when all of them don't
        self.rows = {}          # list id: its rows
        self.then = None        # list of the add-on to open once the page has closed
        self._filling = threading.Lock()    # for the search threads: a key press never takes it
        self._asked = 0         # number of the latest search: older ones are dropped
        self._started = 0
        self._ready = False

    def onInit(self):
        if not self._ready:
            self._ready = True
            self.setFocusId(KEY)
            playback.ui_opened()

    # ------------------------------------------------------------- typing
    def _typed(self, typed):
        """What is in the search box now. Results of something else go."""
        self.typed = typed[:MAX_TYPED]
        self.setProperty('query', self.typed)
        if self.results is not None:
            self._asked += 1
            self.results = None
            self.setProperty('state', '')
            self.setProperty('counts', '')

    def _clear(self):
        """An empty page, ready to type."""
        self._typed('')
        self.setFocusId(KEY)

    def onAction(self, action):
        aid = action.getId()
        if aid in common.ACTION_DIGITS:
            self._typed(self.typed + str(common.ACTION_DIGITS[aid]))
            if SHORTER <= self.getFocusId() < KEY:
                self.setFocusId(SEARCH)         # what was highlighted has gone
        elif aid in ACTION_CLOSE:
            if self.results is not None:
                self._clear()
            elif self.typed:
                self._typed(self.typed[:-1])
            else:
                self.close()

    def onClick(self, control_id):
        if KEY <= control_id < KEY + len(LETTERS):
            self._typed(self.typed + LETTERS[control_id - KEY])
        elif control_id == SPACE:
            if self.typed and not self.typed.endswith(' '):
                self._typed(self.typed + ' ')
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
        if not self.typed.strip():
            return None
        self._asked += 1
        self.results = self.typed
        self.setProperty('counts', 'Searching...')
        thread = threading.Thread(target=self._search, args=(self.typed, self._asked))
        thread.daemon = True
        thread.start()
        return thread

    def _search(self, typed, number):
        t0 = time.time()
        part = typed.strip()
        catalog = Catalog(common.catalog_path())
        shorter, left = 0, 0
        try:
            found = [titles.find(catalog, k[0], part, SHOWN) for k in KINDS]
            while not any(n for _, n in found) and len(part) > 1 and not left and number == self._asked:
                part = part[:-1].strip()
                left = sum(titles.find(catalog, k[0], part, 1)[1] for k in KINDS)
                shorter = len(part) if left else 0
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
        common.log('Search page: %s found and shown in %d ms' % (
            [n for _, n in found] if found else 'nothing', (time.time() - t0) * 1000))

    def _show_failed(self):
        self.shorter = 0
        self.setProperty('message', 'The search didn\'t work. Try again, or update the channels '
                                    'and guide in Settings.')
        self.setProperty('shorter', '')
        self.setProperty('counts', '')
        self.setProperty('state', 'none')

    def _show_results(self, typed, found, shorter, left, wanted):
        self.shorter = shorter
        if found is None:
            return self._show_failed()
        totals = [n for _, n in found]
        first = None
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
        self.setProperty('counts', counts(totals) or 'Nothing found')
        if first is None:
            start = 'first letter matches' if shorter == 1 else 'first %d letters match' % shorter
            self.setProperty('message', 'No film, series or channel matches all of it.' + (
                ' The {} {:,} title{}.'.format(start, left, '' if left == 1 else 's') if shorter else ''))
            self.setProperty('shorter', typed[:shorter])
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
    if kind == 'live':
        from .livesearch import LiveSearch as page
    else:
        page = SearchPage
    win = page(theme.SEARCH_XML, common.ADDON_PATH, theme.SKIN_LIVING, '1080i')
    win.kind = kind
    try:
        win.doModal()
        return win.then
    finally:
        playback.ui_closed()
        del win

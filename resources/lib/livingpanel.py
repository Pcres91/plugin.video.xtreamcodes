# -*- coding: utf-8 -*-
"""The living room look's panel over fullscreen live TV.

OK shows a slim bar: channel number, what is on and what is next. OK again (or Right)
shows the channels nearby to switch to. Opened by zapper.handle('ok').
"""
import threading
import time

import xbmc
import xbmcgui

from . import common, logocheck, playback, theme
from .catalog import Catalog, live_rows
from .epg import EPG
from .living import dress, left_text, merge, on_now, percent

CARDS, EXPAND, BAR_SLIM, BAR_STRIP = 200, 20, 10, 11
AROUND = 60                     # channels each side of the one playing
IDLE_SLIM, IDLE_STRIP = 6, 12   # seconds without a key press
PANEL_BAR = 1808
ACTION_LEFT, ACTION_RIGHT, ACTION_UP, ACTION_DOWN = 1, 2, 3, 4
ACTION_CLOSE = (10, 92)
ACTION_NEXT, ACTION_PREVIOUS = (5, 184), (6, 185)      # PageUp or CH+ / PageDown or CH-
PROP_PANEL = common.ADDON_ID + '.panel'   # when the panel was opened: one at a time


class Panel(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        self.rows, self.progs, self.logos = [], {}, {}
        self.sel = 0
        self.strip = False
        self.choice = None    # a channel row, ('key', name, digit), 'all', 'osd', 'recall' or None
        self.last_key = time.time()
        self._filled = False

    def _programmes(self, row):
        return self.progs.get((row['epg_id'] or '').lower()) or []

    def _logo(self, row):
        url = self.logos.get(row['icon'], '')
        return '' if logocheck.is_bad(url) else url

    def onInit(self):
        if self._filled:
            return
        self._filled = True
        now = time.time()
        row = self.rows[self.sel]
        progs = self._programmes(row)
        cur = on_now(progs, now)
        after = next((p for p in progs if p['start'] >= now), None)
        head = xbmcgui.ListItem('', offscreen=True)
        dress(head, row, self._logo(row), row['num'] or '')
        for key in ('logo', 'tile', 'initials', 'num'):
            self.setProperty(key, head.getProperty(key))
        self.setProperty('title', cur['title'] if cur else row['name'])
        self.setProperty('line', '%s, then %s at %s' % (
            row['name'], after['title'], common.fmt_time(after['start'])) if after else row['name'])
        self.setProperty('left', left_text(cur, now) if cur else '')
        if cur:
            width = max(1, PANEL_BAR * percent(cur, now) // 100)
            self.getControl(BAR_SLIM).setWidth(width)
            self.getControl(BAR_STRIP).setWidth(width)
        self.setFocusId(EXPAND)

    def _expand(self):
        """The second OK: the channels nearby."""
        self.strip = True
        now = time.time()
        offline = playback.offline_ids()
        items = []
        for r in self.rows:
            on = on_now(self._programmes(r), now)
            li = xbmcgui.ListItem(
                r['name'], 'Offline' if r['stream_id'] in offline else on['title'] if on else '',
                offscreen=True)
            dress(li, r, self._logo(r), r['num'] or '')
            items.append(li)
        ctl = self.getControl(CARDS)
        ctl.reset()
        ctl.addItems(items)
        # Going past it first leaves the channel playing in the middle of the five.
        ctl.selectItem(min(self.sel + 2, len(items) - 1))
        ctl.selectItem(self.sel)
        self.setProperty('strip', '1')
        self.setFocusId(CARDS)

    def _finish(self, choice=None):
        self.choice = choice
        self.close()

    def onAction(self, action):
        self.last_key = time.time()
        aid = action.getId()
        if aid in ACTION_CLOSE:
            self._finish()
        elif aid == ACTION_UP:
            self._finish('all')
        elif aid == ACTION_DOWN:
            self._finish('osd')
        elif aid in ACTION_NEXT:
            self._finish(('key', 'chup', '0'))
        elif aid in ACTION_PREVIOUS:
            self._finish(('key', 'chdown', '0'))
        elif aid in common.ACTION_DIGITS:
            self._finish(('key', 'digit', str(common.ACTION_DIGITS[aid])))
        elif not self.strip and aid == ACTION_LEFT:
            self._finish('recall')
        elif not self.strip and aid == ACTION_RIGHT:
            self._expand()

    def onClick(self, control_id):
        self.last_key = time.time()
        if control_id == EXPAND and not self.strip:
            self._expand()
        elif control_id == CARDS:
            pos = self.getControl(CARDS).getSelectedPosition()
            self._finish(self.rows[pos] if 0 <= pos < len(self.rows) and pos != self.sel else None)


def _panel_rows(state):
    """(rows around the channel playing, its position in them)."""
    catalog = Catalog(common.catalog_path())
    try:
        rows, _ = merge(live_rows(catalog, state.get('cat') or '*'), state['id'])
        idx = next((i for i, r in enumerate(rows) if r['stream_id'] == state['id']), None)
        if idx is None:
            row = catalog.get('live', state['id'])
            return ([row], 0) if row is not None else ([], 0)
    finally:
        catalog.close()
    lo = max(0, idx - AROUND)
    return rows[lo:idx + AROUND + 1], idx - lo


def open_panel(state):
    """Show the panel over the channel in `state` and act on the choice."""
    home = xbmcgui.Window(10000)
    try:
        if time.time() - float(home.getProperty(PROP_PANEL) or 0) < 1:
            return None                 # OK pressed twice: it is opening already
    except ValueError:
        pass
    home.setProperty(PROP_PANEL, '%f' % time.time())
    rows, sel = _panel_rows(state)
    if not rows:
        return xbmc.executebuiltin('Action(OSD)')
    win = Panel(theme.PANEL_XML, common.ADDON_PATH, theme.SKIN_LIVING, '1080i')
    win.rows, win.sel = rows, sel
    win.logos = common.logos_now([r['icon'] for r in rows])
    guide = EPG(common.epg_path())
    try:
        win.progs = guide.now_next([r['epg_id'] for r in rows], count=2)
    finally:
        guide.close()
    stop = threading.Event()

    def idle():
        monitor = xbmc.Monitor()
        while not stop.is_set() and not monitor.waitForAbort(0.25):
            if time.time() - win.last_key > (IDLE_STRIP if win.strip else IDLE_SLIM):
                return win.close()
    threading.Thread(target=idle, daemon=True).start()
    try:
        win.doModal()
    finally:
        stop.set()
    choice = win.choice
    if choice is None:
        return None
    if choice == 'osd':
        return xbmc.executebuiltin('Action(OSD)')
    if choice == 'all':
        if playback.window_open():      # TV mode is underneath
            return xbmc.executebuiltin('Action(Fullscreen)')
        return xbmc.executebuiltin('RunPlugin(plugin://%s/?action=tv)' % common.ADDON_ID)
    from . import overlay, zapper
    if choice == 'recall':
        return zapper.handle('recall')
    if isinstance(choice, tuple):
        return zapper.handle(choice[1], choice[2])
    if playback.start_live(choice, state.get('cat'), announce=False):
        overlay.show_banner(choice)
    return None

# -*- coding: utf-8 -*-
"""The living room look's guide: three hours across the whole screen, with channel
numbers, a row of days, and 'No information' where the guide has a gap.

  0, Up from the first channel, or Left from the earliest time: the days ('Now' is first)
  Back: to now first, then out of the guide
"""
import time

import xbmcgui

from . import common, logocheck, reminders
from .catalog import FIND, RECENT, live_rows
from .guide import ACTION_CLOSE, ACTION_DOWN, ACTION_LEFT, ACTION_UP, SLOT, GuideWindow
from .living import TILES, background, initials, left_text, merge

DAYS = 400
LOGO, NAME, NUM, TILE, INITIALS = 110, 120, 130, 140, 150      # + visible row
ACTION_ZERO = 58


class LivingGuide(GuideWindow):
    ROWS, X0, WIDTH, Y0, ROW_H, SPAN = 8, 446, 1418, 376, 78, 6 * SLOT
    BLOCK_GAP = 6
    FONT = 'font13'
    WINDOWED = False        # OK goes straight to fullscreen

    def __init__(self, *args, **kwargs):
        GuideWindow.__init__(self, *args, **kwargs)
        background()

    def _live_rows(self, cat_id):
        return merge(live_rows(self.catalog, cat_id), self.select_id)[0]

    def onInit(self):
        first = not self._ready
        GuideWindow.onInit(self)
        if first:
            names = {'fav': 'Favourites', '*': 'All channels', RECENT: 'Recent'}
            self.setProperty('group', 'Matches for "%s"' % self.cat_id[len(FIND):]
                             if self.cat_id.startswith(FIND) else names.get(self.cat_id)
                             or self.catalog.category_names('live').get(self.cat_id, ''))

    # ------------------------------------------------------------- draw
    def draw(self):
        GuideWindow.draw(self)
        self._draw_days()

    def _days(self):
        """[(label, start of day or None for now)]: the days the guide covers."""
        lt = time.localtime()
        back = self._max_past() // 86400
        out = [('Now', None)]
        for n in range(-back, 7):
            day = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + n, 0, 0, 0, 0, 0, -1))
            out.append(('Today' if n == 0 else time.strftime('%a %d', time.localtime(day)), day))
        return out

    def _draw_days(self):
        ctl = self.getControl(DAYS)
        shown = time.strftime('%Y%m%d', time.localtime(self.start))
        self.days = self._days()
        if ctl.size() != len(self.days):
            ctl.reset()
            ctl.addItems([xbmcgui.ListItem(label, offscreen=True) for label, _ in self.days])
        for i, (_, day) in enumerate(self.days):
            on = day is not None and time.strftime('%Y%m%d', time.localtime(day)) == shown
            ctl.getListItem(i).setProperty('active', '1' if on else '')

    def _fill_gaps(self, progs, end):
        out, at = [], self.start

        def gap(until):
            if until - at >= 60:
                out.append({'start': at, 'stop': until, 'title': 'No information',
                            'descr': '', 'noinfo': True})
        for p in progs:
            gap(min(p['start'], end))
            out.append(p)
            at = max(at, p['stop'])
        gap(end)
        return out

    def _draw_channel(self, r, row, num, fav):
        logo, name, number, tile, short = [
            self.getControl(i + r) for i in (LOGO, NAME, NUM, TILE, INITIALS)]
        if row is None:
            logo.setImage('')
            for ctl in (name, number, short):
                ctl.setLabel('')
            return tile.setVisible(False)
        url = common.logos_now([row['icon']]).get(row['icon'], '')
        url = '' if logocheck.is_bad(url) else url
        back, text = TILES[sum(map(ord, row['name'])) % len(TILES)]
        logo.setImage(url)
        tile.setColorDiffuse('FF263A39' if url else back)
        tile.setVisible(True)
        short.setLabel('' if url else '[COLOR %s]%s[/COLOR]' % (text, initials(row['name'])))
        number.setLabel(str(num))
        name.setLabel(row['name'] + '  *' if fav else row['name'])
        return None

    def _show_info(self, r, p):
        row = self.rows[self.offset + r]
        now = time.time()
        self.setProperty('position', '%d of %d' % (self.offset + r + 1, len(self.rows)))
        self.setProperty('p_title', row['name'] if p.get('noinfo') else p['title'] or row['name'])
        self.setProperty('p_plot', p.get('descr') or '')
        ok = 'Watch'
        if p.get('noinfo'):
            line = 'No guide information'
        else:
            line = '%s, %s to %s' % (row['name'], common.fmt_day_time(p['start']), common.fmt_time(p['stop']))
            if p['start'] <= now < p['stop']:
                line += ', ' + left_text(p, now)
            elif p['stop'] <= now:
                ok = 'Watch again' if row['archive'] else ''
            elif reminders.has(row['stream_id'], p['start']):
                line += ', reminder set'
                ok = 'Remove the reminder'
            else:
                ok = 'Remind me when it starts'
        self.setProperty('p_time', line)
        self.setProperty('ok', ok)

    def _max_past(self):
        """Nothing to see in the past unless a channel here has catch-up."""
        return GuideWindow._max_past(self) if any(r['archive'] for r in self.rows) else 0

    # ---------------------------------------------------------- actions
    def _go(self, start, at):
        self.start = int(start // SLOT * SLOT)
        self.draw()
        self.focus_time = at
        self.focus_cell(self.focus_row, at)

    def _go_now(self):
        now = time.time()
        self._go(now, now)

    def _at_now(self):
        return self.start <= time.time() < self.start + SLOT

    def onAction(self, action):
        aid = action.getId()
        if aid == ACTION_ZERO:
            return self.setFocusId(DAYS)
        if self.getFocusId() == DAYS:
            if aid == ACTION_DOWN or aid in ACTION_CLOSE:
                self.focus_cell(self.focus_row, self.focus_time)
            return None                      # Left and Right: Kodi moves along the list
        if aid in ACTION_CLOSE and not self._at_now():
            return self._go_now()
        cur = self._current()
        if cur is not None:
            r, i, _ = cur
            if (aid == ACTION_UP and r == 0 and self.offset == 0) or (
                    aid == ACTION_LEFT and i == 0
                    and self.start - SLOT < time.time() - self._max_past() - SLOT):
                return self.setFocusId(DAYS)
        return GuideWindow.onAction(self, action)

    def onClick(self, control_id):
        if control_id != DAYS:
            return GuideWindow.onClick(self, control_id)
        pos = self.getControl(DAYS).getSelectedPosition()
        if not 0 <= pos < len(self.days):
            return None
        day = self.days[pos][1]
        if day is None or time.strftime('%Y%m%d', time.localtime(day)) == time.strftime('%Y%m%d'):
            return self._go_now()
        lt = time.localtime()                # another day: the same time of day
        start = day + lt.tm_hour * 3600 + lt.tm_min * 60
        return self._go(start, start)

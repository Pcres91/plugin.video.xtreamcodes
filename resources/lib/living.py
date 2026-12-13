# -*- coding: utf-8 -*-
"""The living room look: TV mode for the sofa.

Differences from the normal TV mode (tvwindow.py):
  * a menu on the left that never moves, with the viewer's channel groups below it.
    'All groups' shows every group across the screen, to open, hide or reorder.
  * the same channel in several qualities is one row ('More' picks the version).
  * OK on a channel goes straight to fullscreen.
Nothing needs a long press: an LG remote may not send those over HDMI.

livingpanel.py is the panel shown while watching, livingguide.py the guide. The
layouts are in resources/skins/living/.
"""
import math
import threading
import time

import xbmc
import xbmcgui

from . import common, customize, groups, logocheck, playback, reminders, theme
from .catalog import FIND, RECENT, Catalog, live_rows, search_term
from .titles import QUALITY, version_key
from .tvwindow import (ACTION_CH_DOWN, ACTION_CH_UP, ACTION_CLOSE, ACTION_CONTEXT, ACTION_PAGE_DOWN,
                       ACTION_PAGE_UP, CHANNELS, DOWN, GROUPS, UP, TVWindow)

BROWSE, FAV_BUTTON, MORE_BUTTON, SCHEDULE = 110, 401, 402, 500
ACTION_LEFT, ACTION_RIGHT = 1, 2
MENU_FILE = 'menu_groups.json'      # ids of the groups the viewer put in the menu
VERSION_FILE = 'versions.json'      # {channel: stream id} of the versions chosen
MENU_DEFAULT = 4                    # groups shown until the viewer has chosen
BAR_WIDTH = 620
PLACE = 'xtreamteam.place'          # property on Home: the group to come back to
BACKGROUND = 'xtreamteam.background'     # property on Home: a colour
LEAVING, LEAVING_MAX = 'xtreamteam.leaving', 8      # property on Home; seconds
ROWS, ROWS_COMPACT, ROWS_BROWSE = 8, 12, 12
# Tiles for channels without a logo: (background, text)
TILES = (('FFE9EEE6', 'FF1F4E5F'), ('FF1F4E5F', 'FFFFFFFF'), ('FF7A2E3A', 'FFFFFFFF'),
         ('FFE8C66A', 'FF2A2410'), ('FF3B3558', 'FFFFFFFF'), ('FF2F6B45', 'FFFFFFFF'))
SECTIONS = (('#films', 'Films'), ('#series', 'Series'),
            ('#search', 'Search'), ('#settings', 'Settings'))
SEARCHES = {'#films': 'vod', '#series': 'series', '#search': 'vod'}     # whose results come first
OWN = (('#find', 'Find a channel'), ('fav', 'Favourites'), (RECENT, 'Recent'))


def sections():
    """The top of the menu. Films, Series and Search are shown only if the viewer wants them."""
    shown = common.setting_bool('show_films')
    return [s for s in SECTIONS if shown or s[0] not in SEARCHES]


def solid():
    """How solid the menu and the guide are over a channel, in % (100: it is not seen)."""
    return min(100, max(0, common.setting_int('background', 80)))


def background():
    """Give the layouts the colour behind the menu and the guide while a channel plays."""
    _home().setProperty(BACKGROUND, '%02X%s' % (round(solid() * 2.55), theme.LIVING.menu_bg[2:]))


# ------------------------------------------------ one row for all versions of a channel
def merge(rows, playing=None):
    """(rows with one per channel, {stream id shown: all its versions}).

    The version shown is the one playing, else the one chosen before, else the first
    one without a quality tag (HD, SD, UHD...) in its name, else the first."""
    if not common.setting_bool('merge_versions'):
        return list(rows), {}
    found, order = {}, []
    for r in rows:
        key = version_key(r['name'])
        if key not in found:
            found[key] = []
            order.append(key)
        found[key].append(r)
    chosen = common.load_json(VERSION_FILE, {})
    out, versions = [], {}
    for key in order:
        same = found[key]
        row = same[0]
        if len(same) > 1:
            by_id = {r['stream_id']: r for r in same}
            row = (by_id.get(playing) or by_id.get(chosen.get(key))
                   or next((r for r in same if not QUALITY.search(r['name'])), row))
        out.append(row)
        versions[row['stream_id']] = same
    return out, versions


# ------------------------------------------------------------------ drawing
def initials(name):
    """Up to 4 characters that stand for a channel: 'Sky News' -> SN, 'ITV 2 HD' -> ITV2."""
    words = [''.join(ch for ch in w if ch.isalnum()) for w in search_term(name).split()]
    words = [w for w in words if w]
    if not words:
        return '?'
    first = words[0]
    if 2 <= len(first) <= 4 and first.isupper():
        if len(words) > 1 and words[1].isdigit() and len(first + words[1]) <= 4:
            return first + words[1]
        return first
    if len(words) == 1:
        return first[:2].upper()
    return ''.join(w[0] for w in words[:3]).upper()


def dress(li, row, logo, num):
    """Everything a channel's layout draws except its programme."""
    li.setProperty('num', str(num))
    if logo:
        li.setProperty('logo', logo)
        return
    back, text = TILES[sum(map(ord, row['name'])) % len(TILES)]
    li.setProperty('tile', back)
    li.setProperty('initials', '[COLOR %s]%s[/COLOR]' % (text, initials(row['name'])))


def percent(p, now):
    return int(100 * min(1.0, max(0.0, (now - p['start']) / float(max(1, p['stop'] - p['start'])))))


def left_text(p, now):
    mins = max(1, int(math.ceil((p['stop'] - now) / 60.0)))
    if mins < 60:
        return '%d minute%s left' % (mins, '' if mins == 1 else 's')
    return '%d h %02d min left' % divmod(mins, 60)


def on_now(progs, now):
    return next((p for p in progs or [] if p['start'] <= now < p['stop']), None)



class LivingWindow(TVWindow):
    def __init__(self, *args, **kwargs):
        TVWindow.__init__(self, *args, **kwargs)
        background()
        self.real = []              # the provider's groups, in the viewer's order
        self.browsing = False       # 'All groups' is on screen
        self.versions = {}
        self._lines = []            # the schedule on screen
        self._was_on = None         # the control the last key press left the highlight on
        self._counts = {}           # {group: channels in it, each once}
        self._logos = logocheck.Checker(self._logo_failed)
        self.setProperty('compact', '1' if common.setting_bool('compact_rows') else '')
        self.cat_id = self._start_group()

    def _start_group(self):
        """Where the viewer was last, else favourites, else the first group."""
        shown = [c['id'] for c in self.catalog.categories('live') if c['cnt']]
        favs = bool(live_rows(self.catalog, 'fav'))
        for last in playback.history()[:1]:
            if not last.get('adult') and (last.get('cat') in shown or (last.get('cat') == 'fav' and favs)):
                return last['cat']
        if favs:
            return 'fav'
        return shown[0] if shown else '*'

    def _opening_group(self, cat_id):
        """Back from one of the add-on's lists: the group that was open before it."""
        place = _home().getProperty(PLACE)
        _home().clearProperty(PLACE)
        if place in ('*', 'fav', RECENT) or place.startswith(FIND) or any(
                c['id'] == place for c in self.catalog.categories('live') if c['cnt']):
            return place
        return cat_id

    def onInit(self):
        first = not self._ready
        TVWindow.onInit(self)
        if first and common.setting_bool('merge_versions'):
            threading.Thread(target=self._count, daemon=True).start()

    def _count(self):
        """How many channels 'All groups' says a group has: versions count as one, as in
        the list. On a thread and a connection of its own, so nothing waits for it."""
        catalog = Catalog(common.catalog_path())
        try:
            self._counts = {r['id']: r['cnt'] for r in catalog._q(
                "SELECT x.category_id AS id, COUNT(DISTINCT t.same) AS cnt FROM live x "
                "JOIN titles t ON t.kind='live' AND t.id=x.stream_id WHERE 1=1%s "
                "GROUP BY x.category_id" % catalog._adult_sql('x.'))}
        except Exception as e:          # a catalogue from before the titles table
            common.log('Channels per group not counted: %s' % e)
        finally:
            catalog.close()

    # ------------------------------------------------------------- menu
    def _pinned(self):
        chosen = common.load_json(MENU_FILE, None)
        return [g['id'] for g in self.real[:MENU_DEFAULT]] if chosen is None else chosen

    def load_groups(self, keep=False):
        self.real = [{'id': c['id'], 'name': c['name'], 'cnt': c['cnt'],
                      'provider_name': c.get('provider_name', c['name'])}
                     for c in self.catalog.categories('live') if c['cnt']]
        pinned = self._pinned()
        menu = [g for g in self.real if g['id'] in pinned]
        own = [{'id': i, 'name': n} for i, n in OWN]
        everything = {'id': '*', 'name': 'All channels'}
        if self.cat_id == '*':
            menu.append(everything)
        elif self.cat_id not in pinned:              # opened from 'All groups'
            menu += [g for g in self.real if g['id'] == self.cat_id]
        top = sections()
        self.groups = ([{'id': i, 'name': n} for i, n in top] + own + menu
                       + [{'id': '#groups', 'name': 'All groups'}])
        old = self.groups_ctl.getSelectedPosition()
        items, sel = [], 0
        for i, g in enumerate(self.groups):
            li = xbmcgui.ListItem(g['name'], offscreen=True)
            if i < len(top):
                li.setProperty('section', '1')
            elif i == len(top):
                li.setProperty('first', '1')
            if g['id'] == self.cat_id:
                li.setProperty('active', 'true')
                sel = i
            items.append(li)
        self.groups_ctl.reset()
        self.groups_ctl.addItems(items)
        self.groups_ctl.selectItem(old if keep and 0 <= old < len(items) else sel)

    def load_channels(self, cat_id, select_id=None):
        self.cat_id = cat_id
        if self.browsing:
            self._clear_for(cat_id)
        if not cat_id.startswith(FIND) and not any(g['id'] == cat_id for g in self.groups):
            self.load_groups()
        TVWindow.load_channels(self, cat_id, select_id)
        name = next((g['name'] for g in self.groups if g['id'] == cat_id), '')
        if cat_id.startswith(FIND):
            name = 'Matches for "%s"' % cat_id[len(FIND):]
        self.setProperty('header', name)
        self._show_position(self._selected_idx())
        self.setProperty('empty', '' if self.rows else {
            'fav': 'No favourites yet. Press Right on a channel to add it.',
            RECENT: 'Channels you watch will be listed here.',
        }.get(cat_id, 'No channel matches.' if cat_id.startswith(FIND) else 'No channels in this group.'))
        if not self.rows:
            for key in ('title', 'when', 'now_plot', 'has_now'):
                self.setProperty(key, '')
            self.sched = []
            self.sched_ctl.reset()

    def _clear_for(self, cat_id):
        """A group was chosen in 'All groups': show its name at once, and not the
        channels of the group before while its own are read."""
        self.chan_ctl.reset()
        self.sched = []
        self.sched_ctl.reset()
        for key in ('title', 'when', 'now_plot', 'has_now', 'position', 'empty'):
            self.setProperty(key, '')
        self.setProperty('header', next((g['name'] for g in self.browse_rows if g['id'] == cat_id), ''))
        self._stop_browsing()

    def _live_rows(self, cat_id):
        rows, self.versions = merge(live_rows(self.catalog, cat_id), self.playing_id)
        return rows

    def _index_rows(self):
        """Every version of a channel leads to its row."""
        for i, r in enumerate(self.rows):
            for v in self.versions.get(r['stream_id'], ()):
                self.index.setdefault(v['stream_id'], i)

    def _show_position(self, idx):
        self.setProperty('position', '%d of %d' % (idx + 1, len(self.rows)) if idx is not None else '')

    # -------------------------------------------------- all groups, across the screen
    def _mark_menu(self, gid):
        """Mark the menu entry that is open."""
        for i in range(min(self.groups_ctl.size(), len(self.groups))):
            self.groups_ctl.getListItem(i).setProperty('active', 'true' if self.groups[i]['id'] == gid else '')

    def _browse(self):
        self.browse_rows = [{'id': '*', 'name': 'All channels'}] + self.real
        pinned = self._pinned()
        counts = self._counts if common.setting_bool('merge_versions') else {}
        items, sel = [], 0
        for i, g in enumerate(self.browse_rows):
            li = xbmcgui.ListItem(g['name'], '%d' % counts.get(g['id'], g['cnt']) if 'cnt' in g else '',
                                  offscreen=True)
            li.setProperty('pinned', '1' if g['id'] in pinned else '')
            if g['id'] == self.cat_id:
                sel = i
            items.append(li)
        ctl = self.getControl(BROWSE)
        ctl.reset()
        ctl.addItems(items)
        # Going past it first leaves the group open now in the middle of the screen.
        ctl.selectItem(min(sel + ROWS_BROWSE // 2, len(items) - 1))
        ctl.selectItem(sel)
        self._mark_menu('#groups')
        self.browsing = True
        self.setProperty('browse', '1')
        self.setFocusId(BROWSE)

    def _stop_browsing(self):
        if self.browsing:
            self.browsing = False
            self.setProperty('browse', '')
            self._mark_menu(self.cat_id)

    def _group_options(self):
        """Right on a group in 'All groups'."""
        ctl = self.getControl(BROWSE)
        pos = ctl.getSelectedPosition()
        if not 0 <= pos < len(self.browse_rows):
            return
        g = self.browse_rows[pos]
        gid, pinned = g['id'], self._pinned()
        options = [('guide', 'Guide for this group')]
        if gid != '*':
            options += [('pin', 'Remove from the menu' if gid in pinned else 'Add to the menu'),
                       ('hide', 'Hide this group'), ('move', 'Move...'), ('rename', 'Rename...')]
        options.append(('many', 'Hide or show many groups...'))
        if common.setting_bool('hide_adult') and common.pin_set():
            options.append(('adult', 'Hide adult content again' if common.adult_unlocked_until()
                            else 'Show adult content (PIN)'))
        pick = xbmcgui.Dialog().contextmenu([label for _, label in options])
        if pick < 0:
            return
        what = options[pick][0]
        if what == 'guide':
            return self._group_guide(gid)
        if what == 'pin':
            ids = [i for i in pinned if i != gid] if gid in pinned else pinned + [gid]
            common.save_json(MENU_FILE, ids)
        elif what == 'hide':
            groups.hide_group('live', gid)
        elif what == 'move':
            if not customize.move_group('live', self.real, gid):
                return
        elif what == 'rename':
            if not customize.rename_group('live', gid, g['name'], g['provider_name']):
                return
        elif what == 'adult':
            if common.adult_unlocked_until():
                common.lock_adult()
            elif not common.unlock_adult():
                return
            self.catalog.hide_adult = common.adult_hidden()
        elif not groups.manage('live'):
            return
        self.catalog.hidden = common.load_hidden()
        self.load_groups()
        if self.cat_id not in ('*', 'fav', RECENT) and not self.cat_id.startswith(FIND) \
                and not any(x['id'] == self.cat_id for x in self.real):
            self.load_channels(self.real[0]['id'] if self.real else '*', select_id=self.playing_id)
        self._browse()
        ctl.selectItem(min(pos, len(self.browse_rows) - 1))

    # ---------------------------------------------------------- menu entries
    def _find(self):
        term = (xbmcgui.Dialog().input('Find a channel') or '').strip()
        if term:
            self.load_channels(FIND + term)
            if self.rows:
                self.setFocusId(CHANNELS)

    def _settings(self):
        base = 'plugin://%s/?action=' % common.ADDON_ID
        compact, merged = common.setting_bool('compact_rows'), common.setting_bool('merge_versions')
        options = (
            ('Show 8 larger rows' if compact else 'Show 12 smaller rows', 'compact_rows'),
            ('List every version of a channel (HD, SD...)' if merged
             else 'Show the versions of a channel (HD, SD...) as one row', 'merge_versions'),
            ('Hide Films, Series and Search' if common.setting_bool('show_films')
             else 'Show Films, Series and Search', 'show_films'),
            ('Menu background: %d%%' % solid(), 'background'),
            ('Sleep timer', 'RunPlugin(%ssleep_timer)' % base),
            ('Account and status', 'RunPlugin(%saccount)' % base),
            ('Update channels and guide now', 'RunPlugin(%srefresh)' % base),
            ('Everything else (catch-up, guide search...)', None),
            ('All settings', 'Addon.OpenSettings(%s)' % common.ADDON_ID))
        pick = xbmcgui.Dialog().select('Settings', [label for label, _ in options])
        if pick < 0:
            return
        what = options[pick][1]
        if what is None:
            self._leave_for('action=menu')
        elif what == 'background':
            levels = list(range(100, -1, -10))
            at = min(range(len(levels)), key=lambda i: abs(levels[i] - solid()))
            pick = xbmcgui.Dialog().select('Menu background', [
                '%d%%%s' % (n, ' (TV hidden)' if n == 100 else '') for n in levels], preselect=at)
            if pick >= 0:
                common.addon().setSetting(what, str(levels[pick]))
                background()
        elif '(' in what:
            xbmc.executebuiltin(what)
        else:
            common.addon().setSetting(what, 'false' if common.setting_bool(what) else 'true')
            if what == 'show_films':
                self.load_groups()
                self.groups_ctl.selectItem([g['id'] for g in self.groups].index('#settings'))
                return
            self.setProperty('compact', '1' if common.setting_bool('compact_rows') else '')
            self.load_channels(self.cat_id, select_id=self.playing_id)

    def close(self):
        _home().setProperty(LEAVING, str(time.time()))      # see leave_menu
        if not getattr(self, '_ui_done', False):
            playback.announce_end()
            self.setProperty('tuning', 'Closing...')        # takes a second or two
        super().close()

    def _search(self, kind):
        """The search page, over TV mode: the channel plays on."""
        from .searchpage import open_search
        then = self._over(lambda: open_search(kind))
        if then:
            self._leave_for(then)

    def _leave_for(self, args):
        """Open one of the add-on's Kodi lists. Kodi forgets a window that a list opens
        over, so TV mode closes; Back from the list reaches the add-on's menu, which
        opens TV mode again. The channel would play on unseen, so it stops."""
        _home().setProperty(PLACE, self.cat_id)
        playback.stop_playback('opened %s' % args)
        self.then = 'ActivateWindow(Videos,"plugin://%s/?%s")' % (common.ADDON_ID, args)
        self.close()

    def _menu_entry(self):
        pos = self.groups_ctl.getSelectedPosition()
        return self.groups[pos] if 0 <= pos < len(self.groups) else None

    def _group_menu(self):
        """The menu key, or a long press, on a group in the menu."""
        entry = self._menu_entry()
        if entry is None or entry['id'].startswith('#'):
            return
        pick = xbmcgui.Dialog().contextmenu(['Guide for this group', 'All groups'])
        if pick == 0:
            self._group_guide(entry['id'])
        elif pick == 1:
            self._browse()

    def _group_guide(self, gid):
        """The guide for a group: the one open, or another."""
        if gid == self.cat_id:
            return self.open_grid()
        from .guide import open_guide
        self._over(lambda: open_guide(gid, self.playing_id))

    def open_grid(self):
        self._over(lambda: TVWindow.open_grid(self))

    def _over(self, show):
        """Show a page over TV mode. Kodi then highlights the channels: put the highlight
        back where it was."""
        focus = self.getFocusId()
        result = show()
        self._last_pos = -1
        if not self._stop.is_set():
            self.setFocusId(focus)
        return result

    def _hop_group(self, step):
        """PageUp / PageDown page through the list here (Kodi does it)."""

    # ------------------------------------------------------------ channels
    def _name(self, idx):
        row = self.rows[idx]
        return row['name'] + '  *' if row['stream_id'] in self._favs else row['name']

    def _dress(self, li, row, logo):
        if logocheck.is_bad(logo):
            logo = ''
        if not logo:
            li.setProperty('logo', '')
        dress(li, row, logo, row['num'] or self.index.get(row['stream_id'], 0) + 1)

    def _label(self, li, idx, offline, now_title=None):
        li.setLabel(self._name(idx))     # the layout colours it: no markup
        if self.rows[idx]['stream_id'] in offline:
            li.setLabel2('Offline')
            li.setProperty('until', '')
            self._grey.add(idx)
        elif now_title is not None or idx in self._grey:
            li.setLabel2(now_title or 'No guide for this channel')
            self._grey.discard(idx)

    def _dress_now(self, li, idx, progs, now):
        cur = None if idx in self._grey else on_now(progs, now)
        li.setProperty('until', 'until %s' % common.fmt_time(cur['stop']) if cur else '')
        li.setProperty('percent', str(percent(cur, now)) if cur else '0')

    def _logo_failed(self, url):
        """A logo near the cursor does not load: use the channel's initials."""
        for i in range(self.view_start, self.view_end):
            if self.rows[i]['icon'] == url:
                pos = self._idx_to_pos(i)
                if pos is not None and pos < self.chan_ctl.size():
                    li = self.chan_ctl.getListItem(pos)
                    li.setProperty('logo', '')
                    self._dress(li, self.rows[i], '')

    def _is_playing(self, row):
        return (self.playing_id is not None and self.index.get(self.playing_id) == self.index.get(row['stream_id'])
                and self._our_live_playing())

    def play_channel(self, row, windowed=True, wanted=None):
        # From 'Recent', Up/Down and the panel continue in the channel's own group:
        # 'Recent' itself is reordered by every channel watched.
        own, cat = self.cat_id, self.cat_id
        if cat == RECENT or row['stream_id'] not in self.index:
            cat = playback.own_group(row)
        self.cat_id = cat
        try:
            return TVWindow.play_channel(self, row, windowed, wanted)
        finally:
            self.cat_id = own

    def _mark_playing(self, sid, select=False):
        TVWindow._mark_playing(self, sid, select)
        row = self.catalog.get('live', sid) if sid else None
        self.setProperty('playing_name', row['name'] if row is not None else '')

    def _page(self, step):
        """CH+ / CH-: a screenful up or down."""
        if self.browsing:
            ctl, size, rows = self.getControl(BROWSE), len(self.browse_rows), ROWS_BROWSE
            return ctl.selectItem(max(0, min(ctl.getSelectedPosition() + step * rows, size - 1)))
        idx = self._selected_idx()
        if idx is not None:
            rows = ROWS_COMPACT if common.setting_bool('compact_rows') else ROWS
            self._select_idx(max(0, min(idx + step * rows, len(self.rows) - 1)))

    def _toggle_fav(self, row):
        added = common.toggle_fav(row['stream_id'])
        common.notify('Added to favourites' if added else 'Removed from favourites', 2500)
        if self.cat_id == 'fav':
            self.load_channels('fav', select_id=self.playing_id)
            if not self.rows:
                self.setFocusId(GROUPS)
        else:
            self._favs = set(common.load_favs())
            self._relabel(row['stream_id'])
            self._show_buttons(row)

    def _show_buttons(self, row):
        count = len(self.versions.get(row['stream_id'], ()))
        self.setProperty('fav_button', 'Remove favourite' if row['stream_id'] in common.load_favs()
                         else 'Add to favourites')
        self.setProperty('more_button', 'More (%d versions)' % count if count > 1 else 'More')

    def _channel_menu(self):
        """'More' beside a channel."""
        idx = self._selected_idx()
        if idx is None:
            return
        row = self.rows[idx]
        sid = row['stream_id']
        versions = self.versions.get(sid, [])
        options = [('version', 'Choose a version (%d)...' % len(versions))] if len(versions) > 1 else []
        if row['archive']:
            options.append(('restart', 'Watch from the beginning'))
        options += [('guide', 'Show in the guide'), ('find', 'Find this channel in all groups')]
        if self.cat_id != RECENT and not self.cat_id.startswith(FIND):
            options.append(('move', 'Move channel...'))
        options.append(('sleep', 'Sleep timer'))
        pick = xbmcgui.Dialog().contextmenu([label for _, label in options])
        if pick < 0:
            return
        what = options[pick][0]
        if what == 'version':
            n = xbmcgui.Dialog().select(row['name'], [v['name'] for v in versions])
            if n >= 0:
                chosen = common.load_json(VERSION_FILE, {})
                chosen[version_key(row['name'])] = versions[n]['stream_id']
                common.save_json(VERSION_FILE, chosen)
                self.play_channel(versions[n], windowed=False)
                self.load_channels(self.cat_id, select_id=versions[n]['stream_id'])
        elif what == 'restart':
            self.restart(row)
        elif what == 'guide':
            self.open_grid()
        elif what == 'find':
            self.load_channels(FIND + search_term(row['name']), select_id=sid)
            self.setFocusId(CHANNELS)
        elif what == 'move':
            if customize.move_channel(self.cat_id, self.rows, sid):
                self.load_channels(self.cat_id, select_id=sid)
        else:
            xbmc.executebuiltin('RunPlugin(plugin://%s/?action=sleep_timer)' % common.ADDON_ID)

    # --------------------------------------------------------------- keys
    def onAction(self, action):
        self._pressed()
        aid = action.getId()
        # Left reaches the menu first; Left again, on the group that is open, is its guide.
        was, self._was_on = self._was_on, self.getFocusId()
        if aid == ACTION_LEFT and was == self._was_on == GROUPS and not self.browsing:
            entry = self._menu_entry()
            if entry and entry['id'] == self.cat_id:
                return self.open_grid()
        if self.browsing and aid in ACTION_CLOSE and not self._digits:
            self._stop_browsing()
            return self.setFocusId(GROUPS)
        if aid in (ACTION_CH_UP, ACTION_CH_DOWN):
            return self._page(-1 if aid == ACTION_CH_UP else 1)
        if aid in (ACTION_PAGE_UP, ACTION_PAGE_DOWN):
            return                       # Kodi pages the list itself
        if self.getFocusId() == BROWSE:
            if aid == ACTION_RIGHT or aid in ACTION_CONTEXT:
                return self._group_options()
        TVWindow.onAction(self, action)

    def onClick(self, control_id):
        if control_id == GROUPS:
            entry = self._menu_entry()
            gid = entry['id'] if entry else ''
            if gid in SEARCHES:
                return self._search(SEARCHES[gid])
            if gid.startswith('#'):
                return {'#settings': self._settings, '#find': self._find, '#groups': self._browse}[gid]()
            self.load_channels(gid, select_id=self.playing_id)
            return self.setFocusId(CHANNELS) if self.rows else None
        if control_id == BROWSE:
            pos = self.getControl(BROWSE).getSelectedPosition()
            if 0 <= pos < len(self.browse_rows):
                self.load_channels(self.browse_rows[pos]['id'], select_id=self.playing_id)
                self.setFocusId(CHANNELS)
            return None
        idx = self._pos_to_idx(self.chan_ctl.getSelectedPosition())
        if control_id == CHANNELS and idx not in (None, UP, DOWN):
            if not self._is_playing(self.rows[idx]):
                return self.play_channel(self.rows[idx], windowed=False)   # straight to fullscreen
            return xbmc.executebuiltin('ActivateWindow(fullscreenvideo)')
        if control_id == FAV_BUTTON:
            return self._toggle_fav(self.rows[idx]) if isinstance(idx, int) else None
        if control_id == MORE_BUTTON:
            return self._channel_menu()
        return TVWindow.onClick(self, control_id)

    # ------------------------------------------------ the highlighted channel
    def _show_channel(self, guide, row, keep_selection=False):
        now = time.time()
        self._show_position(self.index.get(row['stream_id']))
        self._show_buttons(row)
        self._logos.look([self.rows[i]['icon'] for i in range(
            max(0, self.index.get(row['stream_id'], 0) - ROWS_COMPACT),
            min(len(self.rows), self.index.get(row['stream_id'], 0) + ROWS_COMPACT))])
        past = 24 * 3600 if row['archive'] else 0
        progs = guide.listings(row['epg_id'], now - past, now + 24 * 3600)
        cur = on_now(progs, now)
        self.setProperty('title', cur['title'] if cur else row['name'])
        self.setProperty('when', '%s to %s, %s' % (
            common.fmt_time(cur['start']), common.fmt_time(cur['stop']), left_text(cur, now)) if cur
            else 'Nothing listed right now' if progs else 'No guide for this channel')
        self.setProperty('now_plot', (cur.get('descr') or '') if cur else '')
        self.setProperty('has_now', '1' if cur else '')
        if cur:
            self.prog_fg.setWidth(max(1, BAR_WIDTH * percent(cur, now) // 100))

        # What is on now is shown above, so the schedule holds the rest.
        # The same channel again (once a minute, or a reminder set): the list is only
        # touched if it changed, because Kodi scrolls it back to the top.
        same = self.sched_row is not None and self.sched_row['stream_id'] == row['stream_id']
        old = self.sched_ctl.getSelectedPosition()
        at = (self.sched[old]['start'] if same and self.getFocusId() == SCHEDULE
              and 0 <= old < len(self.sched) else None)
        self.sched = [p for p in progs if p is not cur]
        self.sched_row = row
        lines, sel = [], 0
        keep = None
        for i, p in enumerate(self.sched):
            title = p['title']
            if p['start'] <= now:
                sel = i + 1
                title += '  (watch again)'
            elif reminders.has(row['stream_id'], p['start']):
                title += '  (reminder set)'
            if p['start'] == at:
                keep = i
            lines.append((title, common.fmt_time(p['start'])))
        if same and lines == self._lines and self.sched_ctl.size() == len(lines):
            return
        self._lines = lines
        items = [xbmcgui.ListItem(title, start, offscreen=True) for title, start in lines]
        self.sched_ctl.reset()
        if items:
            self.sched_ctl.addItems(items)
            # what comes next at the top; anything to watch again is above it
            self.sched_ctl.selectItem(len(items) - 1)
            self.sched_ctl.selectItem(min(sel, len(items) - 1) if keep is None else keep)


def _home():
    return xbmcgui.Window(10000)


def leaving():
    """TV mode is closing: the menu it covered is being read again, and must not open
    TV mode once more."""
    try:
        return time.time() - float(_home().getProperty(LEAVING) or 0) < LEAVING_MAX
    except ValueError:
        return False


def leave_menu(then=None):
    """TV mode has closed. Run `then`, or if the add-on's menu is what TV mode covered,
    leave that too: it would only open TV mode again.

    Kodi reads the menu again as TV mode closes. Leaving the menu cancels that, and Kodi
    21 crashes if the menu's script ends at the same moment. So wait until it is read."""
    root = 'plugin://%s/' % common.ADDON_ID
    monitor = xbmc.Monitor()
    quiet = 0
    for _ in range(int(LEAVING_MAX * 10)):
        busy = any(xbmc.getCondVisibility(c) for c in (
            'Container.IsUpdating', 'Window.IsActive(busydialog)',
            'Window.IsActive(busydialognocancel)'))
        quiet = 0 if busy else quiet + 1
        if quiet >= 5:
            break
        if monitor.waitForAbort(0.1):
            return
    _home().clearProperty(LEAVING)
    if not playback.window_open():
        playback.stop_on_exit()     # a channel that was just opening as TV mode closed
    if then:
        xbmc.executebuiltin(then)
    elif (xbmc.getCondVisibility('Window.IsActive(videos)')
            and xbmc.getInfoLabel('Container.FolderPath') in (root, root + '?', root + '?action=root')):
        xbmc.executebuiltin('Action(Back)')

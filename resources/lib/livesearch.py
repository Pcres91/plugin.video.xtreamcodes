# -*- coding: utf-8 -*-
"""The search page for live TV: channels, and programmes on now, coming up and on catch-up.

The keyboard, and the rule that a key press never waits, are searchpage.py's. Before a
search the recent ones are listed, so that repeating one needs no typing.
"""
import threading
import time

import xbmc
import xbmcgui

from . import common, living, logocheck, playback, programmes, reminders, titles
from .catalog import Catalog
from .searchpage import AGAIN, KEY, NEW, SEARCH, SHORTER, SearchPage

RESULTS, RECENTS = 703, 710
ACTION_RIGHT, ACTION_CONTEXT = 2, (117, 101)
RECENT_FILE, RECENT_KEPT = 'recent_searches.json', 10
CHANNELS_READ = 300
# section, heading, how many are listed before 'Show all'
SECTIONS = (('live', 'Channels', 4), ('now', 'On now', 5), ('next', 'Coming up', 6), ('past', 'Catch-up', 6))


def some(n, one):
    return '{:,} {}{}'.format(n, one, '' if n == 1 else 's')


class LiveSearch(SearchPage):
    def __init__(self, *args, **kwargs):
        SearchPage.__init__(self, *args, **kwargs)
        self.kind = 'live'
        self.recent = [t for t in common.load_json(RECENT_FILE, []) if isinstance(t, str)]
        self.found = {}         # {section: (entries, is there more)}
        self.lines = []         # the list on screen: (section, entry), or (section, None) for 'Show all'
        self.whole = set()      # the sections shown in full
        self._on = None         # the control with the highlight, as far as onFocus has told
        self._arrived = False   # the key press being handled moved it there
        self._logos = logocheck.Checker(self._logo_failed)
        self.setProperty('mode', 'live')

    def onInit(self):
        first = not self._ready
        SearchPage.onInit(self)
        if first:
            self._show_recent()
            threading.Thread(target=self._warm, daemon=True).start()

    @staticmethod
    def _warm():
        """While the viewer types: after a restart the first search would take seconds."""
        catalog = Catalog(common.catalog_path())
        guide = None
        try:
            titles.find(catalog, 'live', 'zzzz', 1)
            guide = programmes.Programmes(catalog)
            guide.warm()
        except Exception as e:
            common.log('Search page: not warmed up: %s' % e)
        finally:
            if guide:
                guide.close()
            catalog.close()

    # ---------------------------------------------------- recent searches
    def _show_recent(self):
        control = self.getControl(RECENTS)
        control.reset()
        control.addItems([xbmcgui.ListItem(t, offscreen=True) for t in self.recent])
        self.setProperty('recent', '1' if self.recent else '')

    def _remember(self, typed):
        term = ' '.join(typed.split())
        new = ([term] + [t for t in self.recent if t != term])[:RECENT_KEPT]
        if new != self.recent:
            self.recent = new
            common.save_json(RECENT_FILE, new)
            self._show_recent()

    def _recent_menu(self):
        pos = self.getControl(RECENTS).getSelectedPosition()
        if not 0 <= pos < len(self.recent):
            return
        pick = xbmcgui.Dialog().select('Recent searches', ['Remove "%s"' % self.recent[pos], 'Remove all of them'])
        if pick < 0:
            return
        self.recent = [] if pick == 1 else self.recent[:pos] + self.recent[pos + 1:]
        common.save_json(RECENT_FILE, self.recent)
        self._show_recent()
        self._highlight(RECENTS if self.recent else KEY)

    # ------------------------------------------------------------- remote
    def onFocus(self, control_id):
        self._arrived = control_id != self._on
        self._on = control_id

    def onAction(self, action):
        # Only a Right that began in a list counts, not the one that moved there. Kodi tells of
        # both in order, but maybe late, when getFocusId() is already further on.
        arrived, self._arrived = self._arrived, False
        if action.getId() in ACTION_CONTEXT or (action.getId() == ACTION_RIGHT and not arrived):
            if self._on == RESULTS:
                return self._more()
            if self._on == RECENTS:
                return self._recent_menu()
        return SearchPage.onAction(self, action)

    def onClick(self, control_id):
        if control_id == RECENTS:
            pos = self.getControl(RECENTS).getSelectedPosition()
            if 0 <= pos < len(self.recent):
                self._typed(self.recent[pos])
                self.setFocusId(SEARCH)
                self.search()
        elif control_id == RESULTS:
            self._choose()
        else:
            SearchPage.onClick(self, control_id)

    def _highlight(self, control_id):
        self._on = control_id       # so that onFocus does not take it for a key press
        self._arrived = False
        self.setFocusId(control_id)

    # ---------------------------------------------------------- searching
    def _search(self, typed, number):
        t0 = time.time()
        catalog = Catalog(common.catalog_path())
        guide, found, shorter, guided = None, None, 0, True

        def wanted():
            return number == self._asked
        try:
            guide = programmes.Programmes(catalog)
            guided = guide.ok
            found = self._find(catalog, guide, typed)
            if not any(entries for entries, _ in found.values()):
                shorter = self._shorter(catalog, guide, typed, wanted)
        except Exception as e:          # say so, rather than leave the page as it was
            common.log('Search failed: %s' % e, xbmc.LOGERROR)
            found = None
        finally:
            if guide:
                guide.close()
            catalog.close()
        with self._filling:
            if not wanted():
                return
            self._show_found(typed, found, shorter, guided, wanted)
            if not wanted():            # typed on meanwhile: they no longer match
                self.setProperty('state', '')
                self.setProperty('counts', '')
        common.log('Search page: %s found and shown in %d ms' % (
            {s: len(v[0]) for s, v in found.items()} if found else 'nothing', (time.time() - t0) * 1000))

    @staticmethod
    def _find(catalog, guide, typed):
        rows, total = titles.find(catalog, 'live', typed, CHANNELS_READ)
        rows.sort(key=guide.distance)
        rows = rows[:programmes.LIMIT]
        chosen = common.load_json(titles.VERSION_FILE, {})
        out = []
        for r in rows:
            picked = chosen.get(titles.version_key(r['name']))
            r = (catalog.get('live', picked) if picked else None) or r
            out.append({'rows': [r], 'on': guide.on_now(r['epg_id'])})
        found = {'live': (out, total > len(out))}
        found.update(guide.find(typed))
        return found

    @staticmethod
    def _shorter(catalog, guide, typed, wanted):
        """How many of the letters typed do find something. If some do, fewer do too, so
        this halves the rest each time instead of trying every length."""
        low, high = 0, len(typed.rstrip())
        while high - low > 1 and wanted():
            middle = (low + high) // 2
            part = typed[:middle]
            if titles.find(catalog, 'live', part, 1)[1] or guide.any(part):
                low = middle
            else:
                high = middle
        return len(typed[:low].rstrip())

    # ------------------------------------------------------------ results
    def _show_found(self, typed, found, shorter, guided, wanted):
        if found is None:
            return self._show_failed()
        self.found, self.whole = found, set()
        n = {s: len(v[0]) for s, v in found.items()}
        if any(n.values()):
            self._fill()
            if not wanted():
                return
            shows = n['now'] + n['next'] + n['past']
            more = '+' if any(found[s][1] for s in programmes.SECTIONS) else ''
            counts = [some(n['live'], 'channel').replace(' ', '+ ' if found['live'][1] else ' ', 1)] if n['live'] else []
            counts += [some(shows, 'programme').replace(' ', more + ' ', 1)] if shows else []
            self.setProperty('counts', ', '.join(counts) if guided else 'Programmes: after the next guide update')
            self._remember(typed)
            self.setProperty('state', 'found')
            target = RESULTS
        else:
            self.setProperty('counts', 'Nothing found')
            message = 'No channel or programme matches all of it.'
            if not guided:
                message = 'No channel matches all of it. Programmes can be found after the next guide update.'
            if shorter:
                message += ' The first %s.' % ('letter does' if shorter == 1 else '%d letters do' % shorter)
            self.shorter = shorter
            self.setProperty('message', message)
            self.setProperty('shorter', typed[:shorter])
            self.setProperty('state', 'none')
            target = SHORTER if shorter else NEW
        if wanted() and self.getFocusId() == SEARCH:     # not if the viewer has already moved on
            self._highlight(target)

    def _fill(self, select=0):
        """Draw the list."""
        now, reminded = time.time(), reminders.keys()
        lines, items = [], []
        for section, _, few in SECTIONS:
            entries = self.found[section][0]
            # 'Show all' is not worth a row for just one more
            whole = section in self.whole or len(entries) <= few + 1
            lines += [(section, e) for e in (entries if whole else entries[:few])]
            if not whole:
                lines.append((section, None))
        logos = common.logos_now([e['rows'][0]['icon'] for _, e in lines if e])
        heads = {s: text for s, text, _ in SECTIONS}
        before = None
        for section, entry in lines:
            if entry is None:
                entries, more = self.found[section]
                li = xbmcgui.ListItem('Show the first %d' % len(entries) if more else 'Show all %d' % len(entries),
                                      offscreen=True)
                li.setProperty('kind', 'more')
            else:
                li = self._item(section, entry, now, reminded, logos)
            if section != before:
                li.setProperty('head', heads[section])
            before = section
            items.append(li)
        control = self.getControl(RESULTS)
        control.reset()
        control.addItems(items)
        self.lines = lines
        self._logos.look([logos.get(e['rows'][0]['icon']) for _, e in lines if e])
        if select:
            control.selectItem(min(select, len(items) - 1))

    @staticmethod
    def _item(section, entry, now, reminded, logos):
        row = entry['rows'][0]
        li = xbmcgui.ListItem(row['name'] if section == 'live' else entry['title'], offscreen=True)
        url = logos.get(row['icon'], '')
        living.dress(li, row, '' if logocheck.is_bad(url) else url, row['num'] or '')
        li.setProperty('kind', section)
        if section == 'live':
            li.setLabel2(('On now: ' + entry['on']) if entry['on'] else '')
            return li
        others = len(entry['rows']) - 1
        li.setLabel2(row['name'] + (' and %s' % some(others, 'other channel') if others else ''))
        li.setProperty('when', living.left_text(entry, now) if section == 'now' else common.fmt_when(entry['start'], now))
        li.setProperty('reminder', '1' if section == 'next' and any(
            reminders.key(r['stream_id'], entry['start']) in reminded for r in entry['rows']) else '')
        return li

    def _logo_failed(self, url):
        """A logo does not load: show the channel's initials instead."""
        with self._filling:
            control = self.getControl(RESULTS)
            for i, (_, entry) in enumerate(self.lines):
                if entry and entry['rows'][0]['icon'] == url and i < control.size():
                    li = control.getListItem(i)
                    li.setProperty('logo', '')
                    living.dress(li, entry['rows'][0], '', entry['rows'][0]['num'] or '')

    # ------------------------------------------------------------ choosing
    def _line(self):
        pos = self.getControl(RESULTS).getSelectedPosition()
        return (pos,) + self.lines[pos] if 0 <= pos < len(self.lines) else (pos, None, None)

    def _choose(self):
        pos, section, entry = self._line()
        if section is None:
            return
        if entry is None:
            self.whole.add(section)
            threading.Thread(target=self._expand, args=(pos, self._asked), daemon=True).start()
        elif section == 'next':
            self._remind(pos, entry)
        else:
            self._start(section, entry, entry['rows'][0])

    def _expand(self, pos, number):
        with self._filling:
            if number == self._asked:
                self._fill(pos)

    def _remind(self, pos, entry, row=None):
        """Set a reminder, or remove the one there is, whichever channel it was for."""
        keys = reminders.keys()
        had = next((r for r in entry['rows'] if reminders.key(r['stream_id'], entry['start']) in keys), None)
        added = reminders.toggle(had or row or entry['rows'][0], entry)
        self.getControl(RESULTS).getListItem(pos).setProperty('reminder', '1' if added else '')

    def _start(self, how, entry, row):
        """Watch something full screen. The page stays underneath, for afterwards."""
        if time.time() - self._started < AGAIN:
            return
        self._started = time.time()
        threading.Thread(target=self._play, args=(how, entry, row), daemon=True).start()

    @staticmethod
    def _play(how, entry, row):
        try:
            if how == 'past':
                playback.play_programme(row, entry)
            elif how == 'restart':
                playback.restart(row, playback.own_group(row))
            else:
                playback.start_live(row, playback.own_group(row))
        except Exception as e:
            common.log('Search page: could not start it: %s' % e, xbmc.LOGERROR)

    def _more(self):
        """Right on a result: what else can be done with it."""
        pos, section, entry = self._line()
        if entry is None:
            return
        rows = entry['rows']
        row = rows[0]
        options = []
        if section == 'now' and row['archive']:
            options.append(('restart', 'Watch from the beginning'))
        if section == 'next':
            options.append(('remind', 'Set or remove a reminder'))
        options.append(('live', 'Watch %s now' % row['name']))
        if len(rows) > 1:
            options.append(('other', 'Choose another channel (%d)...' % (len(rows) - 1)))
        options.append(('guide', 'Open the guide there'))
        # not contextmenu(): the skin's is too narrow for these
        pick = xbmcgui.Dialog().select(entry.get('title') or row['name'], [text for _, text in options])
        if pick < 0:
            return
        what = options[pick][0]
        if what == 'remind':
            self._remind(pos, entry)
        elif what == 'other':
            pick = xbmcgui.Dialog().select(entry['title'], [r['name'] for r in rows[1:]])
            if pick >= 0 and section == 'next':
                self._remind(pos, entry, rows[pick + 1])
            elif pick >= 0:
                self._start(section, entry, rows[pick + 1])
        elif what == 'guide':
            from .guide import open_guide
            open_guide(playback.own_group(row), row['stream_id'], at=entry.get('start') if section != 'now' else None)
            self._highlight(RESULTS)
        else:
            self._start(what, entry, row)

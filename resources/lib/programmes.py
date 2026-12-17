# -*- coding: utf-8 -*-
"""Finding programmes by title, for the search page (searchpage.py).

The guide update fills a `shows` table with each different title once, as it is typed
(titles.normal), and an index that answers a search without reading the programmes
themselves. A search is then a few SQLite queries, which leave Python free to answer
the remote while they run.
"""
import os
import re
import sqlite3
import time

from . import common, titles
from .epg import MAX_LEN
from .titles import version_key

LIMIT = 100         # programmes listed in a section
READ = 400          # rows read for them: a broadcast is often on several channels
MENU_FILE = 'menu_groups.json'
MENU_DEFAULT = 4    # groups in the menu until the viewer has chosen
SECTIONS = ('now', 'next', 'past')

_COUNTRY = re.compile(r'^\s*\|?\s*([^|:]{2,20}?)\s*[|:]')
# what some channels add to a title: '(Live)', '[NEW]', ': 19/12/2026'
_EXTRA = re.compile(r'[(\[](?:live|new|repeat|premiere)[)\]]|[\s:-]+\d\d/\d\d/\d{4}\s*$', re.I)
_FROM = ('FROM hits h CROSS JOIN programmes p INDEXED BY i_title ON p.title=h.title '
         'JOIN seen s ON s.id=p.channel WHERE ')
# In time order, except what is on now: there, the closest title first.
_WHERE = {'now': ('p.start>:old AND p.start<=:now AND p.stop>:now', 'h.rank, p.start'),
          'next': ('p.start>:now', 'p.start'),
          'past': ('p.start>=:week AND p.start<:now AND p.stop<=:now AND p.start>=s.since', 'p.start DESC')}


def build(con, pause=None):
    """Make the guide being written to `con` searchable."""
    con.execute('CREATE INDEX i_title ON programmes(title, start, stop, channel)')
    con.execute('CREATE TABLE shows(title TEXT, key TEXT, short TEXT, squash TEXT)')
    rows = con.execute('SELECT DISTINCT title FROM programmes')
    while True:
        some = rows.fetchmany(1000)
        if not some:
            break
        keys = [(r[0], titles.normal(r[0])) for r in some]
        con.executemany('INSERT INTO shows VALUES (?,?,?,?)', [
            (title, ' ' + key, titles.without_article(key), key.replace(' ', '')) for title, key in keys if key])
        if pause:
            pause()


def country(group):
    """'UK' from 'UK | Sky Sports', or '' """
    m = _COUNTRY.match(group or '')
    return m.group(1).upper() if m else ''


def broadcast(title):
    """What the titles of one broadcast on several channels have in common."""
    return titles.normal(_EXTRA.sub(' ', title)) or title


def near_groups(catalog):
    """(ids of the groups in the viewer's menu, ids of the others from the same countries).
    Their channels come first, in that order. A provider's guide can cover the whole world."""
    groups = catalog._q("SELECT id, name FROM categories WHERE kind='live' ORDER BY pos")
    menu = common.load_json(MENU_FILE, None)
    if menu is None:
        hidden = catalog.hidden.get('live', ())
        menu = [g['id'] for g in groups if g['id'] not in hidden][:MENU_DEFAULT]
    places = {country(g['name']) for g in groups if g['id'] in menu} - {''}
    own = {g['id'] for g in groups if g['id'] in menu}
    return own, {g['id'] for g in groups if country(g['name']) in places} - own


class Programmes(object):
    """One search of the guide. Not kept open: an update replaces the files."""

    def __init__(self, catalog, now=None):
        self.catalog = catalog
        self.now = int(now or time.time())
        self.ok = False         # False: the guide is missing, or from before the shows table
        self._con = None
        self._chosen = common.load_json(titles.VERSION_FILE, {})
        if not os.path.exists(common.epg_path()):
            return
        self._con = con = sqlite3.connect(common.epg_path(), isolation_level=None)
        con.row_factory = sqlite3.Row
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='shows'").fetchone():
            return
        con.execute('PRAGMA temp_store=MEMORY')
        con.execute('ATTACH ? AS cat', (catalog.path,))
        # the channels the viewer may see, and how far back each can be watched
        self._own, self._near = near_groups(catalog)
        hidden, ids = catalog._hidden_sql('live')
        own, near = [','.join('?' * len(g)) for g in (self._own, self._near)]
        self._seen = catalog._adult_sql() + hidden, ids
        con.execute('CREATE TEMP TABLE seen(id TEXT PRIMARY KEY, since INTEGER, near INTEGER, pos INTEGER) '
                    'WITHOUT ROWID')
        con.execute("INSERT INTO seen SELECT epg_id, ? - MAX(CASE WHEN archive THEN archive_days ELSE 0 END)*86400, "
                    "MAX(CASE WHEN category_id IN (%s) THEN 2 WHEN category_id IN (%s) THEN 1 ELSE 0 END), MIN(pos) FROM cat.live WHERE epg_id!=''%s GROUP BY epg_id"
                    % (own, near, self._seen[0]), [self.now] + list(self._own) + list(self._near) + ids)
        self.ok = True

    def close(self):
        if self._con is not None:
            self._con.close()
            self._con = None

    def distance(self, row):
        """0 for a channel in the viewer's menu, 1 from the same country, else 2."""
        if not self.ok:
            return 0
        return 0 if row['category_id'] in self._own else 1 if row['category_id'] in self._near else 2

    def warm(self):
        """Get the titles off the SD card, so that the first search is as quick as the rest."""
        if self.ok:
            self._con.execute('SELECT COUNT(*) FROM shows WHERE key GLOB ?', ('* zzzz*',)).fetchone()

    def on_now(self, channel):
        """Title of what a channel is showing, or ''. Reads one programme: on an SD card,
        EPG.now_next for a list of channels takes seconds the first time."""
        if self._con is None or not channel:
            return ''
        r = self._con.execute('SELECT title, stop FROM programmes WHERE channel=? AND start>? AND start<=? '
                              'ORDER BY start DESC LIMIT 1', (channel, self.now - MAX_LEN, self.now)).fetchone()
        return r['title'] if r and r['stop'] > self.now else ''

    def _hits(self, typed):
        """Titles with a word that starts with what was typed; first those that start with it."""
        q = titles.normal(typed)
        self._con.execute('DROP TABLE IF EXISTS temp.hits')
        self._con.execute('CREATE TEMP TABLE hits(title TEXT, rank INTEGER)')
        if not q:
            return False
        squash = titles.squashed(q)
        self._con.execute('INSERT INTO hits SELECT title, CASE WHEN short=? THEN 0 WHEN short GLOB ? THEN 1 ELSE 2 END '
                          'FROM shows WHERE key GLOB ? OR squash GLOB ?',
                          (titles.without_article(q), titles.without_article(q) + '*', '* ' + q + '*', squash))
        return True

    def _times(self):
        return {'now': self.now, 'old': self.now - MAX_LEN, 'week': self.now - 30 * 86400}

    def any(self, typed):
        """Is there anything on, coming up or on catch-up for this?"""
        return self.ok and self._hits(typed) and any(
            self._con.execute('SELECT 1 ' + _FROM + _WHERE[s][0] + ' LIMIT 1', self._times()).fetchone()
            for s in SECTIONS)

    def find(self, typed):
        """{'now', 'next', 'past': (programmes, is there more)}. A programme on several
        channels at once is listed once, with all its channels in 'rows'."""
        if not self.ok or not self._hits(typed):
            return {s: ([], False) for s in SECTIONS}
        found = {}
        for section in SECTIONS:
            where, order = _WHERE[section]
            read = self._con.execute(
                'SELECT p.title, p.start, p.stop, p.channel %s%s ORDER BY s.near DESC, %s, s.pos LIMIT %d'
                % (_FROM, where, order, READ), self._times()).fetchall()
            same = {}
            for r in read:
                same.setdefault((broadcast(r['title']), r['start']), []).append(r)
            found[section] = ([{'title': v[0]['title'], 'start': v[0]['start'], 'stop': v[0]['stop'],
                                'channels': [r['channel'] for r in v]} for v in same.values()],
                              len(read) == READ)
        channels = self._channels({c for progs, _ in found.values() for p in progs for c in p['channels']})
        out = {}
        for section, (progs, more) in found.items():
            for p in progs:
                p['rows'] = self._rows(p, channels, section == 'past')
            progs = [p for p in progs if p['rows']]
            out[section] = progs[:LIMIT], more or len(progs) > LIMIT
        return out

    def _channels(self, ids):
        """{guide id: [(version_key, channel)]}, the viewer's own countries first."""
        out, ids = {}, sorted(ids)
        for i in range(0, len(ids), 500):
            some = ids[i:i + 500]
            for r in self._con.execute('SELECT * FROM cat.live WHERE epg_id IN (%s)%s ORDER BY pos' % (
                    ','.join('?' * len(some)), self._seen[0]), some + self._seen[1]):
                out.setdefault(r['epg_id'], []).append((version_key(r['name']), r))
        for rows in out.values():
            rows.sort(key=lambda v: self.distance(v[1]))
        return out

    def _rows(self, p, channels, recorded):
        """The channels showing a programme, each once whatever its versions (HD, SD...)."""
        same = {}
        for c in p['channels']:
            for key, r in channels.get(c, ()):
                if not recorded or (r['archive'] and p['start'] >= self.now - (r['archive_days'] or 0) * 86400):
                    same.setdefault(key, []).append(r)
        return [titles.version(key, rows, self._chosen) for key, rows in same.items()]

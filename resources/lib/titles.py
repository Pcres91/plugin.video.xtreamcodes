# -*- coding: utf-8 -*-
"""Finding films, series and channels by title, for the search page (searchpage.py).

The catalogue update fills a `titles` table with each title as it is typed: lower
case, no accents or punctuation, without its year. A search is then one SQLite query,
which leaves Python free to answer the remote while it runs.
"""
import re
import unicodedata

from .catalog import TABLES, search_term

SCHEMA = ('CREATE TABLE titles(kind TEXT, id TEXT, title TEXT, year TEXT, key TEXT, '
          'short TEXT, squash TEXT, same TEXT)')

VERSION_FILE = 'versions.json'      # {channel: stream id} of the versions chosen
SQUASH_MIN = 4      # letters typed before 'spiderman' also finds 'Spider-Man'

_END_YEAR = re.compile(r'^(.*\S)\s*(?:-\s*((?:19|20)\d\d)|[(\[]((?:19|20)\d\d)[)\]])\s*$')
_ARTICLE = re.compile(r'^(?:the|an|a) (?=.)')
_LETTERS = str.maketrans({'\u00df': 'ss', '\u00e6': 'ae', '\u0153': 'oe', '\u00f8': 'o', '\u0142': 'l', '\u0111': 'd', '\u00f0': 'd',
                          '\u00fe': 'th', '\u0131': 'i', '&': ' and ', '+': ' plus ', "'": '', '\u2019': '', '`': ''})
QUALITY = re.compile(r'\b(UHD|FHD|HD|SD|4K|8K|HEVC|H\.?26[45]|RAW|VIP|BACKUP|LB|HB|LQ|HQ|'
                      r'\d{3,4}[pi]|\d{2} ?FPS)\b|[\u02b0-\u02b8\u1d2c-\u1d6a\u2070-\u209f]', re.I)


def version_key(name):
    """What the versions of a channel have in common: 'Sky News HD', 'Sky News SD' and
    'Sky News HEVC (1080p)' -> 'sky news'. 'ITV +1' stays apart: it shows something else."""
    s = re.sub(r'[\[({][\s,/|.-]*[\])}]', ' ', QUALITY.sub(' ', name or ''))
    s = re.sub(r'\s+', ' ', s).replace(' +', '+').strip(' -|:/').lower()
    return s or (name or '').strip().lower()


def clean(name):
    """('Logan', '2017') from 'Logan - 2017' or 'Logan (2017)'; the year may be ''."""
    m = _END_YEAR.match(name or '')
    if not m:
        return (name or '').strip(), ''
    return m.group(1).rstrip(' -'), m.group(2) or m.group(3)


def normal(text):
    """A title as it is typed: 'Fast & Furious: Spider-Man!' -> 'fast and furious spider man'."""
    s = unicodedata.normalize('NFKD', (text or '').lower().translate(_LETTERS))
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def without_article(key):
    return _ARTICLE.sub('', key)


def squashed(q):
    """GLOB for what was typed as one word: 'spiderman'. '-' matches nothing."""
    joined = q.replace(' ', '')
    return joined + '*' if len(joined) >= SQUASH_MIN else '-'


def version(key, rows, chosen):
    """Which of a channel's versions to use: the one chosen before, else the first one
    without a quality tag (HD, SD, UHD...) in its name, else the first. `chosen` is what
    VERSION_FILE holds."""
    return (next((r for r in rows if r['stream_id'] == chosen.get(key)), None)
            or next((r for r in rows if not QUALITY.search(r['name'])), rows[0]))


def _row(kind, item_id, name):
    title, year = (search_term(name), '') if kind == 'live' else clean(name)
    key = normal(title)
    short = without_article(key)
    if kind == 'live':
        same = version_key(name)
    elif kind == 'vod' and key and year:
        same = '%s|%s' % (key, year)        # the copies of a film
    else:
        same = item_id
    # ' ' before the key, so that every word in it starts with a space
    return kind, item_id, title, year, ' ' + key, short, short.replace(' ', ''), same


def build(con):
    """Fill the table from the catalogue being written to `con`."""
    con.execute(SCHEMA)
    for kind, (table, key) in TABLES.items():
        rows = con.execute('SELECT DISTINCT %s, name FROM %s' % (key, table)).fetchall()
        con.executemany('INSERT INTO titles VALUES (?,?,?,?,?,?,?,?)',
                        [_row(kind, i, name) for i, name in rows])


def find(catalog, kind, typed, limit=20):
    """(best matches, how many there are in all) for what was typed.

    Titles that start with it come first, then those with a later word that does; of
    those the shortest, which is the closest match. 'The' at the start is ignored.
    A film with several copies is listed once, as the copy added last."""
    table, key = TABLES[kind]
    q = normal(typed)
    if not q:
        return [], 0
    squash = squashed(q)
    hidden, ids = catalog._hidden_sql(kind)
    newest = 'MAX(CAST(x.added AS INTEGER))' if kind == 'vod' else 'MIN(x.pos)'
    rows = catalog._q(
        'SELECT x.*, t.title AS title, t.year AS title_year, %s AS pick, COUNT(*) OVER () AS total, '
        'CASE WHEN t.short GLOB ? THEN 0 WHEN t.key GLOB ? OR t.squash GLOB ? THEN 1 ELSE 2 END AS rank '
        'FROM titles t JOIN %s x ON x.%s=t.id '
        'WHERE t.kind=? AND (t.key GLOB ? OR t.squash GLOB ?)%s%s GROUP BY t.same '
        'ORDER BY rank, LENGTH(t.short), t.year DESC, t.title LIMIT ?'
        % (newest, table, key, catalog._adult_sql('x.'), hidden.replace('category_id', 'x.category_id')),
        [q + '*', ' ' + q + '*', squash, kind, '* ' + q + '*', squash] + ids + [limit])
    return rows, (rows[0]['total'] if rows else 0)

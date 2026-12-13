# -*- coding: utf-8 -*-
"""Finding films, series and channels by title, for the search page (searchpage.py).

The catalogue update fills a `titles` table with each title as it is typed: lower
case, no accents or punctuation, without its year. A search is then one SQLite query,
which leaves Python free to answer the remote while it runs.

It also fills a `spelling` table, with which the page shows number keys as words (Speller).
"""
import re
import unicodedata
from bisect import bisect_left
from collections import Counter

from .catalog import TABLES, search_term

SCHEMA = ('CREATE TABLE titles(kind TEXT, id TEXT, title TEXT, year TEXT, key TEXT, '
          'short TEXT, squash TEXT, same TEXT)')

# What each number key of the remote can stand for (0 is also the space).
NUMBER_KEYS = {'0': '[ 0]', '1': '1', '2': '[abc2]', '3': '[def3]', '4': '[ghi4]', '5': '[jkl5]',
               '6': '[mno6]', '7': '[pqrs7]', '8': '[tuv8]', '9': '[wxyz9]'}
# The same the other way round: letters to number keys.
_TO_KEYS = str.maketrans({ch: n for n, group in NUMBER_KEYS.items() for ch in group if ch not in '[]'})
SPELL_MAX = 8       # up to this many keys, the likeliest spelling is worked out in advance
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


def number_keys(text):
    """The keys pressed for a title: 'night' -> '64448'."""
    return text.translate(_TO_KEYS)


class Speller(object):
    """Shows number keys as words, as old phones did: 6 4 4 4 8 is 'night'.

    Kept in memory and looked up by halving, so that it can be used on a key press."""

    def __init__(self, catalog):
        rows = catalog._q('SELECT keys, text FROM spelling ORDER BY keys')
        self.keys = [r['keys'] for r in rows]
        self.texts = [r['text'] for r in rows]

    def _look(self, typed):
        i = bisect_left(self.keys, typed)
        if i < len(self.keys) and self.keys[i].startswith(typed):
            return self.texts[i][:len(typed)]
        return None

    def spell(self, typed):
        """The likeliest text. Keys that fit nothing stay numbers."""
        text = self._look(typed)
        if text is not None or not typed:
            return text or ''
        before, space, last = typed.rpartition('0')
        if space:
            return '%s %s' % (self.spell(before), self._word(last))
        return self._word(typed)

    def _word(self, typed):
        for n in range(len(typed), 0, -1):
            text = self._look(typed[:n])
            if text is not None:
                return text + typed[n:]
        return typed


def matched(typed, title):
    """The part of a title found that the number keys stand for, or None."""
    key = normal(title)
    for text in (_ARTICLE.sub('', key), key):
        if number_keys(text).startswith(typed):
            return text[:len(typed)]
    at = ('0' + number_keys(key)).find('0' + typed)     # a later word
    return key[at:at + len(typed)] if at >= 0 else None


def _row(kind, item_id, name):
    title, year = (search_term(name), '') if kind == 'live' else clean(name)
    key = normal(title)
    short = _ARTICLE.sub('', key)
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
    _build_spelling(con)


def _build_spelling(con):
    """{number keys: their likeliest spelling}. For a few keys, the start that most titles
    have, or else most words; after that, whole words and titles. Adult ones are left out."""
    starts, words, whole = Counter(), Counter(), []
    for kind, (table, key) in TABLES.items():
        for title, short in con.execute(
                'SELECT TRIM(t.key), t.short FROM titles t JOIN %s x ON x.%s=t.id '
                'WHERE t.kind=? AND x.adult=0 GROUP BY t.same' % (table, key), (kind,)):
            starts.update(short[:n] for n in range(1, min(SPELL_MAX, len(short)) + 1))
            words.update(title.split())
            whole += [short, title]
    parts = Counter()
    for word, many in words.items():
        for n in range(1, min(SPELL_MAX, len(word)) + 1):
            parts[word[:n]] += many
    spelling = {}
    for counted in (starts, parts, words):
        for text, _ in sorted(counted.items(), key=lambda c: (-c[1], c[0])):
            spelling.setdefault(number_keys(text), text)
    for text in whole:
        spelling.setdefault(number_keys(text), text)
    spelling.pop('', None)
    con.execute('CREATE TABLE spelling(keys TEXT, text TEXT)')
    con.executemany('INSERT INTO spelling VALUES (?,?)', sorted(spelling.items()))


def find(catalog, kind, typed, limit=20, text=''):
    """(best matches, how many there are in all) for what was typed.

    `typed` is a list of GLOB parts, one for each press: a letter, or NUMBER_KEYS[n].
    Titles that start with it come first, then those with a later word that does; of
    those the shortest, which is the closest match. 'The' at the start is ignored. `text` is
    how the page spells the keys: titles with that spelling come before all others.
    A film with several copies is listed once, as the copy added last."""
    table, key = TABLES[kind]
    parts = [p for p in typed if p not in (' ', NUMBER_KEYS['0'])]
    if not parts:
        return [], 0
    q = ''.join(typed).strip(' ')
    squash = ''.join(parts) + '*' if len(parts) >= SQUASH_MIN else '-'      # '-' matches nothing
    hidden, ids = catalog._hidden_sql(kind)
    newest = 'MAX(CAST(x.added AS INTEGER))' if kind == 'vod' else 'MIN(x.pos)'
    rows = catalog._q(
        'SELECT x.*, t.title AS title, t.year AS title_year, %s AS pick, COUNT(*) OVER () AS total, '
        'CASE WHEN t.short GLOB ? THEN 0 WHEN t.key GLOB ? OR t.squash GLOB ? THEN 1 ELSE 2 END AS rank '
        'FROM titles t JOIN %s x ON x.%s=t.id '
        'WHERE t.kind=? AND (t.key GLOB ? OR t.squash GLOB ?)%s%s GROUP BY t.same '
        'ORDER BY t.key NOT GLOB ?, rank, LENGTH(t.short), t.year DESC, t.title LIMIT ?'
        % (newest, table, key, catalog._adult_sql('x.'), hidden.replace('category_id', 'x.category_id')),
        [q + '*', ' ' + q + '*', squash, kind, '* ' + q + '*', squash] + ids + ['* %s*' % text.strip(), limit])
    return rows, (rows[0]['total'] if rows else 0)

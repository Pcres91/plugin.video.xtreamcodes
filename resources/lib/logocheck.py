# -*- coding: utf-8 -*-
"""Finds channel logos that do not load, so a channel can show its initials instead.

Kodi keeps every logo it has shown on the device. A broken address is the problem: it
leaves an empty tile and Kodi does not say so. Only logos near the cursor are asked
for, one at a time, and each only once; broken ones are remembered for a week.
"""
import threading
import time
import urllib.error
import urllib.request

from . import common

FILE = 'bad_logos.json'     # {url: when it failed}
KEEP = 7 * 86400
TIMEOUT = 4
WAIT = 0.8                  # the cursor has to rest this long first
_BAD = {}
_LOADED = [False]


def _load():
    if not _LOADED[0]:
        _LOADED[0] = True
        since = time.time() - KEEP
        _BAD.update({u: t for u, t in common.load_json(FILE, {}).items() if t > since})


def is_bad(url):
    _load()
    return url in _BAD


def loads(url):
    """False only when the server answers that there is no picture there."""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': common.user_agent()})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            kind = r.headers.get('Content-Type') or ''
            return not kind.startswith(('text/', 'application/json'))
    except urllib.error.HTTPError as e:
        return e.code not in (400, 401, 403, 404, 410)
    except Exception:
        return True         # no answer: that may be our connection, not the logo


class Checker(object):
    def __init__(self, failed):
        self._failed = failed       # called with each logo address found broken
        self._seen = set()
        self._wanted = []
        self._lock = threading.Lock()
        self._running = False

    def look(self, urls):
        """Check these next (they replace any still waiting)."""
        _load()
        with self._lock:
            self._wanted = [u for u in dict.fromkeys(urls)
                            if u and u.startswith('http') and u not in self._seen and u not in _BAD]
            if self._running or not self._wanted:
                return
            self._running = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        found = False
        time.sleep(WAIT)
        while True:
            with self._lock:
                if not self._wanted:
                    self._running = False
                    break
                url = self._wanted.pop(0)
                self._seen.add(url)
            if common.logo(url) and not loads(url):
                _BAD[url] = time.time()
                found = True
                try:
                    self._failed(url)
                except Exception:       # the window has closed
                    pass
        if found:
            common.save_json(FILE, dict(_BAD))

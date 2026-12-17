# Project notes for Claude

Kodi video add-on `plugin.video.xtreamteam` (Python 3, Kodi 21/22) for Xtream
Codes providers. A fork of chisht's `plugin.video.xtreamcodes`, with its own add-on
ID so the two can't replace each other. See `HANDOFF.md` for architecture, test instructions, history
and open to-dos. Read it first.

Rules (set by the owner):
- Do not use Kodi's IPTV/PVR Simple client.
- Never commit credentials, provider URLs, logs or backups. Never copy Trakt
  keys from other add-ons; treat a Trakt Client Secret like a password.
- Logs the user pastes may contain the provider login: scrub before quoting.
- Target hardware: Raspberry Pi 4 (4 GB), LibreELEC 12.2, Kodi 21.3, Python 3.11,
  Arctic Fuse 3 skin, LG TV remote over CEC (arrives as keyboard events). The LG never
  sends its number keys to the Pi, so nothing may depend on them. Storage is
  an SD card, so avoid needless writes. The Pi slows down at 80 °C, so avoid long
  periods of heavy processing.
- The server allows one connection per account. Never retry a rejected login.
- This fork is public: nothing about the team or its servers goes in it.
- `HANDOFF.md` describes upstream's history and hardware, not ours.
- To take upstream's fixes: `git fetch upstream`, then merge `upstream/main`. Keep
  our changes small so merges stay easy.
- Version: upstream's version plus our own number (1.14.17.1 is our first change on
  top of 1.14.17). Bump it in `addon.xml` for each release.
- Don't run the release workflow or `./release.sh`: `repository.chisht/` still points
  at upstream's downloads. Upstream's notes on releasing follow.
- Run `./build.sh` to package.
  The Kodi repository (`kodi-repo` branch) is protected: release from the
  *Release to kodi-repo* workflow (or `./release.sh` with bypass rights) and see
  `docs/RELEASING.md`.
- New user-facing strings go in `resources/language/resource.language.en_gb/strings.po`
  (highest id in use: 30183) and settings in `resources/settings.xml`.
- The living room look (setting `skin` = 2) is ours: `resources/lib/living*.py`. Its
  layouts in `resources/skins/living/` are written by `python3 tools/living_skin.py`,
  so change them there.
- Kodi 21 crashes when a folder of an add-on is left while its script is ending. After
  closing a window over our menu, wait for `Container.IsUpdating` to clear before
  leaving or opening anything else (`living.leave_menu`).
- The search pages open over TV mode: `searchpage.py` (titles in `titles.py`) from Films and Series,
  and `livesearch.py`, made from it, for channels and programmes from Search, or with `RunPlugin(plugin://plugin.video.xtreamteam/?action=search_page)`.
  Its keyboard has a key for every letter. A phone's keypad was tried and rejected: it takes
  fewer presses, but one that goes missing is hard to notice. After a change to the titles
  table, raise `SCHEMA_VERSION` in `catalog.py`.
- Programmes are searched with the `shows` table and `i_title` index that `programmes.build` adds to
  the guide. A guide without them still works: Search says to wait for the next update.
- To test the remote on the Pi, use JSON-RPC (`Input.Left`...), not `kodi-send --action="Action(Left)"`:
  windows here see that press as if it came after the highlight had moved.
- A key press must never wait for work: no search, server request or redraw of a list on a
  press. Do those on OK, on a thread.

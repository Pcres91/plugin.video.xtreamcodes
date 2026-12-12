# -*- coding: utf-8 -*-
"""Full refresh: catalog and XMLTV guide."""
import os

import xbmcgui

from . import common, epg
from .catalog import build_catalog
from .xtream import DownloadCut, XtreamClient, XtreamError


def _sub(progress, lo, hi):
    if not progress:
        return None
    return lambda pct, msg: progress(int(lo + (hi - lo) * max(0, min(pct, 100)) / 100.0), msg)


def request_background(mode='full'):
    xbmcgui.Window(10000).setProperty(common.PROP_REQUEST, mode)


def is_syncing():
    return bool(xbmcgui.Window(10000).getProperty(common.PROP_SYNCING))


def _download_guide(client, progress, abort):
    """Save the guide to storage; one more try if the connection is lost part-way."""
    base = common.profile_file('xmltv.xml')
    try:
        return client.download_xmltv(base, progress, abort)
    except DownloadCut as e:
        common.log('%s; trying once more' % e)
    return client.download_xmltv(base, progress, abort)


def run_sync(mode='full', progress=None, abort=None):
    client = XtreamClient.from_settings()
    if not client.configured():
        raise XtreamError('Account is not configured')
    result = {}
    do_epg = mode in ('full', 'epg') and common.setting_bool('epg_enable')

    if mode in ('full', 'catalog'):
        hi = 40 if do_epg else 95
        result.update(build_catalog(client, common.catalog_path(), _sub(progress, 0, hi), abort))

    if do_epg:
        offset = common.setting_int('epg_offset', 0)
        past = common.setting_int('epg_past_days', 7)
        # Download everything first, then process the saved file. Processing takes
        # minutes on a Raspberry Pi, and reading straight from the server kept the
        # connection open all that time, until the server closed it.
        xml_path = _download_guide(client, _sub(progress, 40, 50), abort)
        try:
            result['programmes'] = epg.build_db(
                xml_path, common.epg_path(), past, _sub(progress, 50, 98), abort,
                offset_min=offset)
        except (ValueError,) + epg.STREAM_ERRORS as e:
            raise XtreamError('EPG could not be read: %s' % e)
        finally:
            os.remove(xml_path)   # in epg.db now, or no use
        result['epg_offset'] = offset

    if progress:
        progress(100, 'Done')
    return result


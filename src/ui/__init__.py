# -*- coding: utf-8 -*-
# themoviedb.org: TMDB API client (tmdbapi.py)
import gettext

from .. import _  # noqa: F401 - TMBD translation domain

__version__ = "9.0"


def ngettext(singular, plural, n):
	text = gettext.dngettext("TMBD", singular, plural, n)
	if text in (singular, plural):
		text = gettext.ngettext(singular, plural, n)
	return text

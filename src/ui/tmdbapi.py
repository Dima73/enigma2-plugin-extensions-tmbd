# -*- coding: utf-8 -*-
# Minimal TMDB API v3 client with the interface of tmdbsimple (only the calls
# the plugin uses). python3-requests when installed, else urllib.
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
	import requests
except ImportError:  # python3-requests missing: plain urllib for the TMDB API
	requests = None

API_KEY = ""
USE_BEARER_AUTH = False  # True: API_KEY is a v4 read access token
BASE_URL = "https://api.themoviedb.org/3"
REQUESTS_SESSION = None
REQUESTS_TIMEOUT = (5, 30)


def _get(path, params):
	params = {k: (str(v).lower() if isinstance(v, bool) else v) for k, v in params.items() if v is not None}
	headers = {"Accept": "application/json"}
	if USE_BEARER_AUTH:
		headers["Authorization"] = "Bearer %s" % API_KEY
	else:
		params["api_key"] = API_KEY
	if requests is None:
		request = Request(f"{BASE_URL}{path}?{urlencode(params)}", headers=headers)
		with urlopen(request, timeout=REQUESTS_TIMEOUT[1]) as response:  # raises HTTPError on 4xx / 5xx
			return json.loads(response.read().decode("utf-8"))
	session = REQUESTS_SESSION or requests
	response = session.get(BASE_URL + path, params=params, headers=headers, timeout=REQUESTS_TIMEOUT)
	response.raise_for_status()
	return response.json()


class _Base:
	path = ""

	def _call(self, sub="", **params):
		return _get(self.path + sub, params)


def _method(sub):
	def call(self, **params):
		return self._call(sub, **params)
	return call


class Movies(_Base):
	def __init__(self, item_id=None):
		self.path = "/movie" + ("/%s" % item_id if item_id else "")

	info = _method("")
	credits = _method("/credits")
	videos = _method("/videos")
	images = _method("/images")
	reviews = _method("/reviews")
	external_ids = _method("/external_ids")
	release_dates = _method("/release_dates")
	recommendations = _method("/recommendations")
	similar_movies = _method("/similar")
	now_playing = _method("/now_playing")
	upcoming = _method("/upcoming")
	popular = _method("/popular")
	top_rated = _method("/top_rated")


class TV(_Base):
	def __init__(self, item_id=None):
		self.path = "/tv" + ("/%s" % item_id if item_id else "")

	info = _method("")
	credits = _method("/credits")
	aggregate_credits = _method("/aggregate_credits")
	videos = _method("/videos")
	images = _method("/images")
	reviews = _method("/reviews")
	external_ids = _method("/external_ids")
	content_ratings = _method("/content_ratings")
	recommendations = _method("/recommendations")
	similar = _method("/similar")
	popular = _method("/popular")
	top_rated = _method("/top_rated")
	on_the_air = _method("/on_the_air")
	airing_today = _method("/airing_today")


class TV_Seasons(_Base):  # noqa: N801 - tmdbsimple name
	def __init__(self, item_id, season):
		self.path = "/tv/%s/season/%s" % (item_id, season)

	info = _method("")


class TV_Episodes(_Base):  # noqa: N801 - tmdbsimple name
	def __init__(self, item_id, season, episode):
		self.path = "/tv/%s/season/%s/episode/%s" % (item_id, season, episode)

	info = _method("")


class People(_Base):
	def __init__(self, item_id):
		self.path = "/person/%s" % item_id

	info = _method("")
	combined_credits = _method("/combined_credits")


class Collections(_Base):
	def __init__(self, item_id):
		self.path = "/collection/%s" % item_id

	info = _method("")


class Search(_Base):
	path = "/search"
	multi = _method("/multi")
	movie = _method("/movie")
	tv = _method("/tv")


class Trending(_Base):
	def __init__(self, media_type="all", time_window="day"):
		self.path = "/trending/%s/%s" % (media_type, time_window)

	info = _method("")

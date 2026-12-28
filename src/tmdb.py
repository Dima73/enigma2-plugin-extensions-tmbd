# -*- coding: utf-8 -*-
# themoviedb.org for the TMBD screen: search results with the attributes the screen
# reads (title, releasedate.year, runtime, overview, genres, cast, crew, ...).
# The details are loaded once, on the first access to one of them.
from Components.config import config

from .ui import tmdbapi

API_KEY = "1f834eb425728133b9a2c1c0c82980eb"
IMAGE_BASE = "https://image.tmdb.org/t/p/"
MAX_PAGES = 3  # 60 results are more than enough for a title search
CERTIFICATIONS = {"G": "VSR-0", "PG": "VSR-6", "PG13": "VSR-12", "PG-13": "VSR-12", "R": "VSR-16",
	"NC-13": "VSR-18", "NC17": "VSR-18", "NC-17": "VSR-18"}
# TMBD language -> TMDB language code
LANGUAGE_CODES = {"po": "pl", "cz": "cs", "fy": "nl"}
LIST_DETAILS = ("genres", "crew", "cast", "studios", "countries")


def set_key():
	key = config.plugins.tmbd.apiKey.value.strip() if hasattr(config.plugins.tmbd, "apiKey") else ""
	if not key or key == "intern":
		key = API_KEY
	tmdbapi.API_KEY = key
	tmdbapi.USE_BEARER_AUTH = len(key) > 40


class Named:
	"""Genre, country, studio or person: the screen reads .name (and .job for the crew)."""

	def __init__(self, name, job="", character="", person_id=None):
		self.name = name
		self.job = job
		self.character = character
		self.id = person_id

	def __repr__(self):
		return self.name


class Release:
	def __init__(self, certification):
		self.certification = certification


class ReleaseDate:
	def __init__(self, date):
		self.year = int(date[:4]) if date and date[:4].isdigit() else ""


class Image:
	def __init__(self, path):
		self.path = path

	@staticmethod
	def sizes():
		return ["w92", "w185", "w342", "w500", "w780", "original"]

	def geturl(self, size=None):
		if not size:
			size = getattr(config.plugins.tmbd, "themoviedb_coversize", None)
			size = size.value if size else "w500"
		return f"{IMAGE_BASE}{size}{self.path}"


class Item:
	"""One search result (movie or series)."""
	DETAILS = ("runtime", "tagline", "genres", "crew", "cast", "studios", "releases", "countries", "seasons",
		"number_of_episodes", "number_of_seasons", "imdb_id")

	def __init__(self, data, media, language):
		self.media = media
		self.language = language
		self.id = data.get("id")
		self.title = data.get("title") or data.get("name") or ""
		self.original_title = data.get("original_title") or data.get("original_name") or ""
		self.releasedate = ReleaseDate(data.get("release_date") or data.get("first_air_date") or "")
		self.overview = data.get("overview") or ""
		self.userrating = round(float(data.get("vote_average") or 0), 1)
		self.votes = data.get("vote_count") or 0
		self.poster = Image(data["poster_path"]) if data.get("poster_path") else None
		self.backdrop = Image(data["backdrop_path"]) if data.get("backdrop_path") else None
		self.loaded = False

	def __getattr__(self, name):
		# only called for the details that are not set yet: load them once
		if name in Item.DETAILS and not self.__dict__.get("loaded"):
			self.load()
			return getattr(self, name)
		raise AttributeError(name)

	def load(self):
		self.loaded = True
		for name in Item.DETAILS:
			setattr(self, name, [] if name in LIST_DETAILS else None)
		self.releases = {}
		self.runtime = ""
		movie = self.media == "movie"
		api = tmdbapi.Movies(self.id) if movie else tmdbapi.TV(self.id)
		extra = "credits,release_dates,external_ids" if movie else "credits,content_ratings,external_ids"
		data = api.info(language=self.language, append_to_response=extra)
		if not self.overview:
			self.overview = data.get("overview") or ""
		self.tagline = data.get("tagline") or ""
		runtimes = data.get("episode_run_time") or []
		self.runtime = data.get("runtime") or (runtimes[0] if runtimes else "") or ""
		self.genres = [Named(g["name"]) for g in data.get("genres", []) if g.get("name")]
		credits = data.get("credits") or {}
		self.cast = [Named(p["name"], character=p.get("character", ""), person_id=p.get("id")) for p in credits.get("cast", []) if p.get("name")]
		self.crew = [Named(p["name"], job=p.get("job", ""), person_id=p.get("id")) for p in credits.get("crew", []) if p.get("name")]
		if not movie:  # the creators of a series take the place of the director
			self.crew = [Named(p["name"], job="Director", person_id=p.get("id")) for p in data.get("created_by", [])] + self.crew
		self.studios = [Named(c["name"]) for c in (data.get("production_companies") or data.get("networks") or []) if c.get("name")]
		self.countries = [Named(c.get("name") or c.get("iso_3166_1")) for c in data.get("production_countries", [])]
		if not self.countries:
			self.countries = [Named(code) for code in data.get("origin_country", [])]
		if movie:
			for entry in (data.get("release_dates") or {}).get("results", []):
				certs = [r.get("certification") for r in entry.get("release_dates", []) if r.get("certification")]
				if certs:
					self.releases[entry.get("iso_3166_1")] = Release(certs[0])
		else:
			for entry in (data.get("content_ratings") or {}).get("results", []):
				if entry.get("rating"):
					self.releases[entry.get("iso_3166_1")] = Release(entry["rating"])
		self.number_of_seasons = data.get("number_of_seasons")
		self.number_of_episodes = data.get("number_of_episodes")
		self.imdb_id = (data.get("external_ids") or {}).get("imdb_id") or data.get("imdb_id")


class Client:
	"""What init_tmdb3() returned before: searchMovie() / searchSeries()."""

	def __init__(self, language):
		self.language = language

	def search(self, media, title):
		set_key()
		results = []
		search = tmdbapi.Search()
		method = search.movie if media == "movie" else search.tv
		adult = getattr(config.plugins.tmbd, "adult", None)
		for page in range(1, MAX_PAGES + 1):
			data = method(query=title, language=self.language, page=page, include_adult=bool(adult and adult.value))
			results += [Item(r, media, self.language) for r in data.get("results", [])]
			if page >= (data.get("total_pages") or 1):
				break
		return results

	def searchMovie(self, title):  # noqa: N802 - name used by plugin.py
		return self.search("movie", title)

	def searchSeries(self, title):  # noqa: N802
		return self.search("tv", title)


def decodeCertification(releases):  # noqa: N802 - name used by plugin.py
	region = getattr(config.plugins.tmbd, "region", None)
	for country in ((region.value if region else "US"), "US"):
		if country in releases:
			cert = releases[country].certification
			return CERTIFICATIONS.get(cert, cert) if country == "US" else f"{cert} ({country})"
	return None


def nextImageIndex(movie):  # noqa: N802
	if len(movie['images']) > 1:
		item = movie['images'].pop(0)
		movie['images'].append(item)


def prevImageIndex(movie):  # noqa: N802
	if len(movie['images']) > 1:
		item = movie['images'].pop(-1)
		movie['images'].insert(0, item)


def init_tmdb3(alternative_lang=None):
	"""Search client for the selected (or the alternative) language."""
	lng = alternative_lang or config.plugins.tmbd.locale.value or "en"
	lng = LANGUAGE_CODES.get(lng, lng)
	return Client(lng)

#!/usr/bin/env python
# -*- coding: utf-8 -*-
#######################################################################
# maintainer: schomi@vuplus-support.org
# This plugin is free software, you are allowed to
# modify it (if you keep the license),
# but you are not allowed to distribute/publish
# it without source code (this version and your modifications).
# This means you also have to distribute
# source code of your modifications.
#######################################################################

from importlib.util import find_spec
from inspect import signature
import json
from os import fdopen, makedirs, remove, replace
from os.path import basename, dirname, exists, isdir
from re import sub
from tempfile import mkstemp
from time import localtime
import shutil
import subprocess

from Components.ActionMap import HelpableActionMap
from Components.Label import Label
from Components.config import config
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText

from Screens.ChoiceBox import ChoiceBox
from Screens.HelpMenu import HelpableScreen
from Screens.InfoBar import MoviePlayer
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from enigma import eServiceReference, eListboxPythonMultiContent, ePicLoad, eSize, eTimer, gFont, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

from requests import get, Session
from . import tmdbapi as tmdb
from twisted.internet import reactor

from . import _, ngettext
from .skins import get_skin, item_height, list_fonts, px
from . import tmdbdata as td
from .tmdbdata import clean_text, clean_end, extract_year

try:
	from PIL import Image
except ImportError:
	Image = None

SESSION = Session()
tmdb.REQUESTS_SESSION = SESSION
tmdb.REQUESTS_TIMEOUT = (5, 30)
BEARER_SUPPORT = True  # tmdbapi takes v4 read access tokens too
INTERNAL_KEY = "1f834eb425728133b9a2c1c0c82980eb"  # the key TMBD always used

PLUGIN_DIR = "/usr/lib/enigma2/python/Plugins/Extensions/TMBD/"
PIC_DIR = f"{PLUGIN_DIR}pic/"
NO_COVER = f"{PIC_DIR}no_cover.png"
NO_COVER_P = f"{PIC_DIR}no_cover_p.png"
TEMP_DIR = "/tmp/tmbd/"
# yt-dlp command line (fallback after the player API): one single (audio+video) http
# stream up to 1080p, yt-dlp's default clients. They need the JavaScript challenge:
# the first JS runtime found is used (slow on receivers).
YT_DLP_ARGS = ("-m", "yt_dlp", "--ignore-config", "--no-cache-dir", "--no-playlist",
	"--socket-timeout", "15", "-f", "b[height<=1080][protocol^=http]/b[height<=1080]/b/best", "-j")
YT_DLP_TIMEOUT = 150
JS_RUNTIMES = (("deno", "deno"), ("node", "node"), ("bun", "bun"), ("quickjs", "qjs"))
MOVIE = "movie"
TV = "tv"
PERSON = "person"
PIC_BATCH_MS = 60  # decoded pictures are shown together after this time (one redraw)
CAST_SLOTS = 7
THUMB_SLOTS = 9

# list modes
DEFAULT = 0
CURRENT_MOVIES = 1
UPCOMING_MOVIES = 2
POPULAR_MOVIES = 3
SIMILAR_MOVIES = 4
RECOMENDED_MOVIES = 5
BEST_RATED_MOVIES = 6
TRENDING = 7
TV_POPULAR = 8
TV_TOP_RATED = 9
TV_ON_THE_AIR = 10
TV_AIRING_TODAY = 11
TV_LISTS = (TV_POPULAR, TV_TOP_RATED, TV_ON_THE_AIR, TV_AIRING_TODAY)
RELATED_LISTS = (SIMILAR_MOVIES, RECOMENDED_MOVIES)

COLOR_NORMAL = "\\c00f2f2f2"
COLOR_HIGHLIGHT = "\\c00ffc107"
COLOR_DIM = 0xa8b0b8
COLOR_DIM_SELECTED = 0x303030

# translated texts used in more than one place
T_PREFIX = "TMDB: "
T_EXIT = _("Exit")
T_SETUP = _("Setup")
T_UP = _("Selection up")
T_DOWN = _("Selection down")
T_PAGE_UP = _("Page up")
T_PAGE_DOWN = _("Page down")
T_DETAILS = _("Show details")
T_LOADING = _("Loading...")
T_NO_RESULTS = _("No results found")
T_FAIL = _("No results found, or does not respond!")
T_NO_DESCRIPTION = _("No description available.")
T_EDIT = _("Edit search")
T_TRAILERS = _("Trailers")
T_IMAGES = _("Images")
T_REVIEWS = _("Reviews")
T_CAST = _("Cast")
T_CREW = _("Crew")
T_SEASONS = _("Seasons")
T_RECOMMENDATIONS = _("Recommendations")
T_COLLECTION = _("Collection")
T_SCROLL = _("CH+/-: scroll text")
T_EXPAND = _("Expand")
T_COLLAPSE = _("Collapse")
T_PLAY = _("Show Trailer")
T_RATING = _("Rating:")
T_NEXT_IMAGE = _("Next image")
T_PREV_IMAGE = _("Previous image")
T_KINDS = _("Backdrops / posters / logos")
T_FILMOGRAPHY = _("List shows as search results")
T_EXPAND_SEASON = _("Expand/collapse season")

# fixed values of the TMDB API (status of a movie / series): shown translated, unknown ones as they come
STATUS_TEXT = {
	"Rumored": _("Rumored"), "Planned": _("Planned"), "In Production": _("In production"),
	"Post Production": _("Post production"), "Returning Series": _("Returning series"),
	"Ended": _("Ended"), "Canceled": _("Canceled"), "Pilot": _("Pilot"),
}
# video types of TMDB and IMDb
VIDEO_KIND_TEXT = {
	"Trailer": _("Trailer"), "Teaser": _("Teaser"), "Clip": _("Clip"), "Featurette": _("Featurette"),
	"Behind the Scenes": _("Behind the scenes"), "Bloopers": _("Bloopers"), "Opening Credits": _("Opening credits"),
	"Promo": _("Promo"), "Interview": _("Interview"), "Vignette": _("Vignette"),
}


def video_kind(video):
	return VIDEO_KIND_TEXT.get(video["kind"], video["kind"])


def status(text):
	return f"{T_PREFIX}{text}"


def labels():
	"""Translated strings for tmdbdata."""
	return {
		"seasons": T_SEASONS, "episodes": _("Episodes"), "season": _("Season"),
		"next_episode": _("Next episode"), "last_episode": _("Last episode"),
		"budget": _("Budget"), "revenue": _("Revenue"), "rent_buy": _("Rent/Buy"),
		"aired": _("Aired"), "rating": _("Rating"), "director": _("Director"),
		"author": _("Author"), "guests": _("Guest stars"), "born": _("Born"),
		"birthplace": _("Birthplace"), "died": _("Died"), "known_for": _("Known for"),
	}


def media_labels():
	return {MOVIE: _("Movie"), TV: _("Series"), PERSON: _("Person")}


def episodes_text(count):
	return ngettext("{n} episode", "{n} episodes", count).format(n=count)


def highlight(text):
	return f"{COLOR_HIGHLIGHT}{text}{COLOR_NORMAL}"


def section(title, body):
	return f"{highlight(title)}\n{body}" if body else ""


def today():
	now = localtime()
	return now.tm_year, now.tm_mon, now.tm_mday


def apply_settings(*_args):
	key = config.plugins.tmbd.apiKey.value.strip()
	if not key or key == "intern":
		key = INTERNAL_KEY
	tmdb.API_KEY = key
	tmdb.USE_BEARER_AUTH = len(key) > 40  # v4 read access token
	if tmdb.USE_BEARER_AUTH and not BEARER_SUPPORT:
		print("[TMDB] a v4 read access token needs tmdbsimple 2.9.8 or newer, use the v3 API key")
	SESSION.verify = config.plugins.tmbd.cert.value


def lang():
	return config.plugins.tmbd.locale.value


def region():
	return config.plugins.tmbd.region.value


def video_languages():
	return f"{lang()},en,null"


def media_api(media, item_id):
	"""tmdbsimple object of a movie or a series."""
	return tmdb.TV(item_id) if media == TV else tmdb.Movies(item_id)


def tv_credits(item_id, language):
	"""Credits of all seasons, else the last season's."""
	api = tmdb.TV(item_id)
	try:
		if hasattr(api, "aggregate_credits"):
			return api.aggregate_credits(language=language)
		# tmdbsimple < 2.9.8: as part of the details
		data = api.info(language=language, append_to_response="aggregate_credits").get("aggregate_credits")
		if data:
			return data
	except Exception as err:  # older API proxies: plain credits
		print(f"[TMDB] aggregate_credits failed, using credits: {err}")
	return tmdb.TV(item_id).credits(language=language)


def english_info(media, item_id, season=None, episode=None):
	"""English details of a movie, series, season or episode (overview fallback)."""
	if episode is not None:
		api = tmdb.TV_Episodes(item_id, season, episode)
	elif season is not None:
		api = tmdb.TV_Seasons(item_id, season)
	else:
		api = media_api(media, item_id)
	return api.info(language="en")


def run_async(func, callback, *args, **kwargs):
	"""Run func in a worker thread, deliver (result, error) on the main thread."""
	def worker():
		try:
			result, error = func(*args, **kwargs), None
		except Exception as err:  # any network / API error is reported to the screen
			result, error = None, err
			print(f"[TMDB] async error in {getattr(func, '__name__', func)}: {err}")
		reactor.callFromThread(callback, result, error)
	reactor.callInThread(worker)


def download_file(urls, file_name):
	"""Download the first working url of urls (str or list) to file_name."""
	last_error = None
	for url in [urls] if isinstance(urls, str) else urls:
		try:
			response = get(url.replace(' ', '%20'), timeout=(3.05, 10), verify=config.plugins.tmbd.cert.value)
			response.raise_for_status()
		except Exception as err:  # try the next url
			last_error = err
			continue
		# own temp file per download: two screens may load the same picture at the same time
		handle, part = mkstemp(dir=dirname(file_name) or ".", suffix=".part")
		with fdopen(handle, "wb") as out:
			out.write(response.content)
		replace(part, file_name)
		return file_name
	raise last_error or IOError("no url")


def python_binary():
	for name in ("python3", "python"):
		path = shutil.which(name)
		if path:
			return path
	return None


def trailer_support():
	"""yt-dlp installed? Checked without importing it."""
	return bool(python_binary()) and find_spec("yt_dlp") is not None


TRAILER_SUPPORT = trailer_support()


def js_runtime_args():
	for runtime, binary in JS_RUNTIMES:
		path = shutil.which(binary)
		if path:
			return ["--js-runtimes", f"{runtime}:{path}"]
	return []


def youtube_android(url):
	"""-> {"url", "user_agent"} from the YouTube player API as the Android app: no yt-dlp, no JavaScript."""
	body, headers = td.youtube_player_request(url.rsplit("v=", 1)[-1], lang())
	response = SESSION.post(td.YOUTUBE_PLAYER_API, data=json.dumps(body), headers=headers, timeout=(5, 15))
	response.raise_for_status()
	stream, reason = td.youtube_stream(response.json())
	if not stream:
		raise RuntimeError(reason)
	return {"url": stream, "user_agent": ""}


def run_yt_dlp(url):
	"""-> {"url", "user_agent"} of yt-dlp's stream. yt-dlp runs in its own process: it can
	use a lot of CPU and memory and must not block or bloat enigma2."""
	command = [python_binary(), *YT_DLP_ARGS, *js_runtime_args()]
	if shutil.which("nice"):  # below enigma2's priority
		command = ["nice", "-n", "10", *command]
	try:
		result = subprocess.run([*command, "--", url], capture_output=True, text=True, timeout=YT_DLP_TIMEOUT, check=False)
	except subprocess.TimeoutExpired:
		raise RuntimeError("yt-dlp timeout") from None
	lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
	found = td.single_stream(json.loads(lines[-1])) if result.returncode == 0 and lines else None
	if not found:
		error = (result.stderr.strip().splitlines() or ["no playable format"])[-1]
		raise RuntimeError(error.replace("ERROR: ", ""))
	return found


def stream_ok(stream):
	"""Does the server deliver the stream? googlevideo refuses some urls (403) that look valid."""
	headers = {"Range": "bytes=0-1023"}
	if stream["user_agent"]:
		headers["User-Agent"] = stream["user_agent"]
	try:
		with SESSION.get(stream["url"], headers=headers, timeout=(5, 10), stream=True) as response:
			return response.status_code in (200, 206)
	except OSError as err:  # also the requests errors
		print(f"[TMDB] stream check: {err}")
		return False


def resolve_trailer(url):
	"""Stream url of a YouTube video, each stream checked before the player gets it: the player
	API as the Android app first (fast), then yt-dlp (JavaScript challenge, slow on receivers)."""
	attempts = [("android app", youtube_android)]
	if TRAILER_SUPPORT:
		attempts.append(("yt-dlp", run_yt_dlp))
	error = "no playable stream"
	for name, attempt in attempts:
		try:
			stream = attempt(url)
		except (RuntimeError, ValueError, OSError) as err:  # try the next way
			error = str(err)
			print(f"[TMDB] trailer {name}: {error}")
			continue
		if stream_ok(stream):
			print(f"[TMDB] trailer {name}: ok")
			return player_url(stream)
		error = _("YouTube refused the stream.")
		print(f"[TMDB] trailer {name}: stream refused")
	raise RuntimeError(error)


def imdb_stream(url):
	"""IMDb video url to play: the best variant of an HLS master playlist, else the url itself."""
	if ".m3u8" not in url:
		return url
	try:
		response = SESSION.get(url, timeout=(4, 10))
		response.raise_for_status()
		return td.best_hls_variant(response.text, url) or url
	except (ValueError, OSError) as err:  # play the master playlist
		print(f"[TMDB] IMDb playlist failed: {err}")
		return url


IMDB_HEADERS = {
	"content-type": "application/json",
	"referer": "https://www.imdb.com/",
	"x-imdb-client-name": "imdb-web-next",
	"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
}


def imdb_videos(imdb_id):
	"""Trailers hosted by IMDb: direct HLS/MP4 urls that servicemp3 plays without yt-dlp."""
	if not imdb_id or not str(imdb_id).startswith("tt"):
		return []
	for query in td.imdb_video_queries(imdb_id):
		try:
			response = SESSION.post(td.IMDB_GRAPHQL, data=json.dumps({"query": query}), headers=IMDB_HEADERS, timeout=(4, 10))
			answer = response.json()
		except (ValueError, OSError) as err:  # network / json error: the other queries would fail the same way
			print(f"[TMDB] IMDb videos query failed: {err}")
			return []
		videos = td.parse_imdb_videos(answer.get("data") or {})
		if videos or not answer.get("errors"):  # the next query only when IMDb rejected this one
			return videos
		print(f"[TMDB] IMDb rejected the videos query: {str(answer['errors'])[:200]}")
	return []


def all_videos(media, item_id, imdb_id, language):
	"""IMDb videos first (they play directly), then TMDB's YouTube videos."""
	api = media_api(media, item_id)
	data = api.videos(language=language, include_video_language=video_languages())
	if not imdb_id:
		imdb_id = api.external_ids().get("imdb_id")
	return imdb_videos(imdb_id) + td.parse_videos(data.get(td.K_RESULTS, []))


def video_thumbs(video):
	return [video["thumb"]] if video.get("thumb") else td.youtube_thumbs(video["key"])


def video_thumb_file(video):
	return f"{TEMP_DIR}video-{video.get('source', 'yt')}-{basename(str(video['key'])) or 'x'}.jpg"


def running_player(session):
	"""An open MoviePlayer (OpenPLi keeps MoviePlayer.movie_instance after it is closed)."""
	dialogs = [getattr(session, "current_dialog", None)]
	dialogs += [entry[0] if isinstance(entry, tuple) else entry for entry in getattr(session, "dialog_stack", [])]
	return next((dialog for dialog in dialogs if isinstance(dialog, MoviePlayer)), None)


class TmdbPlayer(MoviePlayer):
	"""MoviePlayer that returns to the plugin at the end of the video, without questions."""

	def __init__(self, session, service):
		if "fromMovieSelection" in signature(MoviePlayer.__init__).parameters:
			# not from the movie list: keep its playlist and "last movie played"
			MoviePlayer.__init__(self, session, service, fromMovieSelection=False)
		else:
			MoviePlayer.__init__(self, session, service)
		self.skinName = ["MoviePlayer"]  # noqa: N815 - enigma2 attribute
		# the trailer is not the "last movie played" of the movie list
		self.last_movie = config.usage.last_movie_played.value
		self.onClose.append(self.restore_last_movie)

	def restore_last_movie(self):
		config.usage.last_movie_played.value = self.last_movie
		config.usage.last_movie_played.save()

	def close_player(self, *_args):
		self.close()

	def leave_on_exit(self):
		"""EXIT hides the infobar first, then returns to the plugin."""
		if self.shown:
			self.hide()
		else:
			self.close()

	def eof(self, playing):
		# like MoviePlayer: only when the player is the active screen (no dialog on top)
		if self.execing and playing:
			self.close()

	def ignore(self):
		"""No movie list from inside the plugin."""

	leavePlayer = close_player  # noqa: N815 - enigma2 hook names
	leavePlayerOnExit = leave_on_exit  # noqa: N815
	doEofInternal = eof  # noqa: N815
	showMovies = ignore  # noqa: N815


def player_url(stream):
	"""servicemp3 reads extra http headers after '#': the stream is signed for the
	yt-dlp player client and is refused (403) with the default HbbTV User-Agent."""
	agent = (stream.get("user_agent") or "").replace("&", " ").replace("#", " ")
	return f"{stream['url']}#User-Agent={agent}" if agent else stream["url"]


class TmdbList(MenuList):
	"""One or two line list: entry = (text, key[, right_text[, second_line]])."""

	def __init__(self, two_lines=False):
		MenuList.__init__(self, [], content=eListboxPythonMultiContent)
		self.item_height = item_height(two_lines)
		font, font_small = list_fonts()
		self.l.setFont(0, gFont("Regular", font))
		self.l.setFont(1, gFont("Regular", font_small))
		self.l.setItemHeight(self.item_height)
		self.l.setBuildFunc(self.build_entry)

	def applySkin(self, desktop, parent):  # noqa: N802 - enigma2 GUIComponent API
		ret = MenuList.applySkin(self, desktop, parent)
		# show whole rows only: cut the list height down to a multiple of the item height
		size = self.instance.size()
		rows = max(1, size.height() // self.item_height)
		if rows * self.item_height != size.height():
			self.instance.resize(eSize(size.width(), rows * self.item_height))
		return ret

	def build_entry(self, *entry):
		entry = entry[0] if len(entry) == 1 and isinstance(entry[0], tuple) else entry
		width = self.instance.size().width() if self.instance else 1920
		right = entry[2] if len(entry) > 2 else ""
		second = entry[3] if len(entry) > 3 else ""
		# the scrollbar takes its width from the item area: keep the right column clear of it
		width -= px(30)
		right_w = px(120) if right else 0
		text_w = width - px(20) - right_w
		height = self.item_height
		flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
		res = [None]
		if second:
			half = height // 2
			res.append((eListboxPythonMultiContent.TYPE_TEXT, px(10), px(4), text_w, half - px(2), 0, flags, entry[0]))
			res.append((eListboxPythonMultiContent.TYPE_TEXT, px(10), half, text_w, half - px(4), 1, flags, second, COLOR_DIM, COLOR_DIM_SELECTED))
		else:
			res.append((eListboxPythonMultiContent.TYPE_TEXT, px(10), 0, text_w, height, 0, flags, entry[0]))
		if right:
			res.append((eListboxPythonMultiContent.TYPE_TEXT, width - right_w - px(10), 0, right_w, height, 1, RT_HALIGN_RIGHT | RT_VALIGN_CENTER, right))
		return res

	def get_entry(self):
		cur = self.l.getCurrentSelection()
		return cur and cur[0]

	def set_entries(self, entries, index=0):
		self.setList([(entry,) for entry in entries])
		if entries:
			self.moveToIndex(max(0, min(index, len(entries) - 1)))


class TmdbBase(Screen, HelpableScreen):
	"""Common widgets, keys, thread-safe callbacks and picture loading."""
	media = MOVIE
	item_id = "0"
	scroll_widget = None

	def __init__(self, session, pics=()):
		self.skin = get_skin(self.layout)  # per instance: the OSD size can change while enigma2 runs
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.alive = True
		self.picloads = {}
		for name in ("cover", "backdrop") + tuple(pics):
			self[name] = Pixmap()
		for name in ("searchinfo", "hint", "key_red", "key_green", "key_yellow", "key_blue"):
			self[name] = Label("")
		self["key_red"].setText(T_EXIT)
		self["key_menu"] = StaticText(_("MENU"))
		self.delay_timer = eTimer()
		self.delay_timer.callback.append(self.run_delayed)
		self.delayed = None
		# decoded pictures are put on the screen together: one redraw instead of one per picture
		self.pic_queue = {}
		self.pic_timer = eTimer()
		self.pic_timer.callback.append(self.flush_pics)
		self.resolving = False
		self.onClose.append(self.mark_closed)
		if not isdir(TEMP_DIR):
			makedirs(TEMP_DIR, exist_ok=True)
		apply_settings()

	# ---------------------------------------------------------------- keys
	def set_actions(self, extra):
		actions = {
			"cancel": (self.exit, T_EXIT),
			"red": (self.exit, T_EXIT),
			"up": (self.key_up, T_UP),
			"down": (self.key_down, T_DOWN),
			"left": (self.key_left, T_PAGE_UP),
			"right": (self.key_right, T_PAGE_DOWN),
			"nextBouquet": (self.scroll_up, T_PAGE_UP),
			"prevBouquet": (self.scroll_down, T_PAGE_DOWN),
			"menu": (self.open_setup, T_SETUP),
		}
		actions.update(extra)
		self["actions"] = HelpableActionMap(self, "TMBDActions", actions, -1)

	def has_list(self):
		return "list" in self

	def move(self, how):
		if self.has_list():
			getattr(self["list"], how)()
			self.selection_changed()
		elif how in ("up", "pageUp"):
			self.scroll_up()
		else:
			self.scroll_down()

	def key_up(self):
		self.move("up")

	def key_down(self):
		self.move("down")

	def key_left(self):
		self.move("pageUp")

	def key_right(self):
		self.move("pageDown")

	def scroll_up(self):
		if self.scroll_widget:
			self[self.scroll_widget].pageUp()

	def scroll_down(self):
		if self.scroll_widget:
			self[self.scroll_widget].pageDown()

	def selection_changed(self):
		"""Called after the list selection moved."""

	def open_setup(self):
		self.session.openWithCallback(apply_settings, TmdbConfigScreen)

	def exit(self):
		self.close()

	def mark_closed(self):
		self.alive = False
		self.delay_timer.stop()
		self.pic_timer.stop()
		self.pic_queue = {}
		self.picloads = {}

	# ---------------------------------------------------------------- async
	def run_bg(self, func, callback, *args, **kwargs):
		def guarded(result, error):
			if getattr(self, "alive", False):
				callback(result, error)
		run_async(func, guarded, *args, **kwargs)

	def later(self, func, delay=300):
		self.delayed = func
		self.delay_timer.start(delay, True)

	def run_delayed(self):
		func, self.delayed = self.delayed, None
		if func and getattr(self, "alive", False):
			func()

	def set_status(self, text):
		self["searchinfo"].setText(text)

	def fail(self, error=None):
		print(f"[TMDB] request failed: {error}")
		self.set_status(T_FAIL)

	# ---------------------------------------------------------------- pictures
	def image_url(self, path, size=None):
		return td.image_url(path, size or config.plugins.tmbd.themoviedb_coversize.value)

	def has_widget(self, widget):
		return widget in self and self[widget].instance is not None

	def show_pic(self, widget, path, fallback=None):
		if not self.has_widget(widget):
			return
		if not path or not exists(path):
			path = fallback
		if not path or not exists(path):
			self.queue_pic(widget, None)
			return
		loader = self.picloads.get(widget)
		if loader is None:
			loader = ePicLoad()
			loader.PictureData.get().append(lambda _info=None, name=widget: self.pic_ready(name))
			self.picloads[widget] = loader
		size = self[widget].instance.size()
		loader.setPara((size.width(), size.height(), 1, 1, False, 1, "#FF000000"))
		loader.startDecode(path)

	def pic_ready(self, widget):
		loader = self.picloads.get(widget)
		if not loader or not getattr(self, "alive", False) or not self.has_widget(widget):
			return
		ptr = loader.getData()
		if ptr is not None:
			self.queue_pic(widget, ptr)

	def queue_pic(self, widget, ptr):
		"""Collect the decoded pictures (None: hide the widget) for PIC_BATCH_MS and show them
		in one go: every single change of a picture is a redraw of the screen, and with large
		transparent layers several redraws per key look like a shutter."""
		self.pic_queue[widget] = ptr
		if not self.pic_timer.isActive():
			self.pic_timer.start(PIC_BATCH_MS, True)

	def flush_pics(self):
		queue, self.pic_queue = self.pic_queue, {}
		if not getattr(self, "alive", False):
			return
		for widget, ptr in queue.items():
			if not self.has_widget(widget):
				continue
			if ptr is None:
				self[widget].hide()
				continue
			try:
				self[widget].instance.setPixmap(ptr.__deref__())
			except AttributeError:
				self[widget].instance.setPixmap(ptr)
			self[widget].show()

	def fetch_pic(self, widget, urls, file_name, fallback=None, check=None):
		"""Show a cached file or download it; check() -> False drops stale results."""
		if not urls:
			self.show_pic(widget, None, fallback)
			return
		if exists(file_name):
			self.show_pic(widget, file_name, fallback)
			return

		def done(result, error):
			if check is None or check():
				self.show_pic(widget, None if error else result, fallback)
		self.run_bg(download_file, done, urls, file_name)

	def backdrop_name(self):
		return f"{TEMP_DIR}{self.media}-{self.item_id}-backdrop.jpg"

	def show_backdrop(self, path=None):
		if not config.plugins.tmbd.backdrop.value:
			return
		name = self.backdrop_name()
		if exists(name) or not path:
			self.show_pic("backdrop", name)
		else:
			self.fetch_pic("backdrop", td.image_url(path, "w1280"), name)

	# ---------------------------------------------------------------- video
	def open_player(self, url, title):
		# a second MoviePlayer is not allowed (singleton), and a screen on top of this one
		# (other screen, message) means the user went on: then the video is not started
		if running_player(self.session) or not self.execing:
			return
		ref = eServiceReference(4097, 0, url)
		ref.setName(title)
		self.session.open(TmdbPlayer, ref)

	def play_video(self, video, title):
		if self.resolving:
			return
		if running_player(self.session):  # TMDB opened from a running movie
			self.session.open(MessageBox, _("Stop the running movie first."), MessageBox.TYPE_INFO, timeout=5)
			return
		if video.get("source") == "imdb":
			self.resolving = True
			self.run_bg(imdb_stream, lambda url, error: self.imdb_ready(url or video["url"], title), video["url"])
			return
		self.resolving = True
		self.set_status(_("Loading trailer..."))

		def start(stream, error):
			self.resolving = False
			self.set_status(title)
			if error or not stream:
				detail = f"\n\n{str(error)[:200]}" if error else ""
				self.session.open(MessageBox, _("Trailer could not be played.") + detail, MessageBox.TYPE_ERROR, timeout=8)
				return
			self.open_player(stream, title)
		self.run_bg(resolve_trailer, start, video["url"])

	def imdb_ready(self, url, title):
		self.resolving = False
		self.open_player(url, title)


def TmdbConfigScreen(session, *args):  # noqa: N802 - kept as a screen name
	"""The settings of TMBD (they include the TMDB options)."""
	from ..plugin import TMBDSettings
	return TMBDSettings(session, *args)


# ============================================================================
# Search / list screen
# ============================================================================
class TmdbScreen(TmdbBase):
	layout = "TmdbScreen"  # built-in skin, see skins.py
	scroll_widget = "overview"

	LISTS = (
		(TRENDING, _("Trending today")),
		(CURRENT_MOVIES, _("Current movies in cinemas")),
		(UPCOMING_MOVIES, _("Upcoming movies")),
		(POPULAR_MOVIES, _("Popular movies")),
		(BEST_RATED_MOVIES, _("Best rated movies")),
		(TV_POPULAR, _("Popular series")),
		(TV_TOP_RATED, _("Best rated series")),
		(TV_ON_THE_AIR, _("Series on the air")),
		(TV_AIRING_TODAY, _("Series airing today")),
		(SIMILAR_MOVIES, _("Similar movies")),
		(RECOMENDED_MOVIES, _("Recommendations")),
	)

	def __init__(self, session, text="", path="", results=None, keep_temp=False, browse=False, media=MOVIE, keepTemp=False, title="", related=None):  # noqa: N803 - keepTemp: old keyword
		TmdbBase.__init__(self, session)
		keep_temp = keep_temp or keepTemp
		self.fixed_title = title  # header for a handed-over list (recommendations, collection, ...)
		self.raw_text = str(text or "")
		self.text = clean_text(self.raw_text)
		self.year = extract_year(self.raw_text)
		self.save_filename = str(path or "")
		self.results = results
		self.default_media = media
		self.keep_temp = keep_temp
		self.mode = TRENDING if (browse and not self.text) else DEFAULT
		self.list_title = _("Trending today")
		self.page = 1
		self.total_pages = 1
		self.rows = []
		self.request = 0
		self.ref = {"id": None, "media": MOVIE, "title": ""}
		if related:  # (mode, list title, ref): recommendations or similar titles of one movie / series, with paging
			self.mode, self.list_title, self.ref = related
		self.auto_opened = False
		self.auto_timer = eTimer()
		self.auto_timer.callback.append(self.ok)
		self.set_actions({
			"ok": (self.ok, T_DETAILS),
			"green": (self.ok, T_DETAILS),
			"yellow": (self.search_string, T_EDIT),
			"blue": (self.menu, _("Choose a movie list")),
			"eventview": (self.search_string, T_EDIT),
			"nextMarker": (self.next_page, _("Next result page")),
			"prevMarker": (self.prev_page, _("Previous result page")),
			"nextBouquet": (self.ch_up, _("Previous list page / overview up")),
			"prevBouquet": (self.ch_down, _("Next list page / overview down")),
		})
		self["key_green"].setText(_("Details"))
		self["key_yellow"].setText(T_EDIT)
		self["key_blue"].setText(_("Lists"))
		self["list"] = TmdbList()
		self["overview"] = ScrollLabel("")
		for name, caption in (("title", _("Original title:")), ("lang", _("Language:")), ("rating", T_RATING), ("date", _("Release:"))):
			self[name] = Label("-")
			self[f"{name}_txt"] = Label(caption)
		self.onLayoutFinish.append(self.start)
		self.onClose.append(self.auto_timer.stop)

	def start(self):
		self["hint"].setText(_("End of the list: next page   FF/REW: page"))
		if self.text or self.results or self.mode != DEFAULT:
			self.search()
		else:
			# no title (e.g. a channel without EPG event): the keyboard opens once this screen
			# is shown; opening it from here, while the screen is created, is not allowed
			self.later(self.search_string, 50)

	# ---------------------------------------------------------------- data
	def menu(self):
		options = [(title, mode) for mode, title in self.LISTS]
		self.session.openWithCallback(self.menu_callback, ChoiceBox, title=_("Choose a movie list"), list=options)

	def menu_callback(self, choice):
		if choice is None:
			return
		if choice[1] in RELATED_LISTS:
			row = self.current()
			if not row or row["media"] == PERSON:
				self.set_status(_("Select a movie or series first"))
				return
			self.ref = {"id": row["id"], "media": row["media"], "title": row["title"]}
		self.results = None
		self.list_title = choice[0]
		self.mode = choice[1]
		self.page = 1
		self.search()

	def search(self):
		self.set_status(_("Search for %s ...") % self.text if self.mode == DEFAULT else T_LOADING)
		self.request += 1
		request = self.request

		def got_current(data, error):  # FF pressed twice, other list or new search: drop the older answer
			if request == self.request:
				self.got_results(data, error)
		self.run_bg(self.fetch, got_current, self.mode, self.page, lang())

	def fetch(self, mode, page, language):
		if self.results:
			return self.results
		if mode == DEFAULT:
			return self.fetch_search(page, language)
		if mode in RELATED_LISTS:
			return self.fetch_related(mode, page, language)
		return self.fetch_list(mode, page, language)

	def fetch_search(self, page, language):
		adult = config.plugins.tmbd.adult.value

		def search(query, query_lang):
			return tmdb.Search().multi(query=query, language=query_lang, page=page, include_adult=adult)
		data = search(self.text, language)
		if not data.get(td.K_RESULTS) and language != "en":
			data = search(self.text, "en")
		if not data.get(td.K_RESULTS):
			# EPG titles like "Title - Subtitle" / "Title: Episode" -> retry with the main title
			for sep in (" - ", ": "):
				short = clean_text(self.raw_text.split(sep)[0]) if sep in self.raw_text else ""
				if short and short != self.text:
					return search(short, language)
		return data

	def fetch_related(self, mode, page, language):
		api = media_api(self.ref["media"], self.ref["id"])
		if mode == RECOMENDED_MOVIES:
			return api.recommendations(page=page, language=language)
		similar = api.similar if self.ref["media"] == TV else api.similar_movies
		return similar(page=page, language=language)

	@staticmethod
	def fetch_list(mode, page, language):
		lists = {
			TRENDING: (lambda: tmdb.Trending("all", "day").info, False),
			CURRENT_MOVIES: (lambda: tmdb.Movies().now_playing, True),
			UPCOMING_MOVIES: (lambda: tmdb.Movies().upcoming, True),
			POPULAR_MOVIES: (lambda: tmdb.Movies().popular, True),
			BEST_RATED_MOVIES: (lambda: tmdb.Movies().top_rated, False),
			TV_POPULAR: (lambda: tmdb.TV().popular, False),
			TV_TOP_RATED: (lambda: tmdb.TV().top_rated, False),
			TV_ON_THE_AIR: (lambda: tmdb.TV().on_the_air, False),
			TV_AIRING_TODAY: (lambda: tmdb.TV().airing_today, False),
		}
		if mode not in lists:
			return {}
		method, regional = lists[mode]
		params = {"page": page, "language": language}
		if regional:
			params["region"] = region()
		return method()(**params)

	def list_media(self):
		if self.mode in TV_LISTS:
			return TV
		return self.ref["media"] if self.mode in RELATED_LISTS else self.default_media

	def got_results(self, data, error):
		self.paging = False
		if error is not None:
			self.fail(error)
			return
		data = data or {}
		results = data.get(td.K_RESULTS) or []
		self.total_pages = max(1, data.get("total_pages") or 1)
		if self.mode == DEFAULT and not self.results:
			results = td.sort_results(results, self.text, self.year)
		media = self.list_media()
		names = media_labels()
		self.rows = [td.parse_search_result(r, media) for r in results if r.get("id")]
		index = len(self.rows) - 1 if getattr(self, "select_last", False) else 0
		self.select_last = False
		self["list"].set_entries([(td.result_label(r, names), i, r["vote"]) for i, r in enumerate(self.rows)], index)
		if not self.rows:
			self["overview"].setText("")
			self.show_pic("cover", NO_COVER)
			self.set_status(_("No results for %s") % self.text)
			return
		self.set_status(self.list_header())
		self.selection_changed()
		self.maybe_auto_open()

	def list_header(self):
		page = f" ({_('page ')}{self.page}/{self.total_pages})" if self.total_pages > 1 else ""
		if self.mode == DEFAULT:
			return f"{self.fixed_title or _('Results for %s') % self.text}{page}"
		related = f" - {self.ref['title']}" if self.mode in RELATED_LISTS else ""
		return f"{self.list_title}{related}{page}"

	def maybe_auto_open(self):
		real = [r for r in self.rows if r["media"] != PERSON]
		if (config.plugins.tmbd.firsthit.value and self.mode == DEFAULT and not self.results
				and not self.auto_opened and len(self.rows) == 1 and real):
			self.auto_opened = True
			self.auto_timer.start(200, True)

	def current(self):
		cur = self["list"].get_entry()
		return self.rows[cur[1]] if cur and 0 <= cur[1] < len(self.rows) else None

	def selection_changed(self):
		row = self.current()
		if not row:
			return
		self["title"].setText(row["otitle"] or "-")
		self["lang"].setText(row["lang"] or "-")
		self["rating"].setText(row["rating"])
		self["date"].setText(td.format_date(row["date"]) or "-")
		self["title_txt"].setText(_("Known for:") if row["media"] == PERSON else _("Original title:"))
		waiting = not row["overview"] and lang() != "en" and row["media"] != PERSON
		self["overview"].setText(row["overview"] or (T_LOADING if waiting else T_NO_DESCRIPTION))
		self.later(lambda: self.load_selection(row))

	def load_selection(self, row):
		if self.current() is not row:
			return

		def still_selected():
			return self.current() is row
		fallback = NO_COVER_P if row["media"] == PERSON else NO_COVER
		self.fetch_pic("cover", self.image_url(row["cover"]), f"{TEMP_DIR}{row['media']}-{row['id']}.jpg", fallback, still_selected)
		if config.plugins.tmbd.backdrop.value and row["backdrop"]:
			self.fetch_pic("backdrop", td.image_url(row["backdrop"], "w780"), f"{TEMP_DIR}{row['media']}-{row['id']}-backdrop780.jpg", check=still_selected)
		if not row["overview"] and row["media"] != PERSON and lang() != "en":
			self.run_bg(english_info, lambda data, err: self.got_english(row, data), row["media"], row["id"])

	def got_english(self, row, data):
		row["overview"] = ((data or {}).get(td.K_OVERVIEW) or "").strip() or T_NO_DESCRIPTION
		if self.current() is row:
			self["overview"].setText(row["overview"])

	def ok(self):
		row = self.current()
		if not row:
			return
		cover = f"{TEMP_DIR}{row['media']}-{row['id']}.jpg"
		if row["media"] == PERSON:
			self.session.open(TmdbScreenPerson, cover, row["id"], "0", PERSON)
		else:
			self.session.open(TmdbScreenMovie, row["title"], row["media"], cover, row["id"], self.save_filename, row["backdrop"])

	# the list shows one TMDB page (20 results): at its end UP / DOWN / LEFT / RIGHT
	# load the previous / next page, so all pages can be reached with the arrow keys
	def can_page(self, delta):
		target = self.page + delta
		return self.total_pages > 1 and not self.results and 1 <= target <= self.total_pages

	def at_end(self, last):
		if not self.rows:
			return False
		index = self["list"].getSelectionIndex()
		return index >= len(self.rows) - 1 if last else index <= 0

	def page_at_end(self, delta):
		"""Load the next / previous TMDB page when the selection is at the end of the list."""
		if getattr(self, "paging", False):  # the page is still loading: no second request
			return True
		if self.at_end(delta > 0) and self.can_page(delta):
			self.paging = True
			self.page += delta
			self.select_last = delta < 0
			self.search()
			return True
		return False

	def key_down(self):
		if not self.page_at_end(1):
			TmdbBase.key_down(self)

	def key_up(self):
		if not self.page_at_end(-1):
			TmdbBase.key_up(self)

	def key_right(self):
		if not self.page_at_end(1):
			TmdbBase.key_right(self)

	def key_left(self):
		if not self.page_at_end(-1):
			TmdbBase.key_left(self)

	def next_page(self):
		if self.total_pages > 1 and not self.results:
			self.page = self.page + 1 if self.page < self.total_pages else 1
			self.search()

	def prev_page(self):
		if self.total_pages > 1 and not self.results:
			self.page = self.page - 1 if self.page > 1 else self.total_pages
			self.search()

	def ch_down(self):
		if self.mode != DEFAULT and self.total_pages > 1:
			self.next_page()
		else:
			self.scroll_down()

	def ch_up(self):
		if self.mode != DEFAULT and self.total_pages > 1:
			self.prev_page()
		else:
			self.scroll_up()

	def search_string(self):
		self.session.openWithCallback(self.go_search, VirtualKeyBoard, title=_("Search for Movie:"), text=self.text)

	def go_search(self, new_title):
		if new_title:
			self.raw_text = new_title
			self.text = clean_text(new_title) or new_title
			self.year = extract_year(new_title)
			self.mode = DEFAULT
			self.results = None
			self.fixed_title = ""
			self.page = 1
			self.auto_opened = True  # no auto-open after a manual search
			self.search()
		elif not self.rows:
			self.exit()

	def exit(self):
		if not self.keep_temp and isdir(TEMP_DIR):
			shutil.rmtree(TEMP_DIR, ignore_errors=True)
		self.close()


# ============================================================================
# Movie / series details
# ============================================================================
class TmdbScreenMovie(TmdbBase):
	layout = "TmdbScreenMovie"  # built-in skin, see skins.py
	scroll_widget = "fulldescription"
	ROWS = ("year", "runtime", "country", "genre", "director", "author", "studio", "extra", "providers")

	def __init__(self, session, mname, media, cover_name, fid, save_filename, backdrop=None):
		TmdbBase.__init__(self, session, ["fsklogo", "trailerpic", "trailerplay"] + [f"castpic{i}" for i in range(CAST_SLOTS)])
		self.mname = mname
		self.media = media
		self.movie = media == MOVIE
		self.cover_name = cover_name
		self.backdrop = backdrop if backdrop and not str(backdrop).startswith("http") else None
		self.item_id = str(fid)
		self.details = {}
		self.save_filename = save_filename
		self.text = ""
		self.videos = []
		self.set_actions({
			"ok": (self.open_cast, T_CAST),
			"green": (self.open_cast, T_CAST),
			"yellow": (self.open_trailers, T_TRAILERS),
			"blue": (self.menu, _("More")),
			"eventview": (self.open_reviews, T_REVIEWS),
			"showMovies": (self.open_trailers, T_TRAILERS),
			"play": (self.play_first, T_PLAY),
			"1": (self.open_cast, T_CAST),
			"2": (self.open_trailers, T_TRAILERS),
			"3": (self.open_gallery, T_IMAGES),
			"4": (self.open_reviews, T_REVIEWS),
			"5": (self.key_five, f"{T_SEASONS} / {T_RECOMMENDATIONS}"),
		})
		captions = {"year": _("Release:"), "runtime": _("Runtime:"), "country": _("Countries:"), "genre": _("Genre:"),
			"director": _("Director:"), "author": _("Author:"), "studio": _("Studio:"), "extra": _("Info:"), "providers": _("Streaming:")}
		if not self.movie:
			captions.update({"director": _("Created by:"), "studio": _("Network:"), "runtime": _("Seasons:")})
		for name in self.ROWS:
			self[name] = Label("-")
			self[f"{name}_txt"] = Label(captions[name])
		for name in ("rating", "votes_brackets", "fsk", "trailer"):
			self[name] = Label("")
		for i in range(CAST_SLOTS):
			self[f"castname{i}"] = Label("")
		self["fulldescription"] = ScrollLabel("")
		self["key_green"].setText(T_CAST)
		self["key_yellow"].setText(T_TRAILERS)
		self["key_blue"].setText(_("More"))
		self.onLayoutFinish.append(self.start)

	def start(self):
		self["hint"].setText(_("INFO: reviews   3: images   5: more"))
		self.set_status(T_LOADING)
		self.show_pic("cover", self.cover_name)
		self.show_backdrop(self.backdrop)
		self.run_bg(self.fetch, self.got_details, lang())

	def fetch(self, language):
		append = ["credits", "videos", "external_ids", "keywords", "watch/providers"]
		append.append("release_dates" if self.movie else "content_ratings")
		if not self.movie:
			append.append("aggregate_credits")
		api = media_api(self.media, self.item_id)
		data = api.info(language=language, append_to_response=",".join(append), include_video_language=video_languages())
		if language != "en" and not data.get(td.K_OVERVIEW):
			data[td.K_OVERVIEW] = english_info(self.media, self.item_id).get(td.K_OVERVIEW, "")
		return data

	def imdb_id(self):
		return (self.details.get("external_ids") or {}).get("imdb_id") or self.details.get("imdb_id") if self.details else None

	def got_imdb(self, videos, error):
		"""IMDb trailers come after the details (IMDb can be slow): they play directly, so they go first."""
		if videos:
			self.videos = videos + [v for v in self.videos if v.get("source") != "imdb"]
			self.show_trailer_zone()

	def got_details(self, data, error):
		if error is not None or not data:
			self.fail(error)
			return
		self.details = data
		self.set_status(self.mname)
		info = td.parse_details(data, self.movie, region(), labels())
		self.videos = info["trailers"]
		self.show_rows(info)
		self.show_text(info)
		self.show_certification(info)
		self.show_images(data)
		self.show_cast(info["cast"])
		self.show_trailer_zone()
		if self.imdb_id():
			self.run_bg(imdb_videos, self.got_imdb, self.imdb_id())

	def show_rows(self, info):
		for name in self.ROWS:
			self[name].setText(info.get(name) or "-")
		first = info["date"] if self.movie else info["year"]
		state = STATUS_TEXT.get(info["status"], info["status"]) if info["status"] != "Released" else ""
		self["year"].setText(" | ".join(x for x in (first, state) if x) or "-")
		self["rating"].setText(info["rating"])
		self["votes_brackets"].setText(f"({info['votes']})")

	def show_text(self, info):
		head = ", ".join(x for x in (info["genre"], info["country"], info["year"], info["runtime"]) if x)
		ids = " | ".join(x for x in (info["original_title"] if info["original_title"] not in self.mname else "", f"IMDb {info['imdb']}" if info["imdb"] else "") if x)
		parts = [
			highlight(info["tagline"]) if info["tagline"] else "",
			head, ids,
			info["overview"] or T_NO_DESCRIPTION,
			section(T_COLLECTION, info["collection"]),
			section(_("Keywords"), info["keywords"]),
			section(_("Spoken languages"), info["languages"]),
			section(T_SEASONS, info["seasons_text"]),
			section(T_CAST, info["cast_text"]),
			section(T_CREW, info["crew_text"]),
		]
		text = "\n\n".join(p for p in parts if p)
		self.text = sub(r'\\c[0-9a-fA-F]{8}', '', text)
		self["fulldescription"].setText(text)

	def show_certification(self, info):
		logo, text = td.certification_logo(info["certs"], region(), lambda name: exists(f"{PIC_DIR}{name}.png"), info.get("origin"))
		if logo:
			self.show_pic("fsklogo", f"{PIC_DIR}{logo}.png")
		elif text:
			self["fsk"].setText(text)

	def show_images(self, data):
		if not exists(self.cover_name) and data.get(td.K_POSTER):
			self.cover_name = f"{TEMP_DIR}{self.media}-{self.item_id}.jpg"
			self.fetch_pic("cover", self.image_url(data[td.K_POSTER]), self.cover_name, NO_COVER)
		elif not exists(self.cover_name):
			self.show_pic("cover", NO_COVER)
		if data.get(td.K_BACKDROP) and not exists(self.backdrop_name()):
			self.show_backdrop(data[td.K_BACKDROP])

	def show_cast(self, cast):
		enabled = config.plugins.tmbd.castpics.value
		for i in range(CAST_SLOTS):
			person = cast[i] if enabled and i < len(cast) else None
			if person:
				self[f"castname{i}"].setText(f"{person['name']}\n{person['role']}".strip())
				self.fetch_pic(f"castpic{i}", td.image_url(person["profile"], "w185"), f"{TEMP_DIR}person-{person['id']}-w185.jpg", NO_COVER_P)
			else:
				self[f"castname{i}"].setText("")
				self.show_pic(f"castpic{i}", None)

	def show_trailer_zone(self):
		if not self.videos:
			self["trailer"].setText(_("No trailer available."))
			self.show_pic("trailerplay", None)
			self.show_pic("trailerpic", None)
			return
		count = len(self.videos)
		self["trailer"].setText(f"{T_TRAILERS} ({count})\nPLAY  /  2")
		first = self.videos[0]
		self.fetch_pic("trailerpic", video_thumbs(first), video_thumb_file(first))

	# ---------------------------------------------------------------- sub screens
	def play_first(self):
		if self.videos:
			self.play_video(self.videos[0], self.mname)
		else:
			self.open_trailers()

	def open_trailers(self):
		self.session.open(TmdbScreenTrailers, self.mname, self.item_id, self.media, self.videos or None, self.imdb_id())

	def open_cast(self):
		self.session.open(TmdbScreenCast, self.mname, self.item_id, self.media)

	def open_gallery(self):
		self.session.open(TmdbScreenGallery, self.mname, self.item_id, self.media)

	def open_reviews(self):
		self.session.open(TmdbScreenReviews, self.mname, self.item_id, self.media)

	def open_seasons(self):
		self.session.open(TmdbScreenSeason, self.mname, self.item_id, self.media, self.details)

	def key_five(self):
		if self.movie:
			self.open_related("recommendations", T_RECOMMENDATIONS)
		else:
			self.open_seasons()

	def menu(self):
		options = [(T_TRAILERS, "trailers"), (T_IMAGES, "gallery"), (T_REVIEWS, "reviews"), (T_CAST, "cast")]
		if not self.movie:
			options.append((T_SEASONS, "seasons"))
		options += [(T_RECOMMENDATIONS, "recommendations"), (_("Similar"), "similar")]
		collection = (self.details or {}).get("belongs_to_collection")
		if collection:
			options.append((f"{T_COLLECTION}: {collection.get('name', '')}", "collection"))
		if self.save_filename:
			options += [(_("Save movie description"), "txt"), (_("Delete movie EIT file"), "eit"), (_("Save movie cover"), "cover"),
				(_("Save movie backdrop"), "backdrop"), (_("Save description + cover + backdrop"), "all")]
		self.session.openWithCallback(self.menu_callback, ChoiceBox, title=self.mname, list=options)

	def menu_callback(self, choice):
		if choice is None:
			return
		actions = {
			"trailers": self.open_trailers, "gallery": self.open_gallery, "reviews": self.open_reviews,
			"cast": self.open_cast, "seasons": self.open_seasons, "txt": self.create_txt, "eit": self.delete_eit,
			"cover": self.save_cover, "backdrop": self.save_backdrop, "all": self.save_all,
		}
		if choice[1] in actions:
			actions[choice[1]]()
		else:
			self.open_related(choice[1], choice[0])

	def open_related(self, kind, label):
		if kind != "collection":  # recommendations / similar: the list screen pages through them itself
			mode = RECOMENDED_MOVIES if kind == "recommendations" else SIMILAR_MOVIES
			ref = {"id": self.item_id, "media": self.media, "title": self.mname}
			self.session.open(TmdbScreen, self.mname, keep_temp=True, media=self.media, related=(mode, label, ref))
			return
		self.related_title = label
		self.run_bg(self.fetch_collection, self.got_collection, lang())

	def fetch_collection(self, language):
		collection = self.details.get("belongs_to_collection") or {}
		parts = tmdb.Collections(collection.get("id")).info(language=language).get("parts", [])
		parts.sort(key=lambda part: part.get(td.K_RELEASE) or "9999")
		return {td.K_RESULTS: parts, "total_pages": 1}

	def got_collection(self, data, error):
		if error or not data or not data.get(td.K_RESULTS):
			self.session.open(MessageBox, status(T_NO_RESULTS), MessageBox.TYPE_INFO, timeout=3)
			return
		self.session.open(TmdbScreen, self.mname, results=data, keep_temp=True, media=self.media, title=self.related_title)

	def exit(self):
		self.close(True)

	# ---------------------------------------------------------------- files
	def target(self, suffix):
		return f"{clean_end(self.save_filename)}{suffix}"

	@staticmethod
	def resize_copy(src, dst, quality):
		if Image and quality != "original":
			width, height = quality.split("x", 1)
			img = Image.open(src).convert("RGB")
			img = img.resize((int(width), int(height)), getattr(Image, "Resampling", Image).LANCZOS)
			img.save(dst, "JPEG", quality=90)
		else:
			shutil.copy(src, dst)

	def save_image(self, src, suffix, quality, message):
		if not (exists(self.save_filename) and exists(src)):
			return
		try:
			self.resize_copy(src, self.target(suffix), quality)
			self.session.open(MessageBox, message, type=MessageBox.TYPE_INFO, timeout=3)
		except (OSError, ValueError) as err:
			print(f"[TMDB] Error saving {suffix}: {err}")

	def save_cover(self):
		if self.cover_name.startswith(TEMP_DIR):
			self.save_image(self.cover_name, ".jpg", config.plugins.tmbd.coverQuality.value, _("Cover saved!"))

	def save_backdrop(self):
		self.save_image(self.backdrop_name(), ".bdp.jpg", config.plugins.tmbd.backdropQuality.value, _("Backdrop saved!"))

	def save_all(self):
		self.create_txt()
		self.save_cover()
		self.save_backdrop()

	def create_txt(self):
		if exists(self.save_filename) and self.text:
			try:
				with open(self.target(".txt"), "w") as handle:
					handle.write(self.text)
				self.session.open(MessageBox, _("Movie description saved!"), type=MessageBox.TYPE_INFO, timeout=3)
			except OSError as err:
				print(f"[TMDB] Error saving TXT file! {err}")

	def delete_eit(self):
		try:
			remove(self.target(".eit"))
			self.session.open(MessageBox, _("EIT file deleted!"), type=MessageBox.TYPE_INFO, timeout=3)
		except OSError as err:
			print(f"[TMDB] Error deleting EIT file! {err}")


# ============================================================================
# Cast & crew with a detail card
# ============================================================================
class TmdbScreenCast(TmdbBase):
	layout = "TmdbScreenCast"  # built-in skin, see skins.py
	scroll_widget = "data"

	def __init__(self, session, mname, fid, media, *_old_args):  # tmdbScreenPeople callers pass credits, info
		TmdbBase.__init__(self, session)
		self.mname = mname
		self.item_id = str(fid)
		self.media = media
		self.people = {"cast": [], "crew": []}
		self.kind = "cast"
		self.persons = {}
		self.set_actions({
			"ok": (self.ok, T_DETAILS),
			"green": (self.ok, T_DETAILS),
			"yellow": (self.toggle, f"{T_CAST} / {T_CREW}"),
		})
		self["list"] = TmdbList(two_lines=True)
		for name in ("name", "role", "facts", "data"):
			self[name] = Label("") if name != "data" else ScrollLabel("")
		self["key_green"].setText(_("Details"))
		self["key_yellow"].setText(T_CREW)
		self.onLayoutFinish.append(self.start)

	def start(self):
		self["hint"].setText(T_SCROLL)
		self.show_backdrop()
		self.run_bg(self.fetch, self.got_data, lang())

	def fetch(self, language):
		if self.media == MOVIE:
			return tmdb.Movies(self.item_id).credits(language=language)
		return tv_credits(self.item_id, language)

	def got_data(self, data, error):
		if error or not data:
			self.fail(error)
			return
		self.people["cast"] = [td.parse_cast(c) for c in data.get("cast", [])]
		crew = sorted(data.get("crew", []), key=lambda c: (c.get(td.K_DEPARTMENT) != "Directing", c.get(td.K_DEPARTMENT) != td.K_WRITING))
		self.people["crew"] = [td.parse_crew(c) for c in crew]
		self.fill()

	def fill(self):
		items = self.people[self.kind]
		entries = []
		for i, person in enumerate(items):
			role = person["role"]
			if person["episodes"]:
				role = f"{role}  ·  {episodes_text(person['episodes'])}" if role else episodes_text(person["episodes"])
			entries.append((person["name"], i, "", role or person["dept"] or " "))
		self["list"].set_entries(entries)
		title = T_CAST if self.kind == "cast" else T_CREW
		self.set_status(f"{self.mname} - {title} ({len(items)})")
		self["key_yellow"].setText(T_CREW if self.kind == "cast" else T_CAST)
		if items:
			self.selection_changed()
		else:
			self.show_person(None)

	def toggle(self):
		self.kind = "crew" if self.kind == "cast" else "cast"
		self.fill()

	def current(self):
		cur = self["list"].get_entry()
		items = self.people[self.kind]
		return items[cur[1]] if cur and 0 <= cur[1] < len(items) else None

	def selection_changed(self):
		person = self.current()
		self.show_person(person)
		if person:
			self.later(lambda: self.load_person(person))

	def show_person(self, person):
		if not person:
			for name in ("name", "role", "facts", "data"):
				self[name].setText("")
			self.show_pic("cover", NO_COVER_P)
			return
		self["name"].setText(person["name"])
		role = person["role"]
		if person["episodes"]:
			role = f"{role}\n{episodes_text(person['episodes'])}"
		self["role"].setText(role)
		cached = self.persons.get(person["id"])
		self["facts"].setText("\n".join(td.person_facts(cached, labels(), today())) if cached else T_LOADING)
		self["data"].setText((cached or {}).get("biography") or ("" if cached else T_LOADING) or T_NO_DESCRIPTION)

	def load_person(self, person):
		if self.current() is not person:
			return

		def still_selected():
			return self.current() is person
		self.fetch_pic("cover", self.image_url(person["profile"], "w342"), f"{TEMP_DIR}person-{person['id']}.jpg", NO_COVER_P, still_selected)
		if person["id"] not in self.persons:
			self.run_bg(self.fetch_person, lambda data, err: self.got_person(person, data), person["id"], lang())

	@staticmethod
	def fetch_person(pid, language):
		data = tmdb.People(pid).info(language=language, append_to_response="external_ids")
		if not data.get("biography") and language != "en":
			data["biography"] = tmdb.People(pid).info(language="en").get("biography", "")
		return data

	def got_person(self, person, data):
		self.persons[person["id"]] = data or {}
		if self.current() is person:
			self.show_person(person)

	def ok(self):
		person = self.current()
		if person:
			self.session.open(TmdbScreenPerson, f"{TEMP_DIR}person-{person['id']}.jpg", person["id"], self.item_id, self.media)


# ============================================================================
# Person
# ============================================================================
class TmdbScreenPerson(TmdbBase):
	layout = "TmdbScreenPerson"  # built-in skin, see skins.py
	scroll_widget = "fulldescription"

	def __init__(self, session, cover_name, fid, tid, media):
		TmdbBase.__init__(self, session)
		self.cover_name = cover_name
		self.pid = str(fid)
		self.item_id = str(tid)
		self.media = media
		self.mname = ""
		self.credits = None
		self.set_actions({
			"ok": (self.show_credits, T_FILMOGRAPHY),
			"yellow": (self.show_credits, T_FILMOGRAPHY),
		})
		self["fulldescription"] = ScrollLabel("")
		self["data"] = Label("")
		self["key_yellow"].setText(_("Filmography"))
		self.onLayoutFinish.append(self.start)

	def start(self):
		self["hint"].setText(T_SCROLL)
		self.show_backdrop()
		self.show_pic("cover", self.cover_name, NO_COVER_P)
		self.run_bg(self.fetch, self.got_data, lang())

	def fetch(self, language):
		data = tmdb.People(self.pid).info(language=language, append_to_response="combined_credits,external_ids")
		if not (data.get("combined_credits") or {}).get("cast") and language != "en":
			data["combined_credits"] = tmdb.People(self.pid).combined_credits(language="en")
		if not data.get("biography") and language != "en":
			data["biography"] = tmdb.People(self.pid).info(language="en").get("biography", "")
		return data

	def got_data(self, person, error):
		if error or not person:
			self.fail(error)
			self["key_yellow"].setText("")
			return
		self.mname = person.get("name", "")
		facts = td.person_facts(person, labels(), today())
		gender = person.get("gender") or 0
		if 0 < gender < 4:
			facts.insert(2, f"{_('Gender')}: {(_('Female'), _('Male'), _('Non-binary'))[gender - 1]}")
		self["data"].setText("\n".join(facts))
		aka = person.get("also_known_as") or []
		filmography = td.person_credits(person, episodes_text)
		parts = [
			f"{_('Known as: ')}{', '.join(aka[:3])}" if aka else "",
			person.get("biography") or T_NO_DESCRIPTION,
			section(_("Known acting credits"), "\n".join(c[0] for c in filmography)),
		]
		self["fulldescription"].setText("\n\n".join(p for p in parts if p))
		self.set_status(self.mname)
		if not exists(self.cover_name) and person.get(td.K_PROFILE):
			self.cover_name = f"{TEMP_DIR}person-{self.pid}.jpg"
			self.fetch_pic("cover", self.image_url(person[td.K_PROFILE]), self.cover_name, NO_COVER_P)
		if len(filmography) > 1:
			self.credits = {td.K_RESULTS: [c[1] for c in filmography], "total_pages": 1}
		else:
			self["key_yellow"].setText("")

	def show_credits(self):
		if self.credits:
			self.session.open(TmdbScreen, self.mname, results=self.credits, keep_temp=True, title=f"{_('Filmography')} - {self.mname}")
		else:
			self.set_status(_("No acting credits found"))

	def exit(self):
		self.close(True)


# ============================================================================
# Seasons / episodes
# ============================================================================
class TmdbScreenSeason(TmdbBase):
	layout = "TmdbScreenSeason"  # built-in skin, see skins.py
	scroll_widget = "data"

	def __init__(self, session, mname, fid, media, info=None):
		TmdbBase.__init__(self, session)
		self.mname = mname
		self.item_id = str(fid)
		self.media = media
		self.info = info or {}
		self.seasons = []
		self.flat = []
		self.set_actions({
			"ok": (self.ok, T_EXPAND_SEASON),
			"green": (self.ok, T_EXPAND_SEASON),
			"blue": (self.open_setup, T_SETUP),
		})
		self["data"] = ScrollLabel("")
		self["info"] = Label("")
		self["key_green"].setText(T_EXPAND)
		self["key_blue"].setText(T_SETUP)
		self["list"] = TmdbList()
		self.onLayoutFinish.append(self.start)

	def start(self):
		self["hint"].setText(T_SCROLL)
		self.show_backdrop(self.info.get(td.K_BACKDROP))
		self.run_bg(self.fetch, self.got_data, lang())

	def fetch(self, language):
		info = self.info or tmdb.TV(self.item_id).info(language=language)
		out = []
		for season in info.get("seasons", []):
			number = season[td.K_SEASON_NO]
			try:
				data = tmdb.TV_Seasons(self.item_id, number).info(language=language)
			except Exception as err:  # keep the other seasons
				print(f"[TMDB] Error load season {number}: {err}")
				continue
			data.setdefault(td.K_SEASON_NO, number)
			out.append(data)
		return out

	@staticmethod
	def season_entry(season, index):
		episodes = season.get(td.K_EPISODES, [])
		month = str(season.get(td.K_AIR_DATE) or "")[:7]
		head = []
		if season.get(td.K_AIR_DATE):
			head.append(f"{_('Aired')}: {td.format_date(season[td.K_AIR_DATE])}")
		if season.get(td.K_AVERAGE):
			head.append(f"{_('Rating')}: {season[td.K_AVERAGE]:.1f}")
		return {"title": f"{season.get('name', '')} / {len(episodes)}{f' ({month})' if month else ''}",
			"cover": td.image_url(season.get(td.K_POSTER)), "overview": season.get(td.K_OVERVIEW) or "",
			"id": str(season.get("id")), "index": index, "season": season.get(td.K_SEASON_NO), "episode": None,
			"head": "  |  ".join(head), "details": "", "expanded": False, "children": []}

	@staticmethod
	def episode_entry(season, episode):
		number = season.get(td.K_SEASON_NO, 0)
		return {"title": f"{episode.get(td.K_EPISODE_NO, 0):>4}  {episode.get('name', '')}",
			"cover": td.image_url(episode.get("still_path"), "w780"), "overview": episode.get(td.K_OVERVIEW) or "",
			"id": str(episode.get("id")), "index": None, "season": number, "episode": episode.get(td.K_EPISODE_NO),
			"head": f"S{number:02d}E{episode.get(td.K_EPISODE_NO, 0):02d}  {episode.get('name', '')}",
			"details": td.episode_info(episode, labels())}

	def got_data(self, seasons, error):
		if error or seasons is None:
			self.fail(error)
			return
		self.seasons = []
		for index, season in enumerate(seasons):
			entry = self.season_entry(season, index)
			entry["children"] = [self.episode_entry(season, e) for e in season.get(td.K_EPISODES, [])]
			self.seasons.append(entry)
		self.refresh()
		self.set_status(f"{self.mname} - {T_SEASONS}")

	def refresh(self):
		index = self["list"].getSelectedIndex() if self["list"].list else 0
		self.flat = []
		for season in self.seasons:
			self.flat.append(season)
			if season["expanded"]:
				self.flat += season["children"]
		self["list"].set_entries([(e["title"], n) for n, e in enumerate(self.flat)], index or 0)
		self.selection_changed()

	def current(self):
		cur = self["list"].get_entry()
		return self.flat[cur[1]] if cur and 0 <= cur[1] < len(self.flat) else None

	def selection_changed(self):
		entry = self.current()
		if not entry:
			return
		self["info"].setText(entry["head"])
		self.show_entry_text(entry)
		if entry["index"] is None:
			self["key_green"].setText("")
		else:
			self["key_green"].setText(T_COLLAPSE if entry["expanded"] else T_EXPAND)
		file_name = f"{TEMP_DIR}{self.media}-{self.item_id}-{entry['id']}.jpg"
		self.later(lambda: self.fetch_pic("cover", entry["cover"], file_name, NO_COVER, lambda: self.current() is entry))
		if not entry["overview"] and lang() != "en" and not entry.get("english"):
			entry["english"] = True
			self.run_bg(english_info, lambda data, err: self.got_english(entry, data), TV, self.item_id, entry["season"], entry["episode"])

	def got_english(self, entry, data):
		entry["overview"] = ((data or {}).get(td.K_OVERVIEW) or "").strip()
		if self.current() is entry:
			self.show_entry_text(entry)

	def show_entry_text(self, entry):
		text = entry["overview"] or T_NO_DESCRIPTION
		self["data"].setText(f"{entry['details']}\n\n{text}" if entry["details"] else text)

	def ok(self):
		entry = self.current()
		if entry and entry["index"] is not None:
			entry["expanded"] = not entry["expanded"]
			self.refresh()


# ============================================================================
# Reviews
# ============================================================================
class TmdbScreenReviews(TmdbBase):
	layout = "TmdbScreenReviews"  # built-in skin, see skins.py
	scroll_widget = "data"

	def __init__(self, session, mname, fid, media):
		TmdbBase.__init__(self, session, ["listpanel"])
		self.mname = mname
		self.item_id = str(fid)
		self.media = media
		self.reviews = []
		self.set_actions({})
		self["list"] = TmdbList(two_lines=True)
		for name in ("author", "rating", "date", "empty"):
			self[name] = Label("")
		self["data"] = ScrollLabel("")
		self.onLayoutFinish.append(self.start)

	def start(self):
		self["hint"].setText(T_SCROLL)
		self.show_backdrop()
		self.set_status(f"{self.mname} - {T_REVIEWS}")
		self["empty"].setText(T_LOADING)
		self.run_bg(self.fetch, self.got_data, lang())

	def fetch(self, language):
		data = media_api(self.media, self.item_id).reviews(language=language)
		if not data.get(td.K_RESULTS) and language != "en":
			data = media_api(self.media, self.item_id).reviews(language="en")
		return data

	def got_data(self, data, error):
		if error or data is None:
			self["empty"].setText("")
			self.fail(error)
			return
		self.reviews = [td.parse_review(r) for r in data.get(td.K_RESULTS, [])]
		self.reviews.sort(key=lambda r: r["date"][-4:] + r["date"][3:5] + r["date"][:2], reverse=True)
		self.set_status(f"{self.mname} - {T_REVIEWS} ({len(self.reviews)})")
		if not self.reviews:
			self.show_empty()
			return
		self["empty"].setText("")
		self["list"].set_entries([(r["author"], i, r["rating"], r["date"]) for i, r in enumerate(self.reviews)])
		self.selection_changed()

	def show_empty(self):
		for name in ("list", "cover", "listpanel"):
			if self.has_widget(name):
				self[name].hide()
		self["empty"].setText(_("No reviews for %s yet.\n\nTMDB reviews are written by its users, mostly in English.") % self.mname)

	def current(self):
		cur = self["list"].get_entry()
		return self.reviews[cur[1]] if cur and 0 <= cur[1] < len(self.reviews) else None

	def selection_changed(self):
		review = self.current()
		if not review:
			return
		self["author"].setText(review["author"])
		self["rating"].setText(f"{T_RATING} {review['rating']}" if review["rating"] else _("No rating"))
		self["date"].setText(review["date"])
		self["data"].setText(review["content"])
		avatar = review["avatar"]
		file_name = f"{TEMP_DIR}avatar-{basename(avatar) or 'none'}"
		self.later(lambda: self.fetch_pic("cover", avatar, file_name, NO_COVER_P, lambda: self.current() is review))


# ============================================================================
# Trailers / videos
# ============================================================================
class TmdbScreenTrailers(TmdbBase):
	layout = "TmdbScreenTrailers"  # built-in skin, see skins.py
	scroll_widget = None  # "data" is a plain Label: CH+/- has nothing to scroll

	def __init__(self, session, mname, fid, media, videos=None, imdb_id=None):
		TmdbBase.__init__(self, session, ["play"])
		self.imdb_id = imdb_id
		self.mname = mname
		self.item_id = str(fid)
		self.media = media
		self.videos = videos or []
		self.set_actions({
			"ok": (self.play, T_PLAY),
			"green": (self.play, T_PLAY),
			"play": (self.play, T_PLAY),
		})
		self["list"] = TmdbList(two_lines=True)
		for name in ("name", "meta", "data"):
			self[name] = Label("")
		self["key_green"].setText(_("Play"))
		self.onLayoutFinish.append(self.start)

	def start(self):
		self.show_backdrop()
		self.set_status(f"{self.mname} - {T_TRAILERS}")
		if self.videos:
			self.fill()
		else:
			self.run_bg(self.fetch, self.got_data, lang())

	def fetch(self, language):
		return all_videos(self.media, self.item_id, self.imdb_id, language)

	def got_data(self, videos, error):
		if error or videos is None:
			self.fail(error)
			return
		self.videos = videos
		self.fill()

	def fill(self):
		self.set_status(f"{self.mname} - {T_TRAILERS} ({len(self.videos)})")
		self["hint"].setText("")
		if not self.videos:
			self["name"].setText(_("No trailer available."))
			self.show_pic("play", None)
			self.show_pic("cover", NO_COVER)
			return
		entries = [(v["name"], i, "IMDb" if v.get("source") == "imdb" else v["lang"], " · ".join(x for x in (video_kind(v), v["date"] or v["size"]) if x))
			for i, v in enumerate(self.videos)]
		self["list"].set_entries(entries)
		self.selection_changed()

	def current(self):
		cur = self["list"].get_entry()
		return self.videos[cur[1]] if cur and 0 <= cur[1] < len(self.videos) else None

	def selection_changed(self):
		video = self.current()
		if not video:
			return
		self["name"].setText(video["name"])
		official = _("Official") if video["official"] else ""
		self["meta"].setText("  ·  ".join(x for x in (video_kind(video), video["lang"], video["size"], official) if x))
		source = "IMDb" if video.get("source") == "imdb" else "YouTube"
		self["data"].setText(f"{_('Published')}: {video['date']}\n{source}" if video["date"] else source)
		self.later(lambda: self.fetch_pic("cover", video_thumbs(video), video_thumb_file(video), NO_COVER, lambda: self.current() is video))

	def play(self):
		video = self.current()
		if video:
			self.play_video(video, f"{self.mname} - {video['name']}")


# ============================================================================
# Image gallery
# ============================================================================
class TmdbScreenGallery(TmdbBase):
	layout = "TmdbScreenGallery"  # built-in skin, see skins.py
	KINDS = ("backdrops", "posters", "logos")

	def __init__(self, session, mname, fid, media):
		TmdbBase.__init__(self, session, [f"thumb{i}" for i in range(THUMB_SLOTS)])
		self.mname = mname
		self.item_id = str(fid)
		self.media = media
		self.images = {}
		self.kind = "backdrops"
		self.index = 0
		self.set_actions({
			"left": (self.prev_image, T_PREV_IMAGE),
			"right": (self.next_image, T_NEXT_IMAGE),
			"up": (self.prev_image, T_PREV_IMAGE),
			"down": (self.next_image, T_NEXT_IMAGE),
			"ok": (self.next_image, T_NEXT_IMAGE),
			"nextBouquet": (self.jump_back, _("Back 9 images")),
			"prevBouquet": (self.jump_forward, _("Forward 9 images")),
			"green": (self.next_kind, T_KINDS),
			"yellow": (self.prev_kind, T_KINDS),
		})
		self["info"] = Label("")
		self.names = {"backdrops": _("Backdrops"), "posters": _("Posters"), "logos": _("Logos")}
		self.onLayoutFinish.append(self.start)

	def start(self):
		self["hint"].setText(_("< >: image   CH+/-: 9 images"))
		self.set_status(f"{self.mname} - {T_IMAGES}")
		self.show_backdrop()
		self.run_bg(self.fetch, self.got_data, lang())

	def fetch(self, language):
		return media_api(self.media, self.item_id).images(include_image_language=f"{language},en,null")

	def got_data(self, data, error):
		if error or data is None:
			self.fail(error)
			return
		self.images = td.parse_images(data)
		self.kind = next((k for k in self.KINDS if self.images.get(k)), "backdrops")
		self.show_current()

	def kind_items(self):
		return self.images.get(self.kind, [])

	def show_current(self):
		items = self.kind_items()
		position = self.KINDS.index(self.kind)
		self["key_green"].setText(self.names[self.KINDS[(position + 1) % len(self.KINDS)]])  # green: next_kind
		self["key_yellow"].setText(self.names[self.KINDS[(position - 1) % len(self.KINDS)]])  # yellow: prev_kind
		if not items:
			self["info"].setText(_("No images."))
			self.show_pic("cover", None)
			self.show_thumbs()
			return
		self.index %= len(items)
		image = items[self.index]
		lang_text = image["lang"] or "-"
		self["info"].setText(f"{self.names[self.kind]}  {self.index + 1}/{len(items)}   |   {image['width']} x {image['height']}   |   {_('Language:')} {lang_text}   |   {T_RATING} {image['vote']:.1f}")
		# downloads only when the key is released: a held LEFT/RIGHT must not queue hundreds of jobs
		self.later(self.load_current, 250)

	def image_at(self, pos):
		items = self.kind_items()
		return items[pos] if 0 <= pos < len(items) else None

	def load_current(self):
		image = self.image_at(self.index)
		if image:
			size = {"backdrops": "w1280", "logos": "w500"}.get(self.kind, "w780")  # logos: w500 is the largest fixed size
			name = f"{TEMP_DIR}img-{size}-{basename(image['path'])}"
			self.fetch_pic("cover", td.image_url(image["path"], size), name, None, lambda: self.image_at(self.index) is image)
		self.show_thumbs()

	def show_thumbs(self):
		half = THUMB_SLOTS // 2
		size = "w300" if self.kind == "backdrops" else "w185"
		for slot in range(THUMB_SLOTS):
			widget = f"thumb{slot}"
			image = self.image_at(self.index + slot - half)
			if image:
				path = image["path"]
				# check: the strip may have moved on while the thumbnail was loading
				self.fetch_pic(widget, td.image_url(path, size), f"{TEMP_DIR}img-{size}-{basename(path)}", None,
					lambda slot=slot, image=image: self.image_at(self.index + slot - half) is image)
			else:
				self.show_pic(widget, None)

	def step(self, delta):
		if self.kind_items():
			self.index = max(0, min(len(self.kind_items()) - 1, self.index + delta))
			self.show_current()

	def next_image(self):
		self.step(1)

	def prev_image(self):
		self.step(-1)

	def jump_forward(self):
		self.step(THUMB_SLOTS)

	def jump_back(self):
		self.step(-THUMB_SLOTS)

	def switch_kind(self, delta):
		position = self.KINDS.index(self.kind)
		self.kind = self.KINDS[(position + delta) % len(self.KINDS)]
		self.index = 0
		self.show_current()

	def next_kind(self):
		self.switch_kind(1)

	def prev_kind(self):
		self.switch_kind(-1)


# backwards compatible names (other plugins import these)
tmdbScreen = TmdbScreen
tmdbScreenMovie = TmdbScreenMovie
tmdbScreenPeople = TmdbScreenCast
tmdbScreenPerson = TmdbScreenPerson
tmdbScreenSeason = TmdbScreenSeason
tmdbScreenReviews = TmdbScreenReviews
tmdbConfigScreen = TmdbConfigScreen

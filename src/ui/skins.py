# -*- coding: utf-8 -*-
#######################################################################
# TMDB plugin - hybrid skin
#
# Every screen is designed once on a 1920x1080 grid and scaled at runtime
# to the real OSD size (HD 1280x720, FHD 1920x1080, UHD 3840x2160).
#
# Semi-transparent panels are PNG files generated for the exact size with
# PIL and drawn with alphatest="blend": an eLabel with an alpha colour
# would punch a hole into the OSD and show the live TV picture.
#
# "Hybrid": a <screen name="..."> with one of the class names below in the
# active skin (TmdbScreen, TmdbScreenMovie, TmdbScreenCast, TmdbScreenPerson,
# TmdbScreenSeason, TmdbScreenReviews, TmdbScreenTrailers, TmdbScreenGallery)
# replaces the built-in one; every widget is optional there.
#######################################################################
from os import makedirs
from os.path import exists, isdir
from re import sub

try:
	from enigma import getDesktop
except ImportError:  # unit tests
	getDesktop = None

try:
	from PIL import Image, ImageDraw
except ImportError:
	Image = ImageDraw = None

BASE_WIDTH = 1920.0
FACTOR = 1.0
FONT_FACTOR = 1.0

PIC = "/usr/lib/enigma2/python/Plugins/Extensions/TMBD/pic/"
UI_CACHE = "/tmp/tmbd_ui/"

C_ACCENT = "#00ffc107"
C_TEXT = "#00f2f2f2"
C_DIM = "#00a8b0b8"
C_BASE = "#00101418"
C_BLACK = "#00000000"
TRANSPARENT = 'transparent="1"'
NOWRAP = 'noWrap="1"'
FONT = "Regular"

PANEL_RGBA = {
	"panel": (12, 15, 22, 196),
	"card": (22, 26, 36, 220),
	"bar": (0, 0, 0, 200),
}


def update_scale():
	"""Follow the current OSD size: the skin resolution can be changed without a GUI restart."""
	global FACTOR, FONT_FACTOR  # noqa: PLW0603 - module wide scale, read by px() and scale_skin()
	FACTOR = (getDesktop(0).size().width() if getDesktop else BASE_WIDTH) / BASE_WIDTH
	FONT_FACTOR = FACTOR if FACTOR >= 1 else FACTOR * 1.06
	return FACTOR


def px(value):
	return int(round(value * FACTOR))


# --------------------------------------------------------------------------
# generated images
# --------------------------------------------------------------------------

def _save(img, name):
	if not isdir(UI_CACHE):
		makedirs(UI_CACHE, exist_ok=True)
	path = f"{UI_CACHE}{name}"
	if not exists(path):
		img.save(path)
	return path


def make_panel(kind, width, height):
	"""Rounded semi-transparent rectangle of the exact size. None without PIL."""
	if Image is None or width <= 0 or height <= 0:
		return None
	name = f"{kind}_{width}x{height}.png"
	if exists(f"{UI_CACHE}{name}"):
		return f"{UI_CACHE}{name}"
	img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
	radius = 0 if kind == "bar" else max(2, px(12))
	ImageDraw.Draw(img).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=PANEL_RGBA.get(kind, PANEL_RGBA["panel"]))
	return _save(img, name)


def make_overlay(width, height):
	"""Dark vignette over the backdrop: stronger on the left and at the bottom."""
	if Image is None:
		return None
	name = f"overlay_{width}x{height}.png"
	if exists(f"{UI_CACHE}{name}"):
		return f"{UI_CACHE}{name}"
	small = Image.new("RGBA", (96, 54))
	pixels = small.load()
	for y in range(54):
		for x in range(96):
			alpha = 150 + int(60 * (1 - x / 95.0) ** 2) + int(45 * (y / 53.0) ** 3)
			pixels[x, y] = (8, 10, 16, min(240, alpha))
	return _save(small.resize((width, height), Image.BILINEAR), name)


def make_play(size):
	if Image is None:
		return None
	name = f"play_{size}.png"
	if exists(f"{UI_CACHE}{name}"):
		return f"{UI_CACHE}{name}"
	big = size * 4
	img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
	draw = ImageDraw.Draw(img)
	draw.ellipse((0, 0, big - 1, big - 1), fill=(0, 0, 0, 150), outline=(255, 255, 255, 230), width=max(2, big // 24))
	third = big // 3
	draw.polygon([(third + big // 16, third - big // 20), (third + big // 16, big - third + big // 20), (big - third + big // 10, big // 2)], fill=(255, 255, 255, 240))
	return _save(img.resize((size, size), Image.LANCZOS), name)


def make_logo(width, height):
	"""TMDB logo of the title bar, resized from pic/tmdb_logo.png for a sharp picture at every OSD size."""
	if Image is None or not exists(f"{PIC}tmdb_logo.png"):
		return None
	name = f"logo_{width}x{height}.png"
	if exists(f"{UI_CACHE}{name}"):
		return f"{UI_CACHE}{name}"
	with Image.open(f"{PIC}tmdb_logo.png") as src:
		return _save(src.convert("RGBA").resize((width, height), Image.LANCZOS), name)


# --------------------------------------------------------------------------
# scaling
# --------------------------------------------------------------------------

def _scale_coords(match, factor):
	parts = [int(round(int(p) * factor)) if p.strip().lstrip("-").isdigit() else p.strip() for p in match.group(2).split(",")]
	return f'{match.group(1)}="{",".join(str(p) for p in parts)}"'


def _panel_tag(match):
	attrs = {key: value.strip('"') for key, value in (a.split("=", 1) for a in match.group(1).split())}
	x, y = (int(v) for v in attrs["position"].split(","))
	w, h = (int(v) for v in attrs["size"].split(","))
	kind = attrs.get("kind", "panel")
	z = attrs.get("z", "-3")
	makers = {"overlay": lambda: make_overlay(w, h), "play": lambda: make_play(w), "logo": lambda: make_logo(w, h)}
	path = makers.get(kind, lambda: make_panel(kind, w, h))()
	name = f' name="{attrs["name"]}"' if "name" in attrs else ""
	if path:
		tag = "widget" if name else "ePixmap"
		return f'<{tag}{name} pixmap="{path}" position="{x},{y}" size="{w},{h}" zPosition="{z}" alphatest="blend"/>'
	if kind in ("play", "logo"):
		return ""
	color = C_BASE if kind != "bar" else C_BLACK
	return f'<eLabel position="{x},{y}" size="{w},{h}" backgroundColor="{color}" zPosition="{z}"/>'


def scale_skin(xml, factor=None, font_factor=None):
	factor = FACTOR if factor is None else factor
	font_factor = FONT_FACTOR if font_factor is None else font_factor
	if factor != 1 or font_factor != 1:
		xml = sub(r'\b(position|size)="([^"]+)"', lambda m: _scale_coords(m, factor) if factor != 1 else m.group(0), xml)
		xml = sub(r'\bfont="([^;"]+);(\d+)"', lambda m: f'font="{m.group(1)};{max(12, int(round(int(m.group(2)) * font_factor)))}"', xml)
	return sub(r'<panel ([^>]*)/>', _panel_tag, xml)


# --------------------------------------------------------------------------
# building blocks (1920x1080 coordinates)
# --------------------------------------------------------------------------

def label(name, x, y, w, h, font=27, color=C_TEXT, extra=""):
	return f'<widget name="{name}" position="{x},{y}" size="{w},{h}" font="{FONT};{font}" foregroundColor="{color}" {extra} {TRANSPARENT}/>'


def pixmap(name, x, y, w, h, z=0):
	return f'<widget name="{name}" position="{x},{y}" size="{w},{h}" zPosition="{z}" alphatest="blend"/>'


def listbox(x, y, w, h, scrollbar="showOnDemand"):
	return (f'<widget name="list" position="{x},{y}" size="{w},{h}" scrollbarMode="{scrollbar}" foregroundColor="{C_TEXT}" '
		f'foregroundColorSelected="{C_BLACK}" backgroundColorSelected="{C_ACCENT}" {TRANSPARENT}/>')


def panel(x, y, w, h, kind="panel", name=None, z=-3):
	return f'<panel position="{x},{y}" size="{w},{h}" kind="{kind}" z="{z}"{f" name={chr(34)}{name}{chr(34)}" if name else ""}/>'


SCREEN_OPEN = f'<screen position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="{C_BASE}" title="TMDB - The Movie Database">'

BACKGROUND = "\n\t".join((
	f'<eLabel position="0,0" size="1920,1080" backgroundColor="{C_BASE}" zPosition="-6"/>',
	'<widget name="backdrop" position="0,0" size="1920,1080" zPosition="-5" alphatest="on"/>',
	panel(0, 0, 1920, 1080, "overlay", z=-4),
	panel(0, 0, 1920, 100, "bar"),
	panel(0, 1000, 1920, 80, "bar"),
	f'<eLabel position="60,98" size="1800,2" backgroundColor="{C_ACCENT}" zPosition="-2"/>',
	panel(60, 39, 197, 26, "logo", z=-1),  # TMDB logo (486x64 source), also the attribution TMDB asks for
	label("searchinfo", 281, 22, 1259, 60, 38, C_ACCENT, f'valign="center" {NOWRAP}'),
	f'<widget source="global.CurrentTime" render="Label" position="1560,22" size="300,60" font="{FONT};34" foregroundColor="{C_TEXT}" '
	f'halign="right" valign="center" {TRANSPARENT}><convert type="ClockToText">Format:%H:%M</convert></widget>',
))

BUTTON_COLORS = {"red": "#00e53935", "green": "#0043a047", "yellow": "#00fdd835", "blue": "#001e88e5"}
BUTTON_X = {"red": 60, "green": 400, "yellow": 740, "blue": 1080}


def buttons(keys=("red", "green", "yellow", "blue")):
	out = []
	for key in keys:
		x = BUTTON_X[key]
		out.append(f'<eLabel position="{x},1022" size="8,38" backgroundColor="{BUTTON_COLORS[key]}"/>')
		# blue is short ("Lists", "More"): room for the key hint, which is longer in other languages
		out.append(label(f"key_{key}", x + 20, 1018, 210 if key == "blue" else 310, 46, 30, C_TEXT, f'valign="center" {NOWRAP}'))
	out.append(label("hint", 1320, 1018, 540, 46, 24, C_DIM, f'halign="right" valign="center" {NOWRAP}'))
	return "\n\t".join(out)


def screen(*parts, keys=("red", "green", "yellow", "blue")):
	return "\n\t".join((SCREEN_OPEN, BACKGROUND) + parts + (buttons(keys), "</screen>"))


def info_row(name, y):
	return label(f"{name}_txt", 470, y, 210, 40, 27, C_DIM, NOWRAP) + "\n\t" + label(name, 690, y, 1170, 40, 27, C_TEXT, NOWRAP)


# --------------------------------------------------------------------------
# screens
# --------------------------------------------------------------------------

_SEARCH = screen(
	panel(40, 115, 1080, 870), listbox(60, 125, 1040, 850),
	panel(1140, 115, 740, 870),
	pixmap("cover", 1160, 135, 320, 480),
	label("title_txt", 1500, 135, 360, 36, 25, C_DIM), label("title", 1500, 171, 360, 80, 28),
	label("date_txt", 1500, 265, 360, 36, 25, C_DIM), label("date", 1500, 301, 360, 40, 28, extra=NOWRAP),
	label("lang_txt", 1500, 355, 360, 36, 25, C_DIM), label("lang", 1500, 391, 360, 40, 28, extra=NOWRAP),
	label("rating_txt", 1500, 445, 360, 36, 25, C_DIM), label("rating", 1500, 481, 360, 40, 28, C_ACCENT, NOWRAP),
	label("overview", 1160, 635, 700, 335, 27),
)

_CAST_STRIP = "\n\t".join(
	pixmap(f"castpic{i}", 460 + i * 200, 848, 90, 135) + "\n\t" + label(f"castname{i}", 556 + i * 200, 848, 100, 135, 20, extra='valign="center"')
	for i in range(7))

_MOVIE = screen(
	pixmap("cover", 60, 120, 360, 540),
	f'<ePixmap position="55,680" size="130,130" pixmap="{PIC}star.png" scale="1" alphatest="blend"/>',
	label("rating", 55, 727, 130, 40, 32, C_BLACK, 'halign="center" zPosition="2"'),
	label("votes_brackets", 40, 812, 160, 32, 24, extra='halign="center"'),
	label("fsk", 250, 680, 130, 130, 30, extra='halign="center" valign="center"'),
	pixmap("fsklogo", 250, 680, 130, 130),
	panel(40, 852, 400, 140, "card"),
	pixmap("trailerpic", 50, 862, 213, 120, 1),
	panel(132, 898, 48, 48, "play", name="trailerplay", z=2),
	label("trailer", 275, 862, 160, 120, 22, extra='valign="center"'),
	panel(450, 115, 1430, 870),
	info_row("year", 125), info_row("runtime", 165), info_row("country", 205), info_row("genre", 245),
	info_row("director", 285), info_row("author", 325), info_row("studio", 365), info_row("extra", 405),
	info_row("providers", 445),
	'<eLabel position="470,492" size="1390,1" backgroundColor="#00505860"/>',
	label("fulldescription", 470, 502, 1390, 330, 27),
	'<eLabel position="470,838" size="1390,1" backgroundColor="#00505860"/>',
	_CAST_STRIP,
)

_CAST = screen(
	panel(40, 115, 980, 870), listbox(60, 125, 940, 850),
	panel(1040, 115, 840, 870, "card"),
	pixmap("cover", 1060, 135, 300, 450),
	label("name", 1380, 135, 480, 90, 34, C_ACCENT),
	label("role", 1380, 230, 480, 80, 26, C_TEXT),
	label("facts", 1380, 320, 480, 265, 24, C_DIM),
	'<eLabel position="1060,600" size="800,1" backgroundColor="#00505860"/>',
	label("data", 1060, 612, 800, 360, 25),
)

_PERSON = screen(
	panel(40, 115, 1360, 870), label("fulldescription", 60, 125, 1320, 850, 28),
	panel(1420, 115, 460, 870, "card"),
	pixmap("cover", 1450, 135, 400, 600),
	label("data", 1440, 750, 420, 230, 24, C_DIM),
	keys=("red", "yellow"),
)

_SEASON = screen(
	panel(40, 115, 860, 560), listbox(60, 125, 820, 540),
	panel(920, 115, 960, 560, "card"), pixmap("cover", 940, 135, 920, 520),
	panel(40, 690, 1840, 295),
	label("info", 60, 700, 1800, 40, 27, C_ACCENT, NOWRAP),
	label("data", 60, 745, 1800, 232, 27),
	keys=("red", "green", "blue"),
)

_REVIEWS = screen(
	panel(40, 115, 620, 870, name="listpanel"), listbox(55, 125, 590, 850, "showAlways"),
	panel(680, 115, 1200, 870, "card"),
	pixmap("cover", 705, 140, 150, 150),
	label("author", 880, 140, 980, 50, 36, C_ACCENT, NOWRAP),
	label("rating", 880, 195, 980, 44, 30, C_TEXT, NOWRAP),
	label("date", 880, 245, 980, 40, 24, C_DIM, NOWRAP),
	'<eLabel position="705,305" size="1150,1" backgroundColor="#00505860"/>',
	label("data", 705, 320, 1155, 650, 28),
	label("empty", 680, 400, 1200, 300, 34, C_DIM, 'halign="center" valign="center"'),
	keys=("red",),
)

_TRAILERS = screen(
	panel(40, 115, 760, 870), listbox(55, 125, 730, 850),
	panel(820, 115, 1060, 870, "card"),
	pixmap("cover", 840, 135, 1020, 574),
	panel(1302, 374, 96, 96, "play", name="play", z=2),
	label("name", 840, 725, 1020, 90, 32, C_ACCENT),
	label("meta", 840, 820, 1020, 40, 26, C_TEXT, NOWRAP),
	label("data", 840, 868, 1020, 110, 24, C_DIM),
	keys=("red", "green"),
)

_GALLERY_STRIP = "\n\t".join(pixmap(f"thumb{i}", 60 + i * 202, 892, 178, 100, 1) for i in range(9))

_GALLERY = screen(
	panel(40, 115, 1840, 720),
	pixmap("cover", 50, 125, 1820, 700),
	label("info", 60, 842, 1800, 40, 26, C_TEXT, NOWRAP),
	# frame of the current thumbnail as four edges: a filled box shows through transparent logos
	f'<eLabel position="864,887" size="186,4" backgroundColor="{C_ACCENT}" zPosition="0"/>',
	f'<eLabel position="864,993" size="186,4" backgroundColor="{C_ACCENT}" zPosition="0"/>',
	f'<eLabel position="864,887" size="4,110" backgroundColor="{C_ACCENT}" zPosition="0"/>',
	f'<eLabel position="1046,887" size="4,110" backgroundColor="{C_ACCENT}" zPosition="0"/>',
	_GALLERY_STRIP,
	keys=("red", "green", "yellow"),
)

RAW_SKINS = {
	"TmdbScreen": _SEARCH,
	"TmdbScreenMovie": _MOVIE,
	"TmdbScreenCast": _CAST,
	"TmdbScreenPerson": _PERSON,
	"TmdbScreenSeason": _SEASON,
	"TmdbScreenReviews": _REVIEWS,
	"TmdbScreenTrailers": _TRAILERS,
	"TmdbScreenGallery": _GALLERY,
}

_CACHE = {}


def get_skin(name):
	"""Skin XML scaled to the current OSD size, built (and its PNGs generated) once per size."""
	key = (name, update_scale())
	if key not in _CACHE:
		_CACHE[key] = scale_skin(RAW_SKINS[name])
	return _CACHE[key]


def list_fonts():
	"""Font sizes of the first and second list line at the current scale."""
	return max(14, int(round(32 * FONT_FACTOR))), max(12, int(round(24 * FONT_FACTOR)))


def item_height(two_lines=False):
	return px(78 if two_lines else 46)


update_scale()

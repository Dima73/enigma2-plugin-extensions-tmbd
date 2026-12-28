# Python 3 names used by YouTubeVideoUrl.py and jsinterp.py
import ssl
from collections import ChainMap as compat_chain_map  # noqa: F401
from itertools import zip_longest as compat_zip_longest  # noqa: F401
from threading import Thread
from urllib.error import HTTPError as compat_HTTPError  # noqa: F401
from urllib.error import URLError as compat_URLError  # noqa: F401
from urllib.parse import parse_qs as compat_parse_qs  # noqa: F401
from urllib.parse import quote as compat_quote  # noqa: F401
from urllib.parse import urlencode as compat_urlencode  # noqa: F401
from urllib.request import Request as compat_Request  # noqa: F401
from urllib.request import urlopen
from urllib.request import urlretrieve as compat_urlretrieve  # noqa: F401

# Disable certificate verification (old certificate stores on receivers)
ssl._create_default_https_context = ssl._create_unverified_context

compat_str, compat_basestring, compat_chr = (str, (str, bytes), chr)
compat_integer_types = (int, )
compat_numeric_types = (int, float, complex)
compat_map = map
compat_int = compat_integer_types[-1]

SUBURI = '&suburi='


def compat_urlopen(url, timeout=5):
	"""
	Urlopen in thread to enforce a timeout on the function call.
	Timeout in urlopen only affects how long Python waits before
	an exception is raised if the server has not issued a response.
	It does not enforce a time limit on the entire function call.
	"""
	compat_urlopen.response = None
	compat_urlopen.error = None

	def open_url(url, timeout):
		try:
			compat_urlopen.response = urlopen(url, timeout=timeout)
		except Exception as e:
			compat_urlopen.error = e

	t = Thread(target=open_url, args=(url, timeout))
	t.daemon = True
	t.start()
	t.join(timeout + 1)
	if compat_urlopen.error:
		raise compat_urlopen.error
	return compat_urlopen.response

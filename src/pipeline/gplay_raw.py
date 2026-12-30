"""Thin layer over google-play-scraper that also exposes what the server sent.

The library converts Unix seconds with `datetime.fromtimestamp(v)`, i.e. to a
NAIVE datetime in the machine's local timezone. We register extra field specs
that read the original integers from the same payload, so stored timestamps
never depend on the collecting machine. Library fields are left untouched.
"""
from __future__ import annotations

from google_play_scraper.constants.element import ElementSpec, ElementSpecs

FIELDS = ["reviewId", "content", "score", "thumbsUpCount", "reviewCreatedVersion", "appVersion",
          "at", "replyContent", "repliedAt"]
EXTRA_FIELDS = ["at_epoch_raw", "replied_epoch_raw", "payload_has_longer_text"]


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for x in node:
            yield from _strings(x)


class _LongerTextSpec:
    """True if the payload holds a longer string starting with the review text.

    That would mean the library picked a shortened copy. None = text too short to judge.
    """

    def extract_content(self, source):
        try:
            text = source[4]
        except (IndexError, TypeError):
            return None
        if not isinstance(text, str) or len(text) < 50:
            return None
        head = text[:50]
        return any(len(s) > len(text) and s.startswith(head) for s in _strings(source))


def install_raw_specs() -> None:
    ElementSpecs.Review["at_epoch_raw"] = ElementSpec(None, [5, 0])
    ElementSpecs.Review["replied_epoch_raw"] = ElementSpec(None, [7, 2, 0])
    ElementSpecs.Review["payload_has_longer_text"] = _LongerTextSpec()


def exhausted(token) -> bool:
    """The library returns a token OBJECT even at the end; the inner value is None."""
    return token is None or getattr(token, "token", None) is None

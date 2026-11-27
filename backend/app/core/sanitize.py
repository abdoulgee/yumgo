"""Input cleaning for anything a user can type.

Every field in this application is rendered as text, never as markup — React
escapes by default and nothing uses `dangerouslySetInnerHTML`. That is the
real XSS defence. This module is the second layer: it strips markup and
control characters on the way *in*, so hostile content never reaches storage,
never reaches an export or an email, and never depends on the next person who
renders it remembering to escape.
"""

import re
import unicodedata
from html.parser import HTMLParser

#: Characters that are invisible but change how text is read — used to spoof
#: usernames and to hide content inside otherwise innocuous messages.
_ZERO_WIDTH = dict.fromkeys(
    [
        0x200B,  # zero width space
        0x200C,  # zero width non-joiner
        0x200D,  # zero width joiner
        0x2060,  # word joiner
        0xFEFF,  # zero width no-break space
    ]
)

#: Bidirectional overrides, which can visually reverse text (the "trojan
#: source" trick) — a filename or amount can be made to read backwards.
_BIDI_CONTROLS = dict.fromkeys(range(0x202A, 0x202F))
_BIDI_ISOLATES = dict.fromkeys(range(0x2066, 0x206A))

_INVISIBLE = {**_ZERO_WIDTH, **_BIDI_CONTROLS, **_BIDI_ISOLATES}

_MULTI_NEWLINE = re.compile(r"\n{3,}")
_TRAILING_SPACE = re.compile(r"[ \t]+$", re.MULTILINE)


class _TagStripper(HTMLParser):
    """Collects text content and discards every tag."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


def strip_html(value: str) -> str:
    """Remove tags, keeping the readable text between them.

    `<b>hi</b>` becomes `hi`; `<script>alert(1)</script>` becomes `alert(1)`,
    which is inert text rather than something a later renderer might execute.
    """
    if "<" not in value and "&" not in value:
        return value
    stripper = _TagStripper()
    try:
        stripper.feed(value)
        stripper.close()
    except Exception:  # noqa: BLE001 - malformed markup must not 500
        return re.sub(r"<[^>]*>", "", value)
    return stripper.text


def clean_text(value: str | None, *, allow_newlines: bool = False) -> str:
    """Normalise and defang a free-text field.

    Applies NFKC so visually identical characters compare equal, drops
    invisible and control characters, strips markup, and tidies whitespace.
    """
    if not value:
        return ""

    # NFKC first: it folds look-alike forms (fullwidth "＜" -> "<") so tag
    # stripping cannot be bypassed with a homoglyph.
    text = unicodedata.normalize("NFKC", value)
    text = text.translate(_INVISIBLE)
    text = strip_html(text)

    # Drop control characters. Whitespace ones become a space rather than
    # vanishing, so "one\ntwo" collapses to "one two" and not "onetwo" —
    # deleting them silently joins words that were never adjacent.
    keep = {"\n", "\t"} if allow_newlines else set()
    text = "".join(
        char
        if char in keep or unicodedata.category(char)[0] != "C"
        else (" " if char.isspace() else "")
        for char in text
    )

    if allow_newlines:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = _TRAILING_SPACE.sub("", text)
        # Collapse runs of blank lines rather than letting one message push
        # the rest of a conversation off the screen.
        text = _MULTI_NEWLINE.sub("\n\n", text)
        return text.strip()

    return " ".join(text.split())


def clean_line(value: str | None) -> str:
    """Single-line variant: no newlines survive."""
    return clean_text(value, allow_newlines=False)


#: Addresses and transaction hashes are base58/hex-ish. Anything outside this
#: set is either a typo or an attempt to smuggle something through a field
#: that gets displayed verbatim.
_ADDRESS_ALLOWED = re.compile(r"^[A-Za-z0-9:_\-]{4,255}$")


def clean_address(value: str | None) -> str:
    """Validate a wallet address or transaction hash.

    This build never talks to a chain, so an address cannot be checksummed —
    the format check is all the validation available, and it is enforced so
    the field cannot become a smuggling route for markup.
    """
    text = clean_line(value)
    if not text:
        return ""
    if not _ADDRESS_ALLOWED.match(text):
        raise ValueError(
            "Use only letters, numbers, ':', '_' and '-' (4-255 characters)."
        )
    return text

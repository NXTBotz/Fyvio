"""Helpers for building HTTP headers safely."""
import os
import unicodedata
from urllib.parse import quote


def content_disposition(kind: str, filename) -> str:
    """A Content-Disposition value that survives any file name.

    HTTP headers may only hold Latin-1 characters, so a name such as
    "Show.S02E01.[Intermedia™].mp4" or one in Hindi makes the server fail with a
    500 when it builds the response. This sends two forms (RFC 6266): a plain
    ASCII fallback for old clients, and the exact name, percent-encoded, in
    `filename*` for everything modern. Quotes, backslashes and line breaks in a
    name are neutralised, since they could break or inject headers.
    """
    name = str(filename or "").replace("\r", " ").replace("\n", " ").replace("\x00", "").strip()
    name = name.replace("/", "_").replace("\\", "_") or "download"

    # ASCII fallback: "™" becomes "TM", "é" becomes "e", what has no equivalent is dropped.
    stem, ext = os.path.splitext(name)
    plain_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    plain_ext = unicodedata.normalize("NFKD", ext).encode("ascii", "ignore").decode("ascii")
    plain = ((plain_stem.strip() or "download") + plain_ext).replace('"', "'")
    plain = "".join(ch for ch in plain if ch.isprintable())

    return f"{kind}; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"

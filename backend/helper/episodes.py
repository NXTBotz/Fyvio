"""Read season / episode numbers from a file name (TV, anime and K-drama styles).

No third-party imports, so it is easy to test on its own.
"""
import re

_EXT = re.compile(r"\.(mkv|mp4|avi|m4v|webm|mov|ts)$", re.I)
_QUALITY = r"(?:\d{3,4}p|[248]k)"

# A second episode right after the first: E01-E08, E01E02, S01E01-08
_RANGE = re.compile(r"(?<![a-z])(?:s\d{1,2}[ ._-]*)?ep?\d{1,4}[ ._]*(?:-|~|to)?[ ._]*(?:ep?)\d{1,4}(?![a-z0-9])"
                    r"|s\d{1,2}[ ._]*e\d{1,4}-\d{1,4}(?![a-z0-9])", re.I)

# (pattern, has_season)
_PATTERNS = [
    (re.compile(r"(?<![a-z0-9])s(\d{1,2})[ ._-]*(?:e|ep|episode)[ ._-]*(\d{1,4})(?:v\d)?(?![a-z0-9])", re.I), True),
    (re.compile(r"(?<![a-z0-9])season[ ._-]*(\d{1,2})[ ._-]*(?:episode|ep|e|-)[ ._-]*(\d{1,4})(?![a-z0-9])", re.I), True),
    (re.compile(r"(?<![a-z0-9])(\d{1,2})x(\d{2,3})(?![a-z0-9])", re.I), True),
    (re.compile(r"(?<![a-z0-9])s(\d{1,2})[ ._]*-[ ._]*(\d{1,4})(?:v\d)?(?![a-z0-9])", re.I), True),
    (re.compile(r"(?<![a-z0-9-])(?:(?:episode|ep)[ ._-]?|e)(\d{1,4})(?:v\d)?(?![a-z0-9])", re.I), False),
    # anime: "Title - 05 [1080p]" (two or more digits, never a year)
    (re.compile(r"[ _]-[ _](?!(?:19|20)\d\d(?!\d))(\d{2,4})(?:v\d)?(?=$|[ _]*[\[\(]|[ _.]+" + _QUALITY + r")", re.I), False),
]
# Only when the title is already known from /set: "05.mkv", "05 1080p.mkv"
_BARE = re.compile(r"^(?!(?:19|20)\d\d(?!\d))(\d{1,4})(?:v\d)?(?=$|[ ._-]*[\[\(]|[ ._-]+" + _QUALITY + r")", re.I)


def _title_before(name: str, end: int) -> str:
    title = re.sub(r"\[[^\]]*\]", " ", name[:end])          # [SubsPlease]
    title = re.sub(r"[._]+", " ", title)
    title = re.sub(r"[\(\[]?\b(?:19|20)\d\d\b[\)\]]?\s*$", "", title.strip(" -"))
    return re.sub(r"\s+", " ", title).strip(" -([")


def parse_episode(filename: str, pinned: bool = False):
    """Return None (no episode number), "range" (several episodes in one file),
    or {"season": int, "episode": int, "title": str}. Season is 1 when the name has none.
    """
    name = _EXT.sub("", (filename or "").strip())
    if _RANGE.search(name):
        return "range"
    for pattern, has_season in _PATTERNS:
        match = pattern.search(name)
        if match:
            # "Star Wars Episode 1 1999" is a film, not an episode
            if not has_season and not pinned and "episode" in match.group(0).lower() \
                    and re.search(r"(?<!\d)(?:19|20)\d\d(?!\d)", name):
                continue
            season = int(match.group(1)) if has_season else None
            episode = int(match.group(match.lastindex))
            title = _title_before(name, match.start())
            if season is None:
                # "Title S2 E05" / "Title Season 2 - 05"
                found = re.search(r"\b(?:s|season ?)(\d{1,2})$", title, re.I)
                if found:
                    season, title = int(found.group(1)), title[:found.start()].strip(" -")
            return {"season": 1 if season is None else season, "episode": episode, "title": title}
    if pinned:
        match = _BARE.search(re.sub(r"^(?:\[[^\]]*\][ ._-]*)+", "", name))
        if match:
            return {"season": 1, "episode": int(match.group(1)), "title": ""}
    return None

from time import time
from typing import Any, Dict, List, Optional, Union
from backend.helper.encrypt import decode_string
from fastapi import Depends, FastAPI, Query, Request, HTTPException
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import mimetypes
import secrets
import math
import os
from pathlib import Path

from pyrogram.enums import ChatMemberStatus

from backend.logger import LOGGER
from backend.config import Telegram
from backend.pyrofork import StreamBot, work_loads, multi_clients
from backend.helper.exceptions import InvalidHash, FIleNotFound
from backend.helper.custom_dl import ByteStreamer
from fastapi.middleware.cors import CORSMiddleware
from backend.helper.pyro import get_readable_time
from backend import StartTime, __version__, db
from backend.fastapi.auth import router as auth_router, require_login
from backend.helper.headers import content_disposition
from backend.fastapi.site import router as site_router

app = FastAPI()
class_cache = {}

# ---------------------------------------------------------------------------
# Frontend (built React app)
# ---------------------------------------------------------------------------
# The location is resolved from this file, not from the working directory, so
# it works however the process is started. Docker copies the Vite build to
# <repo>/static; a plain `npm run build` leaves it in <repo>/frontend/dist.
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _find_static_dir() -> Optional[Path]:
    candidates = []
    if os.getenv("STATIC_DIR"):
        candidates.append(Path(os.environ["STATIC_DIR"]))
    candidates += [_REPO_ROOT / "static", _REPO_ROOT / "frontend" / "dist"]
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return None


static_dir = _find_static_dir()
if static_dir is None:
    LOGGER.warning("Frontend build not found (looked for static/ and frontend/dist/). "
                   "The API works, but the website will not be served.")
elif (static_dir / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(static_dir / "assets")), name="assets")

# The frontend is served from this same origin, so browsers need no CORS. Only
# origins listed in CORS_ORIGINS are allowed (e.g. a separately hosted
# frontend). A wildcard together with credentials would let any website make
# requests that carry the login cookie, so it is deliberately not offered.
if Telegram.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=Telegram.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(auth_router)
app.include_router(site_router)


@app.exception_handler(InvalidHash)
async def invalid_hash_handler(request: Request, exc: InvalidHash):
    return JSONResponse(status_code=403, content={"detail": "Invalid hash"})


@app.exception_handler(FIleNotFound)
async def file_not_found_handler(request: Request, exc: FIleNotFound):
    return JSONResponse(status_code=404, content={"detail": "File not found"})


@app.get("/healthz", include_in_schema=False)
async def healthz():
    """Cheap liveness probe for the hosting platform (no Telegram/DB calls)."""
    return {"ok": True}


@app.get("/status", response_model=Dict[str, Any])
async def get_bot_workloads():
    """
    Server status: uptime, bot username and each bot's workload.
    """
    response = {
            "server_status": "running",
            "uptime": get_readable_time(time() - StartTime),
            "telegram_bot": "@" + (getattr(StreamBot, "username", None) or "unknown"),
            "connected_bots": len(multi_clients),
            "loads": dict(
                ("bot" + str(c + 1), l)
                for c, (_, l) in enumerate(
                    sorted(work_loads.items(), key=lambda x: x[1], reverse=True)
                )
            ),
            "version": __version__,
        }
    return response

@app.get("/is_member")
async def is_member(user_id: int, channel: int):
    try:
        member = await StreamBot.get_chat_member(channel, user_id)
        if member.status in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return {"is_member": True}
        else:
            return {"is_member": False}
    except Exception as e:
        return {"is_member": False}

@app.get("/watch/{tmdb_id}", include_in_schema=False)
async def watch(
    tmdb_id: int,
    season_number: Optional[int] = Query(None),
    episode_number: Optional[int] = Query(None)
):
    """
    Old player-page URL. The player now lives in the React app, so send the
    visitor to the movie / series page for this TMDB id.
    """
    details = await db.get_media_details(tmdb_id=tmdb_id)
    if not details:
        raise HTTPException(status_code=404, detail="Requested details not found")
    page = "ser" if details.get("type") == "tv" else "mov"
    return RedirectResponse(url=f"/{page}/{tmdb_id}", status_code=302)

@app.get("/api/tvshows", dependencies=[Depends(require_login)], response_model=dict)
async def get_sorted_tv_shows(
    sort_by: List[str] = Query(default=["rating:desc"], description="List of fields to sort by. Format: field:direction"),
    page: int = Query(default=1, ge=1, description="Page number to return"),
    page_size: int = Query(default=10, ge=1, le=100, description="Number of TV shows per page")
):
    try:
        sort_params = [tuple(param.split(":")) for param in sort_by]
        sorted_tv_shows = await db.sort_tv_shows(sort_params, page, page_size)
        return sorted_tv_shows
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/movies", dependencies=[Depends(require_login)], response_model=dict)
async def get_sorted_movies(
    sort_by: List[str] = Query(default=["rating:desc"], description="List of fields to sort by. Format: field:direction"),
    page: int = Query(default=1, ge=1, description="Page number to return"),
    page_size: int = Query(default=10, ge=1, le=100, description="Number of movies per page")
):
    try:
        sort_params = [tuple(param.split(":")) for param in sort_by]
        sorted_movies = await db.sort_movies(sort_params, page, page_size)
        return sorted_movies
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/id/{tmdb_id}", dependencies=[Depends(require_login)], response_model=dict)
async def get_media_details(
    tmdb_id: int,
    season_number: Optional[int] = Query(None),
    episode_number: Optional[int] = Query(None)
) -> Union[dict, None]:
    """
    FastAPI endpoint to get details of a document, specific season, or episode
    by TMDB ID, season number, and episode number.
    """
    details = await db.get_media_details(
        tmdb_id=tmdb_id,
        season_number=season_number,
        episode_number=episode_number
    )

    if not details:
        raise HTTPException(status_code=404, detail="Requested details not found")

    return details

@app.get("/api/similar/", dependencies=[Depends(require_login)])
async def get_similar_media(
    tmdb_id: int,
    media_type: str = Query(..., pattern="^(movie|tvshow)$"),
    page: int = Query(default=1, ge=1, description="Page number to return"),
    page_size: int = Query(default=10, ge=1, le=100, description="Number of similar media per page")
):
    """
    FastAPI endpoint to get similar movies or TV shows based on the parent tmdb_id, sorted by the number of genre matches and rating.
    """
    similar_media = await db.find_similar_media(tmdb_id=tmdb_id, media_type=media_type, page=page, page_size=page_size)
    return similar_media

@app.get("/api/search/", dependencies=[Depends(require_login)], response_model=dict)
async def search_documents_endpoint(
    query: str = Query(..., max_length=200, description="Search query string"),
    page: int = Query(default=1, ge=1, description="Page number to return"),
    page_size: int = Query(default=10, ge=1, le=100, description="Number of documents per page")
):
    """
    FastAPI endpoint to search documents by title across TV and Movie collections,
    with pagination and total count.
    """
    try:
        search_results = await db.search_documents(query=query, page=page, page_size=page_size)
        return search_results
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get('/dl/{id}/{name}')
async def stream_handler(request: Request, id: str, name: str):
    try:
        decoded_data = await decode_string(id)
        msg_id = int(decoded_data['msg_id'])
        chat_id = int(f"-100{decoded_data['chat_id']}")
        secure_hash = decoded_data['hash']
    except Exception:
        # Malformed / tampered link: a client error, not a server crash.
        raise HTTPException(status_code=400, detail="Invalid link")
    if not msg_id or not secure_hash:
        raise HTTPException(status_code=400, detail="Missing id or hash")
    return await media_streamer(request, chat_id, msg_id, secure_hash)

async def media_streamer(request: Request, chat_id: int, id: int, secure_hash: str):
    range_header = request.headers.get("Range", 0)
    if not work_loads:
        # Telegram clients are not initialised (yet).
        raise HTTPException(status_code=503, detail="Streaming is not ready yet. Please retry shortly.")
    index = min(work_loads, key=work_loads.get)
    faster_client = multi_clients[index]
    if Telegram.MULTI_CLIENT:
        LOGGER.debug(f"Client {index} is now serving {request.client.host}")
    if faster_client in class_cache:
        tg_connect = class_cache[faster_client]
        LOGGER.debug(f"Using cached ByteStreamer object for client {index}")
    else:
        LOGGER.debug(f"Creating new ByteStreamer object for client {index}")
        tg_connect = ByteStreamer(faster_client)
        class_cache[faster_client] = tg_connect
    LOGGER.debug("before calling get_file_properties")
    try:
        file_id = await tg_connect.get_file_properties(chat_id=chat_id, message_id=id)
    except (FIleNotFound, InvalidHash):
        raise
    except Exception as e:
        # Telegram refused (channel not reachable by this bot, flood wait, ...).
        # Log the real reason (it also reaches the log channel) instead of a bare 500.
        LOGGER.error(f"Could not read message {id} of chat {chat_id} from Telegram: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail="Could not read this file from Telegram. Please try again in a moment.")
    LOGGER.debug("after calling get_file_properties")
    if file_id.unique_id[:6] != secure_hash:
        LOGGER.debug(f"Invalid hash for message with ID {id}")
        raise InvalidHash
    file_size = file_id.file_size
    if range_header:
        try:
            from_bytes, until_bytes = range_header.replace("bytes=", "").split("-")
            from_bytes = int(from_bytes)
            until_bytes = int(until_bytes) if until_bytes else file_size - 1
        except ValueError:
            return StreamingResponse(
                content=(f"416: Range not satisfiable",),
                status_code=416,
                headers={"Content-Range": f"bytes */{file_size}"},
            )
    else:
        from_bytes = 0
        until_bytes = file_size - 1
    if (until_bytes > file_size) or (from_bytes < 0) or (until_bytes < from_bytes):
        return StreamingResponse(
            content=(f"416: Range not satisfiable",),
            status_code=416,
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    chunk_size = 1024 * 1024
    until_bytes = min(until_bytes, file_size - 1)

    offset = from_bytes - (from_bytes % chunk_size)
    first_part_cut = from_bytes - offset
    last_part_cut = until_bytes % chunk_size + 1

    req_length = until_bytes - from_bytes + 1
    part_count = math.ceil(until_bytes / chunk_size) - math.floor(offset / chunk_size)
    body = tg_connect.yield_file(
    file_id, index, offset, first_part_cut, last_part_cut, part_count, chunk_size
)
    mime_type = file_id.mime_type
    file_name = file_id.file_name
    disposition = "inline"

    if mime_type:
        if not file_name:
            try:
                file_name = f"{secrets.token_hex(2)}.{mime_type.split('/')[1]}"
            except (IndexError, AttributeError):
                file_name = f"{secrets.token_hex(2)}.unknown"
    else:
        if file_name:
            mime_type = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
        else:
            mime_type = "application/octet-stream"
            file_name = f"{secrets.token_hex(2)}.unknown"

    LOGGER.info(f"{mime_type}, {file_name}, {disposition}")
    return StreamingResponse(

        status_code=206 if range_header else 200,
        content=body,
        headers={
            "Content-Type": f"{mime_type}",
            "Content-Range": f"bytes {from_bytes}-{until_bytes}/{file_size}",
            "Content-Length": str(req_length),
            "Content-Disposition": content_disposition(disposition, file_name),
            "Accept-Ranges": "bytes",
        },
    )

# Catch-all route for React Router. It must stay the LAST route.
@app.get("/{path:path}", include_in_schema=False)
async def serve_react_app(path: str):
    """Serve the React app: real files from the build, else index.html so that
    client-side routes (/mov/123, /login, ...) work on direct visits/refresh."""
    # Don't interfere with API routes
    if path.startswith("api/") or path.startswith("dl/"):
        raise HTTPException(status_code=404, detail="Not found")

    if static_dir is None:
        return JSONResponse(
            status_code=503,
            content={"message": "Frontend not built yet. Run `npm run build` in frontend/ (the Docker image does this automatically)."},
        )

    if path:
        candidate = (static_dir / path).resolve()
        # is_relative_to blocks "../" path traversal out of the build folder.
        if candidate.is_file() and candidate.is_relative_to(static_dir):
            return FileResponse(str(candidate))

    # no-cache so a new deploy's index.html (which points at new hashed
    # assets) is picked up immediately.
    return FileResponse(str(static_dir / "index.html"), headers={"Cache-Control": "no-cache"})

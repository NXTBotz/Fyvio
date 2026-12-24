"""Login protected by Google reCAPTCHA v2 (checkbox), verified on the server.

Flow
----
1. The login page renders the reCAPTCHA v2 widget (site key from
   ``GET /api/auth/config``) and sends ``email``, ``password`` and the widget
   token to ``POST /api/auth/login``.
2. The server verifies the token with Google (``siteverify``) *before* it looks
   at the password. No valid captcha -> no password check.
3. The password is then checked against Firebase Auth (REST API) and, on
   success, the server sets a signed, HttpOnly session cookie.

The browser never signs in to Firebase directly for login, so the captcha
cannot be skipped by calling Firebase's API by hand. Each reCAPTCHA token is
single-use: the frontend must reset the widget after every attempt.
"""
import secrets
import time
from typing import Optional

import httpx
import jwt
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend import db
from backend.config import Telegram
from backend.logger import LOGGER

RECAPTCHA_VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"
FIREBASE_SIGN_IN_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"

COOKIE_NAME = "fyvio_session"
FIREBASE_SIGN_UP_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signUp"
FIREBASE_UPDATE_URL = "https://identitytoolkit.googleapis.com/v1/accounts:update"
FIRESTORE_USER_URL = (
    "https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/Users/{uid}"
)
_JWT_ALGORITHM = "HS256"
_HTTP_TIMEOUT = 10  # seconds, for calls to Google / Firebase

# Firebase error codes that simply mean "wrong credentials". They are all
# reported to the user with the same message so the response does not reveal
# whether an email address has an account.
_CREDENTIAL_ERRORS = {
    "INVALID_LOGIN_CREDENTIALS",
    "EMAIL_NOT_FOUND",
    "INVALID_PASSWORD",
    "INVALID_EMAIL",
    "MISSING_PASSWORD",
    "MISSING_EMAIL",
}

if Telegram.SESSION_SECRET:
    _SESSION_SECRET = Telegram.SESSION_SECRET
    if len(_SESSION_SECRET) < 32:
        LOGGER.warning("SESSION_SECRET is shorter than 32 characters; use a long random value.")
else:
    _SESSION_SECRET = secrets.token_urlsafe(48)
    LOGGER.warning(
        "SESSION_SECRET is not set: using a random secret for this process. "
        "Logins will be invalidated on every restart. Set SESSION_SECRET."
    )

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=1024)
    captcha_token: str = Field(..., min_length=1, max_length=8192)


class RegisterRequest(LoginRequest):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)


class ProfileRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)


class PasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=1024)
    new_password: str = Field(..., min_length=6, max_length=1024)


# --------------------------------------------------------------------------
# reCAPTCHA
# --------------------------------------------------------------------------
async def verify_recaptcha(token: str, remote_ip: Optional[str] = None) -> bool:
    """Return True only if Google confirms the reCAPTCHA v2 token is valid.

    Fails closed: if the secret key is missing or Google can't be reached, the
    login is refused (HTTP 503 / 502) rather than let through.
    """
    secret = Telegram.RECAPTCHA_SECRET_KEY
    if not secret:
        LOGGER.error("RECAPTCHA_SECRET_KEY is not set; refusing logins.")
        raise HTTPException(status_code=503, detail="Login is temporarily unavailable.")

    form = {"secret": secret, "response": token}
    if remote_ip:
        form["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            resp = await client.post(RECAPTCHA_VERIFY_URL, data=form)
            resp.raise_for_status()
            payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        LOGGER.error(f"reCAPTCHA verification request failed: {exc!r}")
        raise HTTPException(status_code=502, detail="Could not verify the captcha. Please try again.")

    if payload.get("success") is True:
        return True

    codes = payload.get("error-codes") or []
    # These two mean the *server* is misconfigured, not that the user failed.
    if "invalid-input-secret" in codes or "missing-input-secret" in codes:
        LOGGER.error(f"reCAPTCHA secret key rejected by Google: {codes}")
        raise HTTPException(status_code=503, detail="Login is temporarily unavailable.")
    LOGGER.info(f"reCAPTCHA token rejected: {codes}")
    return False


# --------------------------------------------------------------------------
# Firebase password check
# --------------------------------------------------------------------------
async def firebase_sign_in(email: str, password: str) -> dict:
    """Check email/password with Firebase Auth. Returns {'uid', 'email', 'id_token'}."""
    api_key = Telegram.FIREBASE_API_KEY
    if not api_key:
        LOGGER.error("FIREBASE_API_KEY is not set; refusing logins.")
        raise HTTPException(status_code=503, detail="Login is temporarily unavailable.")

    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            resp = await client.post(
                FIREBASE_SIGN_IN_URL,
                params={"key": api_key},
                json={"email": email, "password": password, "returnSecureToken": True},
            )
    except httpx.HTTPError as exc:
        LOGGER.error(f"Firebase sign-in request failed: {exc!r}")
        raise HTTPException(status_code=502, detail="Could not reach the sign-in service. Please try again.")

    if resp.status_code == 200:
        data = resp.json()
        return {"uid": data.get("localId"), "email": data.get("email") or email,
                "id_token": data.get("idToken")}

    try:
        message = (resp.json().get("error") or {}).get("message") or ""
    except ValueError:
        message = ""
    code = message.split(":")[0].strip()

    if code in _CREDENTIAL_ERRORS:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if code == "USER_DISABLED":
        raise HTTPException(status_code=403, detail="This account has been disabled.")
    if code.startswith("TOO_MANY_ATTEMPTS"):
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait a few minutes and try again.")

    # Anything else (bad API key, email/password sign-in disabled in the
    # Firebase console, ...) is a server-side configuration problem.
    LOGGER.error(f"Unexpected Firebase sign-in error (HTTP {resp.status_code}): {message or resp.text[:200]}")
    raise HTTPException(status_code=503, detail="Login is temporarily unavailable.")


# --------------------------------------------------------------------------
# Firebase sign-up
# --------------------------------------------------------------------------
async def firebase_sign_up(email: str, password: str, first_name: str, last_name: str) -> None:
    """Create the Firebase Auth account, then save the name in Firestore (Users/<uid>)."""
    api_key = Telegram.FIREBASE_API_KEY
    if not api_key:
        LOGGER.error("FIREBASE_API_KEY is not set; refusing sign-ups.")
        raise HTTPException(status_code=503, detail="Sign-up is temporarily unavailable.")

    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            resp = await client.post(
                FIREBASE_SIGN_UP_URL,
                params={"key": api_key},
                json={"email": email, "password": password, "returnSecureToken": True},
            )
    except httpx.HTTPError as exc:
        LOGGER.error(f"Firebase sign-up request failed: {exc!r}")
        raise HTTPException(status_code=502, detail="Could not reach the sign-up service. Please try again.")

    if resp.status_code != 200:
        try:
            message = (resp.json().get("error") or {}).get("message") or ""
        except ValueError:
            message = ""
        code = message.split(":")[0].strip()
        if code == "EMAIL_EXISTS":
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        if code == "WEAK_PASSWORD":
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
        if code == "INVALID_EMAIL":
            raise HTTPException(status_code=400, detail="Enter a valid email address.")
        if code.startswith("TOO_MANY_ATTEMPTS"):
            raise HTTPException(status_code=429, detail="Too many attempts. Please try again later.")
        LOGGER.error(f"Unexpected Firebase sign-up error (HTTP {resp.status_code}): {message or resp.text[:200]}")
        raise HTTPException(status_code=503, detail="Sign-up is temporarily unavailable.")

    # The account exists now, so a failed profile save must not report failure.
    try:
        await save_profile(resp.json()["localId"], first_name, last_name)
    except Exception as exc:
        LOGGER.warning(f"Account created, but the name was not saved: {type(exc).__name__}: {exc}")
    try:
        data = resp.json()
        profile = {"email": email, "firstName": first_name, "lastName": last_name}
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            saved = await client.patch(
                FIRESTORE_USER_URL.format(project=Telegram.FIREBASE_PROJECT_ID, uid=data["localId"]),
                headers={"Authorization": f"Bearer {data['idToken']}"},
                json={"fields": {key: {"stringValue": value} for key, value in profile.items()}},
            )
            saved.raise_for_status()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        LOGGER.warning(f"Account created, but the profile was not saved: {type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------
# Profile (the name is kept in MongoDB, keyed by the Firebase user id)
# --------------------------------------------------------------------------
async def save_profile(uid: str, first_name: str, last_name: str) -> None:
    await db.set_profile(uid, first_name, last_name)


async def import_profile(user: dict) -> None:
    """Accounts made before this: copy the name saved in Firestore, once. Never raises."""
    try:
        if await db.get_profile(user["uid"]):
            return
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            resp = await client.get(
                FIRESTORE_USER_URL.format(project=Telegram.FIREBASE_PROJECT_ID, uid=user["uid"]),
                headers={"Authorization": f"Bearer {user['id_token']}"},
            )
        if resp.status_code == 200:
            fields = resp.json().get("fields") or {}
            first = (fields.get("firstName") or {}).get("stringValue", "")
            last = (fields.get("lastName") or {}).get("stringValue", "")
            if first or last:
                await save_profile(user["uid"], first, last)
    except Exception as exc:
        LOGGER.warning(f"Could not import the saved name: {type(exc).__name__}: {exc}")


async def firebase_change_password(email: str, current: str, new: str) -> None:
    try:
        user = await firebase_sign_in(email, current)
    except HTTPException as exc:
        if exc.status_code == 401:  # 400, so the page does not treat it as "logged out"
            raise HTTPException(status_code=400, detail="Current password is wrong.")
        raise
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            resp = await client.post(
                FIREBASE_UPDATE_URL,
                params={"key": Telegram.FIREBASE_API_KEY},
                json={"idToken": user["id_token"], "password": new, "returnSecureToken": False},
            )
    except httpx.HTTPError as exc:
        LOGGER.error(f"Firebase password change failed: {exc!r}")
        raise HTTPException(status_code=502, detail="Could not reach the sign-in service. Please try again.")
    if resp.status_code != 200:
        if "WEAK_PASSWORD" in resp.text:
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
        LOGGER.error(f"Unexpected password change error (HTTP {resp.status_code}): {resp.text[:200]}")
        raise HTTPException(status_code=503, detail="Could not change the password right now.")


# --------------------------------------------------------------------------
# Session cookie
# --------------------------------------------------------------------------
def _session_ttl_seconds() -> int:
    return max(1, Telegram.SESSION_TTL_DAYS) * 86400


def create_session_token(uid: str, email: str) -> str:
    now = int(time.time())
    claims = {"sub": uid, "email": email, "iat": now, "exp": now + _session_ttl_seconds()}
    return jwt.encode(claims, _SESSION_SECRET, algorithm=_JWT_ALGORITHM)


def read_session_token(token: Optional[str]) -> Optional[dict]:
    """Return {'uid', 'email'} for a valid, unexpired session token, else None."""
    if not token:
        return None
    try:
        claims = jwt.decode(token, _SESSION_SECRET, algorithms=[_JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    return {"uid": claims.get("sub"), "email": claims.get("email")}


def get_session(request: Request) -> Optional[dict]:
    """Current logged-in user from the cookie, or None. Use this to protect routes."""
    return read_session_token(request.cookies.get(COOKIE_NAME))


def require_login(request: Request) -> dict:
    """FastAPI dependency: only signed-in visitors may call the route (else 401).

    The website's pages are guarded in the browser, but that is only a courtesy:
    this is what actually keeps the library data away from visitors who are not logged in.
    """
    session = get_session(request)
    if not session:
        raise HTTPException(status_code=401, detail="Please log in.", headers={"Cache-Control": "no-store"})
    return session


def _is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or forwarded == "https"


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@router.get("/config")
async def auth_config(response: Response):
    """Public settings the login page needs (the reCAPTCHA *site* key)."""
    response.headers["Cache-Control"] = "no-store"
    return {"recaptcha_site_key": Telegram.RECAPTCHA_SITE_KEY or None}


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    client_ip = request.client.host if request.client else None

    # 1) Captcha first: without a valid token the password is never checked.
    if not await verify_recaptcha(body.captcha_token, client_ip):
        raise HTTPException(status_code=400, detail="Captcha verification failed. Please try again.")

    # 2) Then the credentials.
    user = await firebase_sign_in(body.email.strip(), body.password)
    await import_profile(user)

    # 3) Signed, HttpOnly session cookie.
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(user["uid"], user["email"]),
        max_age=_session_ttl_seconds(),
        httponly=True,
        secure=_is_https(request),
        samesite="lax",
        path="/",
    )
    return {"authenticated": True, "user": {"email": user["email"]}}


@router.post("/register")
async def register(body: RegisterRequest, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    client_ip = request.client.host if request.client else None

    if not await verify_recaptcha(body.captcha_token, client_ip):
        raise HTTPException(status_code=400, detail="Captcha verification failed. Please try again.")

    await firebase_sign_up(body.email.strip(), body.password, body.first_name.strip(), body.last_name.strip())
    return {"registered": True}


@router.get("/me")
async def me(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    session = get_session(request)
    if not session:
        return {"authenticated": False, "user": None}
    try:
        profile = await db.get_profile(session["uid"]) or {}
    except Exception as exc:  # a database hiccup must not sign anyone out
        LOGGER.warning(f"Could not read the profile: {type(exc).__name__}: {exc}")
        profile = {}
    return {"authenticated": True, "user": {
        "email": session["email"],
        "first_name": profile.get("first_name", ""),
        "last_name": profile.get("last_name", ""),
    }}


@router.patch("/profile")
async def update_profile(body: ProfileRequest, request: Request):
    session = require_login(request)
    first, last = body.first_name.strip(), body.last_name.strip()
    if not first or not last:
        raise HTTPException(status_code=400, detail="Enter your first and last name.")
    await save_profile(session["uid"], first, last)
    return {"updated": True}


@router.post("/password")
async def change_password(body: PasswordRequest, request: Request):
    session = require_login(request)
    await firebase_change_password(session["email"], body.current_password, body.new_password)
    return {"updated": True}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"authenticated": False}

"""Local JSON endpoints with server-side limits and owner-scoped access."""

import ipaddress
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

from threatlens import __version__
from threatlens.core.config import VERSION
from threatlens.core.detector import IOCType, normalize_ioc
from threatlens.core.providers.manager import REGISTRY
from threatlens.core.security import sensitive_url
from threatlens.db.inputs import delete_input, list_inputs, save_input
from threatlens.services.identity import (
    GUEST_LIFETIME,
    SESSION_LIFETIME,
    Identity,
    QuotaExceeded,
    SignInFailed,
    SignInThrottled,
    UsernameTaken,
)
from threatlens.services.scans import QueueFull

router = APIRouter(prefix="/api")
BROWSER = "tl_browser"
SESSION = "tl_session"


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Payload):
    username: StrictStr = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,39}$")
    password: StrictStr = Field(min_length=8, max_length=128)


class ScanInput(Payload):
    ioc: StrictStr = Field(min_length=1, max_length=8192)
    refresh: StrictBool = False


class PersonalInput(Payload):
    kind: Literal["asset", "apn", "critical", "internal", "cloud", "ioc"]
    value: StrictStr = Field(min_length=1, max_length=8192)
    label: StrictStr = Field(min_length=1, max_length=100)
    notes: StrictStr = Field(default="", max_length=500)
    protect: StrictBool = True
    external_lookup: StrictBool = False
    country_code: StrictStr = Field(default="", pattern=r"^([a-zA-Z]{2})?$")
    isp: StrictStr = Field(default="", max_length=100)

    def validated(self):
        item = self.model_dump()
        for field in ("value", "label", "notes", "isp"):
            item[field] = item[field].strip()
        item["country_code"] = item["country_code"].upper()
        if not item["label"]:
            raise HTTPException(422, "A label is required.")
        try:
            if self.kind == "ioc":
                ioc, kind = normalize_ioc(item["value"])
                if kind == IOCType.URL and sensitive_url(ioc):
                    raise ValueError
                item.update(value=ioc, protect=False, external_lookup=True)
            else:
                network = ipaddress.ip_network(item["value"], strict=True)
                item["value"] = str(network)
        except (ValueError, UnicodeError):
            raise HTTPException(422, "Invalid indicator or network.") from None
        return item


def set_cookie(request, response, key, value, lifetime):
    response.set_cookie(
        key,
        value,
        max_age=lifetime,
        path="/",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )


def identify(request: Request, response: Response):
    submitting = request.method == "POST" and request.url.path == "/api/scans"
    if submitting and not (request.cookies.get(BROWSER) or request.cookies.get(SESSION)):
        raise HTTPException(401, "Initialize your browser session first.")
    actor, browser = request.app.state.scans.accounts.identify(
        request.cookies.get(BROWSER),
        request.cookies.get(SESSION),
        request.client.host if request.client else None,
    )
    if browser:
        set_cookie(request, response, BROWSER, browser, GUEST_LIFETIME)
        # A browser must return its issued cookie before any free work starts.
        if submitting and not actor.user_id:
            raise HTTPException(401, "Initialize your browser session first.")
    # A stale tab must never submit a private IOC without its account's rules.
    if submitting:
        expected = request.headers.get("X-ThreatLens-Account")
        if expected is not None and expected != (actor.username or ""):
            raise HTTPException(401, "Account changed. Check the current session.")
    return actor


Actor = Annotated[Identity, Depends(identify)]


def signed_in(actor: Actor):
    if not actor.user_id:
        raise HTTPException(401, "Sign in to manage inputs.")
    return actor


User = Annotated[Identity, Depends(signed_in)]


@router.get("/session")
def session(actor: Actor):
    return actor.public()


def authenticate(request, response, body, actor, register):
    if actor.user_id:
        raise HTTPException(409, "Sign out before switching accounts.")
    accounts = request.app.state.scans.accounts
    try:
        user, token = accounts.authenticate(
            actor,
            body.username,
            body.password,
            register=register,
        )
    except SignInFailed:
        raise HTTPException(401, "Invalid username or password.") from None
    except UsernameTaken:
        raise HTTPException(409, "Username already in use.") from None
    except SignInThrottled:
        raise HTTPException(429, "Too many sign-in attempts. Try later.") from None
    set_cookie(request, response, SESSION, token, SESSION_LIFETIME)
    return user.public()


@router.post("/auth/register", status_code=201)
def register(request: Request, response: Response, body: Credentials, actor: Actor):
    return authenticate(request, response, body, actor, True)


@router.post("/auth/login")
def login(request: Request, response: Response, body: Credentials, actor: Actor):
    return authenticate(request, response, body, actor, False)


@router.post("/auth/logout")
def logout(request: Request, response: Response, actor: Actor):
    request.app.state.scans.accounts.logout(request.cookies.get(SESSION))
    response.delete_cookie(SESSION, path="/", httponly=True, samesite="strict")
    return Identity(actor.guest, actor.used).public()


@router.get("/inputs")
def inputs(request: Request, actor: User):
    return list_inputs(request.app.state.scans.history, actor.user_id)


def write_input(request, actor, body, entry_id=None):
    item = body.validated()
    try:
        saved = save_input(request.app.state.scans.history, actor.user_id, item, entry_id)
    except ValueError:
        raise HTTPException(409, "This indicator or range already exists.") from None
    if not saved:
        raise HTTPException(404, "Input not found.")
    return saved


@router.post("/inputs", status_code=201)
def create_input(request: Request, actor: User, body: PersonalInput):
    return write_input(request, actor, body)


@router.put("/inputs/{entry_id}")
def edit_input(request: Request, actor: User, entry_id: str, body: PersonalInput):
    return write_input(request, actor, body, entry_id)


@router.delete("/inputs/{entry_id}", status_code=204)
def remove_input(request: Request, actor: User, entry_id: str):
    if not delete_input(request.app.state.scans.history, actor.user_id, entry_id):
        raise HTTPException(404, "Input not found.")


@router.get("/health")
def health():
    return {"status": "ok", "version": __version__, "engine_version": VERSION}


@router.get("/providers")
def providers(request: Request):
    config = request.app.state.scans.config
    return [
        {
            "id": key,
            "name": provider.name,
            "configured": bool(config.keys.get(key)),
            "supported_types": sorted(item.value for item in provider.SUPPORTED_TYPES),
        }
        for key, provider in REGISTRY.items()
    ]


@router.post("/scans", status_code=202)
def create_scan(body: ScanInput, request: Request, actor: Actor):
    if body.refresh:
        raise HTTPException(422, "Forced refresh is disabled during shared caching.")
    try:
        return request.app.state.scans.submit(body.ioc, actor)
    except QuotaExceeded:
        raise HTTPException(401, "Sign in to continue scanning.") from None
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    except QueueFull:
        raise HTTPException(429, "The scan queue is full. Try again shortly.") from None


@router.get("/scans")
def list_scans(
    request: Request,
    actor: Actor,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1_000_000),
    q: str = Query("", max_length=8192),
):
    return request.app.state.scans.history.list(actor.owner, limit, offset, q.strip())


@router.get("/scans/{scan_id}")
def get_scan(scan_id: str, request: Request, actor: Actor):
    result = request.app.state.scans.history.get(scan_id, actor.owner)
    if result is None:
        raise HTTPException(404, "Scan not found.")
    return result


@router.get("/scans/{scan_id}/export")
def export_scan(
    scan_id: str, request: Request, actor: Actor, format: Literal["json", "txt"] = "json"
):
    try:
        content = request.app.state.scans.history.export(scan_id, actor.owner, format)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    if content is None:
        raise HTTPException(404, "Scan not found.")
    return Response(
        content=content,
        media_type="application/json" if format == "json" else "text/plain",
        headers={"Content-Disposition": f'attachment; filename="threatlens-{scan_id}.{format}"'},
    )

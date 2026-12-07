"""Bounded, non-persistent OSRM proxy; independent of pharmacy search and PostgreSQL."""

import asyncio
from contextvars import ContextVar
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import logging
import math
from threading import Lock
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.config import osrm_base_url

router = APIRouter(prefix="/api/routes", tags=["routes"])
MAX_DISTANCE_M = 100_000
MAX_RESPONSE_BYTES = 1_000_000
MAX_POINTS = 20_000
USER_AGENT = "NightPharmacyFinder/0.1 (university demo)"
_private_request = ContextVar("private_osrm_request", default=False)


class _HidePrivateHttpLogs(logging.Filter):
    def filter(self, record):
        return not _private_request.get()


# httpx2/httpcore2 log full outbound URLs at INFO/DEBUG. Suppress these records
# only in the OSRM context, including when application logging is set to DEBUG.
for _name in ("httpx2", "httpcore2.connection", "httpcore2.http11", "httpcore2.http2",
              "httpcore2.proxy", "httpcore2.socks"):
    logging.getLogger(_name).addFilter(_HidePrivateHttpLogs())


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latitude: Annotated[float, Field(strict=True, ge=20, le=37, allow_inf_nan=False)]
    longitude: Annotated[float, Field(strict=True, ge=-18, le=0, allow_inf_nan=False)]


class RouteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: Point
    destination: Point


class Geometry(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]


class RouteFound(BaseModel):
    status: Literal["ok"] = "ok"
    profile: Literal["driving"] = "driving"
    distance_m: float
    duration_s: float
    geometry: Geometry


class NoRoute(BaseModel):
    status: Literal["no_route"] = "no_route"
    profile: Literal["driving"] = "driving"
    distance_m: None = None
    duration_s: None = None
    geometry: None = None


def failure(status, code, retry_after=None):
    headers = {"Cache-Control": "no-store"}
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return HTTPException(status_code=status, detail={"code": code, "message": "Trajet indisponible."}, headers=headers)


def separation_m(value: RouteInput):
    a, b = value.origin, value.destination
    p1, p2 = math.radians(a.latitude), math.radians(b.latitude)
    h = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(b.longitude-a.longitude)/2)**2
    return 2 * 6_371_008.8 * math.asin(math.sqrt(min(1, h)))


def retry_seconds(value):
    try:
        if value and value.strip().isdigit():
            return max(1, int(value))
        date = parsedate_to_datetime(value)
        return max(1, math.ceil((date - datetime.now(timezone.utc)).total_seconds()))
    except (ValueError, TypeError, OverflowError):
        return 1


class Limiter:
    """One process, all clients: no burst, no queue, one in-flight request."""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = Lock()
        self.next_start = float("-inf")
        self.busy = False

    def enter(self):
        with self.lock:
            now = self.clock()
            if self.busy or now < self.next_start:
                raise failure(429, "rate_limited", max(1, math.ceil(self.next_start-now)))
            self.next_start = now + 1
            self.busy = True

    def cooldown(self, seconds):
        with self.lock:
            self.next_start = max(self.next_start, self.clock() + seconds)

    def leave(self):
        with self.lock:
            self.busy = False


def _client():
    return httpx2.AsyncClient(timeout=httpx2.Timeout(3, connect=1), follow_redirects=False, trust_env=False)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate_result(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid response")
    if data.get("code") in ("NoRoute", "NoSegment"):
        return NoRoute()
    routes = data.get("routes")
    if data.get("code") != "Ok" or not isinstance(routes, list) or not routes:
        raise ValueError("Invalid response")
    route = routes[0]
    if not isinstance(route, dict) or not _number(route.get("distance")) or not _number(route.get("duration")):
        raise ValueError("Invalid metrics")
    geometry = route.get("geometry")
    points = geometry.get("coordinates") if isinstance(geometry, dict) else None
    if not isinstance(geometry, dict) or geometry.get("type") != "LineString" or not isinstance(points, list) or not 2 <= len(points) <= MAX_POINTS:
        raise ValueError("Invalid geometry")
    for point in points:
        if not isinstance(point, list) or len(point) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) for v in point):
            raise ValueError("Invalid geometry")
        if abs(point[0]) > 180 or abs(point[1]) > 90:
            raise ValueError("Invalid geometry")
    return RouteFound(distance_m=route["distance"], duration_s=route["duration"], geometry=Geometry(coordinates=points))


class RouteService:
    def __init__(self, client_factory=_client, limiter=None, deadline=3):
        self.client_factory = client_factory
        self.limiter = limiter if limiter is not None else Limiter()
        self.deadline = deadline

    async def route(self, value: RouteInput):
        base = osrm_base_url()
        try:
            parts = urlsplit(base)
            if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
                raise ValueError("Invalid configuration")
        except ValueError:
            raise failure(503, "unavailable") from None
        self.limiter.enter()
        token = _private_request.set(True)
        try:
            a, b = value.origin, value.destination
            url = f"{base}/route/v1/driving/{a.longitude},{a.latitude};{b.longitude},{b.latitude}"
            params = {"geometries": "geojson", "overview": "simplified", "steps": "false",
                      "alternatives": "false", "generate_hints": "false"}
            async with asyncio.timeout(self.deadline):
                async with self.client_factory() as client:
                    async with client.stream("GET", url, params=params, headers={"User-Agent": USER_AGENT}) as response:
                        if response.status_code == 429:
                            seconds = retry_seconds(response.headers.get("Retry-After"))
                            self.limiter.cooldown(seconds)
                            raise failure(429, "rate_limited", seconds)
                        if response.status_code not in (200, 400):
                            raise failure(503, "unavailable")
                        raw = bytearray()
                        async for chunk in response.aiter_bytes():
                            raw.extend(chunk)
                            if len(raw) > MAX_RESPONSE_BYTES:
                                raise failure(502, "invalid_response")
                        data = json.loads(raw)
                        return validate_result(data)
        except HTTPException:
            raise
        except (TimeoutError, httpx2.TimeoutException):
            raise failure(504, "timeout") from None
        except httpx2.HTTPError:
            raise failure(503, "unavailable") from None
        except Exception:
            # No URL, input, response body, exception text, traceback, or coordinates.
            raise failure(502, "invalid_response") from None
        finally:
            _private_request.reset(token)
            self.limiter.leave()


_service = RouteService()


def get_route_service():
    return _service


@router.post("/driving", response_model=RouteFound | NoRoute)
async def driving(request: Request, response: Response, service: Annotated[RouteService, Depends(get_route_service)]):
    response.headers["Cache-Control"] = "no-store"
    try:
        if request.url.query or request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise ValueError("Invalid input")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 4096:
                raise ValueError("Invalid input")
        value = RouteInput.model_validate_json(body)
        if separation_m(value) > MAX_DISTANCE_M:
            raise ValueError("Out of area")
    except (ValueError, ValidationError):
        # FastAPI's default 422 includes input values; this endpoint must not echo them.
        raise failure(422, "invalid_request") from None
    return await service.route(value)

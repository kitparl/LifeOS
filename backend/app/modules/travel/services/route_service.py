"""Routes: Google routing through the gateway with a straight-line fallback, plus user-drawn routes (spec §13, §15).

A trip route is computed only when the user asks (never on map movement). Its `stops_fingerprint`
makes it "stale" as soon as stop order, a stop or the mode changes; the UI then offers Recalculate.
"""

from __future__ import annotations

import logging
from itertools import pairwise

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, get_or_404
from app.modules.travel.geo import decode_polyline, elevation_gain_loss, encode_polyline, path_length_m
from app.modules.travel.itinerary import Stop, stops_fingerprint
from app.modules.travel.maps.errors import MapsError
from app.modules.travel.maps.gateway import MapsGateway
from app.modules.travel.maps.types import Feature, RouteLeg, RouteResult, Sku, TravelMode
from app.modules.travel.models import TravelRoute, TravelRouteWaypoint
from app.modules.travel.repository.adventures import AdventureRepository
from app.modules.travel.repository.routes import RouteRepository
from app.modules.travel.repository.trips import TripRepository
from app.modules.travel.schemas.routes import RouteDetail, RouteDraw, RouteOut
from app.modules.travel.services.trip_service import TripService

logger = logging.getLogger(__name__)

PARTIAL_ROUTE = "partial_route"  # fallback_reason: some legs have no Google route and are straight lines
MAX_ELEVATION_SAMPLES = 256  # Elevation API limit per request
ELEVATION_PATH_POINTS = 200  # keeps the encoded path well inside the URL limit
MAX_ROUTE_STOPS = 27  # origin + destination + Google's 25 intermediates
OFF_ROAD_MIN_M = 30  # a smaller gap between a stop and its road point is just map noise
WALK_SPEED_MPS = 1.4  # ~5 km/h
NOT_FOUND = "Route not found"


def straight_line(stops: list[Stop]) -> RouteResult:
    points = [(s.lat, s.lng) for s in stops]
    return RouteResult(distance_m=round(path_length_m(points), 1), duration_s=None, polyline=encode_polyline(points))


class RouteService:
    def __init__(self, db: AsyncSession):
        self.repo = RouteRepository(db)
        self.trips = TripService(db)
        self.trip_repo = TripRepository(db)
        self.adventures = AdventureRepository(db)
        self.gateway = MapsGateway(db)

    async def compute_trip_route(self, user_id: str, trip_id: str, mode: str) -> RouteOut:
        trip, stops = await self.trips.stops(user_id, trip_id)
        if len(stops) < 2:
            raise BadRequestError("Add at least two stops with places to draw a route")
        if len(stops) > MAX_ROUTE_STOPS:
            raise BadRequestError(f"A route can have at most {MAX_ROUTE_STOPS} stops")
        travel_mode = TravelMode(mode)
        points = [(s.lat, s.lng) for s in stops]
        fallback_reason: str | None = None
        if travel_mode is TravelMode.TRANSIT and len(stops) > 2:
            # Google transit routing has no intermediate stops.
            result, fallback_reason = straight_line(stops), "transit_multi_stop"
        else:
            try:
                result = await self._google_route(user_id, points, travel_mode)
            except MapsError as exc:
                logger.warning("Google route failed (%s): %s", exc.code, exc)
                result, fallback_reason = await self._per_leg_fallback(user_id, stops, points, travel_mode, exc)

        route = await self.repo.for_trip(trip.id)
        if route is None:
            route = await self.repo.add(
                TravelRoute(user_id=user_id, trip_id=trip.id, name=trip.name, source="straight_line", polyline="")
            )
        route.name = trip.name
        has_road = fallback_reason in (None, PARTIAL_ROUTE)  # a partial route still has real Google road legs
        route.source = "google" if has_road else "straight_line"
        route.mode = travel_mode.value
        legs = _road_legs(result, stops, travel_mode) if has_road else None
        walked_m, walked_s = _walk_totals(legs)
        route.distance_m = round(result.distance_m + walked_m, 1)
        route.duration_s = None if result.duration_s is None else result.duration_s + walked_s
        route.polyline = result.polyline
        route.fallback_reason = fallback_reason
        route.legs = legs
        route.stops_fingerprint = stops_fingerprint(stops, travel_mode.value)
        await self.repo.replace_waypoints(
            route.id,
            [
                TravelRouteWaypoint(
                    route_id=route.id, position=i, lat=s.lat, lng=s.lng, name=s.name, place_id=s.place_id
                )
                for i, s in enumerate(stops)
            ],
        )
        return RouteOut.model_validate(await self.repo.flush_refresh(route))

    async def _google_route(self, user_id: str, points: list[tuple[float, float]], mode: TravelMode) -> RouteResult:
        return await self.gateway.call(user_id, Sku.ROUTES, Feature.TRIP_ROUTE, lambda p: p.compute_route(points, mode))

    async def _per_leg_fallback(
        self, user_id: str, stops: list[Stop], points: list[tuple[float, float]], mode: TravelMode, exc: MapsError
    ) -> tuple[RouteResult, str]:
        """Google refused the whole trip (e.g. one stop has no road for this mode): route each leg on its own.

        Only a "no route" style failure is retried per leg; key, quota, timeout and cost-protection errors
        would just repeat. Legs Google cannot route become straight lines; if none can, the whole route is one.
        """
        if exc.code != "provider_unavailable" or len(stops) < 3:
            return straight_line(stops), exc.code
        legs: list[RouteLeg] = []
        for a, b in pairwise(points):
            try:
                legs.append((await self._google_route(user_id, [a, b], mode)).legs[0])
            except (MapsError, IndexError):
                legs.append(_straight_leg(a, b))
        if all(leg.polyline == encode_polyline([a, b]) for leg, (a, b) in zip(legs, pairwise(points), strict=True)):
            return straight_line(stops), exc.code
        path = [pt for leg in legs for pt in decode_polyline(leg.polyline)]
        durations = [leg.duration_s for leg in legs]
        result = RouteResult(
            distance_m=sum(leg.distance_m for leg in legs),
            duration_s=None if None in durations else sum(durations),
            polyline=encode_polyline(path),
            legs=tuple(legs),
        )
        return result, PARTIAL_ROUTE

    async def save_drawn(self, user_id: str, data: RouteDraw) -> RouteDetail:
        if data.trip_id:
            get_or_404(await self.trip_repo.get(user_id, data.trip_id), "Trip not found")
        if data.adventure_id:
            get_or_404(await self.adventures.get(user_id, data.adventure_id), "Adventure not found")
        points = [(lat, lng) for lat, lng in data.points]
        route = await self.repo.add(
            TravelRoute(
                user_id=user_id,
                trip_id=data.trip_id,
                adventure_id=data.adventure_id,
                name=data.name,
                source="user_drawn",
                mode=data.mode,
                distance_m=round(path_length_m(points), 1),
                polyline=encode_polyline(points),
            )
        )
        await self.repo.replace_waypoints(
            route.id,
            [
                TravelRouteWaypoint(route_id=route.id, position=i, lat=w.lat, lng=w.lng, name=w.name)
                for i, w in enumerate(data.waypoints)
            ],
        )
        if data.adventure_id:
            adventure = await self.adventures.get(user_id, data.adventure_id)
            if adventure is not None:
                adventure.route_id = route.id
                await self.repo.flush_refresh(route)
        return route_detail(route)

    async def get(self, user_id: str, route_id: str) -> RouteDetail:
        return route_detail(get_or_404(await self.repo.get(user_id, route_id), NOT_FOUND))

    async def rename(self, user_id: str, route_id: str, name: str) -> RouteDetail:
        route = get_or_404(await self.repo.get(user_id, route_id), NOT_FOUND)
        route.name = name
        return route_detail(await self.repo.flush_refresh(route))

    async def fill_elevation(self, user_id: str, route_id: str) -> RouteDetail:
        """Elevation gain/loss (spec §14). Free when the route came from a GPX with elevation; otherwise one
        tracked Google Elevation request. Without a key it fails with a clear message instead of guessing."""
        route = get_or_404(await self.repo.get(user_id, route_id), NOT_FOUND)
        if route.elevation_profile:
            return route_detail(route)
        points = decode_polyline(route.polyline)
        if len(points) < 2:
            raise BadRequestError("This route has no path to measure")
        path = [points[i] for i in _even_indices(len(points), ELEVATION_PATH_POINTS)]
        samples = min(MAX_ELEVATION_SAMPLES, max(2, len(points)))
        try:
            profile = await self.gateway.call(
                user_id, Sku.ELEVATION, Feature.ADVENTURE_ELEVATION, lambda p: p.elevation(path, samples)
            )
        except MapsError as exc:
            raise BadRequestError(_elevation_unavailable(exc)) from exc
        gain, loss = elevation_gain_loss(profile)
        route.elevation_profile = [round(v, 1) for v in profile]
        route.elevation_gain_m = round(gain, 1)
        route.elevation_loss_m = round(loss, 1)
        return route_detail(await self.repo.flush_refresh(route))

    async def delete(self, user_id: str, route_id: str) -> None:
        await self.repo.delete(get_or_404(await self.repo.get(user_id, route_id), NOT_FOUND))


def _road_legs(result: RouteResult, stops: list[Stop], mode: TravelMode) -> list[dict] | None:
    """Keep legs only when they line up one-to-one with the stops, so leg i is always stop i -> i + 1.

    Google snaps a stop with no road to the nearest road, so the road path stops short of it. For those
    legs a straight-line walk covers the gap, and the leg's distance/time include it.
    """
    if len(result.legs) != len(stops) - 1:
        return None
    legs: list[dict] = []
    for i, leg in enumerate(result.legs):
        walk_start = _walk((stops[i].lat, stops[i].lng), leg.start) if mode is not TravelMode.TRANSIT else None
        walk_end = _walk(leg.end, (stops[i + 1].lat, stops[i + 1].lng)) if mode is not TravelMode.TRANSIT else None
        walks = [w for w in (walk_start, walk_end) if w]
        legs.append(
            {
                "distance_m": round(leg.distance_m + sum(w["distance_m"] for w in walks), 1),
                "duration_s": None if leg.duration_s is None else leg.duration_s + sum(w["duration_s"] for w in walks),
                "polyline": leg.polyline,
                "walk_start": walk_start,
                "walk_end": walk_end,
            }
        )
    return legs


def _straight_leg(a: tuple[float, float], b: tuple[float, float]) -> RouteLeg:
    return RouteLeg(distance_m=round(path_length_m([a, b]), 1), duration_s=None, polyline=encode_polyline([a, b]), start=a, end=b)


def _walk(a: tuple[float, float] | None, b: tuple[float, float] | None) -> dict | None:
    """A straight walk from a to b, or None when either end is unknown or they are (nearly) the same spot."""
    if a is None or b is None:
        return None
    distance = path_length_m([a, b])
    if distance < OFF_ROAD_MIN_M:
        return None
    return {
        "distance_m": round(distance, 1),
        "duration_s": round(distance / WALK_SPEED_MPS),
        "polyline": encode_polyline([a, b]),
    }


def _walk_totals(legs: list[dict] | None) -> tuple[float, int]:
    walks = [w for leg in legs or [] for w in (leg["walk_start"], leg["walk_end"]) if w]
    return sum(w["distance_m"] for w in walks), sum(w["duration_s"] for w in walks)


def route_detail(route: TravelRoute) -> RouteDetail:
    base = RouteOut.model_validate(route).model_dump()
    return RouteDetail(
        **base,
        points=decode_polyline(route.polyline) if route.polyline else [],
        elevation_profile=route.elevation_profile,
    )


def _even_indices(n: int, k: int) -> list[int]:
    if n <= k:
        return list(range(n))
    step = (n - 1) / (k - 1)
    return sorted({round(i * step) for i in range(k)})


def _elevation_unavailable(exc: MapsError) -> str:
    if exc.code == "missing_credential":
        return "Elevation needs a Google Maps key, or import a GPX that already has elevation."
    if exc.code == "cost_protection":
        return "Elevation lookups are paused by maps cost protection."
    return "Elevation is unavailable right now. Try again later."

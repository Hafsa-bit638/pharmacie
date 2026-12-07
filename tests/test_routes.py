"""OSRM is always simulated. No database, Docker, public service or real transport."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import io
import json
import logging
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import httpx2

from backend.features.routes import Limiter, RouteInput, RouteService, get_route_service
from backend.main import app

BODY = {"origin": {"latitude": 33.59, "longitude": -7.62},
        "destination": {"latitude": 33.6, "longitude": -7.62}}
PATH = "/api/routes/driving"
GOOD = {"code": "Ok", "routes": [{"distance": 1750, "duration": 200,
        "geometry": {"type": "LineString", "coordinates": [[-7.62, 33.59], [-7.615, 33.595], [-7.62, 33.6]]}}]}


def simulated(handler):
    return lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False)


class RoutesTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"OSRM_BASE_URL": "https://osrm.invalid/test"})
        self.env.start()
        self.addCleanup(self.env.stop)
        # A missing mock must fail, never contact any network, including the public server.
        self.no_network = patch.object(httpx2.AsyncHTTPTransport, "handle_async_request", side_effect=AssertionError("Real network forbidden"))
        self.no_network.start()
        self.addCleanup(self.no_network.stop)
        self.requests = []
        self.now = 0
        self.handler = lambda request: httpx2.Response(200, json=GOOD)

        async def dispatch(request):
            self.requests.append(request)
            return self.handler(request)

        self.service = RouteService(simulated(dispatch), Limiter(lambda: self.now))
        app.dependency_overrides[get_route_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def post(self, body=None):
        return self.client.post(PATH, json=BODY if body is None else body)

    def test_success_units_geometry_coordinate_order_user_agent_and_configuration(self):
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        result = response.json()
        self.assertEqual((result["status"], result["profile"], result["distance_m"], result["duration_s"]), ("ok", "driving", 1750, 200))
        self.assertEqual(result["geometry"], GOOD["routes"][0]["geometry"])
        request = self.requests[0]
        self.assertEqual(request.url.host, "osrm.invalid")
        self.assertEqual(request.url.path, "/test/route/v1/driving/-7.62,33.59;-7.62,33.6")
        self.assertEqual(dict(request.url.params), {"geometries": "geojson", "overview": "simplified", "steps": "false", "alternatives": "false", "generate_hints": "false"})
        self.assertIn("NightPharmacyFinder", request.headers["User-Agent"])
        self.assertEqual(len(self.requests), 1)

    def test_invalid_missing_nonfinite_and_out_of_rectangle_are_generic_without_network(self):
        cases = [{}, {**BODY, "profile": "bike"}]
        for field, values in (("latitude", [19.99, 37.01, "33.59", None, True, float('nan'), float('inf')]),
                              ("longitude", [-18.01, 0.01, "-7.62", None, False, float('-inf')])):
            for end in ("origin", "destination"):
                for value in values:
                    body = deepcopy(BODY)
                    body[end][field] = value
                    cases.append(body)
        for body in cases:
            with self.subTest(body=body):
                # json.dumps deliberately allows NaN/Infinity: the API must refuse them.
                response = self.client.post(PATH, content=json.dumps(body), headers={"Content-Type": "application/json"})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                self.assertEqual(response.json()["detail"]["code"], "invalid_request")
                for coordinate in ("33.59", "-7.62", "19.99", "37.01"):
                    self.assertNotIn(coordinate, response.text)
        self.assertEqual(self.requests, [])

    def test_rectangle_edges_are_inclusive(self):
        for lat, lon in ((20, -18), (37, 0)):
            self.now += 1
            body = {"origin": {"latitude": lat, "longitude": lon}, "destination": {"latitude": lat, "longitude": lon}}
            self.assertEqual(self.post(body).status_code, 200)

    def test_maximum_straight_separation_100km_before_osrm(self):
        body = deepcopy(BODY)
        body["destination"]["latitude"] = 34.6
        self.assertEqual(self.post(body).status_code, 422)
        self.assertEqual(self.requests, [])
        body["destination"]["latitude"] = 34.4
        self.assertEqual(self.post(body).status_code, 200)

    def test_malformed_large_body_wrong_content_type_or_query(self):
        for response in (
            self.client.post(PATH, content=b'{bad', headers={"Content-Type": "application/json"}),
            self.client.post(PATH, content=b' ' * 4097, headers={"Content-Type": "application/json"}),
            self.client.post(PATH, content=json.dumps(BODY), headers={"Content-Type": "text/plain"}),
            self.client.post(PATH + '?unexpected=1', json=BODY),
        ):
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

    def test_no_route_and_no_segment_are_valid_unavailable_results(self):
        for code in ("NoRoute", "NoSegment"):
            self.now += 1
            self.handler = lambda request, code=code: httpx2.Response(400, json={"code": code})
            response = self.post()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "no_route", "profile": "driving", "distance_m": None, "duration_s": None, "geometry": None})

    def test_invalid_upstream_metrics_geometry_and_json(self):
        cases = [None, {}, {"code": "Ok", "routes": []}]
        for key, value in (("distance", -1), ("duration", True), ("duration", float('nan')),
                           ("geometry", {"type": "Point", "coordinates": [0, 0]}),
                           ("geometry", {"type": "LineString", "coordinates": [[181, 0], [0, 0]]}),
                           ("geometry", {"type": "LineString", "coordinates": [[0, 0]]})):
            data = deepcopy(GOOD)
            data["routes"][0][key] = value
            cases.append(data)
        for data in cases:
            self.now += 1
            self.handler = lambda request, data=data: httpx2.Response(200, content=json.dumps(data))
            response = self.post()
            self.assertEqual(response.status_code, 502)
            self.assertEqual(response.json()["detail"]["code"], "invalid_response")
        self.now += 1
        self.handler = lambda request: httpx2.Response(200, content=b'bad json')
        self.assertEqual(self.post().status_code, 502)

    def test_response_size_and_vertex_limits(self):
        for content in (b' ' * 1_000_001, json.dumps({"code": "Ok", "routes": [{"distance": 1, "duration": 1,
            "geometry": {"type": "LineString", "coordinates": [[0, 0]] * 20001}}]}).encode()):
            self.now += 1
            self.handler = lambda request, content=content: httpx2.Response(200, content=content)
            self.assertEqual(self.post().status_code, 502)

    def test_unavailable_and_redirect_are_not_followed_or_echoed(self):
        for status in (500, 503, 302):
            self.now += 1
            self.handler = lambda request, status=status: httpx2.Response(status, text='PRIVATE 33.59 -7.62', headers={"Location": "https://other.invalid"})
            response = self.post()
            self.assertEqual(response.status_code, 503)
            self.assertNotIn('PRIVATE', response.text)
            self.assertNotIn('33.59', response.text)
        self.assertEqual(len(self.requests), 3)

    def test_transport_error_and_timeout_are_sanitized(self):
        for error, status in ((httpx2.ConnectError('PRIVATE 33.59 -7.62'), 503), (httpx2.ReadTimeout('PRIVATE 33.59'), 504)):
            self.now += 1
            def handler(request): raise error
            self.handler = handler
            response = self.post()
            self.assertEqual(response.status_code, status)
            self.assertNotIn('PRIVATE', response.text)
            self.assertNotIn('33.59', response.text)

    def test_local_rate_limit_is_global_and_uses_monotonic_time(self):
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post().status_code, 429)
        self.now = 0.999
        response = self.post()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers['Retry-After'], '1')
        self.assertEqual(len(self.requests), 1)
        self.now = 1
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(len(self.requests), 2)

    def test_upstream_retry_after_no_automatic_retry(self):
        self.handler = lambda request: httpx2.Response(429, headers={'Retry-After': '3'})
        response = self.post()
        self.assertEqual((response.status_code, response.headers['Retry-After']), (429, '3'))
        self.assertEqual(self.post().status_code, 429)
        self.assertEqual(len(self.requests), 1)
        self.now = 3
        self.handler = lambda request: httpx2.Response(200, json=GOOD)
        self.assertEqual(self.post().status_code, 200)

    def test_retry_after_http_date_or_invalid(self):
        for value in (format_datetime(datetime.now(timezone.utc) + timedelta(seconds=10)), 'invalid'):
            self.service.limiter = Limiter(lambda: self.now)
            self.handler = lambda request, value=value: httpx2.Response(429, headers={'Retry-After': value})
            response = self.post()
            self.assertEqual(response.status_code, 429)
            self.assertGreaterEqual(int(response.headers['Retry-After']), 1)

    def test_http_logging_at_debug_cannot_expose_private_outbound_url(self):
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        root = logging.getLogger()
        old_level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        def dispatch(request):
            logging.getLogger('httpx2').info('Private URL %s', request.url)
            logging.getLogger('httpcore2.http11').debug('Private URL %s', request.url)
            return httpx2.Response(200, json=GOOD)
        self.handler = dispatch
        try:
            response = self.post()
            self.assertEqual(response.status_code, 200)
        finally:
            root.removeHandler(handler)
            root.setLevel(old_level)
        self.assertNotIn('33.59', output.getvalue())
        self.assertNotIn('-7.62', output.getvalue())
        self.assertNotIn('Private URL', output.getvalue())

    def test_health_needs_neither_osrm_nor_database(self):
        self.assertEqual(self.client.get('/health').json(), {'status': 'ok'})
        self.assertEqual(self.requests, [])

    def test_bad_osrm_configuration_does_not_fall_back_to_public(self):
        for value in ('', 'ftp://example.invalid', 'https://user:pass@example.invalid', 'https://example.invalid?q=secret'):
            with patch.dict(os.environ, {'OSRM_BASE_URL': value}):
                response = self.post()
            self.assertEqual(response.status_code, 503)
        self.assertEqual(self.requests, [])


class AsyncRoutesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guard = patch.object(httpx2.AsyncHTTPTransport, 'handle_async_request', side_effect=AssertionError('Real network forbidden'))
        guard.start()
        self.addCleanup(guard.stop)

    async def test_total_deadline_and_limiter_released_on_timeout(self):
        async def slow(request):
            await asyncio.sleep(1)
            return httpx2.Response(200, json=GOOD)
        service = RouteService(simulated(slow), deadline=0.01)
        with self.assertRaises(HTTPException) as caught:
            await service.route(RouteInput.model_validate(BODY))
        self.assertEqual(caught.exception.status_code, 504)
        self.assertFalse(service.limiter.busy)

    async def test_concurrency_and_cancellation_do_not_hold_the_slot(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def waiting(request):
            entered.set()
            await release.wait()
            return httpx2.Response(200, json=GOOD)
        service = RouteService(simulated(waiting))
        value = RouteInput.model_validate(BODY)
        task = asyncio.create_task(service.route(value))
        await entered.wait()
        with self.assertRaises(HTTPException) as caught:
            await service.route(value)
        self.assertEqual(caught.exception.status_code, 429)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertFalse(service.limiter.busy)


if __name__ == '__main__': unittest.main()

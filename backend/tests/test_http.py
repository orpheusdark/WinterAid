import unittest
from app import handler, invoke
from fixtures import fixture
from service import Service
from storage import MemoryStore


class HttpTests(unittest.TestCase):
    def test_preflight_does_not_require_membership_or_database(self):
        response = handler({'requestContext': {'http': {'method': 'OPTIONS'}},
                            'rawPath': '/v1/campaigns/winter-demo/commands/claim'}, None)
        self.assertEqual(response['statusCode'], 204)

    def test_preflight_does_not_open_protected_get(self):
        status, payload = invoke(Service(MemoryStore(fixture())), None, 'GET',
                                 '/v1/campaigns/winter-demo/overview', {}, {})
        self.assertEqual(status, 401)
        self.assertFalse(payload['ok'])

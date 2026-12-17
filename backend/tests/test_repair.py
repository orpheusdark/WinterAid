import copy
import unittest
from fixtures import fixture
from service import Service, ApiError, inventory_ok
from storage import MemoryStore


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore(fixture())
        self.svc = Service(self.store)
        plan = self.svc.preview('demo-coordinator')
        self.cmd('approve', plan)
        self.task = next(v for k, v in self.store.snapshot().items() if k.startswith('TASK#'))

    def cmd(self, action, body, actor='demo-coordinator', key=None):
        return self.svc.command(actor, key or action + '-test-key', action, body)

    def disrupt(self, quantity=25):
        self.cmd('external', {'id': self.task['requirementId'], 'qty': quantity})

    def test_partial_repair_reclaims_only_excess_and_reopens_changed_claim(self):
        self.cmd('claim', {'id': self.task['id'], 'canCarry': True}, 'demo-volunteer-one')
        self.disrupt()
        before = self.store.snapshot()
        plan = self.svc.repair_preview('demo-coordinator')
        self.assertEqual(plan['releases'][0]['quantity'], 25)
        self.assertEqual(before, self.store.snapshot())
        self.cmd('repair', plan)
        self.cmd('repair', plan)  # durable retry must not release twice
        rows = self.store.snapshot()
        t = rows['TASK#' + self.task['id']]
        self.assertEqual((t['quantity'], t['status'], t['volunteerSub']), (15, 'OPEN', None))
        s = rows['STOCK#' + t['stockId']]
        self.assertEqual((s['available'], s['reserved']), (25, 15))
        self.assertEqual(rows['REQ#' + t['requirementId']]['committed'], 15)
        for k, v in rows.items():
            if k.startswith('STOCK#'): inventory_ok(v)
        for k, v in before.items():
            if k.startswith('TASK#') and v['id'] != t['id']: self.assertEqual(rows[k], v)

    def test_full_release_cancels_task(self):
        self.disrupt(40)
        self.cmd('repair', self.svc.repair_preview('demo-coordinator'))
        t = self.store.snapshot()['TASK#' + self.task['id']]
        self.assertEqual((t['quantity'], t['status']), (0, 'CANCELLED'))
        with self.assertRaises(ApiError):
            self.cmd('claim', {'id': t['id'], 'canCarry': True}, 'demo-volunteer-one')

    def test_in_transit_custody_is_held(self):
        self.cmd('claim', {'id': self.task['id'], 'canCarry': True}, 'demo-volunteer-one')
        self.cmd('pickup', {'id': self.task['id'], 'confirmedQty': 40})
        self.disrupt()
        before = copy.deepcopy(self.store.snapshot())
        plan = self.svc.repair_preview('demo-coordinator')
        self.assertFalse(plan['releases'])
        self.assertEqual(plan['holds'][0]['quantity'], 25)
        with self.assertRaises(ApiError): self.cmd('repair', plan)
        self.assertEqual(before, self.store.snapshot())

    def test_stale_and_tampered_repair_rejected(self):
        self.disrupt()
        plan = self.svc.repair_preview('demo-coordinator')
        with self.assertRaises(ApiError): self.cmd('repair', {**plan, 'digest': 'tampered'})
        self.cmd('external', {'id': self.task['requirementId'], 'qty': 1}, key='external-next-key')
        with self.assertRaises(ApiError): self.cmd('repair', plan)

    def test_only_coordinator_can_preview_or_approve(self):
        self.disrupt()
        with self.assertRaises(ApiError): self.svc.repair_preview('demo-donor')
        with self.assertRaises(ApiError):
            self.cmd('repair', self.svc.repair_preview('demo-coordinator'), 'demo-volunteer-one')

    def test_released_supply_can_be_reallocated(self):
        self.disrupt()
        self.cmd('repair', self.svc.repair_preview('demo-coordinator'))
        self.cmd('requirement', {'sku': 'BLANKET', 'qty': 25, 'priority': 'HIGH'}, 'demo-shelter-z')
        plan = self.svc.preview('demo-coordinator')
        self.assertEqual(plan['optimized']['allocated'], 25)
        self.cmd('approve', plan, key='approve-new-plan')
        self.assertEqual(sum(v['reserved'] for k, v in self.store.snapshot().items() if k.startswith('STOCK#')), 80)

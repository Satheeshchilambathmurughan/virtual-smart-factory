"""Run locally with: python -m unittest -v test_simulator.py"""

import unittest
from simulator import VirtualFactory, run_complete, SCENARIOS, STRATEGIES


class FactoryTests(unittest.TestCase):
    def test_baseline_three_orders(self):
        s = run_complete(3)
        self.assertEqual(s.makespan, 13)
        self.assertEqual(s.completed_count, 3)
        self.assertEqual(s.sensor_conflicts, 0)

    def test_known_breakdown(self):
        s = run_complete(3, scenario=SCENARIOS[1])
        self.assertEqual(s.makespan, 14)
        self.assertEqual(s.sensor_conflicts, 0)
        self.assertTrue(any(e['Event'] == 'BREAKDOWN' for e in s.events))

    def test_sensor_lies_but_interlock_blocks(self):
        s = VirtualFactory(3, scenario=SCENARIOS[2])
        s.advance_to(6)
        self.assertEqual(s.sensor_conflicts, 1)
        self.assertTrue(s.robots['W1'].quarantined)
        self.assertTrue(s.robots['W1'].reported_available)
        self.assertTrue(s.robots['W1'].physically_down(6))
        self.assertEqual(s.orders['C'].assigned_robot, 'W2')
        self.assertEqual(s.rejected_starts, 1)
        self.assertTrue(any(msg['Message'] == 'REJECT' for msg in s.messages))
        s.advance_to(1000)
        self.assertTrue(s.done)
        self.assertEqual(s.makespan, 14)
        s.validate()

    def test_three_to_twenty_orders_all_modes(self):
        for count in (3, 5, 10, 20):
            for strategy in STRATEGIES:
                for scenario in SCENARIOS:
                    with self.subTest(count=count, strategy=strategy, scenario=scenario):
                        s = run_complete(count, strategy, scenario)
                        self.assertEqual(s.completed_count, count)
                        s.validate()

    def test_urgent_order_injected_while_running(self):
        s = VirtualFactory(10)
        s.advance_to(8)
        urgent = s.inject_urgent_order()
        self.assertEqual(urgent.name, 'X1')
        self.assertEqual(urgent.release_at, 8)
        s.advance_to(1000)
        self.assertTrue(s.done)
        self.assertEqual(s.completed_count, 11)
        self.assertTrue(s.validate())

    def test_urgent_order_injected_after_completion(self):
        s = run_complete(3)
        s.inject_urgent_order()
        self.assertFalse(s.done)
        s.advance_to(1000)
        self.assertTrue(s.done)
        self.assertTrue(s.validate())


if __name__ == '__main__':
    unittest.main()

import unittest

from routing import classify


class RoutingTests(unittest.TestCase):
    def test_all_categories_and_impacts(self):
        for category, queue in {
            "network": "network", "access": "identity", "software": "applications", "other": "general"
        }.items():
            for impact, priority in {"individual": "normal", "department": "high"}.items():
                with self.subTest(category=category, impact=impact):
                    expected_queue = "major_incidents" if (category, impact) == ("software", "department") else queue
                    self.assertEqual(classify(category, impact), (expected_queue, priority))

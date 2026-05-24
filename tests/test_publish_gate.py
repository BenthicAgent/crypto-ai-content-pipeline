import unittest

from content_pipeline.publishers.gate import can_publish


class PublishGateTests(unittest.TestCase):
    def test_dry_run_blocks_publication(self):
        topic = {"status": "scheduled", "risk_level": "low", "urls": ["https://example.com"]}
        artifacts = [{"kind": "content_package"}]
        decision = can_publish(topic, artifacts, allow_publish=True, dry_run=True)
        self.assertFalse(decision.allowed)
        self.assertIn("Dry-run", decision.reason)

    def test_unscheduled_topic_blocks_publication(self):
        topic = {"status": "drafted", "risk_level": "low", "urls": ["https://example.com"]}
        artifacts = [{"kind": "content_package"}]
        decision = can_publish(topic, artifacts, allow_publish=True, dry_run=False)
        self.assertFalse(decision.allowed)
        self.assertIn("scheduled", decision.reason)

    def test_high_risk_topic_blocks_publication(self):
        topic = {"status": "scheduled", "risk_level": "high", "urls": ["https://example.com"]}
        artifacts = [{"kind": "content_package"}]
        decision = can_publish(topic, artifacts, allow_publish=True, dry_run=False)
        self.assertFalse(decision.allowed)
        self.assertIn("High-risk", decision.reason)

    def test_scheduled_cited_low_risk_topic_can_publish_when_enabled(self):
        topic = {"status": "scheduled", "risk_level": "low", "urls": ["https://example.com"]}
        artifacts = [{"kind": "content_package"}]
        decision = can_publish(topic, artifacts, allow_publish=True, dry_run=False)
        self.assertTrue(decision.allowed)


if __name__ == "__main__":
    unittest.main()

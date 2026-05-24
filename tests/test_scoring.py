from datetime import UTC, datetime
import unittest

from content_pipeline.models import SourceItem
from content_pipeline.scoring import dedupe_source_items, score_items, topic_fingerprint


class ScoringTests(unittest.TestCase):
    def test_crypto_ai_topic_scores_above_threshold(self):
        item = SourceItem(
            source_name="test",
            source_type="github_release",
            title="AI agent release adds DeFi governance monitoring",
            url="https://github.com/example/repo/releases/tag/v1",
            content="Released model agent tools for Ethereum governance monitoring with 12 policy checks.",
            published_at="2026-05-24T12:00:00Z",
            external_id="1",
        )
        scores = score_items(
            [item],
            {item.unique_key(): 1},
            now=datetime(2026, 5, 24, 13, 0, tzinfo=UTC),
        )
        self.assertEqual(len(scores), 1)
        self.assertGreaterEqual(scores[0].relevance_score, 0.75)
        self.assertGreater(scores[0].total_score, 0.70)
        self.assertEqual(scores[0].risk_level, "low")

    def test_rumor_language_raises_risk(self):
        item = SourceItem(
            source_name="test",
            source_type="twitter_export",
            title="Rumor says AI crypto token is guaranteed 100x",
            url="https://x.com/example/status/1",
            content="Unconfirmed anonymous source says this crypto AI token is guaranteed 100x.",
            published_at="2026-05-24T12:00:00Z",
            external_id="1",
        )
        scores = score_items(
            [item],
            {item.unique_key(): 1},
            now=datetime(2026, 5, 24, 13, 0, tzinfo=UTC),
        )
        self.assertEqual(scores[0].risk_level, "high")
        self.assertGreaterEqual(scores[0].risk_score, 0.62)

    def test_existing_fingerprint_reduces_novelty(self):
        item = SourceItem(
            source_name="test",
            source_type="rss",
            title="AI agents monitor crypto governance",
            url="https://example.com/story?utm_source=x",
            content="AI and crypto governance story.",
            published_at="2026-05-24T12:00:00Z",
        )
        fingerprint = topic_fingerprint(item)
        scores = score_items(
            [item],
            {item.unique_key(): 1},
            existing_fingerprints={fingerprint},
            now=datetime(2026, 5, 24, 13, 0, tzinfo=UTC),
        )
        self.assertEqual(scores[0].novelty_score, 0.25)

    def test_dedupe_by_canonical_url(self):
        first = SourceItem(
            source_name="a",
            source_type="rss",
            title="AI agents in crypto",
            url="https://example.com/story?utm_campaign=test",
        )
        second = SourceItem(
            source_name="b",
            source_type="rss",
            title="Different title",
            url="https://example.com/story",
        )
        groups = dedupe_source_items([first, second])
        self.assertEqual(len(groups), 1)


if __name__ == "__main__":
    unittest.main()

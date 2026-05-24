from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from content_pipeline.config import PipelineConfig
from content_pipeline.pipeline import ContentPipeline
from content_pipeline.queue import QueueStore


class PipelineTests(unittest.TestCase):
    def test_sample_pipeline_drafts_review_queue(self):
        with TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "pipeline.sqlite3")
            output_dir = str(Path(tmpdir) / "artifacts")
            config = PipelineConfig(
                database_path=db_path,
                output_dir=output_dir,
                dry_run=True,
                allow_publish=False,
                score_threshold=0.45,
                max_topics=2,
                sources=[{"type": "sample", "name": "mock", "path": "samples/mock_sources.json"}],
            )
            store = QueueStore(db_path)
            summary = ContentPipeline(config, store=store).run(reset=True)
            self.assertGreaterEqual(summary["source_items_discovered"], 1)
            self.assertGreaterEqual(summary["review_queue_count"], 1)
            queued = store.list_topics(status="drafted")
            self.assertTrue(queued)
            artifacts = store.list_artifacts(queued[0]["id"])
            self.assertTrue(any(artifact["kind"] == "content_package" for artifact in artifacts))


if __name__ == "__main__":
    unittest.main()

"""Unit tests for Phase 8 RAG evaluation package (deterministic & CI-safe)."""

from __future__ import annotations

import unittest

from app.evaluation.cli import main as eval_cli_main
from app.evaluation.dataset import list_datasets, load_corpus, load_dataset, load_thresholds
from app.evaluation.evaluators import HeuristicOverlapEvaluator
from app.evaluation.metrics import (
    context_precision_at_k,
    context_recall_at_k,
    hit_rate_at_k,
    mrr_at_k,
)
from app.evaluation.runner import (
    EvaluationConfig,
    EvaluationRunner,
    compare_runs,
    evaluate_thresholds,
)


class TestDatasetLoading(unittest.TestCase):
    def test_list_and_load_golden_v1(self) -> None:
        datasets = list_datasets()
        names = [d["name"] for d in datasets]
        self.assertIn("golden_v1", names)

        ds = load_dataset("golden_v1")
        self.assertEqual(ds.version, "1.0.0")
        self.assertGreaterEqual(len(ds.questions), 10)
        self.assertEqual(len(ds.checksum), 64)

        corpus = load_corpus(ds.corpus_name)
        corpus_ids = {c.chunk_id for c in corpus.chunks}
        for q in ds.questions:
            if not q.should_abstain:
                self.assertTrue(q.expected_chunk_ids, f"{q.id} missing expected_chunk_ids")
                for cid in q.expected_chunk_ids:
                    self.assertIn(cid, corpus_ids)


class TestRetrievalMetrics(unittest.TestCase):
    def test_hit_rate_and_mrr(self) -> None:
        self.assertEqual(hit_rate_at_k(["a", "b", "c"], ["b"], 3), 1.0)
        self.assertEqual(hit_rate_at_k(["a", "b", "c"], ["b"], 1), 0.0)
        self.assertEqual(mrr_at_k(["a", "b", "c"], ["b"], 3), 0.5)
        self.assertEqual(mrr_at_k(["b", "a"], ["b"], 2), 1.0)
        self.assertEqual(mrr_at_k(["a", "c"], ["b"], 2), 0.0)

    def test_precision_and_recall(self) -> None:
        self.assertEqual(context_recall_at_k(["a", "b", "c"], ["a", "d"], 3), 0.5)
        self.assertAlmostEqual(context_precision_at_k(["a", "x", "b"], ["a", "b"], 3), (1.0 + 2.0 / 3.0) / 2.0)
        self.assertEqual(context_precision_at_k(["x", "y"], ["a"], 2), 0.0)

    def test_abstention_case(self) -> None:
        self.assertEqual(hit_rate_at_k([], [], 3), 1.0)
        self.assertEqual(hit_rate_at_k(["a"], [], 3), 0.0)
        self.assertEqual(mrr_at_k([], [], 3), 1.0)
        self.assertEqual(context_recall_at_k([], [], 3), 1.0)


class TestAnswerQualityEvaluator(unittest.TestCase):
    def test_grounded_vs_ungrounded(self) -> None:
        ev = HeuristicOverlapEvaluator()
        grounded = ev.score(
            question="How many days can I return an unused item?",
            answer="You can return unused items within 30 days of delivery for a full refund.",
            contexts=["Customers may return most unused items in original packaging within 30 days of delivery for a full refund."],
            reference_answer="Unused items may be returned within 30 days of delivery for a full refund.",
        )
        self.assertGreater(grounded.faithfulness, 0.8)
        self.assertGreater(grounded.answer_relevancy, 0.7)

        abstain_ok = ev.score(
            question="What is next quarter's espresso machine price?",
            answer="I do not have information about that in the available policy documents.",
            contexts=[],
            should_abstain=True,
        )
        self.assertEqual(abstain_ok.faithfulness, 1.0)
        self.assertEqual(abstain_ok.answer_relevancy, 1.0)

        abstain_missed = ev.score(
            question="What is next quarter's espresso machine price?",
            answer="The espresso machine will cost $499.",
            contexts=[],
            should_abstain=True,
        )
        self.assertEqual(abstain_missed.faithfulness, 0.0)
        self.assertEqual(abstain_missed.answer_relevancy, 0.0)


class TestRunnerAndComparison(unittest.TestCase):
    def test_reproducibility_from_config(self) -> None:
        runner = EvaluationRunner()
        cfg = EvaluationConfig(dataset_name="golden_v1", retrieval_mode="advanced", top_k=3)
        run1 = runner.run(cfg)
        run2 = runner.run(cfg)
        self.assertEqual(run1.config_hash, run2.config_hash)
        self.assertEqual(run1.dataset_checksum, run2.dataset_checksum)
        self.assertEqual(run1.metrics["hit_rate_at_k"], run2.metrics["hit_rate_at_k"])
        self.assertEqual(run1.metrics["mrr"], run2.metrics["mrr"])
        self.assertEqual(run1.metrics["context_precision"], run2.metrics["context_precision"])
        self.assertEqual(run1.metrics["context_recall"], run2.metrics["context_recall"])

    def test_compare_baseline_and_advanced(self) -> None:
        runner = EvaluationRunner()
        baseline = runner.run(EvaluationConfig(dataset_name="golden_v1", retrieval_mode="baseline", top_k=3))
        advanced = runner.run(EvaluationConfig(dataset_name="golden_v1", retrieval_mode="advanced", top_k=3))
        diff = compare_runs(baseline, advanced)
        self.assertIn("deltas", diff)
        self.assertGreaterEqual(advanced.metrics["hit_rate_at_k"], baseline.metrics["hit_rate_at_k"])
        self.assertGreaterEqual(advanced.metrics["mrr"], baseline.metrics["mrr"])

    def test_thresholds_gate(self) -> None:
        thresholds = load_thresholds()["thresholds"]
        runner = EvaluationRunner()
        advanced = runner.run(EvaluationConfig(dataset_name="golden_v1", retrieval_mode="advanced", top_k=3))
        passed_gate = evaluate_thresholds(advanced.metrics, thresholds)
        self.assertTrue(passed_gate["passed"], f"Expected thresholds to pass: {passed_gate}")

        failing_gate = evaluate_thresholds({"hit_rate_at_k": 0.1}, {"min_hit_rate_at_k": 0.9})
        self.assertFalse(failing_gate["passed"])

    def test_cli_exit_code_zero_on_pass(self) -> None:
        exit_code = eval_cli_main(["--dataset", "golden_v1", "--mode", "advanced", "--compare"])
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()

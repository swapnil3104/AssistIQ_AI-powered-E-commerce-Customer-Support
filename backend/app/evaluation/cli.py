"""CLI entrypoint for repeatable RAG evaluation and CI regression checks.

Example:
    python -m app.evaluation.cli --dataset golden_v1 --compare --thresholds app/evaluation/thresholds.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from app.evaluation.dataset import DEFAULT_THRESHOLDS_PATH, load_thresholds
from app.evaluation.runner import (
    EvaluationConfig,
    EvaluationRunner,
    compare_runs,
    evaluate_thresholds,
)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run deterministic SupportRAG evaluation and check CI thresholds."
    )
    parser.add_argument("--dataset", default="golden_v1", help="Golden dataset name")
    parser.add_argument(
        "--mode",
        choices=["baseline", "advanced"],
        default="advanced",
        help="Retrieval mode to evaluate",
    )
    parser.add_argument("--top-k", type=int, default=3, help="Top-K retrieval depth")
    parser.add_argument("--rrf-k", type=int, default=60, help="RRF fusion constant")
    parser.add_argument(
        "--evidence-threshold",
        type=float,
        default=0.18,
        help="Minimum evidence score before abstaining",
    )
    parser.add_argument(
        "--disable-reranker",
        action="store_true",
        help="Disable reranking in advanced mode",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Also run baseline retrieval on the same dataset and show deltas",
    )
    parser.add_argument(
        "--thresholds",
        default=str(DEFAULT_THRESHOLDS_PATH),
        help="Path to thresholds JSON file for CI gating",
    )
    parser.add_argument(
        "--json-out",
        default=None,
        help="Optional path to write full JSON evaluation report",
    )
    args = parser.parse_args(argv)

    runner = EvaluationRunner()

    target_config = EvaluationConfig(
        dataset_name=args.dataset,
        retrieval_mode=args.mode,
        top_k=args.top_k,
        rrf_k=args.rrf_k,
        enable_reranker=not args.disable_reranker,
        evidence_threshold=args.evidence_threshold,
    )
    target_run = runner.run(target_config)

    comparison = None
    baseline_run = None
    if args.compare:
        baseline_cfg = target_config.model_copy(
            update={"retrieval_mode": "baseline", "enable_reranker": False}
        )
        baseline_run = runner.run(baseline_cfg)
        comparison = compare_runs(baseline_run, target_run)

    thresholds_data = load_thresholds(args.thresholds)
    thresholds = thresholds_data.get("thresholds", thresholds_data)
    gate = evaluate_thresholds(target_run.metrics, thresholds)

    print(
        f"Dataset: {target_run.dataset_name} v{target_run.dataset_version} "
        f"(sha256:{target_run.dataset_checksum[:12]})"
    )
    print(f"Mode: {target_run.retrieval_mode} | Config Hash: {target_run.config_hash}")
    print(
        "Metrics: "
        f"hit_rate@k={target_run.metrics['hit_rate_at_k']:.4f}, "
        f"mrr={target_run.metrics['mrr']:.4f}, "
        f"precision={target_run.metrics['context_precision']:.4f}, "
        f"recall={target_run.metrics['context_recall']:.4f}, "
        f"faithfulness={target_run.metrics['faithfulness']:.4f}, "
        f"relevancy={target_run.metrics['answer_relevancy']:.4f}, "
        f"avg_latency_ms={target_run.metrics['avg_latency_ms']:.2f}, "
        f"failures={target_run.metrics['failure_count']}/{target_run.metrics['sample_count']}"
    )

    if comparison and baseline_run:
        print(
            "Comparison vs baseline: "
            f"hit_rate_delta={comparison['deltas']['hit_rate_at_k']:+.4f}, "
            f"mrr_delta={comparison['deltas']['mrr']:+.4f}, "
            f"precision_delta={comparison['deltas']['context_precision']:+.4f}, "
            f"recall_delta={comparison['deltas']['context_recall']:+.4f}, "
            f"improved={len(comparison['improved_question_ids'])}, "
            f"regressed={len(comparison['regressed_question_ids'])}"
        )

    print("Threshold checks:")
    for chk in gate["checks"]:
        status = "PASS" if chk["passed"] else "FAIL"
        print(
            f"  [{status}] {chk['metric']} {chk['operator']} {chk['target']} "
            f"(actual: {chk['actual']})"
        )

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "run": target_run.model_dump(),
            "baseline_run": baseline_run.model_dump() if baseline_run else None,
            "comparison": comparison,
            "threshold_gate": gate,
        }
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return 0 if gate["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

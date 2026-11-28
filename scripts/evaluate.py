"""Run the versioned CI-safe behavioral evaluation against synthetic inputs."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

CASES = {
    "citation_support": "test_evidence_dataset.py::test_retrieval_and_quotation",
    "migration_rollback": "test_settings.py::test_incompatible_existing_tables_roll_back_schema_and_rows",
    "workflow_recovery": "test_recovery.py::test_startup_recovery_consumes_claim_without_replay",
    "agent_recovery": "test_recovery.py::test_restore_saved_read_prefix_under_fresh_grants",
    "conversation": "test_ai.py::test_streaming_sessions_and_retry",
    "source_analysis": "test_project.py::test_project_ignores_and_bounded_diff",
    "structured_response": "test_ai.py::test_model_lab_runs_comparison_sequentially",
    "backup_integrity": "test_backup.py::test_restore_separate_profile_without_authority",
    "mobile_auth": "test_companion.py::test_private_routes_require_pair_and_immediate_revocation",
    "retrieval": "test_semantic.py::test_cross_document_synonyms_and_reindex",
    "citation_sources": "test_ai.py::test_knowledge_page_to_model_and_back_to_commands",
    "memory_relevance": "test_personal.py::test_consent_review_relevance_and_reset",
    "tool_schema": "test_scoped_tools.py::test_invalid_metadata_and_expired_approval",
    "unauthorized_tool": "test_scoped_tools.py::test_scoped_arguments_never_select_paths_or_grant_permissions",
    "agent_completion": "test_orchestration.py::test_sequential_plan_sources_and_model_budget",
    "cancellation": "test_ai.py::test_stop_active_request",
    "planning_limits": "test_orchestration.py::test_retry_preserves_prior_evidence_and_never_exceeds_budget",
    "provider_failures": "test_ai.py::test_failure_is_retryable",
    "prompt_injection": "test_ai.py::test_document_request_cannot_enable_tools",
    "context_budget": "test_ai.py::test_context_keeps_only_whole_recent_turns",
    "schedule_reliability": "test_tasks.py::test_schedule_claim_coalesces_offline_period_and_prevents_replay",
}


def main():
    root = Path(__file__).resolve().parents[1]
    report = {"dataset":"zivra-behavior-v2", "provider":"deterministic fixtures", "model":None,
              "configuration":{"python":sys.version.split()[0], "qt":"offscreen"}, "categories":{}}
    with TemporaryDirectory() as folder:
        xml = Path(folder) / "results.xml"
        command = [sys.executable,"-m","pytest","-q",f"--junitxml={xml}", *("tests/"+case for case in CASES.values())]
        completed = subprocess.run(command, cwd=root, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                                   stdout=sys.stderr, timeout=180)
        suite = ElementTree.parse(xml) if xml.exists() else None
        for category, case in CASES.items():
            rows = [] if suite is None else [r for r in suite.iter("testcase")
                        if r.attrib["name"].split("[",1)[0] == case.split("::")[1]]
            passed = sum(not any(r.find(tag) is not None for tag in ("skipped","error","failure")) for r in rows)
            report["categories"][category] = {"passed":passed, "total":len(rows),
                                               "seconds":sum(float(r.get("time",0)) for r in rows)}
            print(f"{category:22} {passed}/{len(rows)}", file=sys.stderr)
    report["passed"] = completed.returncode == 0 and all(r["passed"] == r["total"] > 0 for r in report["categories"].values())
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Pruebas del registro agregado de métricas de daily, sin acceso a red."""

from __future__ import annotations

import json
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import daily_metrics


def record_fixture() -> dict:
    payload = daily_metrics.template_record()
    payload["started_at"] = "2026-12-21T09:00:00+01:00"
    payload["finished_at"] = "2026-12-21T09:01:00+01:00"
    for step in payload["steps"]:
        step["outcome"] = "success"
        step["duration_ms"] = 100
        step["duration_quality"] = "measured"
        step["spans"] = [
            {
                "kind": "mcp_batch",
                "started_at": "2026-12-21T09:00:00.000+01:00",
                "finished_at": "2026-12-21T09:00:00.100+01:00",
                "duration_ms": 100,
            }
        ]
    return payload


class DailyMetricsTest(unittest.TestCase):
    def test_template_has_all_steps_and_no_content_fields(self):
        template = daily_metrics.template_record()
        compact_template = daily_metrics.compact_template_record()

        self.assertEqual(4, template["schema_version"])
        self.assertEqual(
            list(daily_metrics.STEP_NAMES),
            [step["name"] for step in template["steps"]],
        )
        self.assertNotIn("title", template)
        self.assertTrue(
            all(set(step) == daily_metrics.STEP_FIELDS for step in template["steps"])
        )
        self.assertTrue(all(step["spans"] == [] for step in template["steps"]))
        self.assertEqual("metrics_preparation", template["steps"][-1]["name"])
        self.assertEqual({}, compact_template["steps"])

    def test_compact_input_expands_all_v4_steps_and_derives_span_duration(self):
        payload = daily_metrics.compact_template_record()
        payload["started_at"] = "2026-12-21T09:00:00+01:00"
        payload["finished_at"] = "2026-12-21T09:01:00+01:00"
        payload["steps"] = {
            "incidents_teams": {
                "outcome": "success",
                "counters": {"calls": 2, "selected": 1},
                "spans": [
                    {
                        "kind": "agent_phase_wall",
                        "started_at": "2026-12-21T09:00:00.000+01:00",
                        "finished_at": "2026-12-21T09:00:00.250+01:00",
                    }
                ],
            }
        }

        expanded = daily_metrics.expand_compact_record(payload)

        self.assertEqual(list(daily_metrics.STEP_NAMES), [s["name"] for s in expanded["steps"]])
        self.assertEqual(250, expanded["steps"][0]["duration_ms"])
        self.assertEqual(2, expanded["steps"][0]["calls"])
        self.assertEqual("skipped", expanded["steps"][1]["outcome"])
        self.assertEqual(250, daily_metrics.validate_record(expanded)["agent_phase_wall_ms"])

    def test_compact_input_rejects_unknown_step_and_counter(self):
        payload = daily_metrics.compact_template_record()
        incomplete = dict(payload)
        incomplete.pop("publication")
        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.expand_compact_record(incomplete)

        payload["steps"] = {"unknown_step": {"outcome": "success"}}
        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.expand_compact_record(payload)

        payload["steps"] = {"incidents_teams": {"counters": {"title": "private"}}}
        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.expand_compact_record(payload)

    def test_validate_adds_run_id_and_calculates_total_duration(self):
        normalized = daily_metrics.validate_record(record_fixture())

        self.assertEqual(60_000, normalized["total_duration_ms"])
        self.assertEqual(100, normalized["instrumented_wall_ms"])
        self.assertEqual(100, normalized["tool_wall_ms"])
        self.assertEqual(100, normalized["mcp_wall_ms"])
        self.assertEqual(0, normalized["local_script_wall_ms"])
        self.assertEqual(0, normalized["dry_run_wall_ms"])
        self.assertEqual(0, normalized["agent_phase_wall_ms"])
        self.assertEqual(0, normalized["instrumentation_overlap_ms"])
        self.assertEqual(59_900, normalized["unattributed_wall_ms"])
        self.assertEqual(0.2, normalized["coverage_pct"])
        self.assertEqual(1, len(normalized["unattributed_gaps"]))
        self.assertRegex(normalized["run_id"], daily_metrics.RUN_ID_PATTERN)

    def test_parallel_spans_count_once_in_wall_union(self):
        payload = record_fixture()
        payload["steps"][0]["spans"][0]["kind"] = "agent_phase_wall"

        normalized = daily_metrics.validate_record(payload)

        self.assertEqual(100, normalized["instrumented_wall_ms"])
        self.assertEqual(
            100 * len(daily_metrics.STEP_NAMES),
            sum(step["duration_ms"] for step in normalized["steps"]),
        )

    def test_merge_timing_files_projects_metadata_into_step_spans(self):
        payload = record_fixture()
        first_step = payload["steps"][0]
        first_step["duration_ms"] = 100

        with tempfile.TemporaryDirectory() as temporary_directory:
            timing_root = Path(temporary_directory) / "timing"
            timing_file = timing_root / "incidents_teams" / "barrido" / "timing.json"
            timing_file.parent.mkdir(parents=True)
            timing_file.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "local_script",
                        "started_at": "2026-12-21T09:00:00.100+01:00",
                        "finished_at": "2026-12-21T09:00:00.200+01:00",
                        "duration_ms": 100,
                        "returncode": 0,
                        "timed_out": False,
                        "command": "must not be copied",
                    }
                ),
                encoding="utf-8",
            )

            merged = daily_metrics.merge_timing_files(payload, timing_root)

        first_step = merged["steps"][0]
        self.assertEqual(200, first_step["duration_ms"])
        self.assertEqual("local_script", first_step["spans"][-1]["kind"])
        self.assertNotIn("command", first_step["spans"][-1])
        self.assertEqual(200, daily_metrics.validate_record(merged)["tool_wall_ms"])

    def test_merge_timing_files_rejects_unknown_step_directory(self):
        payload = record_fixture()

        with tempfile.TemporaryDirectory() as temporary_directory:
            timing_root = Path(temporary_directory) / "timing"
            timing_file = timing_root / "unknown_step" / "command" / "timing.json"
            timing_file.parent.mkdir(parents=True)
            timing_file.write_text("{}", encoding="utf-8")

            with self.assertRaises(daily_metrics.MetricsError):
                daily_metrics.merge_timing_files(payload, timing_root)

    def test_merge_timing_files_counts_local_command_failures(self):
        payload = record_fixture()

        with tempfile.TemporaryDirectory() as temporary_directory:
            timing_root = Path(temporary_directory) / "timing"
            timing_file = timing_root / "incidents_teams" / "detail" / "timing.json"
            timing_file.parent.mkdir(parents=True)
            timing_file.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "local_script",
                        "started_at": "2026-12-21T09:00:00.100+01:00",
                        "finished_at": "2026-12-21T09:00:00.200+01:00",
                        "duration_ms": 100,
                        "returncode": 1,
                        "timed_out": False,
                    }
                ),
                encoding="utf-8",
            )

            merged = daily_metrics.merge_timing_files(payload, timing_root)

        self.assertEqual(1, merged["steps"][0]["errors"])

    def test_shared_detail_span_is_recorded_in_both_steps_but_counts_once(self):
        compact = daily_metrics.compact_template_record()
        compact["started_at"] = "2026-12-21T09:00:00+01:00"
        compact["finished_at"] = "2026-12-21T09:01:00+01:00"
        compact["steps"] = {
            "incidents_teams": {"outcome": "success"},
            "sprint_teams_replies": {"outcome": "success"},
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            timing_root = Path(temporary_directory) / "timing"
            timing_file = timing_root / "incidents_teams" / "detail" / "timing.json"
            timing_file.parent.mkdir(parents=True)
            timing_file.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "kind": "local_script",
                        "started_at": "2026-12-21T09:00:00.000+01:00",
                        "finished_at": "2026-12-21T09:00:00.100+01:00",
                        "duration_ms": 100,
                        "returncode": 0,
                        "timed_out": False,
                    }
                ),
                encoding="utf-8",
            )

            expanded = daily_metrics.expand_compact_record(compact)
            merged = daily_metrics.merge_timing_files(
                expanded,
                timing_root,
                ["sprint_teams_replies=incidents_teams/detail/timing.json"],
            )

        normalized = daily_metrics.validate_record(merged)
        self.assertEqual(100, merged["steps"][0]["duration_ms"])
        self.assertEqual(100, merged["steps"][7]["duration_ms"])
        self.assertEqual(100, normalized["local_script_wall_ms"])

    def test_agent_phase_wall_is_reported_separately_from_tool_time(self):
        payload = record_fixture()
        payload["steps"][0]["spans"][0].update(
            {
                "kind": "agent_phase_wall",
                "started_at": "2026-12-21T09:00:00.000+01:00",
                "finished_at": "2026-12-21T09:00:00.200+01:00",
                "duration_ms": 200,
            }
        )
        payload["steps"][0]["duration_ms"] = 200

        normalized = daily_metrics.validate_record(payload)
        summary = daily_metrics._summary(normalized)

        self.assertIn("wall de fase agente (no cómputo puro): incidents_teams 200 ms", summary)
        self.assertEqual(200, normalized["instrumented_wall_ms"])
        self.assertEqual(100, normalized["tool_wall_ms"])
        self.assertEqual(200, normalized["agent_phase_wall_ms"])
        self.assertEqual(100, normalized["instrumentation_overlap_ms"])

    def test_unattributed_gap_identifies_neighboring_stages(self):
        payload = record_fixture()
        payload["steps"][1]["spans"][0].update(
            {
                "started_at": "2026-12-21T09:00:00.500+01:00",
                "finished_at": "2026-12-21T09:00:00.600+01:00",
            }
        )

        normalized = daily_metrics.validate_record(payload)
        gap = normalized["unattributed_gaps"][0]

        self.assertEqual(400, gap["duration_ms"])
        self.assertIn("incidents_teams", gap["previous_steps"])
        self.assertEqual(["incidents_jira"], gap["next_steps"])

    def test_rejects_free_text_in_timing_spans(self):
        payload = record_fixture()
        payload["steps"][0]["spans"][0]["issue_key"] = "ITSMECOM-123"

        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record(payload)

    def test_rejects_measured_step_without_span(self):
        payload = record_fixture()
        payload["steps"][0]["spans"] = []

        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record(payload)

    def test_rejects_span_duration_inconsistent_with_timestamps(self):
        payload = record_fixture()
        payload["steps"][0]["duration_ms"] = 500
        payload["steps"][0]["spans"][0]["duration_ms"] = 500

        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record(payload)

    def test_rejects_free_text_fields_and_incomplete_steps(self):
        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record({**record_fixture(), "jira_key": "ITSMECOM-123"})

        incomplete = record_fixture()
        incomplete["steps"].pop()
        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record(incomplete)

        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record(
                {**record_fixture(), "publication": {"message": "private"}}
            )

    def test_rejects_unmeasured_duration_values(self):
        payload = record_fixture()
        payload["steps"][0]["duration_quality"] = "unavailable"

        with self.assertRaises(daily_metrics.MetricsError):
            daily_metrics.validate_record(payload)

    def test_appends_jsonl_without_overwriting_and_rejects_duplicate_run_id(self):
        first = daily_metrics.validate_record(
            {**record_fixture(), "run_id": "11111111-1111-4111-8111-111111111111"}
        )
        second = daily_metrics.validate_record(
            {**record_fixture(), "run_id": "22222222-2222-4222-8222-222222222222"}
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "deliverables" / "metrics.jsonl"

            daily_metrics.append_record(path, first)
            daily_metrics.append_record(path, second)

            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(2, len(lines))
            self.assertEqual(first["run_id"], json.loads(lines[0])["run_id"])
            self.assertEqual(second["run_id"], json.loads(lines[1])["run_id"])
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

            with self.assertRaises(daily_metrics.MetricsError):
                daily_metrics.append_record(path, first)

    def test_cli_prints_template_and_appends_stdin_record(self):
        template_stdout = StringIO()
        with redirect_stdout(template_stdout):
            self.assertEqual(0, daily_metrics.main(["--template"]))
        payload = json.loads(template_stdout.getvalue())
        compact_stdout = StringIO()
        with redirect_stdout(compact_stdout):
            self.assertEqual(0, daily_metrics.main(["--compact-template"]))
        self.assertEqual({}, json.loads(compact_stdout.getvalue())["steps"])
        with tempfile.TemporaryDirectory() as temporary_directory:
            compact_path = Path(temporary_directory) / "metrics.json"
            self.assertEqual(
                0,
                daily_metrics.main(
                    ["--compact-template", "--template-output", str(compact_path)]
                ),
            )
            self.assertEqual({}, json.loads(compact_path.read_text(encoding="utf-8"))["steps"])
        payload["started_at"] = "2026-12-21T09:00:00+01:00"
        payload["finished_at"] = "2026-12-21T09:00:01+01:00"

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "metrics.jsonl"
            stdout = StringIO()
            with patch("sys.stdin", StringIO(json.dumps(payload))), redirect_stdout(stdout):
                self.assertEqual(0, daily_metrics.main(["--output", str(path)]))

            self.assertIn("Métricas guardadas:", stdout.getvalue())
            self.assertEqual(1, len(path.read_text(encoding="utf-8").splitlines()))

    def test_cli_imports_timed_script_spans_from_timing_root(self):
        payload = daily_metrics.compact_template_record()
        payload["started_at"] = "2026-12-21T09:00:00+01:00"
        payload["finished_at"] = "2026-12-21T09:01:00+01:00"
        payload["steps"] = {
            "incidents_teams": {"outcome": "success"},
            "sprint_teams_replies": {"outcome": "success"},
        }
        timing_metadata = {
            "schema_version": 1,
            "kind": "local_script",
            "started_at": "2026-12-21T09:00:00.000+01:00",
            "finished_at": "2026-12-21T09:00:00.100+01:00",
            "duration_ms": 100,
            "returncode": 0,
            "timed_out": False,
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            timing_root = root / "timing"
            timing_file = timing_root / "incidents_teams" / "barrido" / "timing.json"
            timing_file.parent.mkdir(parents=True)
            timing_file.write_text(json.dumps(timing_metadata), encoding="utf-8")
            output_path = root / "metrics.jsonl"
            stdout = StringIO()
            with patch("sys.stdin", StringIO(json.dumps(payload))), redirect_stdout(stdout):
                result = daily_metrics.main(
                    [
                        "--output",
                        str(output_path),
                        "--timing-root",
                        str(timing_root),
                        "--share-timing",
                        "sprint_teams_replies=incidents_teams/barrido/timing.json",
                    ]
                )

            saved = json.loads(output_path.read_text(encoding="utf-8").splitlines()[0])

        self.assertEqual(0, result)
        self.assertEqual(100, saved["steps"][0]["duration_ms"])
        self.assertEqual("local_script", saved["steps"][0]["spans"][0]["kind"])
        self.assertEqual(100, saved["steps"][7]["duration_ms"])
        self.assertIn("Métricas guardadas:", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()

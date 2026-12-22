"""Pruebas unitarias del cruce de hilos Teams con tareas Jira y PRs."""

import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from scripts.filter_sprint_threads import (
    barrido_snapshot_payload,
    comprobar_cobertura,
    consecutive_roots_before_period,
    fetch_messages,
    filter_messages,
    messages_from_payload,
    teams_cli_environment,
)


class FilterSprintThreadsTest(unittest.TestCase):
    def test_barrido_snapshot_preserves_root_jira_and_pr_links_only(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "canal_01.json").write_text(
                '{"canal":1,"error":null,"hilos":[{"id":"42",'
                '"webUrl":"https://teams.test/thread/42",'
                '"fecha":"22/12/2026 10:00","titulo":"Seguimiento",'
                '"autor":"Autora","texto_raiz":"Comprobación de sprint",'
                '"n_respuestas":2,"jira_keys_raiz":["PACMAN-37281"],'
                '"prs_raiz":[],"prs":[{"url":"https://github.com/inditex/repo/pull/42"}]}],'
                '"coverage_complete":true}',
                encoding="utf-8",
            )

            payload = barrido_snapshot_payload(root)
            messages, truncated, pagination_known = messages_from_payload(payload)
            matches, roots, scanned, _, _ = filter_messages(
                messages,
                ["PACMAN-37281", "PACMAN-40817"],
                {
                    "PACMAN-37281": set(),
                    "PACMAN-40817": {"https://github.com/inditex/repo/pull/42"},
                },
                date(2026, 12, 1),
                date(2026, 12, 22),
            )
            complete, _ = comprobar_cobertura(
                messages, date(2026, 12, 1), truncated, pagination_known
            )

        self.assertEqual(1, roots)
        self.assertEqual(1, scanned)
        self.assertEqual(1, len(matches))
        self.assertEqual("PACMAN-37281", matches[0]["jira_matches"][0]["jira"])
        self.assertEqual("jira_key_opening_body", matches[0]["jira_matches"][0]["matched_by"])
        self.assertTrue(complete)

    def test_barrido_snapshot_fails_on_channel_error(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "canal_01.json").write_text(
                '{"canal":1,"error":"Graph unavailable","hilos":[]}',
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "no terminó correctamente"):
                barrido_snapshot_payload(root)

    def test_barrido_snapshot_does_not_claim_missing_coverage(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "canal_01.json").write_text(
                '{"canal":1,"error":null,"coverage_complete":false,"hilos":[]}',
                encoding="utf-8",
            )

            payload = barrido_snapshot_payload(root)
            messages, truncated, pagination_known = messages_from_payload(payload)
            complete, _ = comprobar_cobertura(
                messages, date(2026, 12, 1), truncated, pagination_known
            )

        self.assertFalse(complete)

    def test_messages_from_payload_tracks_pagination_metadata_presence(self):
        messages = [{"messageType": "message"}]

        wrapped = messages_from_payload(
            {
                "success": True,
                "data": messages,
                "metadata": {"pagination": {"hasNextPage": True}},
            }
        )
        raw = messages_from_payload(messages)

        self.assertEqual((messages, True, True), wrapped)
        self.assertEqual((messages, False, False), raw)

    def test_teams_cli_environment_adds_shared_scripts_and_preserves_existing_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shared = root / ".opencode" / "skills" / "_shared" / "scripts"
            shared.mkdir(parents=True)

            env = teams_cli_environment(root, {"PYTHONPATH": "/existing/site-packages"})

            self.assertEqual(
                f"{shared.resolve()}{os.pathsep}/existing/site-packages",
                env["PYTHONPATH"],
            )

    def test_teams_cli_environment_does_not_duplicate_shared_scripts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shared = root / ".opencode" / "skills" / "_shared" / "scripts"
            shared.mkdir(parents=True)
            shared_path = str(shared.resolve())

            env = teams_cli_environment(
                root, {"PYTHONPATH": f"{shared_path}{os.pathsep}/existing"}
            )

            self.assertEqual(
                f"{shared_path}{os.pathsep}/existing", env["PYTHONPATH"]
            )

    def test_fetch_messages_passes_workspace_environment_to_child_process(self):
        with (
            patch(
                "scripts.filter_sprint_threads.teams_cli_environment",
                return_value={"PYTHONPATH": "/workspace/shared/scripts"},
            ),
            patch(
                "scripts.filter_sprint_threads.subprocess.run",
                return_value=SimpleNamespace(returncode=0, stdout="{}", stderr=""),
            ) as run,
        ):
            fetch_messages(50, 2)

        self.assertEqual(
            "/workspace/shared/scripts", run.call_args.kwargs["env"]["PYTHONPATH"]
        )

    def test_two_consecutive_roots_before_period_certify_window_boundary(self):
        messages = [
            {
                "messageType": "message",
                "createdDateTime": "2026-12-10T10:00:00Z",
            },
            {
                "messageType": "message",
                "createdDateTime": "2026-11-20T10:00:00Z",
            },
            {
                "messageType": "message",
                "createdDateTime": "2026-11-19T10:00:00Z",
            },
        ]

        self.assertEqual(2, consecutive_roots_before_period(messages, date(2026, 11, 21)))

    def test_one_outlier_root_before_period_does_not_certify_window_boundary(self):
        messages = [
            {
                "messageType": "message",
                "createdDateTime": "2026-12-10T10:00:00Z",
            },
            {
                "messageType": "message",
                "createdDateTime": "2026-11-20T10:00:00Z",
            },
            {
                "messageType": "message",
                "createdDateTime": "2026-12-09T10:00:00Z",
            },
        ]

        self.assertEqual(0, consecutive_roots_before_period(messages, date(2026, 11, 21)))

    def test_truncated_source_is_complete_after_certified_root_boundary(self):
        messages = [
            {"messageType": "message", "createdDateTime": "2026-12-10T10:00:00Z"},
            {"messageType": "message", "createdDateTime": "2026-11-20T10:00:00Z"},
            {"messageType": "message", "createdDateTime": "2026-11-19T10:00:00Z"},
        ]

        complete, roots_before = comprobar_cobertura(
            messages,
            date(2026, 11, 21),
            source_truncated=True,
            pagination_known=True,
        )

        self.assertTrue(complete)
        self.assertEqual(2, roots_before)

    def test_truncated_source_without_boundary_remains_incomplete(self):
        messages = [
            {"messageType": "message", "createdDateTime": "2026-12-10T10:00:00Z"},
            {"messageType": "message", "createdDateTime": "2026-11-20T10:00:00Z"},
        ]

        complete, roots_before = comprobar_cobertura(
            messages,
            date(2026, 11, 21),
            source_truncated=True,
            pagination_known=True,
        )

        self.assertFalse(complete)
        self.assertEqual(1, roots_before)

    def test_exhausted_source_is_complete_without_old_roots(self):
        messages = [
            {"messageType": "message", "createdDateTime": "2026-12-10T10:00:00Z"}
        ]

        complete, roots_before = comprobar_cobertura(
            messages,
            date(2026, 11, 21),
            source_truncated=False,
            pagination_known=True,
        )

        self.assertTrue(complete)
        self.assertEqual(0, roots_before)

    def test_missing_pagination_metadata_does_not_claim_source_exhaustion(self):
        messages = [
            {"messageType": "message", "createdDateTime": "2026-12-10T10:00:00Z"}
        ]

        complete, roots_before = comprobar_cobertura(
            messages,
            date(2026, 11, 21),
            source_truncated=False,
            pagination_known=False,
        )

        self.assertFalse(complete)
        self.assertEqual(0, roots_before)

    def test_matches_key_in_title_body_and_confirmed_pr_in_precedence_order(self):
        messages = [
            {
                "id": "1",
                "messageType": "message",
                "createdDateTime": "2026-12-17T11:00:00Z",
                "subject": "PACMAN-37281 review",
                "body": {"content": "PR https://github.com/inditex/repo/pull/42"},
                "webUrl": "https://teams.test/thread/1",
                "from": {"user": {"displayName": "Autora"}},
            },
            {
                "id": "2",
                "messageType": "message",
                "createdDateTime": "2026-12-16T11:00:00Z",
                "subject": "Revisión diaria",
                "body": {"content": "Revisad PACMAN-37281."},
                "webUrl": "https://teams.test/thread/2",
                "from": {"user": {"displayName": "Autora"}},
            },
            {
                "id": "3",
                "messageType": "message",
                "createdDateTime": "2026-12-15T11:00:00Z",
                "subject": "Revisión diaria",
                "body": {"content": "https://github.com/inditex/repo/pull/42"},
                "webUrl": "https://teams.test/thread/3",
                "from": {"user": {"displayName": "Autora"}},
            },
            {
                "id": "4",
                "messageType": "message",
                "createdDateTime": "2026-12-14T11:00:00Z",
                "subject": "Tema parecido, sin vínculo",
                "body": {"content": "Este es otro problema."},
                "webUrl": "https://teams.test/thread/4",
            },
            {
                "id": "5",
                "messageType": "message",
                "replyToId": "parent",
                "createdDateTime": "2026-12-16T12:00:00Z",
                "subject": "PACMAN-37281",
                "body": {"content": "Respuesta, no raíz"},
            },
        ]

        matches, roots_in_window, scanned, nearest_before, oldest_root = filter_messages(
            messages,
            ["PACMAN-37281"],
            {"PACMAN-37281": {"https://github.com/inditex/repo/pull/42"}},
            date(2026, 12, 1),
            date(2026, 12, 21),
        )

        self.assertEqual(4, roots_in_window)
        self.assertEqual(5, scanned)
        self.assertEqual(3, len(matches))
        self.assertEqual("jira_key_title", matches[0]["jira_matches"][0]["matched_by"])
        self.assertEqual("jira_key_opening_body", matches[1]["jira_matches"][0]["matched_by"])
        self.assertEqual("associated_pr_url", matches[2]["jira_matches"][0]["matched_by"])
        self.assertIsNone(nearest_before)
        self.assertEqual("2026-12-14T12:00:00+01:00", oldest_root.isoformat())

    def test_excludes_roots_outside_window_and_deleted_messages(self):
        messages = [
            {
                "id": "old",
                "messageType": "message",
                "createdDateTime": "2026-10-01T10:00:00Z",
                "subject": "PACMAN-37281",
                "body": {"content": ""},
            },
            {
                "id": "boundary",
                "messageType": "message",
                "createdDateTime": "2026-11-20T22:00:00Z",
                "subject": "Anterior al periodo",
                "body": {"content": ""},
            },
            {
                "id": "deleted",
                "messageType": "message",
                "createdDateTime": "2026-12-15T10:00:00Z",
                "deletedDateTime": "2026-12-16T10:00:00Z",
                "subject": "PACMAN-37281",
                "body": {"content": ""},
            },
        ]

        matches, roots_in_window, scanned, nearest_before, _ = filter_messages(
            messages, ["PACMAN-37281"], {}, date(2026, 11, 21), date(2026, 12, 21)
        )

        self.assertEqual([], matches)
        self.assertEqual(0, roots_in_window)
        self.assertEqual(3, scanned)
        self.assertEqual("2026-11-20T23:00:00+01:00", nearest_before.isoformat())


if __name__ == "__main__":
    unittest.main()

"""Pruebas unitarias del cruce de hilos Teams con tareas Jira y PRs."""

import unittest
from datetime import date

from scripts.filter_sprint_threads import filter_messages


class FilterSprintThreadsTest(unittest.TestCase):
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

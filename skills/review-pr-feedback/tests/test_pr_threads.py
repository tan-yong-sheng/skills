#!/usr/bin/env python3
"""Tests for the pr-threads script.

Run: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "pr-threads"

spec = importlib.util.spec_from_loader(
    "pr_threads", importlib.machinery.SourceFileLoader("pr_threads", str(SCRIPT))
)
pr_threads = importlib.util.module_from_spec(spec)
sys.modules["pr_threads"] = pr_threads
spec.loader.exec_module(pr_threads)


class FormatThreadsTest(unittest.TestCase):
    def test_no_unresolved_threads(self):
        self.assertEqual(
            pr_threads.format_threads([], False), "No unresolved review threads."
        )

    def test_truncated_listing_is_flagged(self):
        out = pr_threads.format_threads([], True)
        self.assertIn("truncated", out)

    def test_line_carries_id_path_outdated_author_and_snippet(self):
        threads = [
            {
                "id": "PRRT_1",
                "isResolved": False,
                "isOutdated": True,
                "path": "src/a.ts",
                "line": 12,
                "comments": {
                    "nodes": [
                        {"author": {"login": "eps1lon"}, "body": "please fix  this"}
                    ]
                },
            }
        ]
        out = pr_threads.format_threads(threads, False)
        self.assertIn("PRRT_1", out)
        self.assertIn("src/a.ts:12", out)
        self.assertIn("outdated", out)
        self.assertIn("@eps1lon", out)
        self.assertIn("please fix this", out)

    def test_resolved_threads_are_not_listed(self):
        threads = [
            {
                "id": "PRRT_1",
                "isResolved": True,
                "comments": {"nodes": [{"author": {"login": "a"}, "body": "x"}]},
            }
        ]
        self.assertEqual(
            pr_threads.format_threads(threads, False), "No unresolved review threads."
        )

    def test_listing_is_capped(self):
        threads = [
            {
                "id": f"PRRT_{i}",
                "isResolved": False,
                "comments": {"nodes": [{"author": {"login": "a"}, "body": "x"}]},
            }
            for i in range(pr_threads.LISTED_CAP + 5)
        ]
        out = pr_threads.format_threads(threads, False)
        self.assertIn(f"and {5} more (not listed)", out)


class ResolvePrTest(unittest.TestCase):
    def test_parses_owner_repo_and_number_from_url(self):
        def fake_gh(args, stdin=None):
            return '{"number": 7, "url": "https://github.com/o/r/pull/7"}'

        with mock.patch.object(pr_threads, "gh", fake_gh):
            self.assertEqual(pr_threads.resolve_pr("7", None), ("o", "r", 7))

    def test_rejects_a_url_that_is_not_a_pull_request(self):
        with mock.patch.object(
            pr_threads,
            "gh",
            lambda args, stdin=None: '{"number": 1, "url": "https://github.com/o/r"}',
        ):
            with self.assertRaises(SystemExit) as ctx:
                pr_threads.resolve_pr("1", None)
        self.assertEqual(ctx.exception.code, 1)

    def test_rejects_a_host_other_than_github_com(self):
        # Thread ids live on the GitHub host the pull request came from, so a
        # GitHub Enterprise host is refused rather than resolved against the
        # default host.
        def fake_gh(args, stdin=None):
            return '{"number": 7, "url": "https://ghe.example.com/o/r/pull/7"}'

        with mock.patch.object(pr_threads, "gh", fake_gh):
            with self.assertRaises(SystemExit) as ctx:
                pr_threads.resolve_pr("7", None)
        self.assertEqual(ctx.exception.code, 1)


class OwnershipTest(unittest.TestCase):
    def test_thread_from_another_pull_request_is_refused(self):
        with mock.patch.object(
            pr_threads,
            "graphql",
            lambda query, variables: {
                "node": {
                    "pullRequest": {
                        "number": 9,
                        "repository": {"nameWithOwner": "o/r"},
                    }
                }
            },
        ):
            message = pr_threads.check_ownership("PRRT_1", "o", "r", 7)
        self.assertIsNotNone(message)
        self.assertIn("belongs to o/r#9", message)

    def test_matching_thread_is_allowed(self):
        with mock.patch.object(
            pr_threads,
            "graphql",
            lambda query, variables: {
                "node": {
                    "pullRequest": {
                        "number": 7,
                        "repository": {"nameWithOwner": "O/R"},
                    }
                }
            },
        ):
            self.assertIsNone(pr_threads.check_ownership("PRRT_1", "o", "r", 7))

    def test_thread_without_a_pull_request_is_refused(self):
        with mock.patch.object(
            pr_threads, "graphql", lambda query, variables: {"node": {}}
        ):
            message = pr_threads.check_ownership("PRRT_1", "o", "r", 7)
        self.assertIsNotNone(message)


class ReplyTest(unittest.TestCase):
    def test_empty_body_is_rejected(self):
        args = type("Args", (), {"pr": "7", "repo": None, "id": "PRRT_1", "body": "  "})()
        with mock.patch.object(
            pr_threads, "resolve_pr", lambda pr, repo: ("o", "r", 7)
        ), mock.patch.object(
            pr_threads, "check_ownership", lambda *a, **k: None
        ):
            with self.assertRaises(SystemExit) as ctx:
                pr_threads.cmd_reply(args)
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()

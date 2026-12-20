from __future__ import annotations

import ast
import base64
from contextlib import redirect_stderr, redirect_stdout
import copy
import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
import zipfile
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from scripts import execute_helper_plan as executor
from scripts import recompute_helper_inputs as recompute


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RegisterTests(unittest.TestCase):
    def test_real_register_and_npm_inventory_are_internally_consistent(self):
        register_path = REPO / "extensions/tubehaus/evidence/all-helper-input-register.json"
        register, npm, _ = recompute.load_register(REPO, register_path)
        self.assertEqual(register["revision"], 2)
        self.assertFalse(register["pinsComplete"])
        self.assertEqual(len(register["primaryInputs"]), 17)
        self.assertEqual(len(npm["entries"]), 363)
        self.assertEqual(set(npm["installTimeScriptPackages"]), {"node_modules/@swc/core", "node_modules/canvas"})
        self.assertEqual(len(executor._npm_selection(npm, "build-windows-x64")), 322)
        self.assertEqual(len(executor._npm_selection(npm, "runtime-windows-x64")), 188)
        self.assertTrue(any("not security sandboxes" in item for item in register["blockingGaps"]))

    def test_offline_primary_recompute_checks_size_and_digest(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            data = b"abc"
            entry = {
                "id": "test-input", "url": "https://example.com/input.bin",
                "allowedHosts": ["example.com"], "format": "file", "size": 3, "sha256": sha(data),
                "verification": {"status": "publisher-reported"},
            }
            destination = cache / "primary/test-input.bin"
            destination.parent.mkdir(parents=True)
            destination.write_bytes(data)
            result = recompute.recompute_one(cache, entry, npm=False, offline=True)
            self.assertTrue(result["ok"])
            self.assertEqual(result["actualSize"], 3)
            destination.write_bytes(b"abd")
            result = recompute.recompute_one(cache, entry, npm=False, offline=True)
            self.assertFalse(result["ok"])
            self.assertTrue(destination.exists(), "a pre-existing cache file must not be deleted on mismatch")
            result = recompute.recompute_one(cache, entry, npm=False, offline=False)
            self.assertFalse(result["ok"])
            self.assertIn("CACHE_EXISTS", result["error"])

    def test_offline_npm_recompute_checks_sha512_integrity(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            data = b"locked tarball bytes"
            entry = {
                "id": "npm-test-input", "packagePath": "node_modules/test",
                "url": "https://registry.npmjs.org/test/-/test-1.0.0.tgz",
                "allowedHosts": ["registry.npmjs.org"], "format": "tar.gz",
                "size": len(data), "sha256": sha(data),
                "integrity": "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode(),
            }
            destination = cache / "npm/npm-test-input.tgz"
            destination.parent.mkdir(parents=True)
            destination.write_bytes(data)
            self.assertTrue(recompute.recompute_one(cache, entry, npm=True, offline=True)["ok"])
            entry["integrity"] = "sha512-" + base64.b64encode(bytes(64)).decode()
            self.assertFalse(recompute.recompute_one(cache, entry, npm=True, offline=True)["ok"])

    def test_ci_receipt_cannot_be_minted_outside_actions(self):
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "CI receipts require GitHub Actions"):
                recompute.recompute(
                    REPO, REPO / "extensions/tubehaus/evidence/all-helper-input-register.json",
                    Path(temporary), input_ids=[], all_primary=True, all_npm=True,
                    offline=False, ci=True, plan_path=REPO / "extensions/tubehaus/evidence/all-helper-staging-plan.json",
                )


class RecomputeReceiptTests(unittest.TestCase):
    def fixture(self, root: Path, primary: list[dict], npm_entries: list[dict]):
        repo = root / "repo"
        repo.mkdir()
        register_path = repo / "register.json"
        npm_path = repo / "npm.json"
        plan_path = repo / "plan.json"
        register_path.write_text("{}\n")
        npm_path.write_text("{}\n")
        active = {
            relative: sha((relative + str(index)).encode())
            for index, relative in enumerate(recompute.ACTIVE_REDUCED_CORE_PATHS)
        }
        plan_path.write_text(json.dumps({
            "activeManifestSha256": active[recompute.ACTIVE_REDUCED_CORE_PATHS[0]],
            "activeFilesSha256": active,
        }))
        document = {"revision": 2, "primaryInputs": primary}
        npm = {"entries": npm_entries}
        return repo, register_path, npm_path, plan_path, active, document, npm

    def test_ci_missing_size_preflight_runs_no_downloads_and_covers_every_selection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            primary = [
                {"id": "complete-input", "selected": True, "size": 1, "sha256": "a" * 64,
                 "url": "https://example.com/complete", "format": "file"},
                {"id": "missing-size", "selected": True, "size": None, "sha256": "b" * 64,
                 "url": "https://example.com/missing", "format": "file"},
            ]
            npm_entries = [{
                "id": "npm-input", "size": 2, "sha256": "c" * 64, "integrity": "sha512-test",
                "packagePath": "node_modules/test", "url": "https://registry.npmjs.org/test.tgz",
            }]
            repo, register, npm_path, plan, active, document, npm = self.fixture(root, primary, npm_entries)
            environment = {
                "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "Deniz-1114/atlas-extensions",
                "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "d" * 40,
                "GITHUB_SERVER_URL": "https://github.com",
            }
            with (
                mock.patch.dict(os.environ, environment, clear=True),
                mock.patch.object(recompute, "load_register", return_value=(document, npm, npm_path)),
                mock.patch.object(recompute, "_active_reduced_core_hashes", side_effect=[active, active]),
                mock.patch.object(recompute, "recompute_one") as download,
            ):
                receipt = recompute.recompute(
                    repo, register, root / "cache", input_ids=[], all_primary=True,
                    all_npm=True, offline=False, ci=True, plan_path=plan,
                )
            download.assert_not_called()
            self.assertFalse(receipt["ok"])
            self.assertFalse(receipt["completeRegisterCoverage"])
            self.assertEqual(receipt["selectedInputCount"], 3)
            self.assertEqual(receipt["passedInputCount"], 0)
            self.assertFalse(receipt["manifestModified"])
            self.assertFalse(receipt["activeFilesModified"])
            self.assertTrue(receipt["activeFilesMatchPlan"])
            self.assertEqual(receipt["ci"]["commitSha"], "d" * 40)
            self.assertIn("SIZE_PIN_MISSING", receipt["inputs"][1]["error"])
            self.assertIn("NOT_RUN", receipt["inputs"][0]["error"])
            self.assertIn("NOT_RUN", receipt["inputs"][2]["error"])

    def test_active_file_change_makes_otherwise_successful_receipt_fail(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            primary = [{
                "id": "complete-input", "selected": True, "size": 1, "sha256": "a" * 64,
                "url": "https://example.com/complete", "format": "file",
            }]
            repo, register, npm_path, plan, active, document, npm = self.fixture(root, primary, [])
            changed = dict(active)
            changed[recompute.ACTIVE_REDUCED_CORE_PATHS[0]] = "0" * 64
            with (
                mock.patch.object(recompute, "load_register", return_value=(document, npm, npm_path)),
                mock.patch.object(recompute, "_active_reduced_core_hashes", side_effect=[active, changed]),
                mock.patch.object(recompute, "recompute_one", return_value={"ok": True}),
            ):
                receipt = recompute.recompute(
                    repo, register, root / "cache", input_ids=["complete-input"],
                    all_primary=False, all_npm=False, offline=True, plan_path=plan,
                )
            self.assertFalse(receipt["ok"])
            self.assertTrue(receipt["manifestModified"])
            self.assertTrue(receipt["activeFilesModified"])
            self.assertFalse(receipt["planModified"])


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = REPO / "extensions/tubehaus/evidence/all-helper-staging-plan.json"
        cls.register_path = REPO / "extensions/tubehaus/evidence/all-helper-input-register.json"
        cls.plan = json.loads(cls.path.read_text())

    def load(self, plan):
        with tempfile.TemporaryDirectory(dir=REPO) as temporary:
            path = Path(temporary) / "plan.json"
            path.write_text(json.dumps(plan))
            return executor.load_plan(REPO, path, self.register_path)

    def test_real_plan_is_structurally_valid_but_not_executable(self):
        plan, register, npm, _ = executor.load_plan(REPO, self.path, self.register_path)
        self.assertEqual(plan["inputRegisterRevision"], register["revision"])
        self.assertEqual(len(plan["steps"]), 30)
        npm_path = REPO / register["npmLock"]["path"]
        gates = executor._review_gates(plan, self.path, self.register_path, register, npm_path, REPO)
        self.assertIn("plan declares unresolved execution blockers", gates)
        self.assertIn("two distinct current independent trust reviews are required", gates)
        receipt_gates = executor._receipt_gates(None, plan, self.path, self.register_path, npm_path)
        self.assertEqual(receipt_gates, ["complete CI recompute receipt is required"])

    def test_stale_register_revision_is_refused(self):
        plan = copy.deepcopy(self.plan)
        plan["inputRegisterRevision"] += 1
        with self.assertRaisesRegex(ValueError, "stale"):
            self.load(plan)

    def test_node_eval_is_refused_but_typescript_config_arg_is_allowed(self):
        plan = copy.deepcopy(self.plan)
        step = next(item for item in plan["steps"] if item["id"] == "check-bgutil-types")
        self.assertIn("-p", step["argv"])
        self.load(plan)
        step["argv"].insert(0, "--eval=process.exit(1)")
        with self.assertRaisesRegex(ValueError, "Inline/eval"):
            self.load(plan)

    def test_reserved_environment_and_copy_hash_are_refused(self):
        plan = copy.deepcopy(self.plan)
        step = next(item for item in plan["steps"] if item["id"] == "check-bgutil-types")
        step["env"]["PATH"] = "C:/unreviewed"
        with self.assertRaisesRegex(ValueError, "Unsafe run environment"):
            self.load(plan)
        plan = copy.deepcopy(self.plan)
        step = next(item for item in plan["steps"] if item["id"] == "check-bgutil-types")
        step["env"]["WinDir"] = "C:/unreviewed"
        with self.assertRaisesRegex(ValueError, "Unsafe run environment"):
            self.load(plan)
        plan = copy.deepcopy(self.plan)
        step = next(item for item in plan["steps"] if item["id"] == "check-bgutil-types")
        step["env"]["no_color"] = "1"
        with self.assertRaisesRegex(ValueError, "case-insensitive duplicate"):
            self.load(plan)
        plan = copy.deepcopy(self.plan)
        step = next(item for item in plan["steps"] if item["id"] == "copy-caddyfile")
        step["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Copy source"):
            self.load(plan)

    def test_complete_receipt_requires_every_exact_input_result(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan_path = root / "plan.json"
            plan_path.write_text("{\"plan\":true}\n")
            register_path = root / "register.json"
            npm_path = root / "npm.json"
            primary = {"id": "primary-input", "selected": True, "size": 1, "sha256": "a" * 64}
            npm_entry = {"id": "npm-input", "size": 2, "sha256": "b" * 64}
            register_path.write_text(json.dumps({"primaryInputs": [primary]}))
            npm_path.write_text(json.dumps({"entries": [npm_entry]}))

            def result(entry):
                return {
                    "id": entry["id"], "ok": True, "actualSize": entry["size"],
                    "actualSha256": entry["sha256"], "expectedSize": entry["size"],
                    "expectedSha256": entry["sha256"],
                }

            receipt = {
                "format": recompute.FORMAT, "ok": True,
                "scope": "ci-payload-verification-no-execution", "offline": False,
                "completeRegisterCoverage": True, "registerUnchanged": True,
                "manifestModified": False, "activeFilesModified": False,
                "activeFilesMatchPlan": True, "activeFilesSha256": {"active": "e" * 64},
                "planModified": False, "installationPermissionGranted": False,
                "supportPromoted": False, "registerSha256": executor._digest(register_path),
                "npmInventorySha256": executor._digest(npm_path),
                "planSha256": executor._digest(plan_path),
                "inputs": [result(primary), result(npm_entry)],
                "ci": {
                    "commitSha": "c" * 40, "runId": "123", "runAttempt": "1",
                    "repository": executor.REPOSITORY,
                    "runUrl": f"https://github.com/{executor.REPOSITORY}/actions/runs/123",
                },
            }
            plan = {"requiredInputs": ["primary-input"], "activeFilesSha256": {"active": "e" * 64}}
            receipt_path = root / "receipt.json"
            receipt_path.write_text(json.dumps(receipt))
            self.assertEqual(executor._receipt_gates(receipt_path, plan, plan_path, register_path, npm_path, "c" * 40), [])
            self.assertTrue(executor._receipt_gates(receipt_path, plan, plan_path, register_path, npm_path, "d" * 40))
            receipt["inputs"].pop()
            receipt_path.write_text(json.dumps(receipt))
            self.assertTrue(executor._receipt_gates(receipt_path, plan, plan_path, register_path, npm_path))
            receipt["inputs"] = [result(primary), result(npm_entry)]
            receipt["inputs"][1]["actualSha256"] = "0" * 64
            receipt_path.write_text(json.dumps(receipt))
            self.assertTrue(executor._receipt_gates(receipt_path, plan, plan_path, register_path, npm_path))

    def test_execution_fails_before_staging_when_gates_are_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(executor, "_external_review_gates") as external:
                with self.assertRaisesRegex(ValueError, "Execution gates failed"):
                    executor.execute_plan(
                        REPO, self.path, self.register_path, root / "missing-receipt.json",
                        root / "cache", root / "staging",
                    )
            external.assert_not_called()
            self.assertFalse((root / "staging").exists())

    def test_strict_static_check_rejects_stale_bindings_without_network(self):
        def run(review_gates, repository_gates):
            stdout = io.StringIO()
            stderr = io.StringIO()
            argv = [
                "execute_helper_plan.py", "--plan",
                "extensions/tubehaus/evidence/all-helper-staging-plan.json",
                "--require-current-bindings",
            ]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(executor, "_review_gates", return_value=review_gates),
                mock.patch.object(executor, "_repository_state", return_value=("c" * 40, repository_gates)),
                mock.patch.object(executor, "_fetch_github_reviews") as fetch,
                redirect_stdout(stdout), redirect_stderr(stderr),
            ):
                code = executor.main()
            fetch.assert_not_called()
            return code, stdout.getvalue(), stderr.getvalue()

        code, _, error = run(["helper implementation changed; revise and re-review the plan: scripts/execute_helper_plan.py"], [])
        self.assertEqual(code, 1)
        self.assertIn("Current binding checks failed", error)
        code, output, error = run([], [])
        self.assertEqual(code, 0, error)
        result = json.loads(output)
        self.assertTrue(result["ok"])
        self.assertFalse(result["executionReady"])
        self.assertIn("external GitHub review API verification has not run in static-check mode", result["blockingGates"])
        code, _, error = run([], ["execution requires a clean repository with no uncommitted or untracked files"])
        self.assertEqual(code, 1)
        self.assertIn("Current binding checks failed", error)


class ReviewAncestryTests(unittest.TestCase):
    def test_metadata_descendant_head_accepts_reviewed_ancestor(self):
        commit = "a" * 40
        head = "b" * 40
        plan = {"independentReviews": [{"reviewedCommitSha256": commit}]}
        with mock.patch.object(executor, "_run_bounded", return_value={"exitCode": 0}) as run:
            ancestors, gates = executor._review_commit_ancestors(REPO, plan, head)
        self.assertEqual(ancestors, {commit})
        self.assertEqual(gates, [])
        self.assertEqual(
            run.call_args.args[0],
            ["git", "-C", str(REPO), "merge-base", "--is-ancestor", commit, head],
        )
        self.assertEqual(run.call_args.kwargs["allowed_exit_codes"], frozenset({0, 1}))

    def test_non_ancestor_invalid_commit_and_git_failure_are_closed(self):
        commit = "a" * 40
        head = "b" * 40
        plan = {"independentReviews": [{"reviewedCommitSha256": commit}]}
        with mock.patch.object(executor, "_run_bounded", return_value={"exitCode": 1}):
            ancestors, gates = executor._review_commit_ancestors(REPO, plan, head)
        self.assertEqual(ancestors, set())
        self.assertTrue(any("not an ancestor" in gate for gate in gates))
        with mock.patch.object(executor, "_run_bounded") as run:
            ancestors, gates = executor._review_commit_ancestors(REPO, {"independentReviews": [{"reviewedCommitSha256": "bad"}]}, head)
        run.assert_not_called()
        self.assertEqual(ancestors, set())
        self.assertTrue(gates)
        with mock.patch.object(executor, "_run_bounded", side_effect=executor.PlanError("git failed")):
            ancestors, gates = executor._review_commit_ancestors(REPO, plan, head)
        self.assertEqual(ancestors, set())
        self.assertTrue(any("ancestry check failed" in gate for gate in gates))


class ExternalReviewTests(unittest.TestCase):
    def setUp(self):
        self.plan_path = REPO / "extensions/tubehaus/evidence/all-helper-staging-plan.json"
        self.register_path = REPO / "extensions/tubehaus/evidence/all-helper-input-register.json"
        self.npm_path = REPO / "extensions/tubehaus/evidence/bgutil-npm-inputs.json"
        self.plan = json.loads(self.plan_path.read_text())
        self.plan_digest = executor._review_digest(self.plan)
        self.commit = "c" * 40
        self.reviews = []
        for review_id, reviewer in ((101, "alice"), (102, "bob")):
            self.reviews.append({
                "reviewer": reviewer, "pullRequest": 8, "reviewId": review_id,
                "url": f"https://github.com/{executor.REPOSITORY}/pull/8",
                "reviewedCommitSha256": self.commit,
                "reviewedPlanSha256": self.plan_digest,
                "reviewedRegisterSha256": executor._digest(self.register_path),
                "reviewedNpmInventorySha256": executor._digest(self.npm_path),
            })
        self.plan["independentReviews"] = copy.deepcopy(self.reviews)
        self.payloads = [self.make_payload(review, index) for index, review in enumerate(self.reviews)]

    def make_payload(self, review, index=0, **changes):
        commit = review["reviewedCommitSha256"]
        body = "\n".join((
            "ATLAS-TRUST-REVIEW-v1", self.plan_digest,
            executor._digest(self.register_path), executor._digest(self.npm_path), commit,
        ))
        payload = {
            "id": review["reviewId"],
            "pull_request_url": f"https://api.github.com/repos/{executor.REPOSITORY}/pulls/{review['pullRequest']}",
            "user": {"login": review["reviewer"]}, "state": "APPROVED",
            "commit_id": commit, "author_association": "NONE", "body": body,
            "submitted_at": f"2026-12-19T12:0{index}:00Z",
        }
        payload.update(changes)
        return payload

    def verify(self, plan=None, ancestor_commits=None, payloads=None):
        with mock.patch.object(
            executor, "_fetch_github_reviews",
            return_value=copy.deepcopy(self.payloads if payloads is None else payloads),
        ) as fetch:
            gates = executor._external_review_gates(
                self.plan if plan is None else plan, self.register_path, self.npm_path,
                {self.commit} if ancestor_commits is None else ancestor_commits,
            )
        return gates, fetch

    def test_two_current_non_owner_approvals_pass_static_and_api_checks(self):
        register, _, _ = recompute.load_register(REPO, self.register_path)
        gates = executor._review_gates(
            self.plan, self.plan_path, self.register_path, register, self.npm_path, REPO,
        )
        self.assertNotIn("two distinct current independent trust reviews are required", gates)
        self.assertFalse(any(gate.startswith("independent review is invalid") for gate in gates))
        gates, fetch = self.verify()
        self.assertEqual(gates, [])
        fetch.assert_called_once_with(8)

    def test_api_state_owner_identity_commit_body_and_duplicates_are_rejected(self):
        mutations = (
            ("state", "CHANGES_REQUESTED"),
            ("author_association", "OWNER"),
            ("commit_id", "0" * 40),
            ("body", "unbound review"),
            ("login", "mallory"),
        )
        for field, value in mutations:
            with self.subTest(field=field):
                payloads = copy.deepcopy(self.payloads)
                if field == "login":
                    payloads[0]["user"]["login"] = value
                else:
                    payloads[0][field] = value
                gates, _ = self.verify(payloads=payloads)
                self.assertTrue(gates)
        duplicate = copy.deepcopy(self.plan)
        duplicate["independentReviews"][1]["reviewer"] = "alice"
        payloads = copy.deepcopy(self.payloads)
        payloads[1]["user"]["login"] = "alice"
        gates, _ = self.verify(plan=duplicate, payloads=payloads)
        self.assertTrue(any("two verified distinct" in gate for gate in gates))

    def test_superseded_approval_and_non_ancestor_are_rejected_but_comment_is_not_a_decision(self):
        later_change = self.make_payload(
            {"reviewId": 103, "pullRequest": 8, "reviewer": "alice", "reviewedCommitSha256": self.commit},
            index=3, state="CHANGES_REQUESTED", body="later change",
        )
        gates, _ = self.verify(payloads=self.payloads + [later_change])
        self.assertTrue(any("101" in gate for gate in gates))
        later_comment = self.make_payload(
            {"reviewId": 103, "pullRequest": 8, "reviewer": "alice", "reviewedCommitSha256": self.commit},
            index=3, state="COMMENTED", body="comment only",
        )
        gates, _ = self.verify(payloads=self.payloads + [later_comment])
        self.assertEqual(gates, [])
        gates, _ = self.verify(ancestor_commits=set())
        self.assertTrue(any("two verified distinct" in gate for gate in gates))

    def test_review_network_failure_and_malformed_history_are_closed(self):
        with mock.patch.object(executor, "_fetch_github_reviews", side_effect=OSError("offline")):
            gates = executor._external_review_gates(self.plan, self.register_path, self.npm_path, {self.commit})
        self.assertTrue(any("verification failed" in gate for gate in gates))
        malformed = copy.deepcopy(self.payloads)
        malformed[0]["submitted_at"] = "not-a-time"
        gates, _ = self.verify(payloads=malformed)
        self.assertTrue(any("verification failed" in gate for gate in gates))


class GitHubFetcherTests(unittest.TestCase):
    def test_fixed_origin_no_proxy_redirect_refusal_and_timeout(self):
        url = f"https://api.github.com/repos/{executor.REPOSITORY}/pulls/8/reviews?per_page=100&page=2"
        response = mock.MagicMock()
        response.status = 200
        response.geturl.return_value = url
        response.read.return_value = b"[]"
        response.__enter__.return_value = response
        opener = mock.MagicMock()
        opener.open.return_value = response
        with (
            mock.patch.dict(os.environ, {}, clear=True),
            mock.patch.object(executor.urllib.request, "build_opener", return_value=opener) as build,
        ):
            self.assertEqual(executor._fetch_github_review_page(8, 2), [])
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, url)
        self.assertEqual(opener.open.call_args.kwargs, {"timeout": 20})
        handlers = build.call_args.args
        proxy = next(handler for handler in handlers if isinstance(handler, executor.urllib.request.ProxyHandler))
        self.assertEqual(proxy.proxies, {})
        self.assertTrue(any(isinstance(handler, executor._NoRedirectHandler) for handler in handlers))
        with self.assertRaisesRegex(ValueError, "redirects are forbidden"):
            executor._NoRedirectHandler().redirect_request(None, None, 302, None, None, "https://example.com")

    def test_review_pagination_is_bounded(self):
        with mock.patch.object(executor, "_fetch_github_review_page", return_value=[{} for _ in range(100)]) as page:
            with self.assertRaisesRegex(ValueError, "1,000-review"):
                executor._fetch_github_reviews(8)
        self.assertEqual(page.call_count, 10)
        self.assertEqual(page.call_args_list[0], mock.call(8, 1))
        self.assertEqual(page.call_args_list[-1], mock.call(8, 10))


class AdaptationTests(unittest.TestCase):
    def test_layered_adaptation_and_added_file_require_exact_base(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            package = repo / "extensions/tubehaus"
            patches = package / "patches"
            patches.mkdir(parents=True)
            repo = repo.resolve()
            package = repo / "extensions/tubehaus"
            patches = package / "patches"
            program = root / "program"
            target = program / "tubehaus/server/parts/base.py"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"VALUE = 1\n")
            compiled = root / "compiled"
            compiled.mkdir()
            commit = "a" * 40

            def write_adaptation(name, identity, before, after, base=None, added=False):
                document = {
                    "format": "atlas-source-adaptation-v1", "id": identity, "upstreamCommit": commit,
                    "targets": [{
                        "path": "tubehaus/server/parts/base.py",
                        "expectedSha256": sha(before), "adaptedSha256": sha(after),
                        "replacements": [{"old": before.decode(), "new": after.decode()}],
                    }],
                }
                if base:
                    document["baseAdaptation"] = base
                if added:
                    source = patches / "added.py"
                    source.write_bytes(b"ADDED = True\n")
                    document["addedFiles"] = [{
                        "path": "tubehaus/server/parts/added.py", "packagePath": "patches/added.py",
                        "sha256": sha(source.read_bytes()),
                    }]
                path = patches / name
                path.write_text(json.dumps(document))
                return path, document

            base_path, base_doc = write_adaptation("base.json", "base", b"VALUE = 1\n", b"VALUE = 2\n")
            overlay_path, _ = write_adaptation(
                "overlay.json", "overlay", b"VALUE = 2\n", b"VALUE = 3\n",
                {"id": "base", "sha256": sha(base_path.read_bytes())}, added=True,
            )

            def step(path, commit_value=commit):
                return {
                    "adaptation": path.relative_to(repo).as_posix(), "packageRoot": "extensions/tubehaus",
                    "programRoot": "", "upstreamCommit": commit_value,
                }

            applied = {}
            executor._apply_adaptation(repo, program, step(base_path), applied, compiled, commit)
            executor._apply_adaptation(repo, program, step(overlay_path), applied, compiled, commit)
            self.assertEqual(target.read_bytes(), b"VALUE = 3\n")
            self.assertEqual((program / "tubehaus/server/parts/added.py").read_bytes(), b"ADDED = True\n")
            with self.assertRaisesRegex(ValueError, "base adaptation"):
                executor._apply_adaptation(repo, program, step(overlay_path), {}, compiled, commit)


class WheelTests(unittest.TestCase):
    def test_deterministic_http_only_wheel_and_record(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            adaptation_path = repo / "extensions/tubehaus/patches/bgutil.json"
            adaptation_path.parent.mkdir(parents=True)
            repo = repo.resolve()
            adaptation_path = repo / "extensions/tubehaus/patches/bgutil.json"
            staging = root / "staging"
            plugin_relative = "plugin/yt_dlp_plugins/extractor/getpot_bgutil_http.py"
            plugin_path = staging / "bgutil-src" / plugin_relative
            plugin_path.parent.mkdir(parents=True)
            plugin_bytes = b"# adapted HTTP provider\nVALUE = 2\n"
            plugin_path.write_bytes(plugin_bytes)
            integration = {
                "sourcePluginPath": plugin_relative,
                "wheelPluginPath": "yt_dlp_plugins/extractor/getpot_bgutil_http.py",
                "excludedWheelPaths": ["yt_dlp_plugins/extractor/getpot_bgutil_script.py"],
                "recordRegeneration": "sha256-urlsafe-base64-no-padding; ZIP_STORED; deterministic 2020-02-02 timestamps; fixed Unix mode 0644; original entry order minus exclusions with RECORD last",
            }
            document = {
                "format": "atlas-source-adaptation-v1", "id": "bgutil-authenticated-loopback-2-0-2",
                "upstreamCommit": "b" * 40, "wheelIntegration": integration,
                "targets": [{"path": plugin_relative, "adaptedSha256": sha(plugin_bytes)}],
            }
            adaptation_path.write_text(json.dumps(document))
            original_parts = [
                ("yt_dlp_plugins/extractor/getpot_bgutil.py", b"base"),
                (integration["wheelPluginPath"], b"original http"),
                (integration["excludedWheelPaths"][0], b"script provider"),
                ("bgutil-2.0.2.dist-info/METADATA", b"metadata"),
                ("bgutil-2.0.2.dist-info/WHEEL", b"wheel"),
            ]
            record_name = "bgutil-2.0.2.dist-info/RECORD"
            cache = root / "cache"
            original_path = cache / "primary/bgutil-wheel-original.zip"
            original_path.parent.mkdir(parents=True)
            with zipfile.ZipFile(original_path, "w") as output:
                for name, data in original_parts + [(record_name, b"original record")]:
                    output.writestr(name, data)
            original_bytes = original_path.read_bytes()
            entry = {
                "id": "bgutil-wheel-original", "url": "https://example.com/original.whl",
                "allowedHosts": ["example.com"], "format": "zip", "size": len(original_bytes),
                "sha256": sha(original_bytes), "verification": {"status": "recomputed-local"},
            }
            # Independent expected-byte construction, deliberately not calling the executor builder.
            expected_members = [(name, plugin_bytes if name == integration["wheelPluginPath"] else data)
                                for name, data in original_parts if name != integration["excludedWheelPaths"][0]]
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, lineterminator="\n")
            for name, data in expected_members:
                digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
                writer.writerow([name, "sha256=" + digest, len(data)])
            writer.writerow([record_name, "", ""])
            expected_members.append((record_name, buffer.getvalue().encode()))
            expected_path = root / "expected.whl"
            with zipfile.ZipFile(expected_path, "w") as output:
                for name, data in expected_members:
                    info = zipfile.ZipInfo(name, (2020, 2, 2, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_STORED
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    output.writestr(info, data)
            expected_bytes = expected_path.read_bytes()
            names = sorted(name for name, _ in expected_members)
            step = {
                "id": "build-wheel", "input": "bgutil-wheel-original",
                "adaptation": adaptation_path.relative_to(repo).as_posix(), "sourceRoot": "bgutil-src",
                "destination": "adapted/wheel.whl", "pluginDestination": "site-packages",
                "expectedWheelSha256": sha(expected_bytes),
                "expectedExtractedFileCount": len(expected_members),
                "expectedExtractedBytes": sum(len(data) for _, data in expected_members),
                "expectedExtractedFilesSha256": sha(json.dumps(names, separators=(",", ":")).encode()),
            }
            existing = staging / "site-packages/yt_dlp/existing.py"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"preserve")
            result = executor._build_bgutil_wheel(
                repo, staging, cache, step,
                {"bgutil-authenticated-loopback-2-0-2": {}}, {"bgutil-wheel-original": entry},
            )
            self.assertTrue(result["recordVerified"])
            self.assertEqual((staging / "adapted/wheel.whl").read_bytes(), expected_bytes)
            self.assertEqual(existing.read_bytes(), b"preserve")
            with zipfile.ZipFile(staging / "adapted/wheel.whl") as built:
                self.assertNotIn(integration["excludedWheelPaths"][0], built.namelist())
                self.assertEqual(built.read(integration["wheelPluginPath"]), plugin_bytes)
            step["expectedWheelSha256"] = "0" * 64
            step["destination"] = "adapted/mismatch.whl"
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                executor._build_bgutil_wheel(
                    repo, staging, cache, step,
                    {"bgutil-authenticated-loopback-2-0-2": {}}, {"bgutil-wheel-original": entry},
                )


class TransactionTests(unittest.TestCase):
    def test_layout_digest_uses_sorted_relative_posix_strings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / "staging"
            staging.mkdir()
            archive = root / "ordering.zip"
            members = {
                "yt_dlp/Z.py": b"z",
                "yt_dlp-a/A.py": b"aa",
                "é/λ.txt": b"unicode",
            }
            with zipfile.ZipFile(archive, "w") as output:
                for name, data in members.items():
                    output.writestr(name, data)
            names = sorted(members)
            step = {
                "id": "extract-ordering", "destination": "out", "format": "zip",
                "stripComponents": 0, "include": [], "maxExtractedBytes": 100,
                "expectedExtractedFileCount": len(members),
                "expectedExtractedBytes": sum(len(data) for data in members.values()),
                "expectedExtractedFilesSha256": sha(json.dumps(
                    names, ensure_ascii=False, separators=(",", ":"),
                ).encode()),
            }
            layout = executor._extract_verified(staging, step, archive, {"format": "zip"})
            self.assertEqual(layout["fileCount"], len(members))
            self.assertEqual(layout["filesSha256"], step["expectedExtractedFilesSha256"])

    def test_identical_pre_existing_file_collision_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / "staging"
            staging.mkdir()
            archive = root / "input.zip"
            with zipfile.ZipFile(archive, "w") as output:
                output.writestr("folder/payload.txt", b"payload")
            names = ["folder/payload.txt"]
            step = {
                "id": "extract-test", "destination": "out", "format": "zip",
                "stripComponents": 0, "include": [], "maxExtractedBytes": 100,
                "expectedExtractedFileCount": 1, "expectedExtractedBytes": 7,
                "expectedExtractedFilesSha256": sha(json.dumps(names, separators=(",", ":")).encode()),
            }
            layout = executor._extract_verified(staging, step, archive, {"format": "zip"})
            self.assertEqual(layout["fileCount"], 1)
            destination = staging / "out/folder/payload.txt"
            self.assertEqual(destination.read_bytes(), b"payload")
            with self.assertRaisesRegex(ValueError, "collides with pre-existing path"):
                executor._extract_verified(staging, step, archive, {"format": "zip"})
            self.assertEqual(destination.read_bytes(), b"payload")

    def test_mid_merge_failure_rolls_back_only_new_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            destination = root / "destination"
            (source / "nested").mkdir(parents=True)
            destination.mkdir()
            (source / "a.txt").write_bytes(b"new a")
            (source / "nested/b.txt").write_bytes(b"new b")
            (destination / "keep.txt").write_bytes(b"preserve")
            real_copy = executor.shutil.copyfileobj
            calls = [0]

            def fail_second(*args, **kwargs):
                calls[0] += 1
                if calls[0] == 2:
                    raise OSError("injected copy failure")
                return real_copy(*args, **kwargs)

            with mock.patch.object(executor.shutil, "copyfileobj", side_effect=fail_second):
                with self.assertRaisesRegex(ValueError, "created paths rolled back"):
                    executor._merge_no_clobber(source, destination)
            self.assertEqual((destination / "keep.txt").read_bytes(), b"preserve")
            self.assertEqual([path.relative_to(destination).as_posix() for path in destination.rglob("*")], ["keep.txt"])

    def test_executor_discards_partial_staging_and_preserves_parent_and_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache = root / "cache"
            staging_parent = root / "staging-parent"
            (cache / "primary").mkdir(parents=True)
            staging_parent.mkdir()
            (staging_parent / "keep.txt").write_bytes(b"preserve parent")
            data = b"identical payload"
            entries = {}
            steps = []
            for input_id in ("first-input", "second-input"):
                path = cache / "primary" / f"{input_id}.bin"
                path.write_bytes(data)
                entries[input_id] = {
                    "id": input_id, "url": f"https://example.com/{input_id}",
                    "allowedHosts": ["example.com"], "format": "file", "size": len(data),
                    "sha256": sha(data), "verification": {"status": "synthetic-test"},
                }
                steps.append({
                    "id": "extract-" + input_id, "action": "extract", "input": input_id,
                    "destination": "out/payload.bin", "format": "file", "stripComponents": 0,
                    "include": [], "maxExtractedBytes": len(data), "expectedExtractedFileCount": 1,
                    "expectedExtractedBytes": len(data), "expectedExtractedFilesSha256": sha(data),
                })
            plan = {"steps": steps, "independentReviews": []}
            register = {"npmLock": {"path": "extensions/tubehaus/evidence/bgutil-npm-inputs.json"}}
            fake_module = SimpleNamespace(enter_helper_job=mock.Mock(), close_helper_job=mock.Mock())
            fake_spec = SimpleNamespace(loader=SimpleNamespace(exec_module=lambda module: None))
            with (
                mock.patch.object(executor, "load_plan", return_value=(plan, register, {}, entries)),
                mock.patch.object(executor, "_review_gates", return_value=[]),
                mock.patch.object(executor, "_receipt_gates", return_value=[]),
                mock.patch.object(executor, "_external_review_gates", return_value=[]),
                mock.patch.object(executor, "_repository_state", return_value=("c" * 40, [])),
                mock.patch.object(executor.importlib.util, "spec_from_file_location", return_value=fake_spec),
                mock.patch.object(executor.importlib.util, "module_from_spec", return_value=fake_module),
            ):
                with self.assertRaisesRegex(ValueError, "File extraction destination already exists"):
                    executor.execute_plan(
                        REPO, REPO / "extensions/tubehaus/evidence/all-helper-staging-plan.json",
                        REPO / "extensions/tubehaus/evidence/all-helper-input-register.json",
                        REPO / "extensions/tubehaus/evidence/all-helper-staging-plan.json",
                        cache, staging_parent,
                    )
            fake_module.enter_helper_job.assert_called_once_with()
            fake_module.close_helper_job.assert_called_once_with()
            self.assertEqual([path.name for path in staging_parent.iterdir()], ["keep.txt"])
            self.assertEqual((staging_parent / "keep.txt").read_bytes(), b"preserve parent")
            for input_id in entries:
                self.assertEqual((cache / "primary" / f"{input_id}.bin").read_bytes(), data)


class RepositoryStateTests(unittest.TestCase):
    def test_clean_head_and_dirty_refusal(self):
        with mock.patch.object(executor, "_run_bounded", side_effect=[
            {"outputLines": ["c" * 40], "outputBytes": 41},
            {"outputLines": [], "outputBytes": 0},
        ]):
            self.assertEqual(executor._repository_state(REPO), ("c" * 40, []))
        with mock.patch.object(executor, "_run_bounded", side_effect=[
            {"outputLines": ["c" * 40], "outputBytes": 41},
            {"outputLines": [" M file"], "outputBytes": 8},
        ]):
            head, gates = executor._repository_state(REPO)
            self.assertIsNone(head)
            self.assertTrue(any("clean repository" in gate for gate in gates))


class DisabledOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document = json.loads((REPO / "extensions/tubehaus/patches/all-helpers-runtime.main-41edb3d.overlay.proposed.json").read_text())
        target = next(item for item in document["targets"] if item["path"] == "tubehaus/server/parts/base.py")
        cls.configuration_block = target["replacements"][0]["new"]

    def namespace(self, values=None):
        values = values or {}
        return {
            "os": os,
            "env": lambda key, default="": values.get(key, default),
            "helper_environment": lambda **kwargs: {},
        }

    def test_defaults_and_invalid_opt_ins_fail_closed(self):
        namespace = self.namespace()
        exec(compile(self.configuration_block, "proposed-base-configuration", "exec"), namespace)
        self.assertEqual(namespace["SABR"], "0")
        self.assertFalse(namespace["YTDLP_ENABLED"])
        self.assertFalse(namespace["OFFLINE_SAVE"])
        self.assertFalse(namespace["EJS_ENABLED"])
        self.assertFalse(namespace["LIVE_CAPTIONS"])
        self.assertFalse(namespace["ANY_HELPERS"])
        self.assertFalse(namespace["WARP_ENABLED"])
        with self.assertRaisesRegex(RuntimeError, "yt-dlp is disabled"):
            namespace["_ytdlp_command"]()
        for values, message in (
            ({"HT_YTDLP_ENABLED": "1"}, "requires every reviewed absolute path"),
            ({"HT_WARP": "1"}, "managed separately"),
            ({"HT_YT_PROXY": "http://example.com:40000"}, "HT_YT_PROXY must be"),
        ):
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, message):
                exec(compile(self.configuration_block, "proposed-base-configuration", "exec"), self.namespace(values))

    def test_js_runtime_options_are_exclusive(self):
        namespace = self.namespace()
        exec(compile(self.configuration_block, "proposed-base-configuration", "exec"), namespace)
        namespace.update(YTDLP_ENABLED=True, YTDLP_PYTHON="/fixed/python", YTDLP_LAUNCHER="/fixed/launcher")
        command = namespace["_ytdlp_command"]()
        self.assertEqual(command[:3], ["/fixed/python", "-I", "/fixed/launcher"])
        self.assertIn("--no-js-runtimes", command)
        self.assertNotIn("--js-runtimes", command)
        with tempfile.TemporaryDirectory() as temporary:
            deno = Path(temporary) / "deno.exe"
            deno.write_bytes(b"synthetic")
            deno.chmod(0o755)
            namespace["DENO_RUNTIME"] = str(deno)
            command = namespace["_ytdlp_command"]()
            self.assertIn("--js-runtimes", command)
            self.assertNotIn("--no-js-runtimes", command)

    def test_launcher_refuses_missing_reviewed_site_packages(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            launcher = root / "program/tubehaus/server/yt_dlp_launcher.py"
            launcher.parent.mkdir(parents=True)
            source = REPO / "extensions/tubehaus/patches/all-helpers/yt_dlp_launcher.py"
            launcher.write_bytes(source.read_bytes())
            with self.assertRaisesRegex(RuntimeError, "site-packages directory is missing"):
                load_module("disabled_yt_dlp_launcher_test", launcher)


class ProcessAndConfigurationTests(unittest.TestCase):
    def test_bounded_process_output_and_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "output.py"
            script.write_text("import sys\nsys.stdout.write('x' * 2000000)\n")
            with self.assertRaisesRegex(ValueError, "bounded"):
                executor._run_bounded(
                    [sys.executable, str(script)], cwd=root, env=dict(os.environ), timeout=10,
                )
            script.write_text("raise SystemExit(7)\n")
            with self.assertRaisesRegex(ValueError, "exited 7"):
                executor._run_bounded(
                    [sys.executable, str(script)], cwd=root, env=dict(os.environ), timeout=10,
                )
            script.write_text("raise SystemExit(1)\n")
            result = executor._run_bounded(
                [sys.executable, str(script)], cwd=root, env=dict(os.environ), timeout=10,
                allowed_exit_codes=frozenset({0, 1}),
            )
            self.assertEqual(result["exitCode"], 1)

    def test_helper_start_and_log_output_fail_closed_when_disabled_or_unbounded(self):
        path = REPO / "extensions/tubehaus/patches/all-helpers/helper_process.py"
        module = load_module("helper_process_disabled_test", path)
        module._HELPER_CONTAINMENT = ""
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(RuntimeError, "refusing to start an uncontained helper"):
                module.start_supervised([sys.executable], env={}, cwd=temporary, name="disabled")
        process = SimpleNamespace(stdout=io.BytesIO(b"x" * 4096), terminate=mock.Mock())
        with self.assertRaisesRegex(RuntimeError, "bounded helper output"):
            module._consume_helper_output(process, "synthetic")
        process.terminate.assert_called_once_with()
        module._HELPER_CONTAINMENT = "windows-job-externally-supervised-kill-on-close"
        with tempfile.TemporaryDirectory() as temporary, mock.patch.object(module._helper_subprocess, "Popen") as popen:
            with self.assertRaisesRegex(RuntimeError, "case-insensitive helper environment"):
                module.start_supervised(
                    [sys.executable], env={"Path": "one", "PATH": "two"}, cwd=temporary, name="duplicate",
                )
            popen.assert_not_called()

    def test_windows_environment_keys_are_canonical_and_unique(self):
        supervisor = load_module(
            "helper_job_supervisor_environment_test",
            REPO / "extensions/tubehaus/patches/all-helpers/helper_job_supervisor.py",
        )
        with self.assertRaisesRegex(RuntimeError, "case-insensitive"):
            supervisor._environment_block({"Path": "one", "PATH": "two"})
        helper = load_module(
            "helper_process_environment_test", REPO / "extensions/tubehaus/patches/all-helpers/helper_process.py",
        )
        with tempfile.TemporaryDirectory() as temporary:
            helper.STATE = str(Path(temporary) / "state")
            helper.YT_PROXY = "127.0.0.1:40000"
            with mock.patch.dict(helper._helper_os.environ, {"SystemRoot": "C:/Windows", "SYSTEMROOT": "C:/Windows"}, clear=True):
                environment = helper.helper_environment()
            self.assertEqual(environment["SystemRoot"], "C:/Windows")
            self.assertNotIn("SYSTEMROOT", environment)
            self.assertNotIn("no_proxy", environment)
            self.assertNotIn("http_proxy", environment)
            self.assertEqual(environment["NO_PROXY"], "127.0.0.1,localhost,::1")
            folded = [key.casefold() for key in environment]
            self.assertEqual(len(folded), len(set(folded)))
            supervisor._environment_block(environment)

    def test_supervision_fails_closed_off_windows(self):
        path = REPO / "extensions/tubehaus/patches/all-helpers/helper_job_supervisor.py"
        module = load_module("helper_job_supervisor_test", path)
        with tempfile.TemporaryDirectory() as temporary, mock.patch.object(module._os, "name", "posix"):
            with self.assertRaisesRegex(RuntimeError, "requires Windows"):
                module.supervise([sys.executable], cwd=temporary, env={})
        helper = load_module(
            "helper_process_test", REPO / "extensions/tubehaus/patches/all-helpers/helper_process.py",
        )
        with mock.patch.object(helper._helper_os, "name", "posix"):
            with self.assertRaisesRegex(RuntimeError, "external Windows Job Object"):
                helper.enter_helper_job()

    def test_caddy_and_remote_code_gates_remain_explicit(self):
        caddy = (REPO / "extensions/tubehaus/patches/all-helpers/Caddyfile").read_text()
        self.assertIn("admin off", caddy)
        self.assertIn("http://127.0.0.1:8087", caddy)
        self.assertIn("bind 127.0.0.1", caddy)
        self.assertIn("reverse_proxy 127.0.0.1:8086", caddy)
        self.assertNotIn("0.0.0.0", caddy)
        plan = json.loads((REPO / "extensions/tubehaus/evidence/all-helper-staging-plan.json").read_text())
        self.assertTrue(any("not security sandboxes" in item for item in plan["executionBlocked"]))
        adaptation = json.loads((REPO / "extensions/tubehaus/patches/bgutil-authenticated-loopback.2.0.2.proposed.json").read_text())
        self.assertIn("remote interpreter", adaptation["securityGate"])
        self.assertIn("not a security sandbox", adaptation["securityGate"])


if __name__ == "__main__":
    unittest.main()

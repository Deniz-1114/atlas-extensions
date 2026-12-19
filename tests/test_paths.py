from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from atlas_ext.errors import AtlasExtensionError
from atlas_ext.paths import (
    ensure_contained, remove_tree, resolve_path_template, safe_join,
    validate_path_template, validate_relative_path, validate_roots,
)
from tests.support import make_roots


class PathTests(unittest.TestCase):
    def test_portable_relative_paths(self) -> None:
        self.assertEqual(validate_relative_path("server/parts/base.py"), "server/parts/base.py")
        for value in ("../escape", "a/../../escape", "/absolute", "C:/absolute", "a\\b", "a//b", "a/./b", "NUL", "file.txt:ads", "name."):
            with self.subTest(value=value), self.assertRaises(AtlasExtensionError):
                validate_relative_path(value)

    def test_templates_are_rooted_and_cannot_traverse(self) -> None:
        self.assertEqual(validate_path_template("${data}/config.json"), "${data}/config.json")
        for value in ("data/config.json", "${unknown}/x", "${data}../x", "${data}/../x", "${data}/${cache}"):
            with self.subTest(value=value), self.assertRaises(AtlasExtensionError):
                validate_path_template(value)

    def test_roots_must_be_separate_and_non_nested(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = make_roots(base)
            self.assertEqual(set(validate_roots(roots)), {"program", "data", "cache", "logs"})
            roots["cache"] = roots["data"] / "cache"
            with self.assertRaises(AtlasExtensionError) as caught:
                validate_roots(roots)
            self.assertEqual(caught.exception.code, "INVALID_ROOTS")

    def test_safe_join_rejects_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(AtlasExtensionError):
                safe_join(root, "../outside")
            # The Actions runner exposes a short temp path which Python resolves
            # to its long form; compare canonical paths rather than their aliases.
            self.assertEqual(safe_join(root, "a/b").resolve(), (root / "a" / "b").resolve())

    @unittest.skipIf(os.name == "nt", "Creating symlinks requires additional Windows privilege")
    def test_symlink_is_rejected_even_when_it_stays_inside_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "root"
            root.mkdir()
            (root / "actual").mkdir()
            (root / "link").symlink_to(root / "actual", target_is_directory=True)
            with self.assertRaises(AtlasExtensionError) as caught:
                ensure_contained(root, root / "link" / "file")
            self.assertEqual(caught.exception.code, "UNSAFE_LINK")

    @unittest.skipIf(os.name == "nt", "Creating symlinks requires additional Windows privilege")
    def test_symlink_root_is_not_silently_canonicalized(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = make_roots(base)
            for path in roots.values():
                path.mkdir()
            actual = base / "actual"
            actual.mkdir()
            roots["data"].rmdir()
            roots["data"].symlink_to(actual, target_is_directory=True)
            with self.assertRaises(AtlasExtensionError) as caught:
                validate_roots(roots)
            self.assertEqual(caught.exception.code, "UNSAFE_LINK")

    def test_remove_tree_refuses_parent_and_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            with self.assertRaises(AtlasExtensionError):
                remove_tree(base, allowed_parent=base)
            outside = base / "outside"
            with self.assertRaises(AtlasExtensionError):
                remove_tree(outside, allowed_parent=base / "other")

    def test_resolve_path_template(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = validate_roots(make_roots(Path(temporary)))
            resolved = resolve_path_template("${data}/config/environment.json", roots)
            self.assertEqual(resolved, roots["data"] / "config" / "environment.json")


if __name__ == "__main__":
    unittest.main()

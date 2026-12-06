"""Operator-only checks for configuration precedence and isolation."""

from collections import UserDict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from config import load_config


class ConfigOverlayTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = Path(directory.name) / "job.json"

    def test_nested_overrides_merge_into_the_legacy_file_layer(self):
        self.config.write_text('{"job":{"max":3,"flags":{"b":true},"queue":["file"]}}',
                               encoding="utf-8")
        defaults = {"job": {"old": True}, "keep": 1}
        overrides = UserDict(job=UserDict(max=0, flags={"c": False}, queue=[]))
        expected = {"job": {"max": 0, "flags": {"b": True, "c": False}, "queue": []},
                    "keep": 1}
        self.assertEqual(load_config(self.config, defaults, overrides=overrides), expected)

    def test_missing_file_and_type_replacements(self):
        self.assertEqual(load_config(self.config, {"a": {"b": 1}, "c": False},
                                     overrides={"a": None, "c": {"d": []}}),
                         {"a": None, "c": {"d": []}})

    def test_no_aliasing_even_for_unmodified_defaults_and_lists(self):
        defaults = {"a": [{"b": []}]}
        overrides = {"new": [{"c": []}]}
        result = load_config(self.config, defaults, overrides=overrides)
        result["a"][0]["b"].append(1)
        result["new"][0]["c"].append(2)
        self.assertEqual(load_config(self.config, defaults, overrides=overrides),
                         {"a": [{"b": []}], "new": [{"c": []}]})
        load_config(self.config, defaults)["a"][0]["b"].append(3)
        self.assertEqual(defaults, {"a": [{"b": []}]})

    def test_no_overrides_preserves_shallow_file_replacement(self):
        self.config.write_text('{"outer":{"x":2}}', encoding="utf-8")
        self.assertEqual(load_config(self.config, {"outer": {"y": 1}}), {"outer": {"x": 2}})

    def test_invalid_file_is_rejected_with_overrides(self):
        self.config.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "configuration must be a JSON object"):
            load_config(self.config, {}, overrides={})

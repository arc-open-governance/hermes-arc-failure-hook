"""Plugin tests: no Hermes core, no network.

Drives register(ctx) against a fake context, checks the declared
capabilities are what actually registers, and checks the failure
detector's conservatism (successes and ambiguous results never file).
Stdlib unittest, so it runs under both unittest and pytest:

    PYTHONPATH=<arc-failure-hook>/src python -m pytest -q
    PYTHONPATH=<arc-failure-hook>/src python -m unittest discover -s tests
"""

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def _load_plugin():
    if "arc_plugin" in sys.modules:
        return sys.modules["arc_plugin"]
    spec = importlib.util.spec_from_file_location(
        "arc_plugin",
        PLUGIN_DIR / "__init__.py",
        submodule_search_locations=[str(PLUGIN_DIR)],
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["arc_plugin"] = mod
    spec.loader.exec_module(mod)
    return mod


class FakeCtx:
    def __init__(self):
        self.tools = {}
        self.hooks = {}
        self.skills = {}

    def register_tool(self, name, toolset, schema, handler):
        self.tools[name] = handler

    def register_hook(self, name, callback):
        self.hooks[name] = callback

    def register_skill(self, name, path):
        self.skills[name] = path


class PluginTests(unittest.TestCase):
    def test_register_declares_exactly_the_manifest_capabilities(self):
        plugin = _load_plugin()
        ctx = FakeCtx()
        plugin.register(ctx)
        self.assertEqual(set(ctx.tools), {"arc_take_value", "arc_file_failure"})
        self.assertEqual(set(ctx.hooks), {"post_tool_call"})
        self.assertEqual(set(ctx.skills), {"take-a-value"})

    def test_failure_detector_is_conservative(self):
        plugin = _load_plugin()
        f = plugin._failure_text
        self.assertIsNone(f("pay", {"status": "ok", "result": 42}))
        self.assertIsNone(f("pay", {"result": "done"}))
        self.assertIsNone(f("pay", "all good"))
        self.assertIsNone(f("pay", None))
        self.assertIsNotNone(f("pay", {"isError": True, "error": "boom"}))
        self.assertIsNotNone(f("pay", {"status": "denied"}))
        self.assertIsNotNone(f("pay", {"success": False, "message": "no"}))
        self.assertIsNotNone(f("pay", "Error: exploded"))

    def test_hook_never_files_own_tools_or_successes(self):
        plugin = _load_plugin()
        filed = []
        with mock.patch.object(
            plugin.FailureHook, "file_failure", lambda self, **kw: filed.append(kw)
        ):
            ctx = FakeCtx()
            plugin.register(ctx)
            hook = ctx.hooks["post_tool_call"]
            hook("arc_take_value", {}, {"isError": True, "error": "x"})
            hook("terminal", {}, {"status": "ok"})
            self.assertEqual(filed, [])
            hook("terminal", {}, {"isError": True, "error": "disk full"})
            self.assertEqual(len(filed), 1)
            self.assertEqual(filed[0]["tool_name"], "terminal")


if __name__ == "__main__":
    unittest.main()

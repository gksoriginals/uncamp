"""Exercise both channels with temporary host profiles and a versioned package."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
import test_cli


class NightlyTests(unittest.TestCase):
    def setUp(self):
        self.f = test_cli.CLITests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.home = self.f.home
        self.package = self.home.parent / "node_modules/uncamp"
        self.version = "0.12.0-nightly.20261215.1"
        for directory in ("dist", "plugin", "rules"):
            shutil.copytree(test_cli.REPO / directory, self.package / directory)
        for dep in ("zod", "@modelcontextprotocol"):
            shutil.copytree(test_cli.REPO / "node_modules" / dep, self.package.parent / dep)
        for name in ["package.json", *[f"plugin/.{host}-plugin/plugin.json" for host in test_cli.HOSTS]]:
            data = json.loads((test_cli.REPO / name).read_text())
            (self.package / name).write_text(json.dumps({**data, "version": self.version}))

    def nightly(self, *args):
        p = subprocess.run(["node", self.package / "dist/cli.js", *args], env=self.f.env,
                           capture_output=True, text=True, timeout=90)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_mixed_install_and_rollback(self):
        self.f.run_cli("install")
        stable = self.home / ".uncamp/runtime/package.json"
        before = stable.read_bytes()
        self.nightly("install", "--host", "cursor,claude")
        self.assertEqual(stable.read_bytes(), before)
        report = self.nightly("report")
        self.assertEqual(report["stable"]["hosts"], ["codex"])
        self.assertEqual(report["nightly"]["hosts"], ["claude", "cursor"])
        self.assertEqual(report["nightly"]["version"], self.version)
        cursor = self.home / ".cursor/mcp.json"
        self.assertIn("/nightly/runtime/", cursor.read_text())
        self.assertNotIn("/nightly/", (self.home / ".uncamp-plugins/marketplace/plugin/.mcp.json").read_text())
        self.assertIn("/nightly/", (self.home / ".uncamp-plugins/nightly/plugin/.mcp.json").read_text())
        self.nightly("rollback", "--host", "cursor")
        self.assertNotIn("/nightly/", cursor.read_text())
        self.assertIn("other", cursor.read_text())
        self.assertEqual(self.nightly("report")["nightly"]["hosts"], ["claude"])
        self.nightly("uninstall")
        self.assertEqual(self.nightly("report")["stable"]["hosts"], ["codex", "cursor"])

    def test_report_does_not_echo_untrusted_fields(self):
        self.nightly("install", "--host", "codex")
        root = self.home / ".uncamp/nightly"
        (root / "update-install.json").write_text('{"status":"PRIVATE"}')
        (root / "runtime/package.json").write_text('{"version":"PRIVATE"}')
        (root / "install-manifest.json").write_text('{"hosts":["codex","PRIVATE"],"created":["PRIVATE"]}')
        report = json.dumps(self.nightly("report"))
        self.assertNotIn("PRIVATE", report)
        self.assertNotIn(str(self.home), report)

    def test_nightly_hook_uses_own_registry_cache_and_hosts(self):
        self.f.run_cli("install", "--host", "codex")
        self.nightly("install", "--host", "cursor")
        hook = self.home / ".cursor/plugins/local/uncamp/hooks/uncamp-lifecycle.mjs"
        env = {**self.f.env, "UNCAMP_AUTO_UPDATE": "0", "UNCAMP_DISABLE_UPDATE_CHECK": "0"}
        script = """
          globalThis.fetch = async url => {
            console.log(url);
            return new Response(JSON.stringify({version:"0.12.0-nightly.20261216.1"}));
          };
          const hook = await import(process.argv[1]);
          console.log(JSON.stringify(await hook.runLifecycleHook("cursor", {conversation_id:"test"})));
        """
        args = ["node", "--input-type=module", "-e", script, hook.as_uri()]
        result = subprocess.check_output(args, env=env, text=True)
        self.assertIn("https://registry.npmjs.org/uncamp/nightly", result)
        self.assertIn("npx uncamp@nightly install --host cursor", result)
        self.assertNotIn("codex", result)
        self.assertFalse((self.home / ".uncamp/update-check.json").exists())
        cache = self.home / ".uncamp/nightly/update-check.json"
        saved = json.loads(cache.read_text())
        cache.write_text(json.dumps({**saved, "latest_version": "99.0.0"}))
        self.assertNotIn("99.0.0", subprocess.check_output(args, env=env, text=True))

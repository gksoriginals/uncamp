"""Setup migration checks in isolated homes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime import setup
from trace_runtime import mcp_config
from trace_runtime.legacy_hooks import remaining_registrations
import fake_host_tools

ROOT = Path(__file__).resolve().parents[3]


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        env = patch.dict(os.environ, {"HOME": str(self.home), "TRACE_INSTALL_TRASH_ROOT": str(self.home / "trash")})
        env.start()
        self.addCleanup(env.stop)
        self.codex = self.home / 'fake-codex'
        self.codex.write_text(f'#!{sys.executable}\nimport os, sys\nfrom pathlib import Path\nPath(os.environ["HOME"], "codex-calls").write_text(" ".join(sys.argv[1:]))\n')
        self.codex.chmod(0o755)
        extra = patch.dict(os.environ, {'TRACE_CLAUDE_CLI': str(fake_host_tools.BIN / 'claude'),
                                        'TRACE_CODEX_CLI': str(self.codex), 'TRACE_DISABLED_HOSTS': ''})
        extra.start()
        self.addCleanup(extra.stop)

    def run_setup(self, action, *args):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/setup.py'), action, *args],
                                env=os.environ.copy(), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result

    def test_legacy_cleanup_moves_owned_data_and_reports_bundle(self):
        shim = self.home / '.local/bin/tracectl'
        shim.parent.mkdir(parents=True)
        shim.write_text('exec python -m trace_runtime')
        data = self.home / 'Library/Application Support/Trace'
        data.mkdir(parents=True)
        (data / 'old').write_text('old')
        bundle = self.home / 'fake/Trace.app'
        bundle.mkdir(parents=True)
        actions = setup._legacy_cleanup(self.home, dry_run=False, app_locations=[bundle])
        self.assertFalse(shim.exists())
        self.assertFalse(data.exists())
        self.assertTrue(bundle.exists())
        self.assertTrue(any('drag it to the Trash' in action for action in actions))
        self.assertTrue(any((self.home / 'trash').glob('*/tracectl')))
        shim.parent.mkdir(parents=True, exist_ok=True)
        shim.write_text('unrelated program')
        setup._legacy_cleanup(self.home, dry_run=False, app_locations=[])
        self.assertTrue(shim.exists())

    def test_dry_run_cli_leaves_home_unchanged(self):
        before = list(self.home.iterdir())
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/setup.py'), 'install', '--host', 'codex,claude,cursor', '--dry-run', '--json'], env=os.environ.copy(), text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout)['status'], 'dry-run')
        self.assertEqual(list(self.home.iterdir()), before)

    def test_install_strips_hooks_and_retires_runtime(self):
        for host in ('codex', 'cursor'):
            config = self.home / f'.{host}/hooks.json'
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({'hooks': {'Stop': [{'command': '~/.trace/bin/trace-hook'}, {'command': 'other'}]}}))
        hook = self.home / '.trace/bin/trace-hook'
        hook.parent.mkdir(parents=True)
        hook.write_text('old')
        hooks = self.home / '.trace/hooks'
        hooks.mkdir()
        # Runtime installation is exercised separately; this isolates host migration.
        with patch('trace_runtime.runtime_env.install_runtime', return_value=[]):
            setup.install(['codex', 'cursor'], self.home, dry_run=False, app_locations=[])
        for host in ('codex', 'cursor'):
            config = self.home / f'.{host}/hooks.json'
            self.assertEqual(json.loads(config.read_text())['hooks']['Stop'], [{'command': 'other'}])
            self.assertTrue(list(config.parent.glob('hooks.json.trace-backup-*')))
        self.assertFalse(hook.exists())
        self.assertFalse(hooks.exists())

    def test_global_uninstall_removes_only_files_init_created(self):
        rule = self.home / '.cursor/rules/trace.mdc'
        rule.parent.mkdir(parents=True)
        rule.write_text('User instructions\n')
        config = self.home / '.cursor/hooks.json'
        original = json.dumps({'theme': 'dark', 'hooks': {'stop': [
            {'command': 'user-command'}, {'command': '~/.trace/bin/trace-hook'}]}})
        config.write_text(original)
        self.run_setup('install', '--host', 'cursor')
        self.run_setup('uninstall', '--host', 'cursor')
        self.assertIn('User instructions', rule.read_text())
        self.assertNotIn('trace-rule:start', rule.read_text())
        self.assertEqual(json.loads(config.read_text())['hooks']['stop'], [{'command': 'user-command'}])
        self.assertEqual(json.loads(config.read_text())['theme'], 'dark')
        self.assertEqual([p.read_text() for p in config.parent.glob('hooks.json.trace-backup-*')], [original])
        self.assertFalse((self.home / '.cursor/mcp.json').exists())

    def test_uninstall_keeps_identical_mcp_entry_that_preceded_trace_install(self):
        mcp_config.configure('codex', self.home)
        before = (self.home / '.codex/config.toml').read_text()
        self.run_setup('install', '--host', 'codex')
        self.assertNotIn('codex', json.loads((self.home / '.trace/install-manifest.json').read_text())['mcp_hosts'])
        self.run_setup('uninstall', '--host', 'codex')
        self.assertEqual((self.home / '.codex/config.toml').read_text(), before)

    def test_mcp_prerequisite_fails_before_writing_host_install(self):
        with patch('trace_runtime.runtime_env.shutil.which', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'requires uv'):
                setup.install(['claude'], self.home, dry_run=False, app_locations=[])
        self.assertFalse((self.home / '.claude/settings.json').exists())
        self.assertFalse((self.home / '.trace-plugins').exists())
        self.assertFalse((self.home / '.trace/install-manifest.json').exists())

    def test_project_uninstall_removes_only_trace_created_install_surfaces(self):
        project = self.home / 'project'
        project.mkdir()
        original = project / 'AGENTS.local.md'
        original.write_text('My instructions\n')
        hosts = ['codex', 'claude', 'cursor']
        setup.configure_project(self.home, project, hosts)
        for host in hosts:
            for relative in setup.HOSTS[host]['project_rules']:
                self.assertTrue(setup.has_rule_block(project / relative), relative)
        setup.configure_project(self.home, project, hosts)
        setup.unconfigure_project(self.home, project)
        self.assertIn('My instructions', original.read_text())
        for host in hosts:
            for relative in setup.HOSTS[host]['project_rules']:
                self.assertFalse(setup.has_rule_block(project / relative), relative)
        self.assertTrue((project / '.trace/preferences.json').is_file())
        self.assertFalse((project / '.trace/skills').exists())
        self.assertFalse((project / '.cursor/rules/trace.mdc').exists())
        self.assertFalse((project / '.claude/rules/trace.md').exists())
        setup.configure_project(self.home, project, hosts)
        self.assertTrue(setup.has_rule_block(original))
        # Eval Trash preserves relative paths, so use a fresh destination for
        # a second retirement of the same installed files.
        with patch.dict(os.environ, {'TRACE_INSTALL_TRASH_ROOT': str(self.home / 'trash-second')}):
            setup.unconfigure_project(self.home, project)

    def test_purge_records_moves_records_to_trash(self):
        record = self.home / '.trace/sessions/one.json'
        record.parent.mkdir(parents=True)
        record.write_text('{"record": true}')
        self.run_setup('uninstall', '--host', 'cursor', '--purge-records')
        self.assertFalse(record.exists())
        self.assertEqual([p.read_text() for p in (self.home / 'trash').rglob('one.json')], ['{"record": true}'])

    def test_persistent_host_disable_enable_and_user_removed_install(self):
        (self.home / '.cursor').mkdir()
        optouts = self.home / '.trace/host-opt-outs.json'
        optouts.parent.mkdir()
        optouts.write_text('{"hosts": ["cursor"]}')
        self.assertEqual(setup.detect_hosts(self.home, app_root=self.home / 'apps')['cursor']['tier'], 'disabled')
        optouts.write_text('{"hosts": []}')
        self.assertFalse(setup.detect_hosts(self.home, app_root=self.home / 'apps')['cursor']['disabled'])
        self.run_setup('install', '--host', 'cursor')
        for relative in setup.HOSTS['cursor']['rules']:
            setup.remove_rule(self.home / relative)
        import shutil
        shutil.rmtree(self.home / '.cursor/skills')
        state = setup.detect_hosts(self.home, app_root=self.home / 'apps')['cursor']
        self.assertEqual(state['tier'], 'disabled')
        self.assertIn('removed by the user', state['disabled_reason'])

    def test_install_uninstall_host_unit(self):
        self.run_setup('install', '--host', 'cursor')
        skills = self.home / '.cursor/skills'
        self.assertTrue((skills / 'trace-session-end/SKILL.md').is_file())
        self.assertTrue((skills / 'trace_runtime/mcp_server.py').is_file())
        self.run_setup('install', '--host', 'cursor')
        self.run_setup('uninstall', '--host', 'cursor')
        self.assertFalse((skills / 'trace-session-end').exists())
        self.assertFalse((skills / 'trace_runtime').exists())
        self.assertFalse((self.home / '.trace/skills_source.txt').exists())
        self.assertFalse((self.home / '.cursor/plugins/local/trace').exists())

    def test_marketplace_sync_for_codex_host(self):
        self.run_setup('install', '--host', 'codex')
        market = self.home / '.trace-plugins/marketplace'
        self.assertTrue((market / '.codex-plugin/plugin.json').is_file())
        self.assertTrue((market / '.claude-plugin/marketplace.json').is_file())
        self.assertFalse((market / 'hooks').exists())
        self.run_setup('uninstall', '--host', 'codex')
        self.assertFalse(market.exists())

    def test_all_hosts_install_uninstall_round_trip(self):
        hosts = ['codex', 'claude', 'cursor']
        self.run_setup('install', '--host', ','.join(hosts))
        self.run_setup('uninstall', '--host', ','.join(hosts))
        self.assertEqual(remaining_registrations(self.home), [])
        for host in hosts:
            for relative in setup.HOSTS[host]['rules']:
                self.assertFalse(setup.has_rule_block(self.home / relative))
            for relative in setup._skills_roots(host):
                for skill in (*setup.SKILLS, 'trace_runtime'):
                    self.assertFalse((self.home / relative / skill).exists())
        for relative in ('.trace/runtime', '.trace/install-manifest.json', '.trace/skills_source.txt',
                         '.trace-plugins/marketplace', '.cursor/plugins/local/trace'):
            self.assertFalse((self.home / relative).exists(), relative)
        codex = self.home / '.codex/config.toml'
        if codex.exists():
            self.assertNotIn('trace', tomllib.loads(codex.read_text()).get('mcp_servers', {}))
        cursor = self.home / '.cursor/mcp.json'
        if cursor.exists():
            self.assertNotIn('trace', json.loads(cursor.read_text()).get('mcpServers', {}))
        claude = self.home / '.claude.json'
        if claude.exists():
            self.assertNotIn('trace', json.loads(claude.read_text()).get('mcpServers', {}))
        settings = self.home / '.claude/settings.json'
        if settings.exists():
            self.assertNotIn(setup.PLUGIN_ID, json.loads(settings.read_text()).get('enabledPlugins', {}))


if __name__ == '__main__':
    unittest.main()

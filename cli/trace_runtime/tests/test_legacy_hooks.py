"""Legacy registration retirement and plugin refresh contracts."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.legacy_hooks import remove_legacy_hooks, remaining_registrations
from trace_runtime.cli_contract import _refresh_codex_plugin, _retire_legacy_hook_runtime


class LegacyHooksTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.trash = self.home / 'trash'
        self.env = patch.dict(os.environ, {'HOME': str(self.home), 'TRACE_INSTALL_TRASH_ROOT': str(self.trash)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def config(self, relative, data):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def test_nested_config_backup_and_idempotence(self):
        trace = {'command': '~/.trace/bin/trace-hook stop'}
        keep = {'command': 'other-tool'}
        path = self.config('.codex/hooks.json', {'hooks': {event: [{'hooks': [trace, keep]}]
                           for event in ('SessionStart', 'Stop', 'SessionEnd')}})
        original = path.read_bytes()
        backup = remove_legacy_hooks(path)
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(json.loads(path.read_text())['hooks'], {event: [{'hooks': [keep]}]
                         for event in ('SessionStart', 'Stop', 'SessionEnd')})
        self.assertIsNone(remove_legacy_hooks(path))

    def test_flat_and_action_shapes(self):
        for relative, entry in (('.cursor/hooks.json', {'command': '~/.trace/bin/trace-hook stop'}),
                                ('.kiro/hooks/trace.json', {'action': {'command': '~/.trace/hooks/enqueue.py'}})):
            with self.subTest(relative=relative):
                hooks = [entry, {'command': 'keep'}] if 'kiro' in relative else {'stop': [entry, {'command': 'keep'}]}
                path = self.config(relative, {'version': 1, 'hooks': hooks})
                original = path.read_bytes()
                self.assertEqual(remove_legacy_hooks(path).read_bytes(), original)
                expected = [{'command': 'keep'}] if 'kiro' in relative else {'stop': [{'command': 'keep'}]}
                self.assertEqual(json.loads(path.read_text())['hooks'], expected)
                self.assertIsNone(remove_legacy_hooks(path))

    def test_remaining_and_retirement(self):
        path = self.config('.codex/hooks.json', {'hooks': {'Stop': [{'command': '~/.trace/bin/trace-hook'}]}})
        folder = self.home / '.trace-plugins/marketplace/hooks'
        folder.mkdir(parents=True)
        runtime = self.home / '.trace/bin/trace-hook'
        runtime.parent.mkdir(parents=True)
        runtime.write_text('legacy')
        hooks = self.home / '.trace/hooks'
        hooks.mkdir()
        remaining = remaining_registrations(self.home)
        self.assertTrue(any(str(path) in item for item in remaining))
        self.assertTrue(any(str(folder) in item for item in remaining))
        self.assertIn('left in place', _retire_legacy_hook_runtime(self.home, dry_run=False)[0])
        self.assertTrue(runtime.exists() and hooks.exists())
        remove_legacy_hooks(path)
        folder.rmdir()
        self.assertEqual(remaining_registrations(self.home), [])
        self.assertEqual(len(_retire_legacy_hook_runtime(self.home, dry_run=False)), 2)
        self.assertFalse(runtime.exists() or hooks.exists())
        self.assertTrue(any(self.trash.glob('*/trace-hook')))
        self.assertTrue(any(self.trash.glob('*/hooks')))

    def test_unreadable_config_blocks_retirement(self):
        path = self.home / '.codex/hooks.json'
        path.parent.mkdir(parents=True)
        path.write_text('{bad')
        self.assertIn(f'unreadable: {path}', remaining_registrations(self.home))

    def test_refresh_codex_only_when_configured(self):
        output = self.home / 'argv'
        executable = self.home / 'codex'
        executable.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$HOME/argv"\n')
        executable.chmod(0o755)
        config = self.home / '.codex/config.toml'
        config.parent.mkdir()
        with patch.dict(os.environ, {'TRACE_CODEX_CLI': str(executable)}):
            self.assertEqual(_refresh_codex_plugin(self.home, dry_run=False), [])
            config.write_text('[plugins."another"]\n')
            self.assertEqual(_refresh_codex_plugin(self.home, dry_run=False), [])
            self.assertFalse(output.exists())
            config.write_text('[plugins."trace@trace-local"]\nenabled = true\n')
            self.assertEqual(_refresh_codex_plugin(self.home, dry_run=True), ['would refresh Codex plugin trace@trace-local'])
            _refresh_codex_plugin(self.home, dry_run=False)
            self.assertEqual(output.read_text().splitlines(), ['plugin', 'add', 'trace@trace-local'])


if __name__ == '__main__':
    unittest.main()

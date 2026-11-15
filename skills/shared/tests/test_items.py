"""Item revisions preserve context/history without an action parser or new consent gate."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.items import current_items
from shared.memory import read_events, write_events_markdown
from shared.schemas import SchemaError


class ItemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.memory = self.root / '.trace/memory'
        self.event = {
            'schema_version': 1, 'event_id': 'instruction-1', 'event_type': 'item_instruction',
            'what': {'id': 'release-build', 'name': 'Release build', 'kind': 'Build output', 'location': '/fixture/build'},
            'action': 'Replace the previous build when installing a verified replacement.',
            'why': 'User approves replacement after verification. Keep while in use. Shared consumers must be checked.\n\nNever touch source or secrets.',
            'claim': 'verified', 'agent': {'harness': 'codex', 'session_id': 'session'},
            'project': {'id': 'p', 'consumers': ['Trace']},
            'created': {'at': '2026-11-15T10:00:00Z', 'source': 'observed'},
            'can_go_when': 'Verified replacement ready and consumers stopped.',
            'evidence_ids': ['user-instruction'], 'correction_of': None,
        }

    def test_long_instruction_and_summary_round_trip_without_losing_caveats(self):
        write_events_markdown(self.memory, [self.event])
        result = read_events(self.memory)[0]
        self.assertEqual(result['why'], self.event['why'])
        self.assertEqual(result['what']['name'], 'Release build')
        self.assertEqual(current_items([result])[0]['action'], self.event['action'])

    def test_revision_preserves_history_and_rejects_stale_editor(self):
        write_events_markdown(self.memory, [self.event])
        revised = copy.deepcopy(self.event)
        revised.update(event_id='instruction-2', correction_of='instruction-1', action='Keep until I ask otherwise.')
        revised['created']['at'] = '2026-11-15T11:00:00Z'
        write_events_markdown(self.memory, [revised])
        self.assertEqual(len(read_events(self.memory)), 2)
        self.assertEqual(current_items(read_events(self.memory))[0]['action'], revised['action'])
        stale = {**revised, 'event_id': 'stale-editor', 'action': 'Trash after testing.'}
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [stale])
        self.assertEqual(len(read_events(self.memory)), 2)

    def test_item_revision_cannot_overwrite_existing_history(self):
        write_events_markdown(self.memory, [self.event])
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [{**self.event, 'correction_of': 'instruction-1', 'action': 'Different instruction'}])

    def test_actual_outcome_does_not_replace_future_instruction(self):
        outcome = copy.deepcopy(self.event)
        outcome.update(event_id='moved', event_type='cleanup_outcome', action='Removed', correction_of=None)
        outcome['cleanup'] = {'outcome': 'moved', 'operation_id': 'op', 'trash_destination': '/Trash/build'}
        outcome['created']['at'] = '2026-11-15T12:00:00Z'
        self.assertEqual(current_items([self.event, outcome])[0]['action'], self.event['action'])

    def test_legacy_outcome_is_not_promoted_to_recurring_permission(self):
        old = copy.deepcopy(self.event)
        old.update(event_type='cleanup_outcome', action='Removed')
        old['cleanup'] = {'outcome': 'moved', 'operation_id': 'op', 'trash_destination': '/Trash/build'}
        self.assertEqual(current_items([old]), [], "Outcome history must not create current item rows")

    def test_cli_and_current_projection_match_without_writes(self):
        write_events_markdown(self.memory, [self.event])
        before = {p: p.read_bytes() for p in self.memory.iterdir() if p.is_file()}
        script = Path(__file__).resolve().parents[2] / 'trace/scripts/items.py'
        result = subprocess.run([sys.executable, str(script), '--project-root', str(self.root), '--json'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), current_items(read_events(self.memory)))
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_groups_and_uncertainty_are_free_plain_text(self):
        event = {**self.event, 'action': 'I’m not sure what to do with it. Ask which projects still use it.'}
        write_events_markdown(self.memory, [event])
        self.assertEqual(current_items(read_events(self.memory))[0]['action'], event['action'])

    def test_installed_skill_layout_and_opt_out(self):
        import shutil
        source = Path(__file__).resolve().parents[2]
        installed = self.root / 'host'
        shutil.copytree(source/'shared', installed/'trace-shared', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(source/'trace', installed/'trace')
        write_events_markdown(self.memory, [self.event])
        command = [sys.executable, str(installed/'trace/scripts/items.py'), '--project-root', str(self.root)]
        self.assertIn('| Release build |', subprocess.run(command, capture_output=True, text=True).stdout)
        (self.root/'.trace/opt-out').write_text('opt-out')
        self.assertIn('opted out', subprocess.run(command, capture_output=True, text=True).stdout)

    def test_shared_contract_fixture_matches_swift_table(self):
        fixture = json.loads((Path(__file__).resolve().parents[3] / 'app/Checks/fixtures/item-memory.json').read_text())
        actual = [{key: row[key] for key in ('id', 'name', 'action')} for row in current_items(fixture['events'])]
        self.assertEqual(actual, fixture['expected'])

    def test_existing_project_record_does_not_rewrite_global_index(self):
        from shared.index import upsert_project
        index = self.root / 'global-index.md'
        upsert_project(index, project_id='p', memory_log=self.memory, roots=[str(self.root)])
        before = index.read_bytes(), index.stat().st_mtime_ns
        event_file = self.root / 'new-event.json'
        event_file.write_text(json.dumps([self.event]))
        script = Path(__file__).resolve().parents[2] / 'memory-writer/scripts/record.py'
        result = subprocess.run([sys.executable, str(script), '--project-root', str(self.root),
                                 '--project-id', 'p', '--index', str(index), '--events', str(event_file)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns))
        self.assertEqual(current_items(read_events(self.memory))[0]['event_id'], 'instruction-1')

    def test_duplicate_ids_for_same_location_show_one_latest_item(self):
        newer = copy.deepcopy(self.event)
        newer.update(event_id='other-id', action='Keep until the user asks.')
        newer['what']['id'] = 'different-id'
        newer['what']['location'] += '/'
        newer['created']['at'] = '2026-11-15T12:00:00Z'
        rows = current_items([self.event, newer])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['event_id'], 'other-id')
        write_events_markdown(self.memory, [self.event])
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [newer])

    def test_same_name_at_different_locations_is_not_the_same_item(self):
        other = copy.deepcopy(self.event)
        other['what'].update(id='another-build', location='/fixture/other-build')
        other['event_id'] = 'other-build-event'
        self.assertEqual(len(current_items([self.event, other])), 2)

    def test_legacy_alias_does_not_add_a_second_row(self):
        old = copy.deepcopy(self.event)
        old.update(event_type='artifact', event_id='legacy')
        canonical = copy.deepcopy(self.event)
        canonical['what']['location'] = '/fixture/unused/../build/'
        self.assertEqual(len(current_items([old, canonical])), 1)

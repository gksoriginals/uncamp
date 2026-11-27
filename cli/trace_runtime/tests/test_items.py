"""Item revisions preserve context/history without an action parser or new consent gate."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trace_runtime.memory import current_items
from trace_runtime.memory import read_events, write_events_markdown
from trace_runtime.core import SchemaError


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

    def test_situation_recommendations_round_trip(self):
        event = copy.deepcopy(self.event)
        event['recommendations'] = [{
            'situation': 'After acceptance checks finish',
            'recommendation': 'Consider moving the generated directory to Trash.',
            'scope': 'This project and this exact generated path.',
            'conditions': ['No active process uses the directory.'],
            'rechecks': ['Confirm the current path and fingerprint immediately before moving.'],
            'evidence_ids': ['check-script'],
        }, {
            'situation': 'While a release build is active',
            'recommendation': 'Keep the protected Release product in place.',
            'scope': 'This project and the protected Release product.',
            'conditions': ['The current release product is present.'],
            'rechecks': ['Verify the exact product path.'],
            'evidence_ids': ['release-path'],
        }]
        write_events_markdown(self.memory, [event])
        loaded = read_events(self.memory)[0]
        self.assertEqual(loaded['recommendations'], event['recommendations'])
        self.assertEqual(current_items([loaded])[0]['recommendations'], event['recommendations'])

    def test_situation_recommendation_text_is_redacted_before_storage(self):
        event = copy.deepcopy(self.event)
        event['recommendations'] = [{
            'situation': 'When token=sk-secret-token is configured',
            'recommendation': 'Use the documented setup.', 'scope': 'This project.',
            'conditions': [], 'rechecks': [], 'evidence_ids': ['source'],
        }]
        write_events_markdown(self.memory, [event])
        serialized = next(self.memory.glob('*.md')).read_text()
        self.assertNotIn('sk-secret-token', serialized)
        self.assertIn('[redacted]', serialized)

    def test_situation_recommendations_require_evidence_and_do_not_apply_to_other_events(self):
        event = copy.deepcopy(self.event)
        event['recommendations'] = [{
            'situation': 'After checks', 'recommendation': 'Move to Trash', 'scope': 'This project',
            'conditions': [], 'rechecks': [], 'evidence_ids': [],
        }]
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [event])
        valid = copy.deepcopy(self.event)
        valid['recommendations'] = [{
            'situation': 'After checks', 'recommendation': 'Move to Trash', 'scope': 'This project',
            'conditions': [], 'rechecks': [], 'evidence_ids': ['check-script'],
        }]
        outcome = copy.deepcopy(valid)
        outcome.update(event_id='outcome', event_type='cleanup_outcome')
        with self.assertRaises(SchemaError):
            write_events_markdown(self.memory, [outcome])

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

    def test_current_projection_reads_without_writes(self):
        write_events_markdown(self.memory, [self.event])
        before = {p: p.read_bytes() for p in self.memory.iterdir() if p.is_file()}
        rows = current_items(read_events(self.memory))
        self.assertEqual(rows[0]['id'], 'release-build')
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_groups_and_uncertainty_are_free_plain_text(self):
        event = {**self.event, 'action': 'I’m not sure what to do with it. Ask which projects still use it.'}
        write_events_markdown(self.memory, [event])
        self.assertEqual(current_items(read_events(self.memory))[0]['action'], event['action'])

    def test_installed_skill_layout_and_opt_out(self):
        import shutil
        source = Path(__file__).resolve().parents[3]
        installed = self.root / 'host'
        from trace_runtime.install_manifest import bundle_files
        for relative, package_file in bundle_files(source, ("trace-hygienic-setup", "trace-session-end", "trace-memory-writer", "trace")):
            destination = installed / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(package_file, destination)
        write_events_markdown(self.memory, [self.event])
        from trace_runtime.project_root import upsert_project
        home = self.root / 'home'
        home.mkdir()
        upsert_project(home / '.trace/index.md', project_id='fixture', memory_dir=self.memory,
                       roots=[str(self.root)])
        code = """
import json, sys
from pathlib import Path
from trace_runtime.memory import current_items, read_events
from trace_runtime.project_root import skills_may_act
root = Path(sys.argv[1])
if not skills_may_act(root):
    print('opted out')
else:
    print(json.dumps(current_items(read_events(root / '.trace/memory'))))
"""
        env = dict(os.environ, HOME=str(home), PYTHONPATH=str(installed))
        command = [sys.executable, '-c', code, str(self.root)]
        output = subprocess.run(command, capture_output=True, text=True, env=env)
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn('Release build', output.stdout)
        (self.root/'.trace/opt-out').write_text('opt-out')
        opted_out = subprocess.run(command, capture_output=True, text=True, env=env)
        self.assertEqual(opted_out.returncode, 0, opted_out.stderr)
        self.assertIn('opted out', opted_out.stdout)

    def test_existing_project_record_does_not_rewrite_global_index(self):
        from trace_runtime.project_root import upsert_project
        index = self.root / 'global-index.md'
        upsert_project(index, project_id='p', memory_log=self.memory, roots=[str(self.root)])
        before = index.read_bytes(), index.stat().st_mtime_ns
        event_file = self.root / 'new-event.json'
        event_file.write_text(json.dumps([self.event]))
        script = Path(__file__).resolve().parents[1] / 'scripts/record.py'
        result = subprocess.run([sys.executable, str(script), '--project-root', str(self.root),
                                 '--project-id', 'p', '--index', str(index), '--events', str(event_file)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns))
        self.assertEqual(current_items(read_events(self.memory))[0]['event_id'], 'instruction-1')

    def test_legacy_unanchored_collision_still_projects_newest_item(self):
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

    def test_distinct_anchored_findings_share_one_file_and_keep_identity(self):
        first = copy.deepcopy(self.event)
        first['event_id'] = 'compose-api-restart'
        first['what'].update(id='compose-api-restart', anchor='services.api.restart', name='API restart policy', kind='setup')
        second = copy.deepcopy(self.event)
        second['event_id'] = 'compose-worker-image'
        second['what'].update(id='compose-worker-image', anchor='services.worker.image', name='Worker image tag', kind='setup')
        write_events_markdown(self.memory, [first, second])
        rows = current_items(read_events(self.memory))
        self.assertEqual({row['id'] for row in rows}, {'compose-api-restart', 'compose-worker-image'})
        self.assertEqual({row['anchor'] for row in rows}, {'services.api.restart', 'services.worker.image'})
        self.assertEqual({row['path'] for row in rows}, {'/fixture/build'})

    def test_same_location_requires_unique_anchors(self):
        first = copy.deepcopy(self.event)
        first['what']['anchor'] = 'compose.services.api'
        second = copy.deepcopy(first)
        second['event_id'] = 'another-finding'
        second['what']['id'] = 'another-finding'
        with self.assertRaisesRegex(SchemaError, 'unique'):
            write_events_markdown(self.memory, [first, second])

    def test_revision_cannot_reuse_another_current_anchor(self):
        first = copy.deepcopy(self.event)
        first['event_id'] = 'first-finding'
        first['what'].update(id='first-finding', anchor='services.api.restart')
        second = copy.deepcopy(self.event)
        second['event_id'] = 'second-finding'
        second['what'].update(id='second-finding', anchor='services.worker.image')
        write_events_markdown(self.memory, [first, second])
        revised = copy.deepcopy(second)
        revised['event_id'] = 'second-finding-r2'
        revised['correction_of'] = 'second-finding'
        revised['what']['anchor'] = 'services.api.restart'
        with self.assertRaisesRegex(SchemaError, 'unique'):
            write_events_markdown(self.memory, [revised])

    def test_unrecorded_kind_stays_other_when_the_path_looks_familiar(self):
        event = copy.deepcopy(self.event)
        event['what'].pop('kind', None)
        event['what']['name'] = 'DerivedData'
        event['what']['location'] = '/repo/app/build/DerivedData'
        self.assertEqual(current_items([event])[0]['kind'], 'other')

    def test_tilde_location_is_expanded_before_recording(self):
        event = copy.deepcopy(self.event)
        event['what']['location'] = '~/Library/Developer/DerivedData'
        write_events_markdown(self.memory, [event])
        row = current_items(read_events(self.memory))[0]
        self.assertEqual(row['path'], str(Path.home() / 'Library/Developer/DerivedData'))

    def test_runtime_item_is_projected_without_becoming_a_file_path(self):
        event = copy.deepcopy(self.event)
        event['what'].update(
            id='container-abc123', kind='containers', name='API development container',
            location='runtime://container/abc123',
            runtime_identity={'kind': 'container', 'id': 'abc123', 'name': 'API development container'},
        )
        write_events_markdown(self.memory, [event])
        row = current_items(read_events(self.memory))[0]
        self.assertEqual(row['path'], 'runtime://container/abc123')
        self.assertEqual(row['runtime_identity']['id'], 'abc123')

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

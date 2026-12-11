"""Deterministic text-footprint fixtures; no model calls or host-memory access.

Run before/after builds with --output <path>. Counts serialized MCP responses,
including their diagnostics, separately from loaded-file and schema footprints.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'tests/acceptance'))
from test_mcp_server import MCP

def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')))

def profile(note_count, history_count):
    with tempfile.TemporaryDirectory(prefix='uncamp-cost-') as tmp:
        root = Path(tmp).resolve() / 'project'
        state = root / '.uncamp'
        memory = state / 'memory'
        sessions = state / 'sessions'
        memory.mkdir(parents=True)
        sessions.mkdir()
        (state / 'preferences.json').write_text('{"configured":true,"agents":[],"suppressed_items":[]}')
        for i in range(note_count):
            (memory / f'resource-{i}.md').write_text(f'# Project resource {i}\n## When the task ends\nCheck current consumers.\n')
        (memory / 'sample.md').write_text('# Sample\n## When the task ends\nCheck current consumers.\n')
        revisions = memory / '.history/sample.md'
        revisions.mkdir(parents=True)
        for i in range(30):
            text = f'# Sample\n## After work\nEarlier guidance {i}.\n'
            (revisions / (hashlib.sha256(text.encode()).hexdigest() + '.md')).write_text(text)
        for i in range(history_count):
            resources = [{'id':f'old-{i}-{j}', 'name':f'Resource {j}', 'location':f'native://resource/{j}',
                          'process':{'pid':100000+i, 'started_at':'historical', 'command':'historical-command ' * 30},
                          'decision':{'action':'keep', 'basis':'Historical research ' * 20, 'user_confirmation':'leave this resource running between tasks'},
                          'result':{'status':'handled', 'evidence':'Historical native verification ' * 20, 'at':'2026-12-01T00:00:00Z'}} for j in range(3)]
            resources.append({'id':f'old-{i}-pending', 'name':'Waiting for user',
                              'location':f'native://waiting/{i}',
                              'pending_question':{'question':'Can this resource be retired?',
                                                 'recommendation':"Wait for the user's confirmation",
                                                 'reason':'The exact retention requirement is unknown'}})
            (sessions / f'old-{i:04}.json').write_text(json.dumps({'resources':resources, 'ended_at':'2026-12-01T00:00:00Z'}))
        client = MCP({**os.environ, 'UNCAMP_HOME':str(Path(tmp)/'global')})
        samples = []
        def call(name, /, **extra):
            args = {'project_path':str(root), 'session_id':'cost-profile', **extra}
            result = client.request('tools/call', {'name':name, 'arguments':args})
            assert not result.get('isError'), result
            data = json.loads(result['content'][0]['text'])
            bare = {k:v for k,v in data.items() if k != 'diagnostics'}
            samples.append({'tool':name, 'argument_characters':size(args), 'emitted_result_characters':size(result),
                            'handler_characters':size(bare), 'diagnostic_characters':size(data['diagnostics']) if 'diagnostics' in data else 0})
            return data
        try:
            schema = client.request('tools/list', {})
            init_instructions = len(client.initialized.get('instructions', ''))
            for i in range(10):
                call('record_resource_identity', name=f'Task resource {i}', location=f'native://task/{i}')
            call('list_resource_guidance')
            call('read_resource_guidance', name='sample.md')
            history = call('review_recorded_resources', include_previous_sessions=True)
            first_page_characters = samples[-1]['emitted_result_characters']
            first_page_has_more = history.get('previous_sessions', {}).get('has_more')
            discovered = sum(len(s['resources']) for s in history['previous_sessions']['sessions'])
            seen_questions = {(q['session_id'], q['resource_id']) for q in history['previous_sessions'].get('pending_questions', [])}
            while history.get('previous_sessions', {}).get('has_more'):
                history = call('review_recorded_resources', include_previous_sessions=True,
                               history_cursor=history['previous_sessions']['next_cursor'])
                discovered += sum(len(s['resources']) for s in history['previous_sessions']['sessions'])
                seen_questions.update((q['session_id'], q['resource_id']) for q in history['previous_sessions'].get('pending_questions', []))
            assert discovered == history_count*4, (discovered, history_count)
            discovered_questions = len(seen_questions)
            assert discovered_questions == history_count, (discovered_questions, history_count)
            return {'notes':note_count, 'historical_resources':history_count*4,
                    'schema_characters':size(schema), 'mcp_initialization_characters':init_instructions, 'calls':samples,
                    'history_first_page_characters':first_page_characters,
                    'history_has_more':first_page_has_more, 'discovered_resources':discovered,
                    'discovered_pending_questions':discovered_questions,
                    'emitted_characters':sum(s['emitted_result_characters'] for s in samples)}
        finally:
            client.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = {'revision':subprocess.check_output(['git','rev-parse','HEAD'], cwd=REPO, text=True).strip(),
              'version':json.loads((REPO/'package.json').read_text())['version'],
              'method':'Unicode characters of compact serialized MCP replies, including diagnostics. Not billing, tokenization, reasoning or context replay.',
              'instructions':{str(p.relative_to(REPO)):len(p.read_text()) for p in [REPO/'rules/project-rule.md', *sorted((REPO/'plugin/skills').rglob('*.md'))]},
              'cases':[profile(n,h) for n,h in [(0,0),(1,1),(100,50)]]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    for case in report['cases']:
        print(case['notes'], case['historical_resources'], case['emitted_characters'], 'characters')

if __name__ == '__main__':
    main()

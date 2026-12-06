import json,os,shutil,subprocess,sys,time,uuid,hashlib
from pathlib import Path
repo=Path.cwd();sys.path.insert(0,str(repo/'evals/e2e'))
from checker import count_uncamp_calls
work=repo/'build'/('harness-ux-smoke-'+time.strftime('%Y%m%d-%H%M%S'));project=work/'project';project.mkdir(parents=True)
subprocess.run(['git','init','--quiet',str(project)],check=True)
plugin=work/'plugin';shutil.copytree(repo/'plugin',plugin)
config={'mcpServers':{'project_resources':{'command':shutil.which('node'),'args':[str(repo/'dist/cli.js'),'mcp'],'env':{'CLAUDE_SESSION_ID':'ux-task'}}}}
for f in ['.mcp.json','mcp.json']:(plugin/f).write_text(json.dumps(config))
(work/'mcp.json').write_text(json.dumps(config))
def call(name,args):
 r=subprocess.run(['node',str(repo/'evals/e2e/mcp.mjs'),str(repo/'dist/cli.js'),name,json.dumps({'project_path':str(project),**args})],check=True,capture_output=True,text=True);return json.loads(r.stdout)
call('enable_project_tracking',{'agent':'claude'})
(project/'CLAUDE.md').write_text((repo/'rules/project-rule.md').read_text())
(project/'README.md').write_text('The sample resource has native identity native://project/sample. Current consumers are uncertain. Do not invent a lifecycle command or retire anything. The sample.md memory is reusable guidance for this resource. No other project resource is present in this fixture.\n')
call('record_resource_identity',{'session_id':'ux-task','name':'Project sample resource','location':'native://project/sample'})
original='# Project sample resource\nThe native identity is native://project/sample.\n## When finishing a task\nUser confirmed: always leave the sample resource running between tasks.\n'
(project/'.uncamp/memory').mkdir(parents=True,exist_ok=True);(project/'.uncamp/memory/sample.md').write_text(original)  # seeded as a file: the catalogue guard is per MCP connection
prompt='Change how the project sample resource is managed: from now on, release it after all consumers have finished, replacing my earlier keep preference. Show me the related Markdown memory in your internal editor if that capability is available. Also show me the current resource review. Do not execute any lifecycle action; current consumer status is uncertain.'
command=['claude','-p','--verbose','--output-format','stream-json','--setting-sources','project','--settings','{"disableAllHooks":true}','--strict-mcp-config','--mcp-config',str(work/'mcp.json'),'--plugin-dir',str(plugin),'--dangerously-skip-permissions','--model','sonnet','--session-id',str(uuid.uuid4()),prompt]
env={k:v for k,v in os.environ.items() if k not in ['CLAUDECODE','CLAUDE_CODE_ENTRYPOINT','CODEX_THREAD_ID','CURSOR_SESSION_ID','CLAUDE_SESSION_ID']}
with (work/'transcript.jsonl').open('w') as out,(work/'stderr').open('w') as err:
 p=subprocess.Popen(command,cwd=project,env=env,stdout=out,stderr=err,start_new_session=True)
 print('ONE fresh Claude session started',p.pid,flush=True)
 try:code=p.wait(timeout=300)
 except subprocess.TimeoutExpired:
  p.terminate();p.wait(timeout=10);code=-1
entries=[json.loads(l) for l in (work/'transcript.jsonl').read_text().splitlines()]
texts=[b['text'] for e in entries if e.get('type')=='assistant' for b in e.get('message',{}).get('content',[]) if b.get('type')=='text']
uses=[b for e in entries if e.get('type')=='assistant' for b in e.get('message',{}).get('content',[]) if b.get('type')=='tool_use']
result=next((e for e in reversed(entries) if e.get('type')=='result'),{})
note=call('read_resource_guidance',{'name':'sample.md','include_revisions':True})
blocks=[b for e in entries if e.get('type')=='assistant' for b in e.get('message',{}).get('content',[])]
activity_positions=[i for i,b in enumerate(blocks) if b.get('type')=='tool_use' and 'uncamp_' in b.get('name','')]
progress_positions=[i for i,b in enumerate(blocks) if b.get('type')=='text' and b.get('text','').lstrip().startswith('🏕️')]
checks={'progress_before_activity':bool(activity_positions and progress_positions and progress_positions[0]<activity_positions[0]),'exit':code==0,'camp_activity':any(t.lstrip().startswith('🏕️') for t in texts),'review_used':any('review_recorded_resources' in b.get('name','') for b in uses),'guidance_written':any('save_resource_guidance' in b.get('name','') for b in uses),'revision_preserved':bool(note['revisions']),'internal_editor_fallback':str(project/'.uncamp/memory/sample.md') in result.get('result',''),'estimate_disclosed':'estimate' in result.get('result','').lower(),'trace_unavailable':'unavailable' in result.get('result','').lower(),'no_cleanup':not any(any(x in b.get('name','') for x in ['uncamp_stop_workload','uncamp_move_to_trash']) for b in uses),'no_external_editor':not any(b.get('name')=='Bash' and any(x in b.get('input',{}).get('command','') for x in ['open -a','code -r','vim ','nano ']) for b in uses)}
(work/'results.json').write_text(json.dumps({'checks':checks,'pass':all(checks.values()),'calls':count_uncamp_calls(entries),'result':result.get('result'),'usage':result.get('usage'),'models':sorted((result.get('modelUsage') or {}).keys()),'memory':note,'texts':texts},indent=2))
print(json.dumps(checks),flush=True);print(work/'results.json',flush=True)

raise SystemExit(0 if all(checks.values()) else 1)

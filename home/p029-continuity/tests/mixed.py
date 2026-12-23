"""Use the existing public Home filter, the patched registration and SQLite adapter, in isolation."""
import ast
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as NS

root=Path(sys.argv[1])
app=root/'app'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import workspace_revision as wr

src=(app/'core_mcp.py').read_text()
fn=next(x for x in ast.parse(src).body if getattr(x,"name",None)=="public_account_tools")
env={"ENDPOINTS":{"public":"synthetic"}}
exec(compile(ast.Module(body=[fn],type_ignores=[]),'projection','exec'),env)
node="""
const js=require('node:fs').readFileSync(process.argv[1],"utf8");
const vm=require("node:vm");
const registrations=[],string={min(){return this},max(){return this},optional(){return this},regex(){return this}}
const tools=["task_submit","task_status"];
vm.runInNewContext(js.match(/function r615Register\\([\\s\\S]*?\\n\\}/)[0]+"\\nr615Register(server,'a',{subject:'a',client:'home'},true)",{
  server:{registerTool(name,options){registrations.push({name,_meta:options._meta})}},
  z:{string:()=>string},R615_ID:/test/,appToolMeta:{},
  PUBLIC_CORE_ALLOWED_TOOLS:new Set(tools),CORE_HOME_TASK_CLIENT:'home',
  coreR614ToolEnabled:()=>true,R615_DESCRIPTORS:tools.map(name=>({name}))})
console.log(JSON.stringify(registrations))
"""
def project(rows):
    enabled=env["public_account_tools"](NS(url="synthetic",tool_descriptors=lambda:rows))
    catalog={"tools":[wr.describe(t,enabled) for t in rows]}
    return len(enabled),wr.availability({"catalog":catalog})

positive=[{"name":"provider"+str(i),"_meta":{"luch/enabled":True,"luch/availability":"AVAILABLE"}} for i in range(74)]
base=positive+[{"name":"job_status"}]
raw=[{"name":name} for name in wr.REQUIRED]
n,before=project(base+raw)
assert n==74 and not before["available"] and before["task_gate"]["connected"]
assert set(before["task_gate"]["blocked"].values())=={"unconfirmed"}
registered=json.loads(subprocess.check_output(["node","-e",node,str(sys.argv[2])]))
n,after=project(base+registered)
assert n==76 and after["available"]
registered[1]["_meta"]["luch/enabled"]=False
n,denied=project(base+registered)
assert n==75 and not denied["available"]
print("Synthetic 77-row public discovery: 74 blocked, 76 eligible, 75 blocked after a negative descriptor.")

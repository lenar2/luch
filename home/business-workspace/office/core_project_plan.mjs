// F251 partial: supplied project snapshot, no provider mutation or new persistence.
function buildProjectPlanner(){
  const id={type:"string",minLength:1,maxLength:80,pattern:"^[A-Za-z0-9_-]+$"};
  const str={type:"string",minLength:1,maxLength:240};
  const date={type:"string",pattern:"^\\d{4}-\\d{2}-\\d{2}$",minLength:10,maxLength:10};
  const nullable=s=>({anyOf:[s,{type:"null"}]});
  const shape=(properties)=>({type:"object",properties,required:Object.keys(properties),additionalProperties:false});
  const task=shape({id,title:str,owner_id:nullable(id),due_date:nullable(date),state:{type:"string",enum:["todo","in_progress","blocked","done","cancelled"]},depends_on:{type:"array",items:id,minItems:0,maxItems:200}});
  const descriptor={name:"project_plan_review",title:"Review project tasks and dependencies",description:"Analyze an explicitly supplied project snapshot for actionable tasks, missing dependencies, cycles, overdue dates and owner gaps. Recommendations only; no external project changes.",inputSchema:shape({project_id:id,as_of:date,tasks:{type:"array",items:task,minItems:0,maxItems:500}}),annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}};
  class Invalid extends Error {constructor(code,field){super(code);this.field=field;}}
  const fail=(c,p)=>{throw new Invalid(c,p)};
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  function validate(s,v,p){
    if(s.anyOf){for(const x of s.anyOf){try{validate(x,v,p);return;}catch(e){if(!(e instanceof Invalid))throw e;}}fail("invalid_argument",p);}
    if(s.enum){if(!s.enum.includes(v))fail("invalid_argument",p);return;}
    if(s.type==="null"){if(v!==null)fail("invalid_argument",p);return;}
    if(s.type==="string"){if(typeof v!=="string"||!v.trim()||v.length<s.minLength||v.length>s.maxLength||/[\u0000-\u001f]/u.test(v)||(s.pattern&&!new RegExp(s.pattern,"u").test(v)))fail("invalid_argument",p);return;}
    if(s.type==="array"){if(!Array.isArray(v)||v.length<s.minItems||v.length>s.maxItems)fail("invalid_argument",p);v.forEach((x,i)=>validate(s.items,x,p+"["+i+"]"));return;}
    if(s.type==="object"){if(!v||typeof v!=="object"||Array.isArray(v))fail("invalid_argument",p);for(const k of Object.keys(v))if(!own(s.properties,k))fail("unknown_argument",p+"."+k);for(const k of s.required){if(!own(v,k))fail("missing_argument",p+"."+k);validate(s.properties[k],v[k],p+"."+k);}return;}
    fail("invalid_schema",p);
  }
  function day(v,p){const t=Date.parse(v+"T00:00:00Z");if(v.startsWith("0000")||!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==v)fail("invalid_date",p);return t/86400000;}
  const cmp=(a,b)=>a<b?-1:a>b?1:0;
  function execute(name,args){
    if(name!==descriptor.name)return {ok:false,error:"unknown_project_tool"};
    try{
      validate(descriptor.inputSchema,args,"$");
      const today=day(args.as_of,"as_of"), by=new Map();
      for(const [i,t] of args.tasks.entries()){
        if(by.has(t.id))fail("duplicate_task_id",`tasks[${i}].id`);
        if(new Set(t.depends_on).size!==t.depends_on.length)fail("duplicate_dependency",`tasks[${i}].depends_on`);
        by.set(t.id,{...t,due_day:t.due_date===null?null:day(t.due_date,`tasks[${i}].due_date`)});
      }
      const active=t=>!["done","cancelled"].includes(t.state);
      const ordered=[...by.keys()].sort(cmp);
      // Traverse unresolved dependencies only. A recorded completion satisfies a dependency.
      // Tarjan SCC: every member of an unresolved dependency cycle is marked.
      const indices=new Map(), low=new Map(), stack=[], onStack=new Set(), cycles=new Set();
      let index=0;
      function visit(k){
        indices.set(k,index);low.set(k,index++);stack.push(k);onStack.add(k);
        const t=by.get(k);
        for(const d of t.depends_on){
          if(!by.has(d)||!active(by.get(d)))continue;
          if(!indices.has(d)){visit(d);low.set(k,Math.min(low.get(k),low.get(d)));}
          else if(onStack.has(d))low.set(k,Math.min(low.get(k),indices.get(d)));
        }
        if(low.get(k)===indices.get(k)){
          const component=[];let d;
          do{d=stack.pop();onStack.delete(d);component.push(d);}while(d!==k);
          if(component.length>1||t.depends_on.includes(k))for(const x of component)cycles.add(x);
        }
      }
      for(const k of ordered)if(active(by.get(k))&&!indices.has(k))visit(k);
      const memo=new Map();
      function issues(k){
        if(memo.has(k))return memo.get(k);
        const found=new Set(),seen=new Set(),queue=[k];
        while(queue.length){const x=queue.pop();if(seen.has(x))continue;seen.add(x);const t=by.get(x);
          if(cycles.has(x))found.add("cycle:"+x);
          if(t.state==="blocked")found.add("explicit_block:"+x);
          for(const d of t.depends_on){
            const dep=by.get(d);
            if(!dep)found.add("missing:"+d);
            else if(dep.state==="cancelled")found.add("cancelled:"+d);
            else if(active(dep))queue.push(d);
          }
        }
        const out=[...found].sort(cmp);memo.set(k,out);return out;
      }
      const rows=ordered.map(k=>{
        const t=by.get(k),isActive=active(t),unmet=isActive?t.depends_on.filter(d=>by.get(d)?.state!=="done").sort(cmp):[],blockers=isActive?issues(k):[];
        const days=isActive&&t.due_day!==null?today-t.due_day:null;
        const next=!isActive?"none":blockers.length?"resolve_blockers":unmet.length?"wait_for_dependencies":t.state==="in_progress"?"continue":t.owner_id===null?"choose_owner":"start";
        return {id:k,title:t.title,owner_id:t.owner_id,state:t.state,due_date:t.due_date,overdue_days:days===null?null:Math.max(0,days),unmet_dependencies:unmet,blockers,next};
      });
      const impact=new Map();
      for(const r of rows)for(const b of r.blockers)impact.set(b,(impact.get(b)||0)+1);
      const critical_blockers=[...impact].map(([reason,affected_tasks])=>({reason,affected_tasks})).sort((a,b)=>b.affected_tasks-a.affected_tasks||cmp(a.reason,b.reason));
      const actionable=rows.filter(r=>["start","continue","choose_owner"].includes(r.next)).sort((a,b)=>(b.overdue_days??0)-(a.overdue_days??0)||cmp(a.due_date??"9999-99-99",b.due_date??"9999-99-99")||cmp(a.id,b.id)).map(r=>r.id);
      return {ok:true,evidence:"provided_data_only",provider_action:"none",result:{project_id:args.project_id,as_of:args.as_of,tasks:rows,actionable_task_ids:actionable,critical_blockers,unassigned_active_task_ids:rows.filter(r=>active(r)&&r.owner_id===null).map(r=>r.id),assumptions:["Done dependencies are satisfied; cancelled and missing dependencies are not.","Dates use supplied as_of calendar date; due today is not overdue.","Blocker impact is the number of active tasks affected, not a duration-based critical path.","No actual assignments, due date changes or provider reads performed."]}};
    }catch(e){if(e instanceof Invalid)return {ok:false,error:e.message,field:e.field};throw e;}
  }
  function zodSchema(z,s){
    if(s.anyOf)return z.union(s.anyOf.map(p=>zodSchema(z,p)));
    if(s.enum)return z.enum(s.enum);
    if(s.type==="null")return z.null();
    if(s.type==="object")return z.object(Object.fromEntries(Object.entries(s.properties).map(([k,p])=>[k,zodSchema(z,p)]))).strict();
    if(s.type==="array")return z.array(zodSchema(z,s.items)).min(s.minItems).max(s.maxItems);
    let v=z.string().min(s.minLength).max(s.maxLength);return s.pattern?v.regex(new RegExp(s.pattern,"u")):v;
  }
  function register(s,{z,jsonText,appToolMeta}){
    s.registerTool(descriptor.name,{title:descriptor.title,description:descriptor.description,inputSchema:zodSchema(z,descriptor.inputSchema).shape,annotations:descriptor.annotations,_meta:appToolMeta},async args=>{
      const r=execute(descriptor.name,args);return r.ok?jsonText(r):{isError:true,content:[{type:"text",text:JSON.stringify(r)}]};
    });
  }
  return {descriptor,execute,register};
}
const planner=buildProjectPlanner();
export const PROJECT_PLAN_DESCRIPTORS=[planner.descriptor];
export const PROJECT_PLAN_NAMES=PROJECT_PLAN_DESCRIPTORS.map(d=>d.name);
export const PROJECT_PLAN_REQUIREMENTS={project_plan_review:['F251']};
export const PROJECT_PLAN_SKILL={id:'luch-office-intelligence',requirements:['F251']};
export const executeProjectPlan=planner.execute;
export const registerProjectPlanPort=planner.register;

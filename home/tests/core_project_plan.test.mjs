import {executeProjectPlan} from '../app/core_project_plan.mjs';
function projectFixtures(execute){
  let count=0;const eq=(a,b)=>{if(JSON.stringify(a)!==JSON.stringify(b))throw Error(JSON.stringify({a,b}));count++;};
  const task=(id,changes={})=>({id,title:id,owner_id:"owner",due_date:null,state:"todo",depends_on:[],...changes});
  const run=tasks=>execute("project_plan_review",{project_id:"demo",as_of:"2026-12-07",tasks});
  const result=run([task("c",{depends_on:["b"]}),task("a",{state:"done"}),task("b",{depends_on:["a"],due_date:"2026-12-06"})]).result;
  eq(result.actionable_task_ids,["b"]);eq(result.tasks[1].overdue_days,1);eq(result.tasks[2].next,"wait_for_dependencies");
  const blocked=run([task("a",{depends_on:["missing"]}),task("b",{depends_on:["a"]})]).result;
  eq(blocked.critical_blockers,[{reason:"missing:missing",affected_tasks:2}]);eq(blocked.actionable_task_ids,[]);
  const cyclic=run([task("a",{depends_on:["b"]}),task("b",{depends_on:["a"]}),task("c",{depends_on:["a"]})]).result;
  eq(cyclic.critical_blockers,[{reason:"cycle:a",affected_tasks:3},{reason:"cycle:b",affected_tasks:3}]);
  eq(run([task("a",{state:"cancelled"}),task("b",{depends_on:["a"]})]).result.tasks[1].blockers,["cancelled:a"]);
  eq(run([task("a",{owner_id:null,due_date:"2026-12-07"})]).result.tasks[0].next,"choose_owner");
  eq(run([task("a",{state:"blocked"}),task("b",{depends_on:["a"]})]).result.critical_blockers,[{reason:"explicit_block:a",affected_tasks:2}]);
  eq(run([task("a"),task("a")]).error,"duplicate_task_id");
  eq(run([task("a",{depends_on:["x","x"]})]).error,"duplicate_dependency");
  eq(run([task("a",{due_date:"2026-02-30"})]).error,"invalid_date");
  eq(run([task("a",{unexpected:true})]).error,"unknown_argument");
  eq(run([]).result.tasks,[]);
  eq(run([task("a",{state:"done",depends_on:["a"]}),task("b",{depends_on:["a"]})]).result.actionable_task_ids,["b"]);
  const scc=run([task("a",{depends_on:["b","c"]}),task("b",{depends_on:["a"]}),task("c",{depends_on:["b"]})]).result;
  eq(scc.critical_blockers,[{reason:"cycle:a",affected_tasks:3},{reason:"cycle:b",affected_tasks:3},{reason:"cycle:c",affected_tasks:3}]);
  return count;
}
console.log('PASS '+projectFixtures(executeProjectPlan)+' assertions');

/**
 * LUCH KNOW1 / F434. Compare supplied results of the same ordinary task.
 * No trial launch, route choice mutation, model call or new executor.
 */
import {
  str,pattern,id,stamp,sha,en,integer,bool,nullable,list,shape,READ_ONLY,
  unique,scope,instant,observed,artifact,cmp,fail
} from "./core_getcourse_supplied_data.mjs";
import {ordinaryTaskKind} from "./core_learning_method_know1.mjs";

const currency=pattern(3,"^[A-Z]{3}$");
const trial=shape({
  trial_id:id,account_ref:id,candidate_ref:id,task_digest:sha,contract_revision:id,
  measurement_basis_id:id,observed_at:stamp,
  outcome:en("completed","partial","failed","unknown"),result_verified:bool,
  quality_bps:nullable(integer(0,10000)),
  elapsed_ms:nullable(integer(0,1_000_000_000)),elapsed_coverage:en("complete","partial","unknown"),
  cost_minor:nullable(integer(0,1_000_000_000_000)),currency:nullable(currency),
  cost_coverage:en("complete","partial","unknown"),source_ref:str(512)
});
const policy=shape({
  minimum_trials:integer(1,1000),minimum_quality_bps:integer(0,10000),
  minimum_verified_success_rate_bps:integer(0,10000),
  preferred_metric:en("cost_per_verified_success","elapsed_per_verified_success")
});
const def={
  name:"execution_same_task_benchmark",title:"Compare measured results for the same ordinary task",
  description:"Compare supplied identical-task trials under one evaluation contract, including all measured attempt time/cost and verified successful outcomes. Recommends a measured candidate only; never launches a trial or changes a route.",
  requirements:["F434"],annotations:READ_ONLY,inputSchema:shape({
    as_of:stamp,account_ref:id,task_kind:ordinaryTaskKind,task_digest:sha,contract_revision:id,
    measurement_basis_id:id,window:shape({start_at:stamp,end_at:stamp}),currency,
    candidate_refs:list(id,30,2),policy,observations:list(trial,1500,1)
  })
};
export const EXECUTION_KNOW1_DEFS=[def];
export const EXECUTION_KNOW1_SKILL={id:"luch-execution-intelligence",requirements:["F434"],tools:[def.name]};
export const EXECUTION_KNOW1_HINTS=["same task benchmark","сравнение одинаковых поручений","benchmark result"];

function rational(n,d){return d?{numerator:n.toString(),denominator:String(d)}:null;}
function fractionCmp(a,b){
  const delta=BigInt(a.numerator)*BigInt(b.denominator)-BigInt(b.numerator)*BigInt(a.denominator);
  return delta<0n?-1:delta>0n?1:0;
}
function quantile(values,p){
  if(!values.length)return null;
  const arr=values.slice().sort((a,b)=>a-b);
  return arr[Math.max(0,Math.ceil(p*arr.length/100)-1)];
}
function benchmark(a){
  const now=instant(a.as_of,"as_of");
  const start=instant(a.window.start_at,"window.start_at"),end=observed(a.window.end_at,now,"window.end_at");
  if(start>=end)fail("invalid_window","window");
  unique(a.candidate_refs,x=>x,"candidate_refs");unique(a.observations,x=>x.trial_id,"observations");
  const byCandidate=new Map(a.candidate_refs.map(k=>[k,[]])),excluded=[];
  for(const [i,t] of a.observations.entries()){
    const f="observations["+i+"]";scope(t,a,["account_ref"],f);const at=observed(t.observed_at,now,f+".observed_at");
    const reason=!byCandidate.has(t.candidate_ref)?"unknown_candidate":
      t.task_digest!==a.task_digest?"different_task":
      t.contract_revision!==a.contract_revision?"different_evaluation_contract":
      t.measurement_basis_id!==a.measurement_basis_id?"different_measurement_basis":
      at<start||at>=end?"outside_window":null;
    if(reason){excluded.push({trial_id:t.trial_id,reason});continue;}
    if(t.result_verified&&t.outcome!=="completed")fail("inconsistent_verified_outcome",f);
    if(t.cost_minor!==null&&t.currency===null)fail("missing_cost_currency",f);
    byCandidate.get(t.candidate_ref).push(t);
  }
  const rows=[...byCandidate].map(([candidate_ref,ts])=>{
    const successes=ts.filter(t=>t.outcome==="completed"&&t.result_verified&&t.quality_bps!==null&&t.quality_bps>=a.policy.minimum_quality_bps);
    const verified=ts.filter(t=>t.outcome==="completed"&&t.result_verified);
    const latency=ts.filter(t=>t.elapsed_ms!==null&&t.elapsed_coverage==="complete").map(t=>t.elapsed_ms);
    const completeCost=ts.filter(t=>t.cost_minor!==null&&t.currency===a.currency&&t.cost_coverage==="complete");
    const latencyComplete=ts.length>0&&latency.length===ts.length,costComplete=ts.length>0&&completeCost.length===ts.length;
    const totalTime=latency.reduce((n,x)=>n+BigInt(x),0n);
    const totalCost=completeCost.reduce((n,t)=>n+BigInt(t.cost_minor),0n);
    const metrics={
      elapsed_per_verified_success:latencyComplete?rational(totalTime,successes.length):null,
      cost_per_verified_success:costComplete?rational(totalCost,successes.length):null
    };
    const reasons=[];
    if(ts.length<a.policy.minimum_trials)reasons.push("too_few_trials");
    if(!successes.length||BigInt(successes.length)*10000n<BigInt(a.policy.minimum_verified_success_rate_bps)*BigInt(ts.length))reasons.push("insufficient_verified_quality_success");
    if(metrics[a.policy.preferred_metric]===null)reasons.push("incomplete_preferred_metric");
    return {candidate_ref,trial_count:ts.length,verified_outcome_count:verified.length,
      quality_qualified_success_count:successes.length,verified_quality_success_rate:rational(BigInt(successes.length),ts.length),
      failed_or_unqualified_count:ts.length-successes.length,
      measured_elapsed_attempts:latency.length,measured_cost_attempts:completeCost.length,
      elapsed_complete:latencyComplete,cost_complete_same_currency:costComplete,
      total_elapsed_ms:latencyComplete?totalTime.toString():null,
      total_cost_minor:costComplete?totalCost.toString():null,currency:a.currency,
      observed_elapsed_p50_ms:quantile(latency,50),observed_elapsed_p95_ms:quantile(latency,95),
      ...metrics,eligible:!reasons.length,eligibility_reasons:reasons,
      trial_refs:ts.map(t=>({trial_id:t.trial_id,source_ref:t.source_ref}))};
  });
  const key=a.policy.preferred_metric;
  const ranked=rows.filter(x=>x.eligible).sort((a,b)=>fractionCmp(a[key],b[key])||cmp(a.candidate_ref,b.candidate_ref));
  const winners=ranked.length>=2?ranked.filter(x=>fractionCmp(x[key],ranked[0][key])===0).map(x=>x.candidate_ref):[];
  const doc={schema:"luch.same-task-benchmark.v1",as_of:a.as_of,account_ref:a.account_ref,task_kind:a.task_kind,
    task_digest:a.task_digest,contract_revision:a.contract_revision,measurement_basis_id:a.measurement_basis_id,
    window:a.window,currency:a.currency,policy:a.policy,candidates:rows,excluded_observations:excluded,
    ranked_candidate_refs:ranked.map(x=>x.candidate_ref),equal_best_candidate_refs:winners,
    recommended_candidate_ref:winners.length===1?winners[0]:null,
    recommendation_status:ranked.length<2?"insufficient_comparable_candidates":winners.length>1?"measured_tie":"single_measured_candidate",
    significance_claimed:false,route_changed:false,experiment_launched:false};
  return {...doc,artifact:artifact("luch-same-task-benchmark.json","application/json",doc)};
}
export const EXECUTION_KNOW1_HANDLERS={execution_same_task_benchmark:benchmark};

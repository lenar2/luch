/** Single registrar for ORD1 ordinary source tools. */
import {executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
import {ORD1_LEAD_DEFS,ORD1_LEAD_HANDLERS,ORD1_LEAD_SKILL,ORD1_LEAD_HINTS} from "./core_ordinary_opportunities_ord1.mjs";
import {ORD1_MONITOR_DEFS,ORD1_MONITOR_HANDLERS,ORD1_MONITOR_SKILL,ORD1_MONITOR_HINTS} from "./core_ordinary_monitor_ord1.mjs";
import {ORD1_CALL_DEFS,ORD1_CALL_HANDLERS,ORD1_CALL_SKILL,ORD1_CALL_HINTS} from "./core_ordinary_call_ord1.mjs";
const definitions=[...ORD1_LEAD_DEFS,...ORD1_MONITOR_DEFS,...ORD1_CALL_DEFS];
const handlers={...ORD1_LEAD_HANDLERS,...ORD1_MONITOR_HANDLERS,...ORD1_CALL_HANDLERS};
export const ORD1_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const ORD1_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const ORD1_NAMES=definitions.map(d=>d.name);
export const ORD1_SKILLS=[ORD1_LEAD_SKILL,ORD1_MONITOR_SKILL,ORD1_CALL_SKILL];
export const ORD1_INTENT_HINTS={"luch-lead-intelligence":ORD1_LEAD_HINTS,"luch-automation-architect":ORD1_MONITOR_HINTS,"luch-personal-assistant":ORD1_CALL_HINTS};
export const executeOrdinaryORD1=(name,args)=>executeSupplied(ORD1_DESCRIPTORS,handlers,name,args);
export const registerOrdinaryORD1Port=(s,deps)=>registerSupplied(ORD1_DESCRIPTORS,executeOrdinaryORD1,s,deps);

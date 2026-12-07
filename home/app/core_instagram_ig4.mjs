/** Existing Instagram skill; supplied-event review only. */
import {executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
import {IG4_RULE_DEFS,IG4_RULE_HANDLERS} from "./core_instagram_rules_ig4.mjs";
import {IG4_CONTEXT_DEFS,IG4_CONTEXT_HANDLERS} from "./core_instagram_event_context_ig4.mjs";
const definitions=[...IG4_RULE_DEFS,...IG4_CONTEXT_DEFS],handlers={...IG4_RULE_HANDLERS,...IG4_CONTEXT_HANDLERS};
export const IG4_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const IG4_NAMES=definitions.map(d=>d.name);
export const IG4_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const IG4_SKILL={id:"luch-instagram-intelligence",requirements:definitions.flatMap(d=>d.requirements),tools:IG4_NAMES};
export const IG4_EXISTING_TOOL_HINT="instagram_";
export const executeInstagramIG4=(name,args)=>executeSupplied(IG4_DESCRIPTORS,handlers,name,args);
export const registerInstagramIG4Port=(s,deps)=>registerSupplied(IG4_DESCRIPTORS,executeInstagramIG4,s,deps);

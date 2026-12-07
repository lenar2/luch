/** One existing Core catalog composition for INB1 supplied support analytics. */
import {executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
import {INB1_SLA_DEFS,INB1_SLA_HANDLERS} from "./core_inbox_sla_inb1.mjs";
import {INB1_QUALITY_DEFS,INB1_QUALITY_HANDLERS} from "./core_inbox_support_quality_inb1.mjs";
const definitions=[...INB1_SLA_DEFS,...INB1_QUALITY_DEFS],handlers={...INB1_SLA_HANDLERS,...INB1_QUALITY_HANDLERS};
export const INB1_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const INB1_NAMES=definitions.map(d=>d.name);
export const INB1_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const INB1_SKILL={id:"luch-inbox-operator",requirements:definitions.flatMap(d=>d.requirements),tools:INB1_NAMES};
export const INB1_EXISTING_TOOL_HINT="inbox_";
export const executeInboxINB1=(name,args)=>executeSupplied(INB1_DESCRIPTORS,handlers,name,args);
export const registerInboxINB1Port=(s,deps)=>registerSupplied(INB1_DESCRIPTORS,executeInboxINB1,s,deps);

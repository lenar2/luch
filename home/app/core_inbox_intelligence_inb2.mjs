/** Existing Inbox hint; one source registrar for continuity review only. */
import {executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
import {INB2_CONTINUITY_DEFS,INB2_CONTINUITY_HANDLERS} from "./core_inbox_continuity_inb2.mjs";
import {INB2_SNIPPET_DEFS,INB2_SNIPPET_HANDLERS} from "./core_inbox_snippet_call_inb2.mjs";
const definitions=[...INB2_CONTINUITY_DEFS,...INB2_SNIPPET_DEFS],handlers={...INB2_CONTINUITY_HANDLERS,...INB2_SNIPPET_HANDLERS};
export const INB2_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const INB2_NAMES=definitions.map(d=>d.name);
export const INB2_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const INB2_SKILL={id:"luch-inbox-operator",requirements:definitions.flatMap(d=>d.requirements),tools:INB2_NAMES};
export const INB2_EXISTING_TOOL_HINT="inbox_";
export const executeInboxINB2=(name,args)=>executeSupplied(INB2_DESCRIPTORS,handlers,name,args);
export const registerInboxINB2Port=(s,deps)=>registerSupplied(INB2_DESCRIPTORS,executeInboxINB2,s,deps);

/** Existing Instagram skill / single shared Core catalog composition. */
import {executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
import {IG3_SUPPORT_DEFS,IG3_SUPPORT_HANDLERS} from "./core_instagram_support_ig3.mjs";
import {IG3_EXPERIMENT_DEFS,IG3_EXPERIMENT_HANDLERS} from "./core_instagram_experiment_ig3.mjs";
const definitions=[...IG3_SUPPORT_DEFS,...IG3_EXPERIMENT_DEFS];
const handlers={...IG3_SUPPORT_HANDLERS,...IG3_EXPERIMENT_HANDLERS};
export const IG3_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const IG3_NAMES=definitions.map(d=>d.name);
export const IG3_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const IG3_SKILL={id:"luch-instagram-intelligence",requirements:definitions.flatMap(d=>d.requirements),tools:IG3_NAMES};
export const IG3_EXISTING_TOOL_HINT="instagram_";
export const executeInstagramIG3=(name,args)=>executeSupplied(IG3_DESCRIPTORS,handlers,name,args);
export const registerInstagramIG3Port=(s,deps)=>registerSupplied(IG3_DESCRIPTORS,executeInstagramIG3,s,deps);

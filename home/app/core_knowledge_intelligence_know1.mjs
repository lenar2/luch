/** Single existing Core registrar for the KNOW1 supplied-data source packet. */
import {executeSupplied,registerSupplied} from "./core_getcourse_supplied_data.mjs";
import {LEARNING_KNOW1_DEFS,LEARNING_KNOW1_HANDLERS,LEARNING_KNOW1_SKILL,LEARNING_KNOW1_HINTS} from "./core_learning_method_know1.mjs";
import {RESEARCH_KNOW1_DEFS,RESEARCH_KNOW1_HANDLERS,RESEARCH_KNOW1_SKILL,RESEARCH_KNOW1_HINTS} from "./core_research_table_know1.mjs";
import {EXECUTION_KNOW1_DEFS,EXECUTION_KNOW1_HANDLERS,EXECUTION_KNOW1_SKILL,EXECUTION_KNOW1_HINTS} from "./core_execution_benchmark_know1.mjs";
const definitions=[...LEARNING_KNOW1_DEFS,...RESEARCH_KNOW1_DEFS,...EXECUTION_KNOW1_DEFS];
const handlers={...LEARNING_KNOW1_HANDLERS,...RESEARCH_KNOW1_HANDLERS,...EXECUTION_KNOW1_HANDLERS};
export const KNOW1_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const KNOW1_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const KNOW1_NAMES=definitions.map(d=>d.name);
export const KNOW1_SKILLS=[LEARNING_KNOW1_SKILL,RESEARCH_KNOW1_SKILL,EXECUTION_KNOW1_SKILL];
export const KNOW1_INTENT_HINTS={
  "luch-learning-intelligence":LEARNING_KNOW1_HINTS,
  "luch-research-intelligence":RESEARCH_KNOW1_HINTS,
  "luch-execution-intelligence":EXECUTION_KNOW1_HINTS
};
export const executeKnowledgeKNOW1=(name,args)=>executeSupplied(KNOW1_DESCRIPTORS,handlers,name,args);
export const registerKnowledgeKNOW1Port=(s,deps)=>registerSupplied(KNOW1_DESCRIPTORS,executeKnowledgeKNOW1,s,deps);

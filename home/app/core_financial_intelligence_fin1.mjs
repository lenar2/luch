// One composition seam for the existing financial intelligence profile.
import {FINANCIAL_INVOICE_DESCRIPTORS,FINANCIAL_INVOICE_REQUIREMENTS,FINANCIAL_INVOICE_INTENT_HINTS,executeFinancialInvoice,registerFinancialInvoicePort} from "./core_financial_invoice.mjs";
import {FINANCIAL_BUDGET_DESCRIPTORS,FINANCIAL_BUDGET_REQUIREMENTS,FINANCIAL_BUDGET_INTENT_HINTS,executeFinancialBudget,registerFinancialBudgetPort} from "./core_financial_budget_tariff.mjs";
const parts=[[FINANCIAL_INVOICE_DESCRIPTORS,FINANCIAL_INVOICE_REQUIREMENTS,executeFinancialInvoice,registerFinancialInvoicePort],
  [FINANCIAL_BUDGET_DESCRIPTORS,FINANCIAL_BUDGET_REQUIREMENTS,executeFinancialBudget,registerFinancialBudgetPort]];
export const FINANCIAL_FIN1_DESCRIPTORS=parts.flatMap(x=>x[0]);
export const FINANCIAL_FIN1_NAMES=FINANCIAL_FIN1_DESCRIPTORS.map(d=>d.name);
export const FINANCIAL_FIN1_REQUIREMENTS=Object.assign({},...parts.map(x=>x[1]));
export const FINANCIAL_FIN1_SKILL={id:"luch-financial-intelligence",tools:FINANCIAL_FIN1_NAMES.slice(),requirements:[...new Set(Object.values(FINANCIAL_FIN1_REQUIREMENTS).flat())].sort()};
export const FINANCIAL_FIN1_INTENT_HINTS=[...new Set([...FINANCIAL_INVOICE_INTENT_HINTS,...FINANCIAL_BUDGET_INTENT_HINTS])];
const handlers=new Map();for(const [ds,req,execute] of parts)for(const d of ds){if(handlers.has(d.name)||!req[d.name]?.length)throw Error("inconsistent_financial_manifest");handlers.set(d.name,execute);}
export function executeFinancialFIN1(name,args){return handlers.has(name)?handlers.get(name)(name,args):{ok:false,error:"unknown_financial_tool"};}
export function registerFinancialFIN1Port(s,deps){for(const [,,,register] of parts)register(s,deps);}

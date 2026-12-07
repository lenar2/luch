// One common source composition for the existing Personal Assistant profile.
// Core owners retain actual authorization, provider dispatch and both ports.
import {PERSONAL_PURCHASE_DESCRIPTORS,PERSONAL_PURCHASE_REQUIREMENTS,PERSONAL_PURCHASE_INTENT_HINTS,executePersonalPurchase,registerPersonalPurchasePort} from "./core_personal_purchase.mjs";
import {PERSONAL_TRAVEL_DESCRIPTORS,PERSONAL_TRAVEL_REQUIREMENTS,PERSONAL_TRAVEL_INTENT_HINTS,executePersonalTravel,registerPersonalTravelPort} from "./core_personal_travel.mjs";
const parts=[[PERSONAL_PURCHASE_DESCRIPTORS,PERSONAL_PURCHASE_REQUIREMENTS,executePersonalPurchase,registerPersonalPurchasePort],
  [PERSONAL_TRAVEL_DESCRIPTORS,PERSONAL_TRAVEL_REQUIREMENTS,executePersonalTravel,registerPersonalTravelPort]];
export const PERSONAL_PA1_DESCRIPTORS=parts.flatMap(x=>x[0]);
export const PERSONAL_PA1_NAMES=PERSONAL_PA1_DESCRIPTORS.map(d=>d.name);
export const PERSONAL_PA1_REQUIREMENTS=Object.assign({},...parts.map(x=>x[1]));
// Exact tool names, not a new broad prefix, profile, grant or provider-read alias.
export const PERSONAL_PA1_SKILL={id:"luch-personal-assistant",tools:PERSONAL_PA1_NAMES.slice(),
  requirements:[...new Set(Object.values(PERSONAL_PA1_REQUIREMENTS).flat())].sort()};
export const PERSONAL_PA1_INTENT_HINTS=[...new Set([...PERSONAL_PURCHASE_INTENT_HINTS,...PERSONAL_TRAVEL_INTENT_HINTS])];
const handlers=new Map();
for(const [ds,req,execute] of parts)for(const d of ds){if(handlers.has(d.name)||!req[d.name]?.length)throw Error("inconsistent_personal_manifest");handlers.set(d.name,execute);}
export function executePersonalPA1(name,args){return handlers.has(name)?handlers.get(name)(name,args):{ok:false,error:"unknown_personal_tool"};}
export function registerPersonalPA1Port(s,deps){for(const [,,,register] of parts)register(s,deps);}

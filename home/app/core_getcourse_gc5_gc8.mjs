// Composition for GC5–GC8, not another runtime or registry. The sole Core
// owner registers this seam once OR the individual parts not already present.
import {GETCOURSE_GC5_DESCRIPTORS,GETCOURSE_GC5_REQUIREMENTS,GETCOURSE_GC5_INTENT_HINTS,executeGetcourseGC5,registerGetcourseGC5Port}
  from "./core_getcourse_gc5.mjs";
import {GETCOURSE_COURSE_ASSETS_SKILL} from "./core_getcourse_course_assets.mjs";
import {GETCOURSE_SUBSCRIPTION_DESCRIPTORS,GETCOURSE_SUBSCRIPTION_REQUIREMENTS,GETCOURSE_SUBSCRIPTION_INTENT_HINTS,executeGetcourseSubscription,registerGetcourseSubscriptionPort}
  from "./core_getcourse_subscription_review.mjs";
import {GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS,GETCOURSE_CAMPAIGN_REVIEW_REQUIREMENTS,GETCOURSE_CAMPAIGN_REVIEW_INTENT_HINTS,executeGetcourseCampaignReview,registerGetcourseCampaignReviewPort}
  from "./core_getcourse_campaign_checkout_review.mjs";
import {GETCOURSE_NATIVE_DRAFT_DESCRIPTORS,GETCOURSE_NATIVE_DRAFT_REQUIREMENTS,GETCOURSE_NATIVE_DRAFT_INTENT_HINTS,executeGetcourseNativeDraft,registerGetcourseNativeDraftPort}
  from "./core_getcourse_native_workflow_draft.mjs";
const parts=[
  [GETCOURSE_GC5_DESCRIPTORS,GETCOURSE_GC5_REQUIREMENTS,GETCOURSE_GC5_INTENT_HINTS,executeGetcourseGC5,registerGetcourseGC5Port],
  [GETCOURSE_SUBSCRIPTION_DESCRIPTORS,GETCOURSE_SUBSCRIPTION_REQUIREMENTS,GETCOURSE_SUBSCRIPTION_INTENT_HINTS,executeGetcourseSubscription,registerGetcourseSubscriptionPort],
  [GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS,GETCOURSE_CAMPAIGN_REVIEW_REQUIREMENTS,GETCOURSE_CAMPAIGN_REVIEW_INTENT_HINTS,executeGetcourseCampaignReview,registerGetcourseCampaignReviewPort],
  [GETCOURSE_NATIVE_DRAFT_DESCRIPTORS,GETCOURSE_NATIVE_DRAFT_REQUIREMENTS,GETCOURSE_NATIVE_DRAFT_INTENT_HINTS,executeGetcourseNativeDraft,registerGetcourseNativeDraftPort]
];
export const GETCOURSE_GC5_8_DESCRIPTORS=parts.flatMap(p=>p[0]);
export const GETCOURSE_GC5_8_NAMES=GETCOURSE_GC5_8_DESCRIPTORS.map(p=>p.name);
export const GETCOURSE_GC5_8_REQUIREMENTS=Object.assign({},...parts.map(p=>p[1]));
export const GETCOURSE_GC5_8_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",
  requirements:[...new Set(Object.values(GETCOURSE_GC5_8_REQUIREMENTS).flat())]
    .filter(id=>!GETCOURSE_COURSE_ASSETS_SKILL.requirements.includes(id)).sort()};
export const GETCOURSE_GC5_8_INTENT_HINTS=[...new Set(parts.flatMap(p=>p[2]))];
const executeByName=new Map();
for(const [descriptors,requirements,,execute] of parts)for(const d of descriptors){
  if(executeByName.has(d.name)||!requirements[d.name]?.length)throw Error("inconsistent_getcourse_expansion_manifest");
  executeByName.set(d.name,execute);
}
export function executeGetcourseGC5_8(name,args){
  return executeByName.has(name)?executeByName.get(name)(name,args):{ok:false,error:"unknown_getcourse_tool"};
}
export function registerGetcourseGC5_8Port(s,deps){
  for(const [,,,,register] of parts)register(s,deps);
}

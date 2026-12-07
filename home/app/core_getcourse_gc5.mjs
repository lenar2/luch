// One composition seam for this isolated package. Existing Core owns global
// scoped catalog/admission; this is not a second registry or provider runtime.
import {GETCOURSE_COURSE_ASSETS_DESCRIPTORS,GETCOURSE_COURSE_ASSETS_REQUIREMENTS,
  GETCOURSE_COURSE_ASSETS_INTENT_HINTS,executeGetcourseCourseAssets,registerGetcourseCourseAssetsPort}
  from "./core_getcourse_course_assets.mjs";
import {GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS,GETCOURSE_COMMERCE_REVIEW_REQUIREMENTS,
  GETCOURSE_COMMERCE_REVIEW_INTENT_HINTS,executeGetcourseCommerceReview,registerGetcourseCommerceReviewPort}
  from "./core_getcourse_commerce_review.mjs";
export const GETCOURSE_GC5_DESCRIPTORS=[...GETCOURSE_COURSE_ASSETS_DESCRIPTORS,...GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS];
export const GETCOURSE_GC5_NAMES=GETCOURSE_GC5_DESCRIPTORS.map(d=>d.name);
export const GETCOURSE_GC5_REQUIREMENTS={...GETCOURSE_COURSE_ASSETS_REQUIREMENTS,...GETCOURSE_COMMERCE_REVIEW_REQUIREMENTS};
export const GETCOURSE_GC5_SKILL={id:"luch-getcourse-sales",tool_prefix:"getcourse_",
  requirements:[...new Set(Object.values(GETCOURSE_GC5_REQUIREMENTS).flat())].sort()};
export const GETCOURSE_GC5_INTENT_HINTS=[...new Set([...GETCOURSE_COURSE_ASSETS_INTENT_HINTS,...GETCOURSE_COMMERCE_REVIEW_INTENT_HINTS])];
const courseNames=new Set(GETCOURSE_COURSE_ASSETS_DESCRIPTORS.map(d=>d.name));
const commerceNames=new Set(GETCOURSE_COMMERCE_REVIEW_DESCRIPTORS.map(d=>d.name));
export function executeGetcourseGC5(name,args){
  if(courseNames.has(name))return executeGetcourseCourseAssets(name,args);
  if(commerceNames.has(name))return executeGetcourseCommerceReview(name,args);
  return {ok:false,error:"unknown_getcourse_tool"};
}
export function registerGetcourseGC5Port(s,deps){
  if(new Set(GETCOURSE_GC5_NAMES).size!==GETCOURSE_GC5_NAMES.length)throw Error("duplicate_gc5_tool");
  registerGetcourseCourseAssetsPort(s,deps);
  registerGetcourseCommerceReviewPort(s,deps);
}

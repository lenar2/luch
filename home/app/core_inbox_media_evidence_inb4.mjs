/** F312–F314: Inbox-specific supplied original/derived evidence; no media provider. */
import {str,id,stamp,sha,en,integer,nullable,list,shape,READ_ONLY,unique,scope,
  instant,observed,digest,canonicalText,artifact,fail,executeSupplied,registerSupplied}
  from "./core_getcourse_supplied_data.mjs";
const ref=str(512),language=str(40),sc={account_ref:id,workspace_ref:id,case_ref:id,thread_ref:id};
const base={...sc,as_of:stamp},witness={...sc,observed_at:stamp,source_ref:ref};
const original=shape({...witness,message_ref:id,language,text:str(20000),text_sha256:sha});
const translation=shape({...witness,message_ref:id,revision_ref:id,original_sha256:sha,
  source_language:language,target_language:language,text:str(20000)});
const glossary=shape({term_ref:id,source_term:str(200),target_term:str(200),source_ref:ref});
const audio=shape({...witness,attachment_ref:id,sha256:sha,duration_ms:integer(1,86400000)});
const segment=shape({segment_ref:id,start_ms:integer(0,86400000),end_ms:integer(1,86400000),text:str(5000)});
const transcript=shape({...witness,attachment_ref:id,audio_sha256:sha,revision_ref:id,language,
  segments:list(segment,300,1)});
const edit=shape({segment_ref:id,corrected_text:str(5000),correction_ref:id,source_ref:ref});
const attachment=shape({...witness,attachment_ref:id,sha256:sha,kind:en("photo","screenshot","receipt","invoice","document")});
const fact=shape({...witness,attachment_ref:id,attachment_sha256:sha,fact_ref:id,subject_ref:id,field:id,value:str(4000),
  location_ref:ref,verification:en("verified","unverified","unknown")});
const definitions=[
  {name:"inbox_translation_pair_review",title:"Review message translation and original",
    description:"Pair supplied original and translated revision with exact source digest, direction, and literal brand glossary evidence. Does not generate a translation.",
    requirements:["F312"],annotations:READ_ONLY,inputSchema:shape({...base,direction:en("incoming","outgoing"),original,translation,glossary:list(glossary,100)})},
  {name:"inbox_transcript_revision_review",title:"Review a voice-message transcript correction",
    description:"Preserve supplied audio identity and timing; produce an explicit corrected transcript preview without changing the original. Does not transcribe or store audio.",
    requirements:["F313"],annotations:READ_ONLY,inputSchema:shape({...base,audio,transcript,expected_revision_ref:id,corrections:list(edit,300)})},
  {name:"inbox_attachment_context_review",title:"Review extracted attachment facts for a case",
    description:"Correlate supplied existing OCR/media fact receipts to exact attachment identity, case and digest; preserve provenance and disagreements. Does not read or OCR attachments.",
    requirements:["F314"],annotations:READ_ONLY,inputSchema:shape({...base,attachments:list(attachment,50,1),facts:list(fact,300)})}
];
function check(a,x,key){scope(x,a,Object.keys(sc),key);observed(x.observed_at,instant(a.as_of,"as_of"),key+".observed_at");}
function result(a,schema,name,data){
  const doc={schema,...Object.fromEntries(Object.keys(base).map(k=>[k,a[k]])),...data,provider_action_performed:false};
  return {...doc,artifact:artifact(name+".json","application/json",doc)};
}
const fold=x=>x.normalize("NFKC").toLowerCase();
const wordSegmenter=new Intl.Segmenter(undefined,{granularity:"word"});
function glossaryMatcher(text){
  const normalized=fold(text),boundaries=new Set([normalized.length]);
  for(const segment of wordSegmenter.segment(normalized))boundaries.add(segment.index);
  return term=>{
    const value=fold(term).trim();
    if(!value)return false;
    for(let i=normalized.indexOf(value);i!==-1;i=normalized.indexOf(value,i+1)){
      if(boundaries.has(i)&&boundaries.has(i+value.length))return true;
    }
    return false;
  };
}
function pair(a){
  const o=a.original,t=a.translation;check(a,o,"original");check(a,t,"translation");
  if(digest(o.text)!==o.text_sha256||t.original_sha256!==o.text_sha256||t.message_ref!==o.message_ref)
    fail("original_revision_mismatch","translation");
  if(fold(o.language)!==fold(t.source_language)||fold(t.source_language)===fold(t.target_language))
    fail("translation_direction_mismatch","translation");
  unique(a.glossary,x=>x.term_ref,"glossary");
  const sourceContains=glossaryMatcher(o.text),targetContains=glossaryMatcher(t.text);
  const terms=a.glossary.map(g=>({term_ref:g.term_ref,source_term:g.source_term,target_term:g.target_term,source_ref:g.source_ref,
    status:!sourceContains(g.source_term)?"not_present_in_original":
      targetContains(g.target_term)?"literal_target_present":"review_missing_literal_target"}));
  return result(a,"luch.inbox-translation-pair.v1","luch-translation-pair",{
    direction:a.direction,original:o,translated_revision:t,glossary_review:terms,
    status:terms.some(g=>g.status==="review_missing_literal_target")?"glossary_review_needed":"paired_supplied_text",
    translation_created:false,translation_accuracy_asserted:false});
}
function revise(a){
  const x=a.audio,t=a.transcript;check(a,x,"audio");check(a,t,"transcript");
  if(x.attachment_ref!==t.attachment_ref||x.sha256!==t.audio_sha256||t.revision_ref!==a.expected_revision_ref)
    fail("transcript_original_mismatch","transcript");
  unique(t.segments,s=>s.segment_ref,"segments");unique(a.corrections,s=>s.segment_ref,"corrections");
  unique(a.corrections,s=>s.correction_ref,"corrections");
  let end=0;
  for(const s of t.segments){if(s.start_ms<end||s.end_ms<=s.start_ms||s.end_ms>x.duration_ms)fail("invalid_segment_timing","segments");end=s.end_ms;}
  const ids=new Set(t.segments.map(s=>s.segment_ref)),edits=new Map();
  for(const e of a.corrections){if(!ids.has(e.segment_ref))fail("unknown_segment","corrections");edits.set(e.segment_ref,e);}
  const corrected=t.segments.map(s=>{const e=edits.get(s.segment_ref);return e?{...s,text:e.corrected_text,correction_ref:e.correction_ref,correction_source_ref:e.source_ref}:{...s};});
  return result(a,"luch.inbox-transcript-revision.v1","luch-transcript-preview",{
    original_audio:x,original_transcript:t,expected_revision_ref:a.expected_revision_ref,
    corrected_segments:corrected,corrected_sha256:digest(canonicalText(corrected)),
    correction_count:a.corrections.length,transcription_performed:false,original_changed:false,revision_saved:false});
}
function context(a){
  unique(a.attachments,x=>x.attachment_ref,"attachments");unique(a.facts,x=>x.fact_ref,"facts");
  const attachments=new Map(),ignored=[],groups=new Map();
  for(const [i,x] of a.attachments.entries()){check(a,x,"attachments["+i+"]");attachments.set(x.attachment_ref,x);}
  for(const [i,f] of a.facts.entries()){
    check(a,f,"facts["+i+"]");const x=attachments.get(f.attachment_ref);
    if(!x||x.sha256!==f.attachment_sha256||f.verification!=="verified"){
      ignored.push({fact_ref:f.fact_ref,source_ref:f.source_ref,reason:!x?"missing_attachment":x.sha256!==f.attachment_sha256?"attachment_digest_mismatch":"not_verified"});continue;
    }
    const group=canonicalText([f.subject_ref,f.field]);
    if(!groups.has(group))groups.set(group,[]);groups.get(group).push(f);
  }
  const fields=[...groups.values()].map(fs=>{
    const values=[...new Set(fs.map(f=>f.value))];
    return {subject_ref:fs[0].subject_ref,field:fs[0].field,status:values.length===1?"supplied_verified_value":"conflicting_supplied_values",value:values.length===1?values[0]:null,
      evidence:fs.map(({fact_ref,attachment_ref,value,location_ref,source_ref})=>({fact_ref,attachment_ref,value,location_ref,source_ref}))};
  });
  const covered=new Set([...groups.values()].flat().map(x=>x.attachment_ref));
  return result(a,"luch.inbox-attachment-context.v1","luch-attachment-context",{
    attachments:a.attachments,fields,ignored_facts:ignored,attachments_without_verified_facts:a.attachments.filter(x=>!covered.has(x.attachment_ref)).map(x=>x.attachment_ref),
    actual_attachment_read:false,ocr_performed:false});
}
const handlers={inbox_translation_pair_review:pair,inbox_transcript_revision_review:revise,inbox_attachment_context_review:context};
export const INB4_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const INB4_NAMES=definitions.map(d=>d.name);
export const INB4_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const INB4_SKILL={id:"luch-inbox-operator",requirements:definitions.flatMap(d=>d.requirements),tools:INB4_NAMES};
export const INB4_EXISTING_TOOL_HINT="inbox_";
export const executeInboxINB4=(name,args)=>executeSupplied(INB4_DESCRIPTORS,handlers,name,args);
export const registerInboxINB4Port=(s,deps)=>registerSupplied(INB4_DESCRIPTORS,executeInboxINB4,s,deps);

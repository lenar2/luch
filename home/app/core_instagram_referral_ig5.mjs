/**
 * LUCH IG5 / F263. Own inbound campaign link and local printable QR.
 * The Meta link format and prerequisites are documented here:
 * https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/ig-me-links
 * This module makes no requests, grants no authority, and never distributes a link.
 */
import {str,pattern,id,stamp,en,bool,nullable,shape,READ_ONLY,scope,instant,
  observed,fail,digest,canonicalText,artifact,executeSupplied,registerSupplied}
  from "./core_getcourse_supplied_data.mjs";

const META_REFERRAL_DOC="https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/ig-me-links";
const ref=str(512),account={account_ref:id},providerAccount={...account,provider_account_id:pattern(512,"^[A-Za-z0-9_-]+$")};
const currentEvidence={observed_at:stamp,valid_until:stamp,source_ref:ref,authorization:en("authorized","denied","unknown")};
const profile=shape({...providerAccount,...currentEvidence,operation:en("instagram_profile"),
  receipt_ref:id,username:pattern(30,"^[A-Za-z0-9._]+$")});
const setup=shape({...providerAccount,...currentEvidence,
  icebreakers:en("configured","not_configured","unknown"),
  app_publication:en("published","not_published","unknown"),
  messaging_referral:en("subscribed","not_subscribed","unknown")});
const medium=en("own_website","own_email_newsletter","own_print","own_packaging","own_event_display");
const placementScope={...account,campaign_ref:id,placement_ref:id,medium};
const placement=shape({...placementScope,...currentEvidence});
const inputSchema=shape({...placementScope,as_of:stamp,include_qr:bool,
  profile_witness:nullable(profile),setup_witness:nullable(setup),placement_witness:nullable(placement)});
const definitions=[{name:"instagram_direct_referral_asset_draft",
  title:"Prepare an own Instagram Direct campaign link and QR draft",
  description:"Use supplied current own Instagram profile, referral setup and approved placement evidence to construct a campaign-level ig.me link and optional local printable SVG QR. No actual provider call, message, publication or tracking of people.",
  requirements:["F263"],annotations:READ_ONLY,inputSchema}];

// Fixed QR version 5-L, single Reed-Solomon block: 108 data + 26 ECC
// codewords, 37×37 modules. Generated campaign URLs are ASCII and at most
// 106 bytes, so this bounded encoder needs no external service or dependency.
const QR_SIZE=37, QR_DATA=108, QR_ECC=26, QR_MARGIN=4;
function multiplyGF(a,b){
  let r=0;
  for(let i=0;i<8;i++){
    if(b&1)r^=a;
    b>>>=1;a<<=1;
    if(a&0x100)a^=0x11d;
  }
  return r;
}
function eccFor(data){
  let generator=[1],root=1;
  for(let i=0;i<QR_ECC;i++){
    const next=Array(generator.length+1).fill(0);
    for(let j=0;j<generator.length;j++){
      next[j]^=generator[j];
      next[j+1]^=multiplyGF(generator[j],root);
    }
    generator=next;root=multiplyGF(root,2);
  }
  const buffer=[...data,...Array(QR_ECC).fill(0)];
  for(let i=0;i<data.length;i++){
    const coefficient=buffer[i];
    if(coefficient!==0)for(let j=0;j<generator.length;j++)buffer[i+j]^=multiplyGF(generator[j],coefficient);
  }
  return buffer.slice(data.length);
}
function dataFor(text){
  if(typeof text!=="string"||!text.length||/[^\x20-\x7e]/u.test(text))fail("qr_payload_not_ascii","qr_payload");
  const bytes=Buffer.from(text,"utf8");
  if(bytes.length>106)fail("qr_payload_too_large","qr_payload");
  const bits=[];
  const put=(n,width)=>{for(let i=width-1;i>=0;i--)bits.push((n>>>i)&1);};
  put(4,4);put(bytes.length,8);
  for(const byte of bytes)put(byte,8);
  put(0,Math.min(4,QR_DATA*8-bits.length));
  while(bits.length%8)bits.push(0);
  const data=[];
  for(let i=0;i<bits.length;i+=8){
    let b=0;
    for(let j=0;j<8;j++)b=(b<<1)|bits[i+j];
    data.push(b);
  }
  for(let pad=0;data.length<QR_DATA;pad++)data.push(pad%2?0x11:0xec);
  return [...data,...eccFor(data)];
}
function maskBit(mask,x,y){
  switch(mask){
    case 0:return (x+y)%2===0;
    case 1:return y%2===0;
    case 2:return x%3===0;
    case 3:return (x+y)%3===0;
    case 4:return (Math.floor(y/2)+Math.floor(x/3))%2===0;
    case 5:return (x*y)%2+(x*y)%3===0;
    case 6:return ((x*y)%2+(x*y)%3)%2===0;
    case 7:return ((x+y)%2+(x*y)%3)%2===0;
    default:throw Error("qr_mask_invalid");
  }
}
function matrixFor(codewords,mask){
  const n=QR_SIZE,cells=Array.from({length:n},()=>Array(n).fill(false)),
    fixed=Array.from({length:n},()=>Array(n).fill(false));
  const set=(x,y,b)=>{cells[y][x]=Boolean(b);fixed[y][x]=true;};
  for(const [cx,cy] of [[3,3],[n-4,3],[3,n-4]])
    for(let dy=-4;dy<=4;dy++)for(let dx=-4;dx<=4;dx++){
      const x=cx+dx,y=cy+dy,d=Math.max(Math.abs(dx),Math.abs(dy));
      if(x>=0&&x<n&&y>=0&&y<n)set(x,y,d!==2&&d!==4);
    }
  for(let i=8;i<n-8;i++){set(i,6,i%2===0);set(6,i,i%2===0);}
  // Version 5 alignment centres are 6 and 30; the other three overlap finders.
  for(let dy=-2;dy<=2;dy++)for(let dx=-2;dx<=2;dx++)
    set(30+dx,30+dy,Math.max(Math.abs(dx),Math.abs(dy))!==1);
  const data=(1<<3)|mask; // correction level L
  let remainder=data;
  for(let i=0;i<10;i++)remainder=(remainder<<1)^(((remainder>>>9)&1)*0x537);
  const format=((data<<10)|remainder)^0x5412,bit=i=>((format>>>i)&1)!==0;
  for(let i=0;i<=5;i++)set(8,i,bit(i));
  set(8,7,bit(6));set(8,8,bit(7));set(7,8,bit(8));
  for(let i=9;i<15;i++)set(14-i,8,bit(i));
  for(let i=0;i<8;i++)set(n-1-i,8,bit(i));
  for(let i=8;i<15;i++)set(8,n-15+i,bit(i));
  set(8,n-8,true);
  let index=0;
  for(let right=n-1;right>=1;right-=2){
    if(right===6)right=5;
    for(let v=0;v<n;v++){
      const y=((right+1)&2)===0?n-1-v:v;
      for(let offset=0;offset<2;offset++){
        const x=right-offset;
        if(fixed[y][x])continue;
        const raw=index<codewords.length*8&&((codewords[index>>>3]>>>(7-(index&7)))&1)!==0;
        cells[y][x]=raw!==maskBit(mask,x,y);
        index++;
      }
    }
  }
  if(index!==(QR_DATA+QR_ECC)*8+7)throw Error("qr_matrix_capacity_mismatch");
  return cells;
}
function penalty(cells){
  const n=cells.length;
  let score=0,black=0;
  const lineScore=line=>{
    let run=1,out=0;
    for(let i=1;i<line.length;i++){
      if(line[i]===line[i-1])run++;
      else {if(run>=5)out+=run-2;run=1;}
    }
    if(run>=5)out+=run-2;
    const s=line.map(b=>b?"1":"0").join("");
    for(let i=0;i+11<=s.length;i++){
      const p=s.slice(i,i+11);
      if(p==="00001011101"||p==="10111010000")out+=40;
    }
    return out;
  };
  for(let i=0;i<n;i++){
    score+=lineScore(cells[i])+lineScore(cells.map(row=>row[i]));
    for(let x=0;x<n;x++){
      if(cells[i][x])black++;
      if(i+1<n&&x+1<n&&cells[i][x]===cells[i+1][x]&&
        cells[i][x]===cells[i][x+1]&&cells[i][x]===cells[i+1][x+1])score+=3;
    }
  }
  return score+10*Math.floor(Math.abs(black*20-n*n*10)/(n*n));
}
export function encodeReferralQrV5L(text){
  const codewords=dataFor(text);
  let best=null,bestScore=Infinity,bestMask=0;
  for(let mask=0;mask<8;mask++){
    const matrix=matrixFor(codewords,mask),score=penalty(matrix);
    if(score<bestScore){best=matrix;bestScore=score;bestMask=mask;}
  }
  const side=QR_SIZE+2*QR_MARGIN,parts=[];
  for(let y=0;y<QR_SIZE;y++){
    let x=0;
    while(x<QR_SIZE){
      if(!best[y][x]){x++;continue;}
      const start=x;
      while(x<QR_SIZE&&best[y][x])x++;
      const len=x-start;
      parts.push("M"+(start+QR_MARGIN)+" "+(y+QR_MARGIN)+"h"+len+"v1h-"+len+"z");
    }
  }
  const svg='<svg xmlns="http://www.w3.org/2000/svg" width="450" height="450" viewBox="0 0 '+side+" "+side+
    '" shape-rendering="crispEdges"><rect width="'+side+'" height="'+side+'" fill="#fff"/><path fill="#000" d="'+
    parts.join("")+'"/></svg>\n';
  return {version:5,error_correction:"L",mask:bestMask,quiet_zone_modules:QR_MARGIN,matrix:best,svg};
}
function current(w,now,field){
  const at=observed(w.observed_at,now,field+".observed_at"),until=instant(w.valid_until,field+".valid_until");
  if(until<at)fail("invalid_validity",field+".valid_until");
  return w.authorization==="authorized"&&until>=now;
}
function prepare(a){
  const now=instant(a.as_of,"as_of"),p=a.profile_witness,s=a.setup_witness,w=a.placement_witness;
  const base={as_of:a.as_of,account_ref:a.account_ref,campaign_ref:a.campaign_ref,placement_ref:a.placement_ref,
    medium:a.medium,source_reference:META_REFERRAL_DOC,provider_read_performed:false,
    link_published:false,contact_performed:false,message_sent:false,individual_tracking:false};
  const unavailable=reason=>({...base,status:"not_configured",reason,link:null,qr_artifact:null,manifest:null});
  if(p===null||s===null||w===null)return unavailable("current_profile_setup_or_placement_evidence_missing");
  scope(p,a,["account_ref"],"profile_witness");
  scope(s,p,["account_ref","provider_account_id"],"setup_witness");
  scope(w,a,["account_ref","campaign_ref","placement_ref","medium"],"placement_witness");
  if(!current(p,now,"profile_witness")||!current(s,now,"setup_witness")||!current(w,now,"placement_witness"))
    return unavailable("supplied_authorization_or_validity_unestablished");
  if(s.icebreakers!=="configured"||s.app_publication!=="published"||s.messaging_referral!=="subscribed")
    return unavailable("supplied_referral_setup_not_established");
  const url=new URL("https://ig.me/m/"+p.username);
  if(url.pathname!=="/m/"+p.username)fail("invalid_profile_handle","profile_witness.username");
  // Campaign/placement-level token only: no recipient, contact or session identifier.
  const referral="cmp_"+digest(canonicalText(["instagram-referral-v1",a.account_ref,p.provider_account_id,
    a.campaign_ref,a.placement_ref,a.medium])).slice(0,32);
  url.searchParams.set("ref",referral);
  const link=url.href,qr=a.include_qr?encodeReferralQrV5L(link):null;
  const qrArtifact=qr?artifact("instagram-direct-campaign.svg","image/svg+xml; charset=utf-8",qr.svg):null;
  const manifest={...base,status:"draft_from_supplied_current_evidence",provider_account_id:p.provider_account_id,
    profile_receipt_ref:p.receipt_ref,profile_source_ref:p.source_ref,setup_source_ref:s.source_ref,placement_source_ref:w.source_ref,
    campaign_parameter:referral,link,qr_payload:qr?link:null,
    qr:qr?{version:qr.version,error_correction:qr.error_correction,mask:qr.mask,
      quiet_zone_modules:qr.quiet_zone_modules,sha256:qrArtifact.sha256}:null,
    live_account_or_referral_delivery_verified:false,
    interpretation:"Locally prepared inbound asset from caller-supplied evidence. Actual account configuration, client compatibility and referral receipt are not checked. No distribution or provider action."};
  return {...manifest,qr_artifact:qrArtifact,manifest:artifact("instagram-direct-referral-draft.json","application/json",manifest)};
}
const handlers={instagram_direct_referral_asset_draft:prepare};
export const IG5_DESCRIPTORS=definitions.map(({requirements,...d})=>d);
export const IG5_NAMES=definitions.map(d=>d.name);
export const IG5_REQUIREMENTS=Object.fromEntries(definitions.map(d=>[d.name,d.requirements]));
export const IG5_SKILL={id:"luch-instagram-intelligence",requirements:["F263"],tools:IG5_NAMES};
export const IG5_EXISTING_TOOL_HINT="instagram_";
export const executeInstagramIG5=(name,args)=>executeSupplied(IG5_DESCRIPTORS,handlers,name,args);
export const registerInstagramIG5Port=(s,deps)=>registerSupplied(IG5_DESCRIPTORS,executeInstagramIG5,s,deps);

import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {executeInstagramIG5 as run,encodeReferralQrV5L,IG5_DESCRIPTORS,IG5_REQUIREMENTS,IG5_SKILL}
  from "../app/core_instagram_referral_ig5.mjs";
const name="instagram_direct_referral_asset_draft",
  as_of="2026-12-07T10:00:00Z",observed_at="2026-12-07T09:00:00Z",valid_until="2026-12-07T11:00:00Z";
const account_ref="fixture_account",provider_account_id="fixture_ig";
export function fixture(username="fixture.brand",extra={}){
  const scope={account_ref,campaign_ref:"campaign_alpha",placement_ref:"print_a",medium:"own_packaging"};
  const evidence={observed_at,valid_until,authorization:"authorized"};
  return {...scope,as_of,include_qr:true,
    profile_witness:{account_ref,provider_account_id,...evidence,source_ref:"fixture-profile",operation:"instagram_profile",receipt_ref:"profile_receipt",username},
    setup_witness:{account_ref,provider_account_id,...evidence,source_ref:"fixture-setup",icebreakers:"configured",app_publication:"published",messaging_referral:"subscribed"},
    placement_witness:{...scope,...evidence,source_ref:"fixture-owned-placement"},...extra};
}
const result=a=>{const r=run(name,a);assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.provider_status,"not_configured");assert.equal(r.provider_action,"none");return r.result;};
test("F263 authorized supplied own profile and placement produce a real local link and SVG QR draft",()=>{
  const x=result(fixture()),u=new URL(x.link);
  assert.equal(x.status,"draft_from_supplied_current_evidence");
  assert.equal(u.origin,"https://ig.me");assert.equal(u.pathname,"/m/fixture.brand");
  assert.match(u.searchParams.get("ref"),/^cmp_[a-f0-9]{32}$/);
  assert.equal(x.qr_payload,x.link);assert.equal(x.qr.version,5);
  assert.equal(x.qr.quiet_zone_modules,4);assert.match(x.qr_artifact.text,/viewBox="0 0 45 45"/);
  assert.equal(x.qr_artifact.sha256,createHash("sha256").update(x.qr_artifact.text).digest("hex"));
  const m=JSON.parse(x.manifest.text);assert.equal(m.link,x.link);assert.equal(m.qr.sha256,x.qr_artifact.sha256);
  assert.equal(x.link_published,false);assert.equal(x.message_sent,false);assert.equal(x.provider_read_performed,false);
  assert.equal(x.individual_tracking,false);assert.equal(x.live_account_or_referral_delivery_verified,false);
});
test("campaign placement reference is stable, distinct, and can be link-only",()=>{
  const a=fixture(),x=result(a);
  assert.equal(result(a).campaign_parameter,x.campaign_parameter);
  const y=result({...a,placement_ref:"print_b",placement_witness:{...a.placement_witness,placement_ref:"print_b"},include_qr:false});
  assert.notEqual(y.campaign_parameter,x.campaign_parameter);assert.equal(y.qr_artifact,null);assert.equal(y.qr_payload,null);
});
test("missing, denied, expired or unconfigured evidence never yields a campaign asset",()=>{
  const a=fixture();
  for(const args of [{...a,profile_witness:null},{...a,setup_witness:null},{...a,placement_witness:null},
    {...a,profile_witness:{...a.profile_witness,authorization:"denied"}},
    {...a,placement_witness:{...a.placement_witness,valid_until:"2026-12-07T09:30:00Z"}},
    {...a,setup_witness:{...a.setup_witness,icebreakers:"unknown"}},
    {...a,setup_witness:{...a.setup_witness,messaging_referral:"not_subscribed"}}]){
    const r=result(args);assert.equal(r.status,"not_configured");assert.equal(r.link,null);assert.equal(r.qr_artifact,null);
  }
});
test("different account, wrong placement and invalid URL segment do not yield a link",()=>{
  const a=fixture();
  assert.equal(run(name,{...a,setup_witness:{...a.setup_witness,provider_account_id:"different"}}).error,"scope_mismatch");
  assert.equal(run(name,{...a,placement_witness:{...a.placement_witness,placement_ref:"different"}}).error,"scope_mismatch");
  assert.equal(run(name,fixture("..")).error,"invalid_profile_handle");
});
test("bounded QR encoding has correct dimensions and no external content",()=>{
  const q=encodeReferralQrV5L("a".repeat(106));assert.equal(q.matrix.length,37);
  assert.ok(q.matrix.every(r=>r.length===37&&r.every(b=>typeof b==="boolean")));
  assert.match(q.svg,/viewBox="0 0 45 45"/);assert.ok(!q.svg.includes("href="));assert.ok(!q.svg.includes("<script"));
  assert.throws(()=>encodeReferralQrV5L("a".repeat(107)),e=>e.code==="qr_payload_too_large");
  assert.throws(()=>encodeReferralQrV5L("Привет"),e=>e.code==="qr_payload_not_ascii");
});
test("one existing Instagram profile, one read-only descriptor and exact F263 requirement",()=>{
  assert.equal(IG5_DESCRIPTORS.length,1);assert.equal(IG5_DESCRIPTORS[0].annotations.readOnlyHint,true);
  assert.deepEqual(IG5_REQUIREMENTS,{[name]:["F263"]});assert.equal(IG5_SKILL.id,"luch-instagram-intelligence");
});

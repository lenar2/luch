"""Deploy or undo the two canonical Home frontend assets for PR 45 in the existing service."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

BASE = Path("/opt/luch-home-aws-r1-20261206")
STATE = Path("/var/lib/luch-home-inbox-return-assets-pr45")
UNIT = "luch-home-aws-r1.service"
LOCKS = [Path("/run/lock/luch-home-aws-ingress.lock"), Path("/run/lock/luch-home-aws-migration.lock")]
PINS = {
    "frontend/app.js": ("fbb5dd343788e3f9aac8eb90ac6d31f58ed036c94c28aa2bdeb721114a33f265","6cb8a87668e7790601d53bcb2932f035aec0a67065297fd4830f06bcfa20151a"),
    "frontend/core-settings-panel.js": ("f754c3d3637e2a99744ef0f9da62735c7fe52a0b0acdc870f3e7e7e0624004ab","6f5d23434ce8ced0faf649d67fb2ce357a3c95649103ab53b6b7d1956cc93bbc"),
}
PATCH = b'--- a/frontend/app.js\n+++ b/frontend/app.js\n@@ -216,7 +216,47 @@\n }\n const extensionConsent=window.createExtensionConsent?.(request,al,coreIdentity,()=>coreAction(\'link\',{}),showToast,()=>showPage(\'assistants\'));\n const recoveryTasks=window.createHomeRecoveryTasks?.(request,al,coreIdentity);\n-const corePanel=window.createCoreSettingsPanel($(\'core-settings-panel\'),request);\n+const directoryIntentKey=\'luch.home.integration-return.v1\';\n+function clearDirectoryIntent(){\n+ try{sessionStorage.removeItem(directoryIntentKey)}catch{}\n+}\n+async function directorySession(identity){\n+ const bytes=await crypto.subtle.digest(\'SHA-256\',new TextEncoder().encode(identity));\n+ return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,\'0\')).join(\'\');\n+}\n+async function rememberDirectory(identity){\n+ try{\n+   const session=await directorySession(identity);\n+   if(coreIdentity()===identity){\n+     sessionStorage.setItem(directoryIntentKey,JSON.stringify({session,lang,expires:Date.now()+600000}));\n+   }\n+ }catch{}\n+}\n+async function resumeDirectory(){\n+ const url=new URL(location.href),outcome=url.searchParams.get(\'core\'),identity=coreIdentity();\n+ if(!identity||url.pathname!==\'/home/\'||url.searchParams.getAll(\'core\').length!==1||\n+    ![\'linked\',\'not-connected\'].includes(outcome))return;\n+ let saved;\n+ try{\n+   const raw=sessionStorage.getItem(directoryIntentKey);\n+   if(!raw)return;\n+   clearDirectoryIntent();\n+   saved=JSON.parse(raw);\n+   const now=Date.now();\n+   if(!saved||![\'ru\',\'en\'].includes(saved.lang)||!Number.isFinite(saved.expires)||\n+      saved.expires<=now||saved.expires>now+600000||saved.session!==await directorySession(identity)||\n+      coreIdentity()!==identity)return;\n+ }catch{return}\n+ url.searchParams.delete(\'core\');\n+ url.searchParams.set(\'lang\',saved.lang);\n+ url.hash=\'permissions\';\n+ history.replaceState(null,\'\',url.pathname+url.search+url.hash);\n+ if(lang!==saved.lang){lang=saved.lang;luchChooseLanguage(lang);translate();}\n+ showPage(\'permissions\');\n+ corePanel.resumeDirectory(outcome);\n+}\n+const corePanel=window.createCoreSettingsPanel($(\'core-settings-panel\'),request,\n+ ()=>coreAction(\'link\',{},true));\n function text(id,value){$(id).textContent=escapeText(value)}\n function showToast(message){\n  const el=$(\'toast\');el.textContent=message;el.hidden=false;\n@@ -1005,14 +1045,19 @@\n   if (u.username || u.password || u.hash || (endpoint !== consent && !rejected)) throw new Error(\'Invalid authorization route\');\n   location.assign(u.href);\n }\n-async function coreAction(action,body){\n+async function coreAction(action,body,returnToDirectory=false){\n  if(coreBusy||!coreIdentity())return;\n+ if(action===\'link\')clearDirectoryIntent();\n  const identity=coreIdentity();coreBusy=true;$(\'home-core-link\').disabled=true;$(\'home-core-read\').disabled=true;paintWorkspaceConnection();\n  showCoreArtifact();\n  try{\n   const v=await request(\'core/\'+action,body);\n   if(coreIdentity()!==identity)return;\n-  if(action===\'link\'){navigateHomeAuthorization(v.authorization_url);return;}\n+  if(action===\'link\'){\n+   if(returnToDirectory)await rememberDirectory(identity);\n+   if(coreIdentity()===identity)navigateHomeAuthorization(v.authorization_url);\n+   return;\n+  }\n   if(action===\'devices\'){\n    if(v.state)coreRetry=null;\n    coreAwaitingResult=!v.state||v.state===\'pending\';\n@@ -1020,6 +1065,7 @@\n   if(action===\'revoke\'){clearCore();}\n  }catch(e){\n   if(coreIdentity()!==identity)return;\n+  if(action===\'link\')clearDirectoryIntent();\n   if(action===\'devices\'){\n    // A lost submission response can still mean the request was accepted.\n    coreAwaitingResult=!e.status||e.status===408||e.status>=500;\n@@ -1085,6 +1131,7 @@\n function applyWorkspaceState(next){\n  if(!next.authenticated||coreIdentity()!==coreIdentity(next)){clearAgent();clearCore();lastResult=null;selectingOtherSite=false;failedAttempt=null;}\n  state=next;render();\n+ if(next.authenticated)resumeDirectory();else clearDirectoryIntent();\n }\n async function refresh(){\n  try{applyWorkspaceState(await request(\'state\'));}\n--- a/frontend/core-settings-panel.js\n+++ b/frontend/core-settings-panel.js\n@@ -1,5 +1,5 @@\n /* LUCH Home: settings presentation only. Authority remains in Core. */\n-window.createCoreSettingsPanel = function(root, request) {\n+window.createCoreSettingsPanel = function(root, request, connectInbox) {\n   "use strict";\n   const ru={title:"\xd0\xa4\xd1\x83\xd0\xbd\xd0\xba\xd1\x86\xd0\xb8\xd0\xb8 LUCH",intro:"\xd0\x92\xd1\x8b\xd0\xb1\xd0\xb5\xd1\x80\xd0\xb8\xd1\x82\xd0\xb5, \xd0\xba\xd0\xb0\xd0\xba\xd0\xb8\xd0\xb5 \xd1\x84\xd1\x83\xd0\xbd\xd0\xba\xd1\x86\xd0\xb8\xd0\xb8 \xd0\xbc\xd0\xbe\xd0\xb6\xd0\xb5\xd1\x82 \xd0\xb2\xd1\x8b\xd0\xb7\xd1\x8b\xd0\xb2\xd0\xb0\xd1\x82\xd1\x8c \xd0\xb2\xd0\xb0\xd1\x88 \xd0\x98\xd0\x98. \xd0\x92\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbd\xd0\xb5 \xd0\xbf\xd1\x80\xd0\xb5\xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd0\xb0\xd0\xb2\xd0\xbb\xd1\x8f\xd0\xb5\xd1\x82 \xd0\xbd\xd0\xbe\xd0\xb2\xd1\x8b\xd1\x85 \xd0\xbf\xd1\x80\xd0\xb0\xd0\xb2 \xd0\xb8 \xd0\xbd\xd0\xb5 \xd0\xb3\xd0\xb0\xd1\x80\xd0\xb0\xd0\xbd\xd1\x82\xd0\xb8\xd1\x80\xd1\x83\xd0\xb5\xd1\x82 \xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbd\xd0\xbe\xd1\x81\xd1\x82\xd1\x8c \xd1\x81\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd1\x81\xd0\xb0.",load:"\xd0\x97\xd0\xb0\xd0\xb3\xd1\x80\xd1\x83\xd0\xb7\xd0\xb8\xd1\x82\xd1\x8c \xd0\xbd\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb8 CORE",search:"\xd0\x9f\xd0\xbe\xd0\xb8\xd1\x81\xd0\xba \xd0\xbf\xd0\xbe \xd0\xbd\xd0\xb0\xd0\xb7\xd0\xb2\xd0\xb0\xd0\xbd\xd0\xb8\xd1\x8e \xd1\x84\xd1\x83\xd0\xbd\xd0\xba\xd1\x86\xd0\xb8\xd0\xb8",connected:"\xd0\x9d\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb8 \xd0\xb0\xd0\xba\xd0\xba\xd0\xb0\xd1\x83\xd0\xbd\xd1\x82\xd0\xb0 CORE",loading:"\xd0\x97\xd0\xb0\xd0\xb3\xd1\x80\xd1\x83\xd0\xb7\xd0\xba\xd0\xb0\xe2\x80\xa6",saving:"\xd0\xa1\xd0\xbe\xd1\x85\xd1\x80\xd0\xb0\xd0\xbd\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5\xe2\x80\xa6",saved:"\xd0\xa1\xd0\xbe\xd1\x85\xd1\x80\xd0\xb0\xd0\xbd\xd0\xb5\xd0\xbd\xd0\xbe \xd0\xb2 CORE",conflict:"\xd0\x9d\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb8 \xd0\xb8\xd0\xb7\xd0\xbc\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xbb\xd0\xb8\xd1\x81\xd1\x8c \xd0\xb2 \xd0\xb4\xd1\x80\xd1\x83\xd0\xb3\xd0\xbe\xd0\xbc \xd1\x81\xd0\xb5\xd0\xb0\xd0\xbd\xd1\x81\xd0\xb5. \xd0\x97\xd0\xb0\xd0\xb3\xd1\x80\xd1\x83\xd0\xb6\xd0\xb5\xd0\xbd\xd0\xbe \xd0\xbd\xd0\xbe\xd0\xb2\xd0\xbe\xd0\xb5 \xd1\x81\xd0\xbe\xd1\x81\xd1\x82\xd0\xbe\xd1\x8f\xd0\xbd\xd0\xb8\xd0\xb5; \xd0\xbf\xd0\xbe\xd0\xb2\xd1\x82\xd0\xbe\xd1\x80\xd0\xb8\xd1\x82\xd0\xb5 \xd0\xbd\xd1\x83\xd0\xb6\xd0\xbd\xd0\xbe\xd0\xb5 \xd0\xb4\xd0\xb5\xd0\xb9\xd1\x81\xd1\x82\xd0\xb2\xd0\xb8\xd0\xb5.",unknown:"\xd0\xa0\xd0\xb5\xd0\xb7\xd1\x83\xd0\xbb\xd1\x8c\xd1\x82\xd0\xb0\xd1\x82 \xd1\x81\xd0\xbe\xd1\x85\xd1\x80\xd0\xb0\xd0\xbd\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8f \xd0\xbd\xd0\xb5\xd0\xb8\xd0\xb7\xd0\xb2\xd0\xb5\xd1\x81\xd1\x82\xd0\xb5\xd0\xbd. \xd0\x9e\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xb8\xd1\x82\xd0\xb5 \xd0\xbd\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb8 \xd0\xbf\xd0\xb5\xd1\x80\xd0\xb5\xd0\xb4 \xd0\xbf\xd0\xbe\xd0\xb2\xd1\x82\xd0\xbe\xd1\x80\xd0\xbe\xd0\xbc.",unavailable:"\xd0\x9d\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb8 CORE \xd0\xbd\xd0\xb5\xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbd\xd1\x8b. \xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd1\x91\xd0\xbd\xd0\xbd\xd0\xbe\xd0\xb3\xd0\xbe \xd0\xb0\xd0\xba\xd0\xba\xd0\xb0\xd1\x83\xd0\xbd\xd1\x82\xd0\xb0 \xd1\x82\xd1\x80\xd0\xb5\xd0\xb1\xd1\x83\xd0\xb5\xd1\x82\xd1\x81\xd1\x8f.",invalid:"CORE \xd0\xb2\xd0\xb5\xd1\x80\xd0\xbd\xd1\x83\xd0\xbb \xd0\xbd\xd0\xb5\xd0\xbf\xd0\xbe\xd0\xbb\xd0\xbd\xd1\x8b\xd0\xb9 \xd0\xb8\xd0\xbb\xd0\xb8 \xd0\xbd\xd0\xb5\xd0\xb2\xd0\xb5\xd1\x80\xd0\xbd\xd1\x8b\xd0\xb9 \xd1\x81\xd0\xbf\xd0\xb8\xd1\x81\xd0\xbe\xd0\xba. \xd0\x98\xd0\xb7\xd0\xbc\xd0\xb5\xd0\xbd\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8f \xd0\xbd\xd0\xb5\xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbd\xd1\x8b.",off:"\xd0\x9e\xd1\x82\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xbe",on:"\xd0\x92\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xbe \xc2\xb7 \xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbd\xd0\xbe\xd1\x81\xd1\x82\xd1\x8c \xd0\xbd\xd0\xb5 \xd0\xbf\xd1\x80\xd0\xbe\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb5\xd0\xbd\xd0\xb0",refresh:"\xd0\x9e\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xb8\xd1\x82\xd1\x8c",count:"\xd0\xb2\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xbe",empty:"\xd0\x9d\xd0\xb5\xd1\x82 \xd1\x81\xd0\xbe\xd0\xb2\xd0\xbf\xd0\xb0\xd0\xb4\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb9"};\n   const en={title:"LUCH functions",intro:"Choose which functions your AI can invoke. Enabling a function does not grant new permissions or guarantee provider availability.",load:"Load CORE settings",search:"Find a function",connected:"CORE account settings",loading:"Loading\xe2\x80\xa6",saving:"Saving\xe2\x80\xa6",saved:"Saved in CORE",conflict:"Settings changed in another session. The latest state is loaded; repeat the intended change.",unknown:"Save outcome unknown. Refresh before trying again.",unavailable:"CORE settings unavailable. A verified account connection is required.",invalid:"CORE returned an incomplete or invalid list. Changes are unavailable.",off:"Disabled",on:"Enabled \xc2\xb7 availability unverified",refresh:"Refresh",count:"enabled",empty:"No matches"};\n@@ -26,7 +26,8 @@\n   query.type="search";tabs.append(all,connected);controls.append(tabs,query,category,reloadDirectory);\n   const status=el("p","integration-notice"), cards=el("div","integration-list"), footer=el("div","integration-pagination"), prev=el("button","button secondary"), pages=el("span","field-note"), next=el("button","button secondary"), detail=el("section","integration-detail");\n   status.setAttribute("role","status");status.setAttribute("aria-live","polite");prev.type=next.type="button";\n-  footer.append(prev,pages,next);shell.append(header,controls,status,cards,footer,detail);dialog.append(shell);root.append(dialog);\n+  const inboxLink=el("button","button secondary integration-core-connect");inboxLink.type="button";\n+  footer.append(prev,pages,next);shell.append(header,controls,status,inboxLink,cards,footer,detail);dialog.append(shell);root.append(dialog);\n   const iw={\n     ru:{title:"\xd0\x98\xd0\xbd\xd1\x82\xd0\xb5\xd0\xb3\xd1\x80\xd0\xb0\xd1\x86\xd0\xb8\xd0\xb8",hint:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb0\xd0\xb9\xd1\x82\xd0\xb5 \xd1\x81\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd1\x81\xd1\x8b \xd0\xb8 \xd1\x83\xd0\xbf\xd1\x80\xd0\xb0\xd0\xb2\xd0\xbb\xd1\x8f\xd0\xb9\xd1\x82\xd0\xb5 \xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbe\xd0\xbc \xd0\xb2 \xd0\xbe\xd0\xb4\xd0\xbd\xd0\xbe\xd0\xbc \xd0\xbc\xd0\xb5\xd1\x81\xd1\x82\xd0\xb5.",browse:"\xd0\x9e\xd1\x82\xd0\xba\xd1\x80\xd1\x8b\xd1\x82\xd1\x8c \xd0\xba\xd0\xb0\xd1\x82\xd0\xb0\xd0\xbb\xd0\xbe\xd0\xb3",close:"\xd0\x97\xd0\xb0\xd0\xba\xd1\x80\xd1\x8b\xd1\x82\xd1\x8c",all:"\xd0\x92\xd1\x81\xd0\xb5",connected:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8f",search:"\xd0\x9d\xd0\xb0\xd0\xb9\xd1\x82\xd0\xb8 \xd1\x81\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd1\x81",categories:"\xd0\x92\xd1\x81\xd0\xb5 \xd0\xba\xd0\xb0\xd1\x82\xd0\xb5\xd0\xb3\xd0\xbe\xd1\x80\xd0\xb8\xd0\xb8",category:"\xd0\x9a\xd0\xb0\xd1\x82\xd0\xb5\xd0\xb3\xd0\xbe\xd1\x80\xd0\xb8\xd1\x8f",refresh:"\xd0\x9e\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xb8\xd1\x82\xd1\x8c",loading:"\xd0\x97\xd0\xb0\xd0\xb3\xd1\x80\xd1\x83\xd0\xb7\xd0\xba\xd0\xb0 \xd0\xb8\xd0\xbd\xd1\x82\xd0\xb5\xd0\xb3\xd1\x80\xd0\xb0\xd1\x86\xd0\xb8\xd0\xb9\xe2\x80\xa6",error:"\xd0\x9a\xd0\xb0\xd1\x82\xd0\xb0\xd0\xbb\xd0\xbe\xd0\xb3 \xd0\xb2\xd1\x80\xd0\xb5\xd0\xbc\xd0\xb5\xd0\xbd\xd0\xbd\xd0\xbe \xd0\xbd\xd0\xb5\xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xb5\xd0\xbd. \xd0\x9e\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xb8\xd1\x82\xd0\xb5 \xd1\x81\xd0\xbf\xd0\xb8\xd1\x81\xd0\xbe\xd0\xba.",link:"\xd0\xa1\xd0\xbd\xd0\xb0\xd1\x87\xd0\xb0\xd0\xbb\xd0\xb0 \xd0\xb2\xd0\xbe\xd0\xb9\xd0\xb4\xd0\xb8\xd1\x82\xd0\xb5 \xd0\xb2 \xd1\x81\xd0\xb2\xd0\xbe\xd0\xb9 \xd0\xb0\xd0\xba\xd0\xba\xd0\xb0\xd1\x83\xd0\xbd\xd1\x82 CORE.",empty:"\xd0\x9d\xd0\xb8\xd1\x87\xd0\xb5\xd0\xb3\xd0\xbe \xd0\xbd\xd0\xb5 \xd0\xbd\xd0\xb0\xd0\xb9\xd0\xb4\xd0\xb5\xd0\xbd\xd0\xbe.",emptyConnected:"\xd0\x9f\xd0\xbe\xd0\xba\xd0\xb0 \xd0\xbd\xd0\xb5\xd1\x82 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd1\x91\xd0\xbd\xd0\xbd\xd1\x8b\xd1\x85 \xd0\xbf\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb9.",ready:"\xd0\x94\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbd\xd0\xbe \xd0\xb4\xd0\xbb\xd1\x8f \xd0\xbd\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb8",unconfigured:"\xd0\x9d\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb0 \xd0\xbd\xd0\xb5 \xd0\xb7\xd0\xb0\xd0\xb2\xd0\xb5\xd1\x80\xd1\x88\xd0\xb5\xd0\xbd\xd0\xb0",authorized:"\xd0\x92\xd1\x85\xd0\xbe\xd0\xb4 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd1\x91\xd0\xbd \xc2\xb7 \xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf \xd0\xb5\xd1\x89\xd1\x91 \xd0\xbd\xd0\xb5 \xd0\xb0\xd0\xba\xd1\x82\xd0\xb8\xd0\xb2\xd0\xb8\xd1\x80\xd0\xbe\xd0\xb2\xd0\xb0\xd0\xbd",active:"\xd0\x94\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf \xd0\xba \xd1\x87\xd1\x82\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8e \xd1\x80\xd0\xb0\xd0\xb7\xd1\x80\xd0\xb5\xd1\x88\xd1\x91\xd0\xbd",partial:"\xd0\x94\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf \xd1\x80\xd0\xb0\xd0\xb7\xd1\x80\xd0\xb5\xd1\x88\xd1\x91\xd0\xbd \xd1\x87\xd0\xb0\xd1\x81\xd1\x82\xd0\xb8\xd1\x87\xd0\xbd\xd0\xbe",unavailable:"\xd0\xa1\xd1\x82\xd0\xb0\xd1\x82\xd1\x83\xd1\x81 \xd0\xbd\xd0\xb5\xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xb5\xd0\xbd",connect:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb8\xd1\x82\xd1\x8c",reconnect:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb8\xd1\x82\xd1\x8c \xd0\xb7\xd0\xb0\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xbe",back:"\xd0\x9d\xd0\xb0\xd0\xb7\xd0\xb0\xd0\xb4 \xd0\xba \xd0\xba\xd0\xb0\xd1\x82\xd0\xb0\xd0\xbb\xd0\xbe\xd0\xb3\xd1\x83",waiting:"\xd0\x9e\xd1\x82\xd0\xba\xd1\x80\xd1\x8b\xd0\xb2\xd0\xb0\xd0\xb5\xd0\xbc \xd1\x81\xd1\x82\xd1\x80\xd0\xb0\xd0\xbd\xd0\xb8\xd1\x86\xd1\x83 \xd1\x81\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd1\x81\xd0\xb0\xe2\x80\xa6",cancelled:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbe\xd1\x82\xd0\xbc\xd0\xb5\xd0\xbd\xd0\xb5\xd0\xbd\xd0\xbe.",failed:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbd\xd0\xb5 \xd0\xb7\xd0\xb0\xd0\xb2\xd0\xb5\xd1\x80\xd1\x88\xd0\xb5\xd0\xbd\xd0\xbe.",social:"\xd0\xa1\xd0\xbe\xd1\x86\xd0\xb8\xd0\xb0\xd0\xbb\xd1\x8c\xd0\xbd\xd1\x8b\xd0\xb5 \xd1\x81\xd0\xb5\xd1\x82\xd0\xb8",marketplace:"\xd0\x9c\xd0\xb0\xd1\x80\xd0\xba\xd0\xb5\xd1\x82\xd0\xbf\xd0\xbb\xd0\xb5\xd0\xb9\xd1\x81\xd1\x8b",communication:"\xd0\x9a\xd0\xbe\xd0\xbc\xd0\xbc\xd1\x83\xd0\xbd\xd0\xb8\xd0\xba\xd0\xb0\xd1\x86\xd0\xb8\xd0\xb8",productivity:"\xd0\xa0\xd0\xb0\xd0\xb1\xd0\xbe\xd1\x82\xd0\xb0 \xd0\xb8 \xd0\xb4\xd0\xbe\xd0\xba\xd1\x83\xd0\xbc\xd0\xb5\xd0\xbd\xd1\x82\xd1\x8b",business:"\xd0\x91\xd0\xb8\xd0\xb7\xd0\xbd\xd0\xb5\xd1\x81",finance:"\xd0\xa4\xd0\xb8\xd0\xbd\xd0\xb0\xd0\xbd\xd1\x81\xd1\x8b",previous:"\xd0\x9d\xd0\xb0\xd0\xb7\xd0\xb0\xd0\xb4",next:"\xd0\x94\xd0\xb0\xd0\xbb\xd0\xb5\xd0\xb5",activeNote:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbf\xd1\x80\xd0\xbe\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb5\xd0\xbd\xd0\xbe \xd0\xb4\xd0\xbb\xd1\x8f \xd1\x82\xd0\xb5\xd0\xba\xd1\x83\xd1\x89\xd0\xb5\xd0\xb3\xd0\xbe \xd0\xb0\xd0\xba\xd0\xba\xd0\xb0\xd1\x83\xd0\xbd\xd1\x82\xd0\xb0 CORE. \xd0\xad\xd1\x82\xd0\xbe \xd0\xbd\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xbb\xd1\x83\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8f \xd1\x81\xd0\xbe\xd0\xbe\xd0\xb1\xd1\x89\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb9.",authorizedNote:"\xd0\xa1\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd1\x81 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb4\xd0\xb8\xd0\xbb \xd0\xb2\xd1\x85\xd0\xbe\xd0\xb4. \xd0\x94\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf \xd1\x87\xd0\xb5\xd1\x80\xd0\xb5\xd0\xb7 CORE \xd0\xb5\xd1\x89\xd1\x91 \xd0\xbd\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd1\x91\xd0\xbd.",partialNote:"\xd0\xa7\xd0\xb0\xd1\x81\xd1\x82\xd1\x8c \xd1\x84\xd1\x83\xd0\xbd\xd0\xba\xd1\x86\xd0\xb8\xd0\xb9 \xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf\xd0\xbd\xd0\xb0. \xd0\x9f\xd0\xbe\xd0\xbb\xd0\xbd\xd1\x8b\xd0\xb9 \xd0\xb4\xd0\xbe\xd1\x81\xd1\x82\xd1\x83\xd0\xbf \xd0\xb5\xd1\x89\xd1\x91 \xd0\xbd\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd1\x91\xd0\xbd.",readyNote:"\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb8\xd1\x82\xd0\xb5 \xd1\x81\xd0\xb2\xd0\xbe\xd0\xb9 \xd0\xb0\xd0\xba\xd0\xba\xd0\xb0\xd1\x83\xd0\xbd\xd1\x82 \xd0\xbd\xd0\xb0 \xd1\x81\xd0\xb0\xd0\xb9\xd1\x82\xd0\xb5 \xd1\x81\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd1\x81\xd0\xb0.",unconfiguredNote:"\xd0\x9d\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb0 \xd0\xbf\xd1\x80\xd0\xb8\xd0\xbb\xd0\xbe\xd0\xb6\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8f LUCH \xd1\x83 \xd0\xbf\xd1\x80\xd0\xbe\xd0\xb2\xd0\xb0\xd0\xb9\xd0\xb4\xd0\xb5\xd1\x80\xd0\xb0 \xd0\xb5\xd1\x89\xd1\x91 \xd0\xbd\xd0\xb5 \xd0\xb7\xd0\xb0\xd0\xb2\xd0\xb5\xd1\x80\xd1\x88\xd0\xb5\xd0\xbd\xd0\xb0.",unavailableNote:"\xd0\xa1\xd0\xbe\xd1\x81\xd1\x82\xd0\xbe\xd1\x8f\xd0\xbd\xd0\xb8\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd1\x8f \xd0\xbf\xd0\xbe\xd0\xba\xd0\xb0 \xd0\xbd\xd0\xb5 \xd0\xbf\xd0\xbe\xd0\xb4\xd1\x82\xd0\xb2\xd0\xb5\xd1\x80\xd0\xb6\xd0\xb4\xd0\xb5\xd0\xbd\xd0\xbe."},\n     en:{title:"Integrations",hint:"Connect your services and manage access in one place.",browse:"Browse integrations",close:"Close",all:"All",connected:"Connections",search:"Find a service",categories:"All categories",category:"Category",refresh:"Refresh",loading:"Loading integrations\xe2\x80\xa6",error:"Directory is unavailable. Refresh to try again.",link:"Connect your CORE account first.",empty:"No matches.",emptyConnected:"No confirmed connections yet.",ready:"Available to configure",unconfigured:"Setup incomplete",authorized:"Signed in \xc2\xb7 access not yet active",active:"Read access authorized",partial:"Partial access",unavailable:"Status unavailable",connect:"Connect",reconnect:"Reconnect",back:"Back to directory",waiting:"Opening provider\xe2\x80\xa6",cancelled:"Connection cancelled.",failed:"Connection could not be completed.",social:"Social",marketplace:"Marketplaces",communication:"Communication",productivity:"Productivity",business:"Business",finance:"Finance",previous:"Previous",next:"Next",activeNote:"Access is authorized for this CORE account. No message read has been verified.",authorizedNote:"The provider confirmed sign-in. CORE access is not yet confirmed.",partialNote:"Some operations are authorized. Full access is not confirmed.",readyNote:"Connect your account on the provider website.",unconfiguredNote:"The LUCH provider application is not configured yet.",unavailableNote:"Connection status has not been verified."}\n@@ -112,6 +113,8 @@\n     category.replaceChildren(...["",...cats].map(c=>{const o=el("option");o.value=c;o.textContent=tr(c||"categories");return o}));\n     category.value=cats.includes(oldCategory)?oldCategory:"";\n     status.textContent=dirBusy?tr("loading"):dirError?tr(dirError):callbackNote?tr(callbackNote):inboxNotice&&!selected?tr(inboxNotice):"";\n+    inboxLink.textContent=t("connect");\n+    inboxLink.hidden=!signed||dirBusy||dirError!==""||!!selected||inboxNotice!=="inboxUnlinked"||typeof connectInbox!=="function";\n     const current=directory.find(x=>x.id===selected);\n     controls.hidden=cards.hidden=footer.hidden=!!current;\n     detail.hidden=!current;detail.replaceChildren();cards.replaceChildren();\n@@ -198,6 +201,12 @@\n   }\n   function showDirectory(){if(!signed)return;if(!dialog.open)dialog.showModal();loadDirectory()}\n   openHub.addEventListener("click",showDirectory);close.addEventListener("click",()=>dialog.close());\n+  inboxLink.addEventListener("click",async()=>{\n+    if(inboxLink.hidden||dirBusy||!signed)return;\n+    const run=++dirEpoch;dirBusy=true;renderDirectory();\n+    try{await connectInbox()}\n+    finally{if(run===dirEpoch){dirBusy=false;renderDirectory()}}\n+  });\n   dialog.addEventListener("click",e=>{if(e.target===dialog)dialog.close()});\n   all.addEventListener("click",()=>{tab="all";pageNo=0;renderDirectory()});\n   connected.addEventListener("click",()=>{tab="connected";pageNo=0;renderDirectory()});\n@@ -300,6 +309,11 @@\n       renderDirectory();inboxReturn();\n       paint();\n     },\n+    resumeDirectory(outcome){\n+      if(!signed)return;\n+      callbackNote=outcome==="not-connected"?"failed":"";\n+      showDirectory();\n+    },\n     async continueConnection(action,account){\n       if(!signed||busy)return false;\n       const key=sessionKey;\n'
FRONTEND = tuple(PINS)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, timeout=45).decode().strip()


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data, source_stat=None):
    fd, temporary = tempfile.mkstemp(prefix=".pr45-", dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            if source_stat:
                os.fchown(stream.fileno(),source_stat.st_uid,source_stat.st_gid)
                os.fchmod(stream.fileno(),stat.S_IMODE(source_stat.st_mode))
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
        sync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def outputs():
    segments = PATCH.split(b"--- a/")[1:]
    require(len(segments) == len(PINS), "Patch inventory changed")
    versions = {}
    with tempfile.TemporaryDirectory() as directory:
        file = Path(directory) / "source"
        for block in segments:
            name = block.partition(b"\n")[0].decode()
            path = BASE / name
            require(name in PINS and path.is_file() and not path.is_symlink() and
                    path.resolve() == path, "Unexpected target")
            raw = path.read_bytes()
            key = digest(raw)
            require(key in PINS[name], "Source drift: "+name)
            side = PINS[name].index(key)
            file.write_bytes(raw)
            direction = "--reverse" if side==1 else "--forward"
            subprocess.run(["/usr/bin/patch","--silent","--batch","--fuzz=0",direction,str(file)],
                           input=b"--- a/"+block, check=True, timeout=8)
            transformed = file.read_bytes()
            require(digest(transformed)==PINS[name][1-side], "Patch postimage drift: "+name)
            versions[name] = (raw,transformed) if side==0 else (transformed,raw)
    require(set(versions)==set(PINS), "Incomplete patch")
    return versions


def read_pid():
    return int(run("systemctl","show","--property=MainPID","--value",UNIT))


def assert_service_source():
    require(str(BASE / "app/server.py") in run("systemctl","show","--property=ExecStart","--value",UNIT),
            "Home no longer runs the expected program")
    require(run("systemctl","show","--property=WorkingDirectory","--value",UNIT)==str(BASE),
            "Home no longer runs at the expected path")


def get(url):
    req = urllib.request.Request(url,headers={"Cache-Control":"no-cache","Accept-Encoding":"identity"})
    try:
        result = urllib.request.urlopen(req,timeout=7)
    except urllib.error.HTTPError as error:
        result = error
    with result:
        require(result.geturl()==url,"Unexpected redirect for "+url)
        return result.status,result.read(300000)


def health():
    until = time.monotonic()+15
    while time.monotonic()<until:
        try:
            status, body = get("http://127.0.0.1:18098/healthz")
            if status==200 and json.loads(body).get("service")=="luch-home-r7":
                return
        except (OSError,ValueError):
            pass
        time.sleep(.25)
    raise RuntimeError("Expected local Home health did not return")


def proof(versions, side):
    health()
    root="https://luchone.com/home/"
    code,body = get(root+"healthz")
    require(code==200 and json.loads(body).get("service")=="luch-home-r7","Canonical health failed")
    code,body = get(root+"api/integrations")
    require(code==401 and json.loads(body).get("ok") is False,"Unexpected anonymous integrations state")
    for name in FRONTEND:
        code,raw = get(root+name.split("/",1)[1])
        require(code==200 and raw==versions[name][side],"Canonical asset drift: "+name)


def replace(versions,names,side):
    for name in names:
        path = BASE / name
        current = path.read_bytes()
        require(current in versions[name],"Concurrent release changed "+name)
        if current != versions[name][side]:
            atomic(path,versions[name][side],path.stat())


def write_state(record):
    atomic(STATE/"state.json",json.dumps(record,sort_keys=True).encode()+b"\n")


def transition(versions, side, record=None):
    direction = "apply" if side==1 else "rollback"
    if record is None or record.get("pending")!=direction:
        record={"pending":direction,"pid_before":read_pid()}
        write_state(record)
    replace(versions,FRONTEND if side else reversed(FRONTEND),side)
    proof(versions,side)
    record={"status":"published" if side==1 else "rolled_back","pid":read_pid(),"pid_before":record["pid_before"],"files":len(PINS)}
    write_state(record)
    return record


def execute(mode):
    require(mode in ("inspect","apply","rollback"),"Unknown operation")
    assert_service_source()
    if mode=="inspect":
        versions=outputs()
        sides={name:PINS[name].index(digest((BASE/name).read_bytes())) for name in PINS}
        if len(set(sides.values()))==1:
            proof(versions,next(iter(sides.values())))
        return {"sides":sides,"pid":read_pid()}
    require(os.geteuid()==0,"Existing AWS release administrator required")
    with contextlib.ExitStack() as stack:
        for path in LOCKS:
            lock=stack.enter_context(path.open("a+b"))
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        versions=outputs()
        present=STATE/"state.json"
        record=json.loads(present.read_bytes()) if present.is_file() else {}
        if not record:
            require(all((BASE/name).read_bytes()==versions[name][0] for name in PINS),
                    "Expected initial source generation")
            require(read_pid()>0,"Existing Home process unavailable")
            proof(versions,0)
            if mode=="rollback":
                return {"status":"already_original"}
            STATE.mkdir(mode=0o700,exist_ok=True)
            sync_directory(STATE.parent)
        side=int(mode=="apply")
        target="published" if side else "rolled_back"
        if record.get("status")==target:
            require(all((BASE/name).read_bytes()==versions[name][side] for name in PINS),"Deployment state drift")
            proof(versions,side)
            return record
        require(not record.get("pending") or record["pending"]==mode or mode=="rollback",
                "Interrupted rollback must finish before another apply")
        try:
            return transition(versions,side,record)
        except BaseException:
            if mode=="apply":
                transition(versions,0)
            raise


if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Use inspect, apply or rollback")
    print(json.dumps(execute(sys.argv[1]),sort_keys=True))

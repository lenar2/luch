"""LUCH Live R1: owner pilot, reusing BrowserAgent account and task history."""
import base64, hashlib, json, time, urllib.request, urllib.error
import telegram_mts_voice as mts

VOICES = ("maria", "gleb", "islam")
MODEL = "gpt-live-transcribe"
API = "https://api.openai.com/v1/realtime/"

class LiveError(RuntimeError):
    pass

def owner(agent, token, data):
    subject = data.get("expected_subject")
    if not isinstance(subject,str) or not subject:
        raise LiveError("account_scope_unavailable")
    _, binding = agent.session_for_subject(token, subject)
    uid = mts._demo_settings()
    if not uid or not mts.demo_allowed(uid):
        raise LiveError("live_provider_unavailable")
    with agent.db() as db:
        row=db.execute("SELECT account_id FROM browser_agent_links WHERE telegram_uid=?",(uid,)).fetchone()
    if not row or row[0] != binding["account_id"]:
        raise LiveError("live_provider_unavailable")
    agent.session_for_subject(token,subject)
    return subject,uid

def connect(agent, subject, sdp, opener):
    if not isinstance(sdp,str) or len(sdp)>65536 or not sdp.startswith("v=0") or "m=audio " not in sdp or "m=application " not in sdp:
        raise LiveError("live_offer_invalid")
    ident=hashlib.sha256(subject.encode()).hexdigest()
    config={"type":"transcription","audio":{"input":{"format":{"type":"audio/pcm","rate":24000},"transcription":{"model":MODEL},"turn_detection":None}}}
    try:
        # Official transcription client credential is used only for the SDP exchange.
        req=urllib.request.Request(API+"client_secrets",data=json.dumps({"session":config}).encode(),
            headers={"Authorization":"Bearer "+agent.key,"Content-Type":"application/json","OpenAI-Safety-Identifier":ident},method="POST")
        with opener(req,timeout=15) as response:
            grant=json.load(response)
        value=grant.get("value")
        session=grant.get("session",{})
        model=session.get("audio",{}).get("input",{}).get("transcription",{}).get("model")
        if not isinstance(value,str) or not value or grant.get("expires_at",0)<=time.time() or session.get("type")!="transcription" or model!=MODEL:
            raise LiveError("live_transcription_unavailable")
        req=urllib.request.Request(API+"calls",data=sdp.encode(),headers={"Authorization":"Bearer "+value,"Content-Type":"application/sdp","OpenAI-Safety-Identifier":ident},method="POST")
        with opener(req,timeout=20) as response:
            answer=response.read(65537).decode()
        if len(answer)>65536 or not answer.startswith("v=0"):
            raise LiveError("live_transcription_unavailable")
        return {"sdp":answer,"model":MODEL}
    except LiveError:
        raise
    except (OSError,ValueError,TypeError,AttributeError,urllib.error.URLError):
        raise LiveError("live_transcription_unavailable") from None

def handle(agent,token,data,op,*,opener=urllib.request.urlopen,synth=None):
    if op not in ("live/status","live/connect","live/speak"):
        raise LiveError("not_found")
    try:
        subject,uid=owner(agent,token,data)
    except LiveError as error:
        if op=="live/status" and str(error)=="live_provider_unavailable":
            return {"available":False}
        raise
    if op=="live/status":
        return {"available":True,"voices":list(VOICES),"default_voice":"maria","transcription":MODEL,"tts":"audiogram_demo_wav"}
    if op=="live/connect":
        if agent.status(token).get("remaining",0)<=0:
            raise LiveError("beta_budget")
        out=connect(agent,subject,data.get("sdp"),opener)
        agent.session_for_subject(token,subject)
        return out
    voice,text=data.get("voice"),data.get("text")
    if voice not in VOICES or not isinstance(text,str) or not text.strip() or len(text)>1000:
        raise LiveError("live_voice_input_invalid")
    try:
        # R1 uses sentence-size WAV chunks; paid bidirectional gRPC is not yet enabled.
        audio=(synth or mts._demo_synthesize)(text.strip(),voice)
        if not audio or len(audio)>mts.MAX_WAV_BYTES or audio[:4]!=b"RIFF" or audio[8:12]!=b"WAVE":
            raise LiveError("live_voice_unavailable")
    except (OSError,ValueError,RuntimeError):
        raise LiveError("live_voice_unavailable") from None
    agent.session_for_subject(token,subject)
    return {"voice":voice,"format":"audio/wav","audio":base64.b64encode(audio).decode("ascii")}

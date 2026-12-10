import io,json,sqlite3,time,unittest,base64
from unittest.mock import patch
import luch_live as live
class Agent:
 def __init__(self):
  self.key="fixture-only";self.subject="account-fixture";self.connection=sqlite3.connect(":memory:")
  self.connection.execute("create table browser_agent_links(telegram_uid integer,account_id text)")
  self.connection.execute("insert into browser_agent_links values(101,?)",(self.subject,))
 def db(self):return self.connection
 def session_for_subject(self,token,subject):
  if token!="fixture" or subject!=self.subject:raise RuntimeError("sign_in_required")
  return "fixture-session",{"account_id":subject}
 def status(self,token):return {"remaining":100}
class Response(io.BytesIO):
 def __enter__(self):return self
 def __exit__(self,*args):self.close()
class Test(unittest.TestCase):
 def setUp(self):
  self.agent=Agent();self.data={"expected_subject":self.agent.subject}
  p=patch.object(live.mts,"_demo_settings",return_value=101);p.start();self.addCleanup(p.stop)
  p=patch.object(live.mts,"demo_allowed",side_effect=lambda uid:uid==101);p.start();self.addCleanup(p.stop)
  self.addCleanup(self.agent.connection.close)
 def call(self,op,extra=None,**kwargs):return live.handle(self.agent,"fixture",{**self.data,**(extra or {})},op,**kwargs)
 def test_voices(self):
  r=self.call("live/status");self.assertTrue(r["available"]);self.assertEqual(r["default_voice"],"maria");self.assertIn("islam",r["voices"])
 def test_account_mismatch(self):
  with self.assertRaises(RuntimeError):self.call("live/speak",{"expected_subject":"other","voice":"maria","text":"hi"})
 def test_owner_unlinked(self):
  self.agent.connection.execute("delete from browser_agent_links");self.assertFalse(self.call("live/status")["available"])
  with self.assertRaisesRegex(live.LiveError,"live_provider_unavailable"):self.call("live/speak",{"voice":"maria","text":"hi"})
 def test_voice_exact(self):
  seen=[]
  def synth(text,voice):seen.append((text,voice));return b"RIFF1234WAVEdata"
  for v in ("maria","islam","gleb"):
   r=self.call("live/speak",{"voice":v,"text":"Проверка"},synth=synth)
   self.assertEqual(r["voice"],v);self.assertEqual(base64.b64decode(r["audio"]),b"RIFF1234WAVEdata")
  self.assertEqual([x[1] for x in seen],["maria","islam","gleb"])
 def test_invalid_voice(self):
  with self.assertRaisesRegex(live.LiveError,"live_voice_input_invalid"):self.call("live/speak",{"voice":"unknown","text":"hi"})
 def test_connect_transcription_scope(self):
  calls=[]
  def opener(req,timeout):
   calls.append(req)
   if len(calls)==1:
    d=json.loads(req.data);self.assertEqual(d["session"]["type"],"transcription")
    self.assertEqual(d["session"]["audio"]["input"]["transcription"]["model"],live.MODEL)
    return Response(json.dumps({"value":"fixture-ephemeral","expires_at":int(time.time())+60,"session":d["session"]}).encode())
   self.assertEqual(req.get_header("Authorization"),"Bearer fixture-ephemeral")
   return Response(b"v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n")
  r=self.call("live/connect",{"sdp":"v=0\r\nm=audio 9 RTP/AVP 111\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n"},opener=opener)
  self.assertTrue(r["sdp"].startswith("v=0"));self.assertNotIn("value",r);self.assertEqual(len(calls),2)
 def test_budget(self):
  self.agent.status=lambda token:{"remaining":0}
  with self.assertRaisesRegex(live.LiveError,"beta_budget"):self.call("live/connect",{"sdp":"v=0"})
 def test_invalid_sdp(self):
  with self.assertRaisesRegex(live.LiveError,"live_offer_invalid"):self.call("live/connect",{"sdp":"bad"})
 def test_no_fallback(self):
  def synth(*args):raise OSError("provider unavailable")
  with self.assertRaisesRegex(live.LiveError,"live_voice_unavailable"):self.call("live/speak",{"voice":"islam","text":"test"},synth=synth)
if __name__=="__main__":unittest.main()

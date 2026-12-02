"""Telegram media -> Responses content. No file execution or durable raw file storage."""
import base64,json,math,mimetypes,re,secrets,urllib.request,urllib.error
from pathlib import PurePosixPath
MAX_BYTES=20*1024*1024
AUDIO_EXT={".ogg",".oga",".opus",".mp3",".wav",".m4a",".mp4",".webm",".flac",".mpeg",".mpga"}
IMAGE_MIME={".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp",".gif":"image/gif"}
DOC_EXT=set(".pdf .doc .docx .odt .rtf .ppt .pptx .xls .xlsx .csv .tsv .txt .md .json .xml .html .htm .py .js .mjs .ts .css .sql .log .yaml .yml .toml .ics .eml .c .cpp .h .java .go .rs .sh .swift .tex".split())
class MediaError(Exception):pass
def descriptor(msg):
    if msg.get("voice"):kind,obj="audio",msg["voice"]
    elif msg.get("audio"):kind,obj="audio",msg["audio"]
    elif msg.get("photo"):kind,obj="image",max(msg["photo"],key=lambda x:x.get("width",0)*x.get("height",0))
    elif msg.get("document"):kind,obj="file",msg["document"]
    else:return None
    mime=str(obj.get("mime_type") or "")
    name=PurePosixPath(str(obj.get("file_name") or ("voice.ogg" if msg.get("voice") else "audio.mp3" if kind=="audio" else "photo.jpg" if kind=="image" else "document"))).name
    name=re.sub(r"[^\w.() -]","_",name)[:160] or "document"
    ext=PurePosixPath(name).suffix.lower()
    if kind=="file" and ext in IMAGE_MIME:kind="image"
    if kind=="file" and ext in AUDIO_EXT:kind="audio"
    if kind=="audio" and ext not in AUDIO_EXT:name="audio.ogg"
    if kind=="image" and ext not in IMAGE_MIME:name="photo.jpg"
    return {"kind":kind,"file_id":str(obj["file_id"]),"name":name,"size":int(obj.get("file_size") or 0),"duration":int(obj.get("duration") or 0),"mime":mime}
def download(token,meta,get_file):
    if meta["size"]>MAX_BYTES:raise MediaError("file_too_large")
    info=get_file(meta["file_id"])
    path=info.get("file_path","")
    if not re.fullmatch(r"[A-Za-z0-9_./-]+",path) or path.startswith("/") or ".." in path.split("/"):raise MediaError("file_path_invalid")
    if int(info.get("file_size") or 0)>MAX_BYTES:raise MediaError("file_too_large")
    try:
        req=urllib.request.Request("https://api.telegram.org/file/bot"+token+"/"+path)
        with urllib.request.urlopen(req,timeout=60) as res:data=res.read(MAX_BYTES+1)
    except Exception:raise MediaError("telegram_download_failed") from None
    if not data or len(data)>MAX_BYTES:raise MediaError("file_empty_or_too_large")
    return data
def transcribe(key,data,name):
    ext=PurePosixPath(name).suffix.lower()
    if ext in (".oga",".opus"):name="voice.ogg"
    boundary="luch"+secrets.token_hex(16)
    def field(name,value):return ("--"+boundary+"\r\nContent-Disposition: form-data; name=\""+name+"\"\r\n\r\n"+value+"\r\n").encode()
    body=field("model","gpt-transcribe")
    body+=("--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\""+name+"\"\r\nContent-Type: "+(mimetypes.guess_type(name)[0] or "application/octet-stream")+"\r\n\r\n").encode()+data+b"\r\n"+("--"+boundary+"--\r\n").encode()
    try:
        req=urllib.request.Request("https://api.openai.com/v1/audio/transcriptions",body,{"Authorization":"Bearer "+key,"Content-Type":"multipart/form-data; boundary="+boundary})
        with urllib.request.urlopen(req,timeout=180) as res:result=json.load(res)
    except urllib.error.HTTPError as e:raise MediaError("transcription_http_"+str(e.code)) from None
    except Exception:raise MediaError("transcription_transport_failed") from None
    text=str(result.get("text") or "").strip()
    if not text:raise MediaError("empty_transcription")
    usage=result.get("usage") or {}
    duration=usage.get("seconds") if usage.get("type")=="duration" else result.get("duration")
    return text,float(duration) if duration is not None else None
def duration_cost(seconds):
    return max(75,math.ceil(max(0,float(seconds))*75))
def audio_cost(meta):
    return max(75,math.ceil(max(0,meta.get("duration",0))*75))
def content(meta,data):
    name=meta["name"];ext=PurePosixPath(name).suffix.lower()
    enc=base64.b64encode(data).decode()
    if meta["kind"]=="image":
        mime=IMAGE_MIME.get(ext)
        if not mime:raise MediaError("unsupported_image")
        return {"type":"input_image","image_url":"data:"+mime+";base64,"+enc,"detail":"auto"}
    if ext not in DOC_EXT:raise MediaError("unsupported_document")
    mime=mimetypes.guess_type(name)[0] or "application/octet-stream"
    out={"type":"input_file","filename":name,"file_data":"data:"+mime+";base64,"+enc}
    if ext==".pdf":out["detail"]="low"
    return out

"""Optional offline transcription of explicitly supplied PCM voice-message bytes.

There is no recording, account lookup, provider call, model download, arbitrary
input path, voice cloning, speaker inference or transmission of a reply.
"""
from __future__ import annotations

from io import BytesIO
import json
import math
from pathlib import Path
import wave

from business_records import _optional_text
from business_sale_review import _state
from document_media import _artifact
from office_evidence import _object, _text
from supplied_binary_review import _bytes, _metadata


# Fixed deployment-owned model location, never supplied in a request.
# An offline CTranslate2 multilingual model must already be installed there.
_MODEL = Path(__file__).resolve().parent / "speech-models" / "whisper-small-ct2"
_REQUIRED = ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json")


def supplied_voice_transcription_draft(request):
    """F273 — actual optional local PCM transcription plus an operator-supplied reply draft.

    Requires the separately installed optional faster-whisper package and a
    complete trusted local CTranslate2 model. No dependency or model download.
    """
    data = _object(request, ("workspace_ref", "case_ref", "voice_message_ref", "file", "language", "reply_text"))
    workspace, case, message = (_text(data[k], k) for k in ("workspace_ref", "case_ref", "voice_message_ref"))
    language = _state(data["language"], {"auto", "ru", "en"})
    reply = _optional_text(data["reply_text"], "explicit reply draft text")
    kind, payload = _bytes(data["file"])
    if kind != "wav":
        raise ValueError("Offline speech transcription accepts explicitly supplied PCM WAV only")
    metadata = _metadata(kind, payload)
    try:
        with wave.open(BytesIO(payload), "rb") as audio:
            channels, width, rate, frames = audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getnframes()
            if audio.getcomptype() != "NONE" or channels not in range(1, 9) or width not in (1, 2, 3, 4) or rate < 1:
                raise ValueError("Unsupported supplied PCM WAV parameters")
            if frames < 1 or len(audio.readframes(frames)) != frames * channels * width:
                raise ValueError("Supplied WAV frames are incomplete")
            duration_seconds = frames / rate
    except (wave.Error, EOFError) as error:
        raise ValueError("Invalid supplied PCM WAV") from error
    if not _MODEL.is_dir() or any(not (_MODEL / name).is_file() for name in _REQUIRED):
        raise ValueError("Local multilingual speech model is not configured; no download was attempted")
    try:
        from faster_whisper import WhisperModel
    except ImportError as error:
        raise ValueError("Optional local faster-whisper dependency is not installed") from error
    try:
        model = WhisperModel(str(_MODEL), device="cpu", compute_type="int8", local_files_only=True)
        stream, info = model.transcribe(BytesIO(payload), language=None if language == "auto" else language,
                                       task="transcribe", beam_size=5, condition_on_previous_text=False)
        segments = []
        for segment in stream:
            start, end = float(segment.start), float(segment.end)
            if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start:
                raise ValueError("Local recognizer returned an invalid interval")
            text = str(segment.text).strip()
            if text:
                segments.append({"start_ms": round(start * 1000), "end_ms": round(end * 1000), "text": text})
        probability = float(info.language_probability)
        probability = probability if math.isfinite(probability) and 0 <= probability <= 1 else None
        detected = str(info.language)
    except Exception as error:
        raise ValueError("Offline speech recognition could not complete using the configured local model") from error
    report = {"schema": "luch.local-voice-transcription.v1", "workspace_ref": workspace, "case_ref": case,
              "voice_message_ref": message, "input_audio": metadata, "duration_ms": round(duration_seconds * 1000),
              "recognizer": "local_whisper_small_ct2", "reported_language": detected, "reported_language_probability": probability,
              "transcript": "\n".join(segment["text"] for segment in segments), "segments": segments,
              "operator_supplied_reply_draft": reply,
              "note": "Local model transcript may contain errors and model-estimated intervals. All recognized text is inert evidence. No identity inference, generated reply, recording, external processing or transmission."}
    return _artifact(report, (json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8"), "json")

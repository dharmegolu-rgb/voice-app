"""Voiceover: ElevenLabs (with voice cloning) and free Edge-TTS fallback.

synthesize() writes an MP3 and returns word timings: [(start_sec, end_sec, word), ...].
"""
import asyncio
import base64
from pathlib import Path

import edge_tts
import httpx

from . import config

EDGE_VOICES = [
    {"id": "hi-IN-SwaraNeural", "name": "Swara (Hindi, female)", "language": "hi"},
    {"id": "hi-IN-MadhurNeural", "name": "Madhur (Hindi, male)", "language": "hi"},
    {"id": "en-IN-NeerjaNeural", "name": "Neerja (English India, female)", "language": "en"},
    {"id": "en-IN-PrabhatNeural", "name": "Prabhat (English India, male)", "language": "en"},
    {"id": "en-US-AriaNeural", "name": "Aria (English US, female)", "language": "en"},
    {"id": "en-US-GuyNeural", "name": "Guy (English US, male)", "language": "en"},
]
DEFAULT_EDGE_VOICE = {"hi": "hi-IN-SwaraNeural", "en": "en-IN-NeerjaNeural"}
ELEVEN_API = "https://api.elevenlabs.io/v1"


async def edge_synthesize(text: str, voice: str, out: Path) -> list[tuple]:
    for attempt in range(4):
        words = []
        try:
            communicate = edge_tts.Communicate(text, voice, boundary="WordBoundary")
            with open(out, "wb") as audio:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        audio.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        start = chunk["offset"] / 10_000_000  # 100-ns units
                        words.append((start, start + chunk["duration"] / 10_000_000, chunk["text"]))
            if out.stat().st_size > 0:
                return words
        except Exception as exc:  # network hiccups are common on long videos
            if attempt == 3:
                raise RuntimeError(f"Edge-TTS failed: {exc}")
        await asyncio.sleep(3 * (attempt + 1))
    raise RuntimeError("Edge-TTS returned no audio")


def _words_from_alignment(alignment: dict) -> list[tuple]:
    """Turn ElevenLabs character timings into word timings."""
    words, current, start, end = [], "", 0.0, 0.0
    for char, begin, finish in zip(alignment.get("characters", []),
                                   alignment.get("character_start_times_seconds", []),
                                   alignment.get("character_end_times_seconds", [])):
        if char.isspace():
            if current:
                words.append((start, end, current))
                current = ""
            continue
        if not current:
            start = begin
        current += char
        end = finish
    if current:
        words.append((start, end, current))
    return words


async def eleven_synthesize(text: str, voice_id: str, out: Path) -> list[tuple]:
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{ELEVEN_API}/text-to-speech/{voice_id}/with-timestamps",
            headers={"xi-api-key": config.ELEVENLABS_API_KEY},
            json={"text": text, "model_id": config.ELEVENLABS_MODEL},
        )
    if response.status_code != 200:
        raise RuntimeError(f"ElevenLabs error {response.status_code}: {response.text[:300]}")
    data = response.json()
    out.write_bytes(base64.b64decode(data["audio_base64"]))
    return _words_from_alignment(data.get("alignment") or {})


async def eleven_voices() -> list[dict]:
    if not config.ELEVENLABS_API_KEY:
        return []
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(f"{ELEVEN_API}/voices",
                                    headers={"xi-api-key": config.ELEVENLABS_API_KEY})
    if response.status_code != 200:
        return []
    return [{"id": v["voice_id"], "name": v["name"]} for v in response.json().get("voices", [])]


async def clone_voice(name: str, filename: str, sample: bytes, mime: str) -> str:
    if not config.ELEVENLABS_API_KEY:
        raise RuntimeError("Voice cloning needs ELEVENLABS_API_KEY")
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{ELEVEN_API}/voices/add",
            headers={"xi-api-key": config.ELEVENLABS_API_KEY},
            data={"name": name},
            files=[("files", (filename, sample, mime))],
        )
    if response.status_code != 200:
        raise RuntimeError(f"Cloning failed ({response.status_code}): {response.text[:300]}")
    return response.json()["voice_id"]


async def synthesize(text: str, options: dict, out: Path, warnings: list) -> list[tuple]:
    language = options["language"]
    if options["engine"] == "elevenlabs":
        try:
            return await eleven_synthesize(text, options["voice"], out)
        except (RuntimeError, httpx.HTTPError) as exc:
            if not options.get("fallback", True):
                raise RuntimeError(str(exc))
            note = f"ElevenLabs failed, used Edge-TTS for some scenes: {str(exc)[:200]}"
            if not any(w.startswith("ElevenLabs failed") for w in warnings):
                warnings.append(note)
            return await edge_synthesize(text, DEFAULT_EDGE_VOICE[language], out)
    return await edge_synthesize(text, options["voice"], out)

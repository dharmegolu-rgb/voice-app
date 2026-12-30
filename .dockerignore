"""Prompt -> scene-by-scene script using Gemini or OpenAI."""
import asyncio
import json
import math
import re

import httpx

from . import config

WORDS_PER_MINUTE = {"en": 145, "hi": 125}
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi (Devanagari script)"}
CHAPTER_MINUTES = 2  # long videos are written a chapter at a time


async def _post(client: httpx.AsyncClient, url: str, headers: dict, body: dict) -> dict:
    """POST with retries for rate limits and temporary server errors."""
    for attempt in range(5):
        try:
            response = await client.post(url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            if attempt == 4:
                raise RuntimeError(f"Could not reach the AI service: {type(exc).__name__}")
        else:
            if response.status_code == 200:
                return response.json()
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise RuntimeError(f"AI service error {response.status_code}: {response.text[:300]}")
        await asyncio.sleep(5 * 2 ** attempt)
    raise RuntimeError("AI service did not respond")


async def ask_llm(prompt: str) -> dict:
    """Return the model's answer parsed as JSON."""
    async with httpx.AsyncClient(timeout=180) as client:
        for attempt in range(3):
            if config.GEMINI_API_KEY:
                data = await _post(
                    client,
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{config.GEMINI_MODEL}:generateContent",
                    {"x-goog-api-key": config.GEMINI_API_KEY},
                    {"contents": [{"parts": [{"text": prompt}]}],
                     "generationConfig": {"responseMimeType": "application/json"}},
                )
                try:
                    text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
                except (KeyError, IndexError):
                    text = ""
            elif config.OPENAI_API_KEY:
                data = await _post(
                    client,
                    "https://api.openai.com/v1/chat/completions",
                    {"Authorization": f"Bearer {config.OPENAI_API_KEY}"},
                    {"model": config.OPENAI_MODEL,
                     "messages": [{"role": "user", "content": prompt}],
                     "response_format": {"type": "json_object"}},
                )
                text = data["choices"][0]["message"]["content"] or ""
            else:
                raise RuntimeError("Add GEMINI_API_KEY or OPENAI_API_KEY to your .env file")

            text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
            try:
                result = json.loads(text)
                if isinstance(result, dict):
                    return result
            except json.JSONDecodeError:
                pass
    raise RuntimeError("The AI did not return a valid script. Please try again.")


async def generate_script(topic: str, minutes: int, language: str, on_progress) -> dict:
    """Return {"title": str, "scenes": [{"narration": str, "query": str}]}."""
    total_words = minutes * WORDS_PER_MINUTE[language]
    chapters = max(1, math.ceil(minutes / CHAPTER_MINUTES))
    lang = LANGUAGE_NAMES[language]

    outline = await ask_llm(
        f"Plan a {minutes}-minute narrated video in {lang} about this topic:\n{topic}\n\n"
        f"Return JSON: {{\"title\": \"...\", \"chapters\": [\"one-line summary\", ...]}} "
        f"with exactly {chapters} chapters in a logical order, without repetition."
    )
    plan = [str(c) for c in outline.get("chapters", [])][:chapters] or [topic]
    words_per_chapter = round(total_words / len(plan))
    scenes_per_chapter = max(2, round(words_per_chapter / 35))

    scenes: list[dict] = []
    for index, summary in enumerate(plan):
        previous = scenes[-1]["narration"] if scenes else "(this is the start of the video)"
        data = await ask_llm(
            f"You are writing chapter {index + 1} of {len(plan)} of a video about: {topic}\n"
            f"Full outline: {json.dumps(plan, ensure_ascii=False)}\n"
            f"Write ONLY this chapter: {summary}\n"
            f"The previous narration ended with: {previous}\n\n"
            f"Rules: narration in {lang}; exactly {scenes_per_chapter} scenes; each narration "
            f"30-40 words of natural spoken language; about {words_per_chapter} words in total; "
            "no headings, emojis or stage directions; greet only in chapter 1 and conclude only "
            "in the last chapter; do not invent facts or statistics.\n"
            "For each scene give 'query': 2-4 ENGLISH words to search stock footage.\n"
            "Return JSON: {\"scenes\": [{\"narration\": \"...\", \"query\": \"...\"}]}"
        )
        for scene in data.get("scenes", []):
            narration = str(scene.get("narration", "")).strip()
            if narration:
                scenes.append({"narration": narration[:1500],
                               "query": str(scene.get("query") or "nature landscape")[:100]})
        await on_progress((index + 1) / len(plan))

    if not scenes:
        raise RuntimeError("The AI returned an empty script. Please try again.")
    return {"title": str(outline.get("title") or topic)[:150], "scenes": scenes}

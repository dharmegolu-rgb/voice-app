"""Fetch matching HD stock videos / photos from Pexels."""
from pathlib import Path

import httpx

from . import config

API = "https://api.pexels.com"
MAX_BYTES = 80 * 1024 * 1024


async def _download(client: httpx.AsyncClient, url: str, out: Path) -> bool:
    size = 0
    try:
        async with client.stream("GET", url, follow_redirects=True) as response:
            if response.status_code != 200:
                return False
            with open(out, "wb") as handle:
                async for chunk in response.aiter_bytes(1 << 16):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        break
                    handle.write(chunk)
    except httpx.HTTPError:
        size = 0
    if 0 < size <= MAX_BYTES:
        return True
    out.unlink(missing_ok=True)
    return False


async def _search(client: httpx.AsyncClient, path: str, query: str,
                  orientation: str, warnings: list) -> dict:
    try:
        response = await client.get(
            f"{API}{path}",
            headers={"Authorization": config.PEXELS_API_KEY},
            params={"query": query, "per_page": 15, "orientation": orientation},
        )
    except httpx.HTTPError:
        return {}
    if response.status_code != 200:
        note = f"Pexels returned error {response.status_code} (check key or hourly limit)"
        if note not in warnings:
            warnings.append(note)
        return {}
    return response.json()


def _best_file(video: dict, width: int) -> str | None:
    """Pick the MP4 whose width is closest to the output width."""
    files = [f for f in video.get("video_files", [])
             if f.get("file_type") == "video/mp4" and f.get("width")]
    if not files:
        return None
    return min(files, key=lambda f: abs(f["width"] - width))["link"]


async def fetch_visuals(query: str, count: int, folder: Path, prefix: str,
                        used: set, width: int, orientation: str, warnings: list) -> list[Path]:
    """Return up to `count` local files. An empty list means: use a plain background."""
    if not config.PEXELS_API_KEY:
        note = "PEXELS_API_KEY is missing, so plain backgrounds were used"
        if note not in warnings:
            warnings.append(note)
        return []

    found: list[Path] = []
    async with httpx.AsyncClient(timeout=90) as client:
        data = await _search(client, "/videos/search", query, orientation, warnings)
        # Unused clips first, so the video does not keep repeating itself.
        videos = sorted(data.get("videos", []), key=lambda v: v["id"] in used)
        for video in videos:
            if len(found) >= count:
                break
            link = _best_file(video, width)
            out = folder / f"{prefix}_{len(found)}.mp4"
            if link and await _download(client, link, out):
                used.add(video["id"])
                found.append(out)

        if not found:
            data = await _search(client, "/v1/search", query, orientation, warnings)
            for photo in data.get("photos", [])[:count]:
                out = folder / f"{prefix}_{len(found)}.jpg"
                if await _download(client, photo["src"]["large2x"], out):
                    found.append(out)
    return found

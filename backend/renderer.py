"""FFmpeg work: one MP4 per scene (chunk), then join all chunks and add music."""
import asyncio
import json
from pathlib import Path

from . import config


async def run(*args: str, cwd: Path | None = None, timeout: int = 1800) -> str:
    process = await asyncio.create_subprocess_exec(
        *args, cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(process.communicate(), timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        process.kill()
        await process.wait()
        raise
    if process.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {err.decode(errors='ignore')[-600:]}")
    return out.decode(errors="ignore")


async def probe(path: Path) -> dict:
    out = await run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                    "-print_format", "json", "-show_format", "-show_streams", str(path))
    return json.loads(out)


async def duration_of(path: Path) -> float:
    return float((await probe(path))["format"]["duration"])


async def is_safe_audio(path: Path) -> bool:
    """Accept only real audio containers (blocks playlist-style uploads)."""
    allowed = {"mp3", "wav", "flac", "ogg", "aac", "mov,mp4,m4a,3gp,3g2,mj2"}
    try:
        info = await probe(path)
    except RuntimeError:
        return False
    return (info["format"]["format_name"] in allowed
            and any(s["codec_type"] == "audio" for s in info["streams"]))


def _ass_time(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _clean(word: str) -> str:
    """Remove characters that have a special meaning inside ASS subtitles."""
    return word.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def write_subtitles(path: Path, words: list, text: str, duration: float,
                    width: int, height: int) -> None:
    """Animated captions: lines fade in and each word lights up as it is spoken."""
    if not words:  # no timing data: spread words evenly by their length
        parts = text.split()
        total = sum(len(p) + 1 for p in parts) or 1
        cursor, words = 0.0, []
        for part in parts:
            span = duration * (len(part) + 1) / total
            words.append((cursor, cursor + span, part))
            cursor += span

    portrait = height > width
    size = round(width * 0.065) if portrait else round(height * 0.065)
    margin_v = round(height * (0.18 if portrait else 0.07))
    per_line = 4 if portrait else 6
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Noto Sans,{size},&H0000E5FF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    groups = [words[i:i + per_line] for i in range(0, len(words), per_line)]
    for index, group in enumerate(groups):
        start = group[0][0]
        end = groups[index + 1][0][0] if index + 1 < len(groups) else min(duration, group[-1][1] + 0.4)
        text_parts = []
        for position, (begin, finish, word) in enumerate(group):
            until = group[position + 1][0] if position + 1 < len(group) else finish
            text_parts.append(f"{{\\k{max(1, round((until - begin) * 100))}}}{_clean(word)}")
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,"
                     f"{{\\fad(120,60)}}{' '.join(text_parts)}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


async def render_scene(folder: Path, index: int, voice: Path, visuals: list[Path],
                       words: list, text: str, width: int, height: int) -> Path:
    """Render one scene to scene_XXXX.mp4. All scenes share identical codec settings."""
    out = folder / f"scene_{index:04d}.mp4"
    temp = folder / f"scene_{index:04d}.tmp.mp4"
    subtitles = f"sub_{index:04d}.ass"
    frames = max(1, int((await duration_of(voice) + 0.25) * config.FPS) + 1)
    duration = frames / config.FPS
    write_subtitles(folder / subtitles, words, text, duration, width, height)

    fit = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    chains, labels = [], []
    count = max(1, len(visuals))
    for i in range(count):
        part = frames // count + (frames % count if i == count - 1 else 0)
        source = visuals[i] if visuals else None
        if source is None:
            args += ["-f", "lavfi", "-i", f"color=c=0x1e1b4b:s={width}x{height}:r={config.FPS}"]
            chain = f"[{i}:v]vignette"
        elif source.suffix == ".jpg":  # slow zoom on photos
            args += ["-i", source.name]
            chain = (f"[{i}:v]{fit},zoompan=z='min(zoom+0.0006,1.15)':d={part}:"
                     f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={config.FPS}")
        else:  # loop short clips
            args += ["-stream_loop", "-1", "-i", source.name]
            chain = f"[{i}:v]{fit},fps={config.FPS}"
        chains.append(f"{chain},trim=end_frame={part},setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v{i}]")
        labels.append(f"[v{i}]")

    args += ["-i", voice.name]
    chains.append(f"{''.join(labels)}concat=n={count}:v=1:a=0,subtitles={subtitles}[v]")
    chains.append(f"[{count}:a]aresample=48000,apad,atrim=duration={duration:.6f}[a]")
    args += ["-filter_complex", ";".join(chains), "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", config.PRESET, "-crf", "23", "-pix_fmt", "yuv420p",
             "-r", str(config.FPS), "-c:a", "pcm_s16le", "-ac", "2", "-ar", "48000",
             "-f", "mov", temp.name]
    # cwd=folder keeps file names simple, so no path escaping is needed in filters.
    await run(*args, cwd=folder)
    temp.replace(out)  # only finished chunks get the final name (enables resume)
    return out


async def assemble(folder: Path, chunks: list[Path], music: Path | None,
                   music_volume: float) -> Path:
    """Join chunks without re-encoding video, then encode audio once (with music)."""
    listing = folder / "chunks.txt"
    listing.write_text("".join(f"file '{c.name}'\n" for c in chunks), encoding="utf-8")
    temp, final = folder / "final.tmp.mp4", folder / "final.mp4"

    args = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing.name]
    if music:
        args += ["-stream_loop", "-1", "-i", music.name, "-filter_complex",
                 f"[1:a]aresample=48000,volume={music_volume:.2f}[m];"
                 "[0:a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
                 "-map", "0:v", "-map", "[a]"]
    else:
        args += ["-map", "0:v", "-map", "0:a"]
    args += ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
             "-movflags", "+faststart", temp.name]
    await run(*args, cwd=folder, timeout=3600)
    temp.replace(final)
    return final

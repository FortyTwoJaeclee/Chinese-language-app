#!/usr/bin/env python3
"""
Generate standard Mandarin (zh-CN-XiaoxiaoNeural) MP3 files via edge-tts
for any HSK 1-6 characters missing from pwa/audio/cmn-{char}.mp3, then
rebuild pwa/audio/index.json.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import List

import edge_tts

VOICE = "zh-CN-XiaoxiaoNeural"
CONCURRENCY = 8
MAX_RETRIES = 4


def collect_missing_chars(data_dir: Path, audio_dir: Path) -> List[str]:
    all_chars: List[str] = []
    seen = set()
    for lvl in range(1, 7):
        p = data_dir / f"hsk_level_{lvl}.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        for c in data["characters"]:
            ch = c["char"]
            if ch not in seen:
                seen.add(ch)
                all_chars.append(ch)
    return [ch for ch in all_chars if not (audio_dir / f"cmn-{ch}.mp3").exists() or (audio_dir / f"cmn-{ch}.mp3").stat().st_size < 500]


async def synth_one(ch: str, out_path: Path, sem: asyncio.Semaphore) -> None:
    async with sem:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                comm = edge_tts.Communicate(ch, VOICE, rate="-10%")
                await comm.save(str(out_path))
                if out_path.exists() and out_path.stat().st_size >= 500:
                    return
            except Exception as exc:
                if attempt == MAX_RETRIES:
                    raise RuntimeError(f"Failed to synthesize '{ch}': {exc}") from exc
            await asyncio.sleep(0.6 * attempt)
        raise RuntimeError(f"Empty audio generated for '{ch}'")


async def main() -> None:
    data_dir = Path("pwa/data")
    audio_dir = Path("pwa/audio")
    audio_dir.mkdir(parents=True, exist_ok=True)

    missing = collect_missing_chars(data_dir, audio_dir)
    print(f"Missing Mandarin MP3s: {len(missing)}")

    sem = asyncio.Semaphore(CONCURRENCY)
    done = 0

    async def run_one(ch: str) -> None:
        nonlocal done
        await synth_one(ch, audio_dir / f"cmn-{ch}.mp3", sem)
        done += 1
        if done % 100 == 0 or done == len(missing):
            print(f"  Generated {done}/{len(missing)}")

    await asyncio.gather(*(run_one(ch) for ch in missing))

    # Rebuild index.json
    chars = sorted(
        p.stem.removeprefix("cmn-")
        for p in audio_dir.glob("cmn-*.mp3")
        if p.stat().st_size >= 500
    )
    (audio_dir / "index.json").write_text(
        json.dumps(chars, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    total_bytes = sum(p.stat().st_size for p in audio_dir.glob("cmn-*.mp3"))
    print(f"Rebuilt pwa/audio/index.json: {len(chars)} entries ({total_bytes / (1024 * 1024):.2f} MB total)")


if __name__ == "__main__":
    asyncio.run(main())

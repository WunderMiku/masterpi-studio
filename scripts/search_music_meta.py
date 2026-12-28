"""Search official music metadata, album cover URLs, and synced .lrc lyrics.

Uses public, legal APIs only (iTunes Search API + LRCLIB open lyrics DB) and
prints official search links for NetEase Cloud Music / MusicBrainz.
Does NOT download copyrighted audio streams or bypass platform restrictions.

Usage:
    python3 scripts/search_music_meta.py "One Last Kiss 宇多田ヒカル"
    python3 scripts/search_music_meta.py "SHINY DAYS 亜咲花" --save-lrc --save-cover --out ./meta_out
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List


UA = "MasterPiStudio-MetaSearch/1.0"


def _get_json(url: str, timeout: float = 10.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", text).strip()[:80] or "track"


def search_itunes(query: str, country: str = "JP", limit: int = 5) -> List[Dict[str, Any]]:
    qs = urllib.parse.urlencode({"term": query, "entity": "song", "country": country, "limit": limit})
    data = _get_json(f"https://itunes.apple.com/search?{qs}")
    out: List[Dict[str, Any]] = []
    for it in data.get("results", []):
        art = str(it.get("artworkUrl100") or "")
        cover_hd = art.replace("100x100bb.jpg", "600x600bb.jpg") if art else ""
        dur_ms = int(it.get("trackTimeMillis") or 0)
        out.append({
            "title": it.get("trackName", ""),
            "artist": it.get("artistName", ""),
            "album": it.get("collectionName", ""),
            "duration_s": round(dur_ms / 1000.0, 1) if dur_ms else 0.0,
            "cover_url": cover_hd or art,
            "official_url": it.get("trackViewUrl", ""),
        })
    return out


def search_lrclib(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    qs = urllib.parse.urlencode({"q": query})
    rows = _get_json(f"https://lrclib.net/api/search?{qs}")
    if not isinstance(rows, list):
        return []
    out: List[Dict[str, Any]] = []
    for r in rows[:limit]:
        out.append({
            "title": r.get("trackName", ""),
            "artist": r.get("artistName", ""),
            "album": r.get("albumName", ""),
            "duration_s": r.get("duration", 0),
            "synced_lyrics": r.get("syncedLyrics") or "",
            "plain_lyrics": r.get("plainLyrics") or "",
        })
    return out


def _download_file(url: str, dest: Path, timeout: float = 15.0) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        dest.write_bytes(resp.read())


def main() -> None:
    ap = argparse.ArgumentParser(description="Search official metadata, cover URLs, and LRCLIB synced .lrc lyrics")
    ap.add_argument("query", help="Song title and/or artist")
    ap.add_argument("--country", default="JP", help="iTunes storefront country (e.g. JP, CN, US)")
    ap.add_argument("--limit", type=int, default=5, help="Max results per source")
    ap.add_argument("--save-lrc", action="store_true", help="Save top synced .lrc match from LRCLIB")
    ap.add_argument("--save-cover", action="store_true", help="Save top album cover image from iTunes")
    ap.add_argument("--out", default="./meta_out", help="Output directory for --save-lrc / --save-cover")
    args = ap.parse_args()

    q_enc = urllib.parse.quote(args.query)
    print(f"=== Official Search Links: {args.query} ===")
    print(f"- NetEase Cloud Music : https://music.163.com/#/search/m/?s={q_enc}")
    print(f"- MusicBrainz         : https://musicbrainz.org/search?query={q_enc}&type=recording")
    print(f"- LRCLIB              : https://lrclib.net/search/{q_enc}\n")

    it_rows: List[Dict[str, Any]] = []
    try:
        it_rows = search_itunes(args.query, country=args.country, limit=args.limit)
        print(f"=== iTunes Metadata & Cover ({len(it_rows)}) ===")
        for i, r in enumerate(it_rows, 1):
            print(f"[{i}] {r['artist']} - {r['title']} ({r['album']}, {r['duration_s']}s)")
            print(f"    cover : {r['cover_url']}")
            print(f"    page  : {r['official_url']}")
    except Exception as exc:
        print(f"[iTunes error] {exc}")

    print()
    lrc_rows: List[Dict[str, Any]] = []
    try:
        lrc_rows = search_lrclib(args.query, limit=args.limit)
        print(f"=== LRCLIB Synced Lyrics ({len(lrc_rows)}) ===")
        for i, r in enumerate(lrc_rows, 1):
            kind = "SYNCED" if r["synced_lyrics"] else ("PLAIN" if r["plain_lyrics"] else "EMPTY")
            print(f"[{i}] [{kind}] {r['artist']} - {r['title']} ({r['duration_s']}s)")
    except Exception as exc:
        print(f"[LRCLIB error] {exc}")

    out_dir = Path(args.out)
    if args.save_lrc:
        hit = next((r for r in lrc_rows if r["synced_lyrics"]), None)
        if hit:
            out_dir.mkdir(parents=True, exist_ok=True)
            p = out_dir / f"{_safe_name(hit['artist'] + ' - ' + hit['title'])}.lrc"
            p.write_text(hit["synced_lyrics"], encoding="utf-8")
            print(f"\nSaved .lrc -> {p}")
        else:
            print("\nNo synced .lrc found to save.")
    if args.save_cover and it_rows and it_rows[0]["cover_url"]:
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f"{_safe_name(it_rows[0]['artist'] + ' - ' + it_rows[0]['title'])}.jpg"
        _download_file(it_rows[0]["cover_url"], p)
        print(f"Saved cover -> {p}")


if __name__ == "__main__":
    main()

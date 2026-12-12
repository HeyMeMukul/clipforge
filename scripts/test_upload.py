#!/usr/bin/env python3
"""Private YouTube upload smoke test. Uploads a 6s test, verifies it, deletes it."""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from googleapiclient.http import MediaFileUpload

from clipforge.publish import youtube

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def make_video(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=0x101018:s=1080x1920:d=6:r=30",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
            "-vf",
            f"drawtext=fontfile={FONT}:text='CLIPFORGE TEST':fontcolor=white:"
            "fontsize=64:x=(w-text_w)/2:y=(h-text_h)/2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(path),
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--privacy", default="private", choices=["private", "unlisted", "public"]
    )
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.mp4"
        make_video(path)
        print("built test video:", path.stat().st_size, "bytes")

        yt = youtube._build()
        body = {
            "snippet": {
                "title": "ClipForge upload test - delete me",
                "description": "Upload verification. #Shorts",
                "categoryId": "24",
            },
            "status": {
                "privacyStatus": args.privacy,
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": False,
            },
        }
        media = MediaFileUpload(str(path), chunksize=-1, resumable=True, mimetype="video/mp4")
        request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _, response = request.next_chunk()

        video_id = response["id"]
        print("UPLOADED", video_id, f"https://youtube.com/shorts/{video_id}")

        info = yt.videos().list(part="status,snippet", id=video_id).execute()
        item = info["items"][0]
        print("STATUS", item["status"]["privacyStatus"], item["status"]["uploadStatus"])

        yt.videos().delete(id=video_id).execute()
        print("DELETED", video_id)


if __name__ == "__main__":
    main()

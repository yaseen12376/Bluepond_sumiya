"""Download the openly licensed damage photos used for the photo bake-off and the demo claim
(Wikimedia Commons). Writes seed/photos_src/ + ATTRIBUTION.md.  python -m seed.fetch_photos"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

DEST = Path(__file__).parent / "photos_src"
BASE = "https://upload.wikimedia.org/wikipedia/commons/"
PHOTOS = [  # local name, commons path, title, license, author
    ("ceiling_water_damage.jpg", "b/b9/Ceiling_water_damage.jpg", "Ceiling water damage", "CC BY 3.0", "Atomicdragon136"),
    ("ceiling_sheetrock_peeling.jpg", "1/1a/Ceiling_sheetrock_damaged_by_water_so_paint_was_peeling.jpg",
     "Ceiling sheetrock damaged by water so paint was peeling", "CC0", "Tomwsulcer"),
    ("water_damage_ed.jpg", "7/71/Water_Damage.JPG", "Water Damage", "CC BY-SA 3.0", "Ed! (Photography Gallery)"),
    ("mold_on_ceiling_katrina.jpg", "0/02/Mold_on_Ceiling_on_House_on_Dublin_Street_New_Orleans_after_Katrina.jpg",
     "Mold on Ceiling on House on Dublin Street New Orleans after Katrina", "CC BY 3.0", "Infrogmation"),
    ("mammoth_cave_hotel_water_damage.jpg", "1/12/7_Mammoth_Cave_Hotel_Water_Damage_%2807718eef-10d9-4b15-b3d0-573126bcbb8b%29.JPG",
     "7 Mammoth Cave Hotel Water Damage", "Public domain", "NPS Photo"),
    ("living_room_after_katrina.jpg", "e/e7/New_Orleans_Living_Room_After_Katrina.jpg", "New Orleans Living Room After Katrina",
     "CC BY 2.0", "King Prince"),
    ("navy_flooded_storage_room.jpg", "e/e9/US_Navy_100506-N-5862D-003_Interior_Communications_Electrician_1st_Class_Matthew_Ford_"
     "surveys_a_computer_storage_room_that_was_damaged_by_floodwaters_at_the_Navy_Recruiting_Command_storage_annex.jpg",
     "US Navy 100506-N-5862D-003 computer storage room damaged by floodwaters", "Public domain", "U.S. Navy photo by Chris Desmond"),
    ("fema_cutting_damaged_sheetrock.jpg", "2/21/FEMA_-_30611_-_Woman_cutting_damaged_Sheetrock.jpg",
     "FEMA - 30611 - Woman cutting damaged Sheetrock", "Public domain", "Marvin Nauman / FEMA"),
]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    DEST.mkdir(parents=True, exist_ok=True)
    lines = ["# Photo attribution", "", "Openly licensed photos from Wikimedia Commons, used unmodified as test inputs "
             "(demo copies are resized). Not photos of the fictional claim property.", "",
             "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    # curl, not httpx: Wikimedia's bot filter rejects some HTTP client fingerprints; this is a one-off 8-file fetch
    for name, path, title, lic, author in PHOTOS:
        f = DEST / name
        if not f.exists():
            time.sleep(4)  # stay well under the media servers' rate limit
            subprocess.run(["curl", "-sSfL", "--retry", "6", "--retry-delay", "20", "-A",
                            "ClaimReviewDemo/0.1 (local offline test-data fetch)", "-o", str(f), BASE + path], check=True)
            if f.read_bytes()[:2] != bytes([0xFF, 0xD8]):
                f.unlink()
                raise RuntimeError(f"{name}: download is not a JPEG")
        print(f"{name:42s} {f.stat().st_size / 1e6:5.2f} MB")
        lines.append(f"| {name} | {title} | {lic} | {author} | https://commons.wikimedia.org/wiki/File:{path.split('/', 2)[2]} |")
    (DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

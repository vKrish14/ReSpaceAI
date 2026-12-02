"""Fetch the open-licensed photographs used by the local ReSpaceAI demo.

Run explicitly: environment\\Scripts\\python.exe scripts\\download_demo_assets.py
No files are written outside the F: workspace.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "assets" / "demo"
CATALOG = BASE / "catalog"
MANIFEST = BASE / "manifest.json"
USER_AGENT = "ReSpaceAI local demo asset setup/1.0 (offline inference application)"

# The size values are planning envelopes used by the geometry engine. The source
# images identify furniture archetypes; they do not claim to depict a specific
# manufacturer's measured model. Values are in metres (length, depth, height).
ITEMS = [
    ("sofa-parlor", "Parlor Sofa · carved walnut", "Sofa", "Sofa MET 1999.396.jpg", (2.05,.88,.94), "Walnut brown", "Wood frame, upholstered fabric", "Traditional", "A two-seat lounge sofa reference."),
    ("sofa-studio", "Studio Sofa · tailored upholstery", "Sofa", "Sofa MET DP171097.jpg", (2.15,.90,.86), "Warm neutral", "Wood frame, upholstered fabric", "Contemporary", "A compact three-seat sofa reference."),
    ("armchair-tiffany", "Tiffany Armchair · carved frame", "Armchair", "Armchair MET DP-14129-053.jpg", (.78,.82,.96), "Dark wood", "Carved wood, upholstered fabric", "Traditional", "Single-seat lounge chair."),
    ("armchair-rococo", "Rococo Armchair · upholstered", "Armchair", "Armchair MET DP-14129-054.jpg", (.82,.84,.98), "Natural wood", "Wood, upholstered fabric", "Traditional", "Single-seat lounge chair."),
    ("bed-iron", "Iron Bed · full size", "Bed", "Bed MET 194837.jpg", (2.05,1.45,1.18), "Black", "Painted metal", "Traditional", "Full-size bed frame reference."),
    ("bed-davanzati", "Davanzati Bed · carved wood", "Bed", "Bed from the Davanzati Palace MET 184024.jpg", (2.10,1.65,1.34), "Dark walnut", "Carved wood", "Traditional", "Queen-size bed frame reference."),
    ("bedside-antique", "Casa Loma Bedside Table", "Bedside table", "Antique bedside table - Casa Loma.jpg", (.52,.42,.64), "Warm brown", "Wood", "Traditional", "Compact bedside storage."),
    ("bedside-log", "Logcraft Bedside Table", "Bedside table", "Log furniture bedside table 2.jpg", (.48,.40,.58), "Natural timber", "Solid wood", "Rustic", "Small bedside table with open storage."),
    ("coffee-wheels", "Workshop Coffee Table · castors", "Coffee table", "Coffee Table on Wheels.jpg", (1.08,.60,.42), "Natural wood", "Wood, metal", "Industrial", "Low rectangular living-room table."),
    ("coffee-glass", "Glass Coffee Table", "Coffee table", "Glass Coffee Table 1 2016-05-21.jpg", (1.10,.62,.40), "Clear glass", "Glass, metal", "Modern", "Low glass-topped occasional table."),
    ("coffee-eames", "Molded Plywood Coffee Table", "Coffee table", "Eames Molded Plywood Coffee Table (1947-1953) Designed by Charles and Ray Eames and manufactured in the United States by Herman Miller, Inc. (Object ID 89.177.6) - Fully Furnished - Historic Furniture Exhibit - Henry Ford Museum.jpg", (1.02,.76,.40), "Warm brown", "Molded plywood", "Mid-century modern", "Low sculptural table reference."),
    ("dining-white", "White Zara Dining Table", "Dining table", "White zara dining table copy.jpg", (1.60,.85,.76), "White", "Wood composite", "Contemporary", "Four-seat rectangular dining table."),
    ("dining-pedestal", "Pedestal Dining Table", "Dining table", "Harry Eisman, Dining Table, c. 1936, NGA 17771.jpg", (1.50,.82,.76), "Walnut", "Wood", "Traditional", "Four-seat dining table reference."),
    ("chair-brant", "Brant Dining Chair", "Dining chair", "Dining Chair of Henry Brant.jpg", (.48,.52,.88), "Dark brown", "Wood", "Traditional", "Dining chair with a compact footprint."),
    ("chair-amsterdam", "Amsterdam Dining Chair", "Dining chair", "Chair, dining (AM 1994.112).jpg", (.48,.50,.84), "Natural wood", "Wood", "Contemporary", "Dining chair reference."),
    ("desk-writing", "Writing Desk · single pedestal", "Desk", "Desk, writing (AM 1932.233-1).jpg", (1.35,.68,.76), "Dark wood", "Wood", "Traditional", "Compact writing desk reference."),
    ("desk-brede", "Brede Writing Desk", "Desk", "Brede-LilleBrede-writing-desk-closeup.jpg", (1.45,.70,.75), "Natural wood", "Wood", "Scandinavian", "Writing desk reference."),
    ("chair-office-buerostuhl", "Bürostuhl Office Chair", "Office chair", "Buerostuhl (fcm).jpg", (.66,.66,1.10), "Charcoal", "Fabric, metal", "Modern", "Swivel task chair reference."),
    ("chair-office-swivel", "Swivel Desk Chair", "Office chair", "Chair, swivel desk (AM 53362-1).jpg", (.64,.64,1.08), "Dark wood", "Wood, upholstered fabric", "Traditional", "Desk chair with a swivel base."),
    ("wardrobe-met", "Wardrobe · paneled doors", "Wardrobe", "Wardrobe MET DP235302.jpg", (1.50,.62,2.05), "Dark brown", "Wood", "Traditional", "Full-height bedroom storage."),
    ("wardrobe-am", "American Wardrobe", "Wardrobe", "Wardrobe (AM 4647-1).jpg", (1.35,.60,1.95), "Warm brown", "Wood", "Traditional", "Two-door wardrobe reference."),
    ("cabinet-met", "Display Cabinet · glazed", "Cabinet", "Cabinet MET DT6011.jpg", (1.15,.48,1.48), "Walnut", "Wood, glass", "Traditional", "Tall cabinet reference."),
    ("bookshelf-saam", "SAAM Bookcase", "Bookshelf", "Bookcase-saam 1966.11.7.jpg", (.95,.34,1.82), "Dark brown", "Wood", "Traditional", "Open bookcase reference."),
    ("sidetable-met", "Occasional Side Table", "Side table", "Side table MET DP-14129-183.jpg", (.54,.50,.58), "Walnut", "Wood", "Traditional", "Small occasional table."),
    ("tv-console", "TV Media Console", "TV unit", "TV stand.jpg", (1.55,.42,.54), "Black", "Wood composite", "Contemporary", "Low media storage console."),
    ("floorlamp-met", "Tripod Floor Lamp", "Floor lamp", "Floor Lamp MET ADA5713.jpg", (.38,.38,1.62), "Dark bronze", "Metal, textile", "Traditional", "Tall floor lamp reference."),
    ("floorlamp-modern", "Sculptural Floor Lamp", "Floor lamp", "Floor Lamp MET DT8293.jpg", (.36,.36,1.68), "Dark metal", "Metal, textile", "Modern", "Tall reading lamp reference."),
]

ROOM_TITLE = "Empty apartment room with corner windows.jpg"
OPENVERSE_ITEMS = [
    {
        "id": "bcc53ee6-31da-4c49-8f4f-3b1dd57891a8",
        "slug": "armchair-breuer", "name": "Breuer B35 Lounge Chair", "category": "Armchair",
        "dimensions": (.74, .78, .82), "colour": "Burnt orange", "material": "Upholstery, chrome-plated steel",
        "style": "Modernist", "description": "Tubular-steel lounge chair reference.",
    },
]


def _api_for_titles(titles: list[str]) -> dict[str, dict]:
    params = {
        "action": "query", "titles": "|".join("File:" + t for t in titles),
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 960,
        "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(5):
        try:
            payload = json.load(urllib.request.urlopen(req, timeout=35))
            return {p["title"].removeprefix("File:"): p for p in payload["query"]["pages"].values() if "missing" not in p}
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** (attempt + 1))
    return {}


def _download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                dest.write_bytes(response.read())
            with Image.open(dest) as image:
                image.verify()
            return
        except Exception:
            dest.unlink(missing_ok=True)
            if attempt == 4:
                raise
            time.sleep(2 ** (attempt + 1))


def _credit(page: dict, title: str, file_path: Path) -> dict:
    info = page["imageinfo"][0]
    meta = info.get("extmetadata", {})
    def value(key: str) -> str:
        raw = meta.get(key, {}).get("value", "")
        return re.sub(r"<[^>]*>", "", raw).strip()
    license_name = value("LicenseShortName")
    if not license_name or license_name.lower() in {"fair use", "unknown"}:
        raise ValueError(f"No reusable license was reported for {title}")
    return {
        "file": str(file_path), "source_title": title,
        "source_page": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote("File:" + title.replace(" ", "_"), safe=":()-,.'"),
        "original_url": info.get("descriptionurl", ""),
        "creator": value("Artist") or "Creator not stated",
        "license": license_name,
        "license_url": value("LicenseUrl"),
        "attribution": value("Attribution") or value("Artist") or title,
        "download_url": info.get("thumburl") or info.get("url"),
        "width_px": info.get("thumbwidth") or info.get("width"),
        "height_px": info.get("thumbheight") or info.get("height"),
    }


def main() -> None:
    BASE.mkdir(parents=True, exist_ok=True)
    CATALOG.mkdir(parents=True, exist_ok=True)
    titles = [row[3] for row in ITEMS] + [ROOM_TITLE]
    pages = _api_for_titles(titles)
    manifest = {"storage_policy": "F: drive only", "room": None, "items": []}
    if ROOM_TITLE not in pages:
        raise RuntimeError(f"Room photograph not found on Wikimedia Commons: {ROOM_TITLE}")
    room_path = BASE / "demo-room.jpg"
    room = _credit(pages[ROOM_TITLE], ROOM_TITLE, room_path)
    _download(room["download_url"], room_path)
    manifest["room"] = room
    for slug, name, category, title, dimensions, colour, material, style, description in ITEMS:
        if title not in pages:
            print(f"SKIP · source not available: {title}")
            continue
        folder = CATALOG / slug
        folder.mkdir(parents=True, exist_ok=True)
        image_path = folder / "original.jpg"
        try:
            credit = _credit(pages[title], title, image_path)
            if not image_path.is_file():
                _download(credit["download_url"], image_path)
            else:
                with Image.open(image_path) as image:
                    image.verify()
        except Exception as error:
            print(f"SKIP · {title}: {error}")
            continue
        manifest["items"].append({
            "slug": slug, "name": name, "category": category,
            "length": dimensions[0], "width": dimensions[1], "height": dimensions[2],
            "colour": colour, "material": material, "style": style,
            "description": description, "image": str(image_path),
            "cutout": None, "image_status": "original-photo",
            "source": credit,
        })
        print(f"OK · {category:16} · {name}")
        time.sleep(.35)
    for entry in OPENVERSE_ITEMS:
        api_url = f"https://api.openverse.org/v1/images/{entry['id']}/"
        request = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
        try:
            details = json.load(urllib.request.urlopen(request, timeout=30))
            license_name = details.get("license", "")
            if license_name not in {"cc0", "by", "by-sa"}:
                raise ValueError(f"Unsupported image license: {license_name}")
            folder = CATALOG / entry["slug"]
            folder.mkdir(parents=True, exist_ok=True)
            image_path = folder / "original.jpg"
            if not image_path.is_file():
                _download(details["thumbnail"], image_path)
            manifest["items"].append({
                "slug": entry["slug"], "name": entry["name"], "category": entry["category"],
                "length": entry["dimensions"][0], "width": entry["dimensions"][1], "height": entry["dimensions"][2],
                "colour": entry["colour"], "material": entry["material"], "style": entry["style"],
                "description": entry["description"], "image": str(image_path), "cutout": None,
                "image_status": "original-photo",
                "source": {"source_page": details.get("foreign_landing_url", ""),
                           "original_url": details.get("url", ""), "creator": details.get("creator") or "",
                           "license": f"{'CC0' if license_name == 'cc0' else 'CC ' + license_name.upper()} {details.get('license_version','')}",
                           "license_url": details.get("license_url", ""),
                           "attribution": details.get("attribution", ""),
                           "download_url": details.get("thumbnail", ""),
                           "width_px": details.get("width"), "height_px": details.get("height")},
            })
            print(f"OK · {entry['category']:16} · {entry['name']}")
        except Exception as error:
            print(f"SKIP · Openverse {entry['name']}: {error}")
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(manifest['items'])} furniture photos and room photo under {BASE}")
    print(f"Manifest: {MANIFEST}")


if __name__ == "__main__":
    main()

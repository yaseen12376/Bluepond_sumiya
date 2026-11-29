"""Download openly licensed photos from Wikimedia Commons.

    python -m seed.fetch_photos               the damage photos of the photo bake-off and the demo claim
                                              -> seed/photos_src/ + ATTRIBUTION.md
    python -m seed.fetch_photos --set triage  the photo-v5 triage set (app.eval.triage): photos that show no damage
                                              (the context photos a claim file also holds) and photos that do
                                              -> seed/photos_triage/ + labels.json + ATTRIBUTION.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).parent
DEST = HERE / "photos_src"
TRIAGE_DEST = HERE / "photos_triage"
BASE = "https://upload.wikimedia.org/wikipedia/commons/"
THUMBS = "https://thumb.wikimedia.org/wikipedia/commons/thumb/"
UA ="ClaimReviewDemo/0.1 (local offline test-data fetch)"  # a generic client name, never anyone's email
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

# The triage set (26 Nov 2026). Each photo was checked by eye at full size before it was labelled. types: the damage
# types (vision/schemas.DAMAGE_TYPES) a reader may fairly report; an empty list = the photo shows no damage. px: the
# width of the Wikimedia thumbnail fetched (1920 landscape, 1280 portrait), 0 = the original (already small).
# scene: close_up, room, exterior, document_sign, equipment or other (the quick look's scene words).
TRIAGE = [  # local name, Commons file name, licence, author, px, scene, types, what it shows
    # ---- no damage: the photos a claim file holds besides the damage photos
    ("clean_elevator_door.jpg", "Elevator door in the lobby of the Hotel.jpg", "CC BY 4.0", "P1898", 1280, "room", [],
     "closed stainless elevator door in a hotel lobby, floor indicator above it"),
    ("clean_lift_doors_logo.jpg", "OXO Tower Restaurant, Bar and Brasserie, lift doors Bankside 2025-07-31.jpg", "CC BY-SA 4.0",
     "Ewan Munro", 1280, "room", [], "closed lift doors with a printed logo"),
    ("clean_elevator_car_panel.jpg", "Otis HydroFit elevator panel.jpg", "CC0", "Winnebaggo", 1280, "equipment", [],
     "elevator car control panel, buttons and printed labels"),
    ("clean_elevator_buttons.jpg", "Elevator buttons at Santos Place lift car.jpg", "CC BY-SA 4.0", "Kgbo", 1280, "equipment", [],
     "elevator button panel with floor numbers"),
    ("clean_school_hallway.jpg", "Yashima JHS 2F hallway 3.jpg", "CC BY 3.0", "Douglas P Perkins", 1920, "room", [],
     "school corridor with a wooden floor"),
    ("clean_street_corridor.jpg", "Monterey Corridor, San Jose 0431.jpg", "CC BY-SA 4.0", "Cristiano Tomás", 1280,
     "exterior", [], "commercial building on a street, address number on the front"),
    ("clean_lift_lobby_sign.jpg", "HK Wan Chai China Resources Building office lift lobby interior Oct-2012.JPG",
     "CC BY-SA 3.0", "Powfreytmn", 1920, "room", [], "office lift lobby with a floor-range sign"),
    ("clean_office_lobby.jpg", "Chater House Office lobby 2015.jpg", "CC BY-SA 4.0", "Wpcpey", 1920, "room", [],
     "office building lobby"),
    ("clean_hotel_lobby.jpg", "Entrance lobby of Amantaka luxury Resort & Hotel in Luang Prabang Laos.jpg", "CC BY-SA 4.0",
     "Basile Morin", 1920, "room", [], "hotel entrance lobby with furniture"),
    ("clean_postcard.jpg", "Miami - View of lobby, Corona Hotel 02.jpg", "Public domain", "Curt Teich & Co.", 0,
     "document_sign", [], "the printed back of an old postcard"),
    ("clean_pink_facade.jpg", "Pink apartment building facade, Rio de Janeiro.jpg", "CC0", "Wilfredor", 1280, "exterior", [],
     "apartment building front, windows and balconies"),
    ("clean_plaque.jpg", "NHCP historical marker for the Pacific Commercial Company Building - 2.jpg", "CC BY 4.0", "P1898", 1280,
     "document_sign", [], "metal plaque with printed text on a wall"),
    ("clean_door_203.jpg", "Hopewell Lofts apartment door.jpg", "CC BY-SA 4.0", "AgnosticPreachersKid", 1280, "close_up", [],
     "apartment door with its number"),
    ("clean_doors_2056.jpg", "Dayton Apartment Building.jpg", "CC BY-SA 3.0", "Visitor7", 1920, "exterior", [],
     "apartment building entrance doors with street numbers"),
    ("clean_house_number.jpg", "2026-09-17 8 Gizo Nishnianidze Street house number sign, Tbilisi.jpg", "CC BY 4.0", "FingerWiki",
     1280, "document_sign", [], "house number sign on a wall"),
    ("clean_breaker_panel.jpg", "Electrical panel opened.jpg", "CC BY-SA 4.0", "FuriousYogi", 1280, "equipment", [],
     "open electrical breaker panel with its label card"),
    ("clean_meter_cabinet.jpg", "Hermannstadt (Sibiu)-distribution board in Calea Gusteritei (street)-04ASD.jpg", "CC BY-SA 4.0",
     "Asurnipal", 1280, "equipment", [], "street electrical distribution cabinet with stickers"),
    ("clean_elevator_certificate.jpg", "Massachusetts Elevator Inspection Certificate - Pass Card.JPG", "CC0", "NWRGeek", 1920,
     "document_sign", [], "framed elevator inspection certificate"),
    ("clean_nameplate.jpg", "Tesla 350kVA charger nameplate, March 2020.jpg", "CC BY-SA 4.0", "Steven Baltakatei Sandoval", 1280,
     "close_up", [], "equipment nameplate with printed ratings"),
    ("clean_drop_ceiling_vent.jpg", "Drop Ceiling HVAC Air Vent and Office Lighting (53076027164).jpg", "CC BY-SA 2.0",
     "Tony Webster", 1920, "close_up", [], "suspended ceiling with an air vent and a light"),
    ("clean_drop_ceiling_lights.jpg", "Office Drop Ceiling HVAC Vents and Lights.jpg", "CC BY 2.0", "Tony Webster", 1920,
     "close_up", [], "suspended ceiling with vents and lights"),
    ("clean_empty_office.jpg", "Empty office.jpg", "CC BY 2.0", "Ged Carroll", 1920, "room", [],
     "empty office, carpet and walls"),
    ("clean_tile_floor.jpg", "Arnaud's Tile Floor, New Orleans French Quarter.jpg", "CC BY-SA 2.0", "Gary J. Wood", 1920,
     "close_up", [], "hexagonal mosaic tile floor"),
    ("clean_shingle_roof.jpg", "Shingle Roof 1 2017-04-21.jpg", "CC BY-SA 4.0", "FASTILY", 1920, "close_up", [],
     "asphalt shingle roof, intact; twigs and needles lie on it"),
    # ---- damage
    ("damage_ceiling_tile_stain.jpg", "Ceiling water damage.jpg", "CC BY 3.0", "Atomicdragon136", 1920, "close_up",
     ["water_staining", "swelling_warping", "delamination_peeling"],
     "ceiling tiles, brown water stain, the tile surface blistered"),
    ("damage_ceiling_corner_stain.jpg", "Water Damage.JPG", "CC BY-SA 3.0", "Ed! (Photography Gallery)", 1920, "close_up",
     ["water_staining", "delamination_peeling", "cracking", "missing_material"],
     "ceiling corner, brown stain along the wall line, a crack and a chip of plaster at the joint"),
    ("damage_ceiling_mould.jpg", "Mold on Ceiling on House on Dublin Street New Orleans after Katrina.jpg", "CC BY 3.0",
     "Infrogmation", 1920, "room", ["possible_microbial_growth", "water_staining", "delamination_peeling"],
     "room ceiling with mould and staining after a flood"),
    ("damage_store_ceiling_stain.jpg", "7 Mammoth Cave Hotel Water Damage (07718eef-10d9-4b15-b3d0-573126bcbb8b).JPG",
     "Public domain", "NPS Photo", 1280, "room",
     ["water_staining", "possible_microbial_growth", "delamination_peeling", "missing_material"],
     "shop wall and ceiling corner, dark growth, peeling and a hole, a water streak down the wall"),
    ("damage_collapsed_ceiling.jpg", "Homes in Need (20220127-RD-LSC-0532).jpg", "Public domain", "USDAgov", 1920, "room",
     ["sagging_collapse", "missing_material", "debris", "water_staining", "delamination_peeling"],
     "bedroom with a collapsed ceiling"),
    ("damage_ceiling_rot.jpg", "Homes in Need (20220129-RD-LSC-0398).jpg", "Public domain", "USDAgov", 1280, "close_up",
     ["possible_microbial_growth", "water_staining", "missing_material", "delamination_peeling"],
     "ceiling with mould and rotted material"),
    ("damage_wall_mould.jpg", "Mold on wall1.jpg", "CC BY-SA 4.0", "שי אבידן", 1920, "close_up",
     ["possible_microbial_growth"], "wall with black mould spots"),
    ("damage_window_corner_mould.jpg", "Mold on wall3.jpg", "CC BY-SA 4.0", "שי אבידן", 1920, "close_up",
     ["possible_microbial_growth"], "wall corner by a window, mould"),
    ("damage_brick_crack.jpg", "A crack in the wall - geograph.org.uk - 5721178.jpg", "CC BY-SA 2.0", "Bob Harvey", 1280,
     "close_up", ["cracking"], "brick wall with a long crack"),
    ("damage_concrete_cracks.jpg", "1800 I Street NW - International Square - Washington DC - concrete detail with cracks.JPG",
     "CC BY-SA 3.0", "Tim1965", 1280, "close_up", ["cracking"], "cracked concrete panels"),
    ("damage_storm_chimney.jpg", "Storm damaged chimney on Ferniehill Drive - geograph.org.uk - 2760644.jpg", "CC BY-SA 2.0",
     "M J Richardson", 1920, "exterior", ["missing_material", "broken_shattered", "debris"],
     "house roof with a storm-damaged chimney"),
    ("damage_church_roof.jpg", "Darłowo-damaged roof of church in effect of hurricane.jpg", "CC BY-SA 3.0", "Mariochom", 1920,
     "exterior", ["missing_material", "broken_shattered"], "church roof with a hole after a storm"),
    ("damage_broken_window.jpg", "Broken-plate-glass-window-fisher-body-21-detroit.jpg", "CC BY-SA 4.0", "Dylan L. Tanner", 0,
     "close_up", ["broken_shattered", "delamination_peeling", "rust_corrosion"],
     "broken plate glass window, chipped paint on its frame"),
    ("damage_shattered_glass.jpg", "Glass cobweb.jpg", "CC BY-SA 4.0", "Daniela M.", 1920, "close_up",
     ["broken_shattered", "cracking"], "shattered safety glass"),
    ("damage_burnt_interior.jpg", "Burned house in Hamina, interior.JPG", "CC BY-SA 3.0", "Niera", 0, "room",
     ["burn_char", "soot_smoke_staining", "debris"], "burnt room interior, charred walls"),
    ("damage_fire_roof.jpg", "Fire damaged properties in Heol Don - Whitchurch - geograph.org.uk - 1806397.jpg", "CC BY-SA 2.0",
     "Mick Lobb", 0, "exterior", ["burn_char", "missing_material", "soot_smoke_staining"], "houses with a fire-damaged roof"),
]
# made here, not downloaded: a fictional loss notice photographed on a desk (its text names damage the photo does not show)
FORM_PHOTO = ("clean_photographed_form.jpg", "document_sign",
              "a printed loss notice photographed on a desk; its text names water and smoke damage, the photo shows none")

# claims-v2 test photos (28 Nov 2026, the owner approved about 40): fresh photos photo-v5 and the claim check were never
# tuned on, for app.eval.photo_texts_test. Picked from Commons metadata alone, so the names say what each photo is of,
# not whether it shows damage. local name, Commons file name, licence, author, px (0: the original, which is smaller than
# 1920 wide), scene, group, what the metadata says
CLAIMS_DEST = HERE / "photos_claims"
CLAIMS = [
    # ---- elevators: cars, doors, shafts, pits
    ("elev_car_between_floors.jpg", "Elevator stopped between floors with door forced open in Sanatorium du Basil, Stoumont, Belgium (DSCF3611).jpg", "CC BY 4.0", "Trougnouf", 1920, "room", "elevator",
     "Elevator stopped between floors with door forced open in Sanatorium du Basil, Stoumont, Belgium"),
    ("elev_aldwych_shaft.jpg", "View down the lift-shaft Aldwych tube station.jpg", "CC BY-SA 2.0", "generalising", 1920, "room", "elevator",
     "The blue is the reflected light from the puddles at the bottom of the shaft."),
    ("elev_hospital_new_orleans.jpg", "Physicians Hospital New Orleans - Elevator.jpg", "CC BY 2.0", "Bart Everson", 1920, "room", "elevator",
     "Physicians Hospital New Orleans - Note the flood lines."),
    ("elev_car_top_otis.jpg", "OTIS GEN 2 Comfort Roof Taket (Daniel Åhs).jpg", "CC BY-SA 3.0", "Daniel Åhs Karlsson", 1920, "equipment", "elevator",
     "An OTIS GEN 2 Comfort lift seen from above (the car roof)."),
    ("elev_open_doors_hotel.jpg", "Open elevator doors, Hotel Murano, Tacoma, Washington.jpg", "CC BY-SA 4.0", "Mxn", 1920, "room", "elevator",
     "Open elevator doors, going down, on the seventh floor of the Hotel Murano in Tacoma, Washington, United States."),
    ("elev_door_operator.jpg", "Elevator opening mechanism (Poznan, Sobieskiego).jpg", "CC BY-SA 4.0", "MOs810", 1920, "equipment", "elevator",
     "The door opening mechanism of a lift in Poznan."),
    ("elev_buttons_panel.jpg", "Кнопки лифта.jpg", "CC BY-SA 3.0", "Valera N. Trubin", 1920, "equipment", "elevator",
     "The buttons of one of the old lifts in Tolyatti."),
    ("elev_pit_bottom.jpg", "Fondfosse1.jpg", "CC BY-SA 3.0", "JeanBa", 1920, "room", "elevator",
     "The bottom of an elevator pit."),
    ("elev_ropes_car_top.jpg", "Elevator hoist ropes on top of Lift car.jpg", "CC BY-SA 3.0", "Harrihealey02", 1920, "equipment", "elevator",
     "These are the ropes attached on top of the elevator car."),
    ("elev_hydraulic.jpg", "Elevator hydraulic.jpg", "CC BY 3.0", "Atomicdragon136", 1920, "equipment", "elevator",
     "Pit of a hydraulic scenic elevator"),
    ("elev_vintage_car_controller.jpg", "Interior of a vintage Montgomery elevator with a modified controller.jpg", "CC BY 4.0", "Baron Maddock", 1920, "room", "elevator",
     "A vintage Montgomery hydraulic elevator interior that has a modified controller and interior."),
    ("elev_fort_sainte_agnes.jpg", "Ouvrage de Sainte-Agnes elevator.jpg", "Public domain", "Tangopaso", 1920, "room", "elevator",
     "Elevator between the levels of the Maginot fort of Sainte-Agnès (Alpes-Maritimes, France)."),
    ("elev_derelict_lift.jpg", "Fahrstuhlanlage in Rückbau-Gebäude P4420584-HDR.jpg", "Public domain", "Fernost", 1920, "room", "elevator",
     "Lift system in an abandoned building"),
    # ---- elevator machinery
    ("elev_machine_room_1960s.jpg", "1960s lift motor room equipment and controller by Otis 01.jpg", "CC BY-SA 4.0", "Kgbo", 1920, "equipment", "machinery",
     "1960s lift motor room equipment and controller by Otis"),
    ("elev_motor_wtc.jpg", "New York City 05 - Elevator motor from World Trade Center.jpg", "CC BY-SA 4.0", "Geraldshields11", 1920, "equipment", "machinery",
     "Elevator motor from the World Trade Center, on display in New York City"),
    ("elev_control_board.jpg", "Матична плоча од управувачка конзола за лифт.jpg", "CC0", "Делфина", 0, "equipment", "machinery",
     "An electronic board from an elevator control console; the defect shows as a large spot on it"),
    ("elev_lift_motor.jpg", "Lift motor (16223917655).jpg", "CC BY-SA 2.0", "beeveephoto from Belgium", 0, "equipment", "machinery",
     "Lift motor"),
    ("elev_governor.jpg", "Governor Otis (27131448071).jpg", "CC BY-SA 2.0", "Dennis van Zuijlekom from Ermelo, The Netherlands", 1920, "equipment", "machinery",
     "An Otis governor, photographed on a lift maintenance job"),
    ("elev_brake.jpg", "Warner Elevator Brake.jpg", "Public domain", "Krotz", 1920, "equipment", "machinery",
     "Installation of a Warner Electric elevator brake on a new Japanese traction machine"),
    ("elev_engine_dismantled.jpg", "Elevator engine B W (28728378481).jpg", "CC BY 2.0", "lost places from Deutschland", 0, "equipment", "machinery",
     "Elevator engine, black and white, in an abandoned building"),
    # ---- damaged electrical equipment
    ("equip_water_electrical_box.jpg", "FEMA - 44796 - Water damaged electrical box in Humphreys County TN.jpg", "Public domain", "Martin Grube", 1920, "equipment", "equipment",
     "The electrical room of a school was flooded by severe storms (FEMA, 2010)"),
    ("equip_flood_breakers.jpg", "FEMA - 42329 - Flood Damaged Electrical Breakers at Atlanta Waste System.jpg", "Public domain", "George Armstrong", 1920, "equipment", "equipment",
     "Flood-damaged electrical components disassembled for cleaning or replacement (FEMA, 2009)"),
    ("equip_pcb_corrosion.jpg", "PCB corrosion.jpg", "CC BY-SA 3.0", "Binarysequence", 1920, "equipment", "equipment",
     "Severe PCB corrosion from a leaky PCB-mounted Ni-Cd battery"),
    ("equip_burnt_panel.jpg", "Cuadro acometida quemado.jpg", "CC BY-SA 3.0", "Fmcontinentesa", 1920, "equipment", "equipment",
     "A service-entrance panel burnt by a switch flash-over"),
    ("equip_burnt_motor.jpg", "Burnt motor.jpg", "CC BY 4.0", "K.kudelina", 1920, "equipment", "equipment",
     "Motor damage is caused by overheating"),
    ("equip_rusty_controls.jpg", "Turbo kraftstation Bergslagssafari 01.jpg", "CC BY-SA 4.0", "Calle Eklund/Vivo", 1920, "equipment", "equipment",
     "The derelict power station of a sulphite factory in Sweden"),
    # ---- rooms and buildings
    ("room_museum_floor.jpg", "Wasserschaden Kölnisches Stadtmuseum Juni 2017-5566.jpg", "CC BY-SA 4.0", "Raimond Spekking", 1920, "room", "rooms",
     "Water damage in a museum: swollen parquet on the first floor, dehumidifiers running"),
    ("room_flooded_basement.jpg", "Flash flood Canandaigua NY July 23, 2017 04 flooded basement.jpg", "CC0", "B137", 1920, "room", "rooms",
     "Flood in Upstate NY. Basement flooded over two feet deep."),
    ("room_burned_classroom.jpg", "Classroom Burned.jpg", "CC BY-SA 4.0", "Jgpphoto", 1920, "room", "rooms",
     "Burned Classroom"),
    ("room_clinic_corridor.jpg", "The Optometry Clinic at The Ohio State University - Corridor.jpg", "CC BY-SA 4.0", "Issa not", 1920, "room", "rooms",
     "An upper floor corridor at The Optometry Clinic at The Ohio State University."),
    ("room_homes_in_need.jpg", "Homes in Need (20220125-RD-LSC-0336).jpg", "Public domain", "USDAgov", 1920, "room", "rooms",
     "A dining room with a sagging ceiling and separating walls, in need of structural repair (USDA, 2022)"),
    ("room_bathroom.jpg", "Bathroom-mold.jpg", "CC BY-SA 3.0", "Milliped", 1920, "room", "rooms",
     "nasty mould in the bathroom"),
    ("room_dishwasher.jpg", "Melted Dishwasher (4780894129).jpg", "CC BY-SA 2.0", "Peretz Partensky from San Francisco, USA", 1920, "room", "rooms",
     "Kitchen fire."),
    ("room_hotel_ceiling_fan.jpg", "Bancroft Hotel, Berkeley, California - Room with ceiling fan.jpg", "CC BY 2.0", "Sharon Hahn Darlin", 1920, "room", "rooms",
     "Bancroft Hotel, Berkeley, California - Room with ceiling fan"),
    ("room_mall_ceiling.jpg", "PopCorn Mall Ceiling collapse 20150820.jpg", "CC BY 3.0", "Wing1990hk", 1920, "room", "rooms",
     "PopCorn Mall ceiling collapse"),
    ("room_cream_walls.jpg", "Cracked Cream Walls (Unsplash).jpg", "CC0", "Nolan Issac nolanissac", 1920, "room", "rooms",
     "Cracked cream walls (Rochester, United States)"),
    ("room_window_glass.jpg", "Broken glass in window.JPG", "Public domain", "Dmitry G", 1920, "room", "rooms",
     "Broken glass in window in Kassisaba, Tallinn, Estonia."),
    ("room_laundry_panorama.jpg", "2022-05-23 20 08 30 Panoramic view of the utility and laundry room of the basement of a house along Aquetong Lane in the Mountainview section of Ewing Township, Mercer County, New Jersey.jpg", "CC BY-SA 4.0", "Famartin", 1920, "room", "rooms",
     "Panoramic view of the utility and laundry room of the basement of a house in New Jersey"),
    ("room_roof_shingles.jpg", "Asphalt shingles damage.jpg", "CC BY-SA 4.0", "Samuel Bolton", 1920, "exterior", "rooms",
     "Shingles damaged in a thunderstorm when branches fell onto the roof."),
    ("room_hotel_ceiling.jpg", "Part of the Ceiling of the Hotelroom (Les Gens de Mer) at 44 Rue Voltaire, 76600 Le Havre, France, June 2015 (1769).jpg", "CC BY-SA 4.0", "Gary Dee", 1920, "room", "rooms",
     "Part of the ceiling of a hotel room in Le Havre, France"),
    ("room_stairwell.jpg", "Stairwell landing inside the Thurber House.jpg", "CC BY-SA 4.0", "Laurel Stvan", 1920, "room", "rooms",
     "Interior stairwell landing at the Thurber House in Columbus, Ohio"),
    ("room_tornado_house.jpg", "EF2 tornado damage near Blum, Texas May 2021.jpg", "Public domain", "NWS Fort Worth", 1920, "exterior", "rooms",
     "A house that lost its roof and some exterior walls to an EF2 tornado in Blum, Texas."),
]


def _curl(url: str, f: Path) -> None:
    time.sleep(4)  # stay well under the media servers' rate limit
    subprocess.run(["curl", "-sSfL", "--retry", "6", "--retry-delay", "30", "-A", UA, "-o", str(f), url], check=True)
    if f.read_bytes()[:2] != bytes([0xFF, 0xD8]):
        f.unlink()
        raise RuntimeError(f"{f.name}: download is not a JPEG")


def commons_url(name: str, px: int = 0) -> str:
    """The address of a Commons file, or with px > 0 of its standard-width thumbnail (the host the API hands out)."""
    u = name.replace(" ", "_")
    h = hashlib.md5(u.encode()).hexdigest()
    q = urllib.parse.quote(u)
    return f"{BASE}{h[0]}/{h[:2]}/{q}" if not px else f"{THUMBS}{h[0]}/{h[:2]}/{q}/{px}px-{q}"


def bakeoff() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    lines = ["# Photo attribution", "", "Openly licensed photos from Wikimedia Commons, used unmodified as test inputs "
             "(demo copies are resized). Not photos of the fictional claim property.", "",
             "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    # curl, not httpx: Wikimedia's bot filter rejects some HTTP client fingerprints; this is a one-off 8-file fetch
    for name, path, title, lic, author in PHOTOS:
        f = DEST / name
        if not f.exists():
            _curl(BASE + path, f)
        print(f"{name:42s} {f.stat().st_size / 1e6:5.2f} MB")
        lines.append(f"| {name} | {title} | {lic} | {author} | https://commons.wikimedia.org/wiki/File:{path.split('/', 2)[2]} |")
    (DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def form_photo(f: Path) -> None:
    """A fictional printed loss notice, photographed at an angle on a desk (perspective, uneven light, sensor noise)."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    def font(size: int):
        for name in ("arial.ttf", "DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()

    pw, ph = 1240, 1754  # A4 at 150 DPI
    page = Image.new("RGB", (pw, ph), (247, 246, 241))
    d = ImageDraw.Draw(page)
    d.text((90, 90), "NOTICE OF LOSS", font=font(54), fill=(20, 20, 20))
    d.text((90, 165), "Northgate Mutual Insurance - property claims", font=font(28), fill=(60, 60, 60))
    d.line((90, 215, pw - 90, 215), fill=(30, 30, 30), width=3)
    rows = [("Claim number", "CLM-90417"), ("Insured", "Harbor View Apartments LLC"), ("Location", "Building B, unit 4B"),
            ("Date of loss", "02/14/2026"), ("Reported by", "Property manager"), ("Cause reported", "Pipe burst, kitchen")]
    y = 260
    for k, v in rows:
        d.text((90, y), k, font=font(30), fill=(70, 70, 70))
        d.text((470, y), v, font=font(30), fill=(15, 15, 15))
        d.line((470, y + 42, pw - 90, y + 42), fill=(180, 180, 180), width=2)
        y += 70
    y += 30
    d.text((90, y), "Description of damage", font=font(34), fill=(20, 20, 20))
    y += 60
    for s in ["Water damage to the kitchen ceiling and the hallway walls of unit 4B.",
              "Smoke damage reported in the stairwell after the electrical fault.",
              "Mould suspected behind the sink cabinet. See the attached photos.",
              "Tenant moved out on 02/15/2026. Drying equipment placed 02/16/2026."]:
        d.text((90, y), s, font=font(28), fill=(25, 25, 25))
        y += 50
    y += 40
    d.rectangle((90, y, pw - 90, y + 260), outline=(40, 40, 40), width=2)
    for i, h in enumerate(["Item", "Room", "Qty", "Note"]):
        d.text((110 + i * 260, y + 18), h, font=font(28), fill=(20, 20, 20))
    for r in range(1, 4):
        d.line((90, y + r * 65, pw - 90, y + r * 65), fill=(150, 150, 150), width=1)
    for r, row in enumerate([("Ceiling tile", "Kitchen", "12", "replace"), ("Drywall", "Hallway", "64 SF", "cut 2 ft")], 1):
        for i, t in enumerate(row):
            d.text((110 + i * 260, y + r * 65 + 18), t, font=font(26), fill=(30, 30, 30))
    d.text((90, ph - 200), "Signature: ______________________     Date: 02/16/2026", font=font(28), fill=(30, 30, 30))
    d.line((260, ph - 175, 520, ph - 205), fill=(20, 30, 90), width=4)

    rng = np.random.default_rng(7)
    W, H = 1920, 1440
    yy, xx = np.mgrid[0:H, 0:W]
    desk = np.zeros((H, W, 3), np.float32)
    grain = (np.sin(xx / 9.0 + np.sin(yy / 60.0) * 3) * 10 + rng.normal(0, 4, (H, W))).astype(np.float32)
    for c, base in enumerate((92, 120, 150)):  # BGR: a mid-brown wooden desk
        desk[..., c] = base + grain
    src = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
    dst = np.float32([[520, 90], [1450, 170], [1390, 1380], [430, 1290]])
    m = cv2.getPerspectiveTransform(src, dst)
    paper = cv2.cvtColor(np.asarray(page), cv2.COLOR_RGB2BGR).astype(np.float32)
    warped = cv2.warpPerspective(paper, m, (W, H), borderValue=(0, 0, 0))
    mask = cv2.warpPerspective(np.ones((ph, pw), np.float32), m, (W, H))
    shadow = cv2.GaussianBlur(cv2.warpPerspective(np.ones((ph, pw), np.float32), m, (W, H),
                                                  borderValue=0), (0, 0), 18)
    img = desk * (1 - 0.35 * np.roll(shadow, (14, 10), (0, 1))[..., None])
    img = img * (1 - mask[..., None]) + warped * mask[..., None]
    light = 0.82 + 0.25 * np.exp(-(((xx - 700) / 900.0) ** 2 + ((yy - 400) / 800.0) ** 2))  # a desk lamp up left
    img = img * light[..., None] + rng.normal(0, 3.0, img.shape)
    img = cv2.GaussianBlur(np.clip(img, 0, 255).astype(np.uint8), (0, 0), 0.8)
    cv2.imwrite(str(f), img, [cv2.IMWRITE_JPEG_QUALITY, 88])


def triage() -> None:
    TRIAGE_DEST.mkdir(parents=True, exist_ok=True)
    labels, lines = [], ["# Triage photo attribution", "", "Openly licensed photos from Wikimedia Commons (thumbnails made "
                         "by Wikimedia's own resizer, otherwise unmodified), used only as local test inputs for the photo "
                         "triage eval. Not photos of any claim property. clean_photographed_form.jpg is made by "
                         "seed/fetch_photos.py; its form and names are fictional.", "",
                         "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    for name, title, lic, author, px, scene, types, what in TRIAGE:
        f = TRIAGE_DEST / name
        url = commons_url(title, px)
        if not f.exists():
            _curl(url, f)
        page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(title.replace(" ", "_"))
        print(f"{name:34s} {f.stat().st_size / 1e6:5.2f} MB")
        labels.append({"file": name, "title": title, "source": page, "url": url, "author": author, "license": lic,
                       "damage": bool(types), "types": types, "scene": scene, "notes": what})
        lines.append(f"| {name} | {title} | {lic} | {author} | {page} |")
    name, scene, what = FORM_PHOTO
    if not (TRIAGE_DEST / name).exists():
        form_photo(TRIAGE_DEST / name)
    labels.append({"file": name, "title": "Fictional loss notice (made locally)", "source": "seed/fetch_photos.py",
                   "url": None, "author": "generated", "license": "none (fictional, made locally)", "damage": False,
                   "types": [], "scene": scene, "notes": what})
    (TRIAGE_DEST / "labels.json").write_text(json.dumps(labels, indent=1, ensure_ascii=False), encoding="utf-8")
    (TRIAGE_DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    n = sum(1 for x in labels if x["damage"])
    print(f"{len(labels)} photos ({len(labels) - n} with no damage, {n} with damage) -> {TRIAGE_DEST}")


def claims() -> None:
    """The claims-v2 test photos (CLAIMS): downloaded once, with sources.json and ATTRIBUTION.md. Their texts and labels
    are in app/eval/photo_texts_test.py, written by looking at each photo before the check ever ran on it."""
    CLAIMS_DEST.mkdir(parents=True, exist_ok=True)
    rows, lines = [], ["# Claim-check test photo attribution", "", "Openly licensed photos from Wikimedia Commons "
                       "(thumbnails made by Wikimedia's own resizer, or the original where it is under 1920 px wide; "
                       "otherwise unmodified), used only as local test inputs for the claims-v2 eval "
                       "(app/eval/photo_texts_test.py). Not photos of any claim property.", "",
                       "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    for name, title, lic, author, px, scene, group, what in CLAIMS:
        f = CLAIMS_DEST / name
        url = commons_url(title, px)
        if not f.exists():
            _curl(url, f)
        page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(title.replace(" ", "_"))
        print(f"{name:34s} {f.stat().st_size / 1e6:5.2f} MB")
        rows.append({"file": name, "title": title, "source": page, "url": url, "author": author, "license": lic,
                     "scene": scene, "group": group, "notes": what})
        lines.append(f"| {name} | {title} | {lic} | {author} | {page} |")
    (CLAIMS_DEST / "sources.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    (CLAIMS_DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} photos -> {CLAIMS_DEST}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("bakeoff", "triage", "claims"), default="bakeoff")
    a = ap.parse_args()
    {"triage": triage, "claims": claims}.get(a.set, bakeoff)()


if __name__ == "__main__":
    main()

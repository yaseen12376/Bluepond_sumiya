"""Download openly licensed photos from Wikimedia Commons.

    python -m seed.fetch_photos               the damage photos of the photo bake-off and the demo claim
                                              -> seed/photos_src/ + ATTRIBUTION.md
    python -m seed.fetch_photos --set triage  the photo-v5 triage set (app.eval.triage): photos that show no damage
                                              (the context photos a claim file also holds) and photos that do
                                              -> seed/photos_triage/ + labels.json + ATTRIBUTION.md
    python -m seed.fetch_photos --set claims  the claims-v2 test photos -> seed/photos_claims/
    python -m seed.fetch_photos --set scope   the scope-v1 held-out photos (whole items) -> seed/photos_scope/
    python -m seed.fetch_photos --set rooms   the rooms-v1 showcase photos (seed/generate_rooms.py) -> seed/photos_rooms/
    python -m seed.fetch_photos --set rooms_eval  the rooms-v1 eval candidates (app/eval/rooms_photo.py), licence and
                                              size checked -> seed/photos_rooms_eval/
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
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


# scope-v1 held-out photos (1 Dec 2026, the owner approved about 40): whole items (doors, windows, signs, sinks and
# toilets, light fixtures, cabinets, a bookcase, appliances) for the whole-item scope check (app.eval.scope) and a
# fresh held-out set for claims-v2 rung C4 (app.eval.photo_texts_scope). Picked by eye from Commons thumbnails after
# the pre-registration was frozen (data/eval/prereg_1dec.json, docs/scope_v1/prereg.md), before any model saw them.
# group: how each was picked, to balance the set (heavy / small / clean damage at thumbnail size); never a label (the
# labels are the texts' own, set blind). local name, Commons file name, licence, author, px (0: the original, smaller
# than the standard width), scene, item (scope_photo.ITEMS), group, what the metadata says
SCOPE_DEST = HERE / "photos_scope"
SCOPE = [
    # ---- picked as heavy damage
    ("door_school_nepal.jpg", "Broken toilet door - WASH in schools - Nepal (38403503622).jpg", "CC BY-SA 2.0", "SuSanA Secretariat", 1280, "room", "door", "heavy",
     "Broken toilet door, WASH in schools, Nepal"),
    ("door_church_new_orleans.jpg", "Low9Wd1Nov08BattlegroundDoorRust.jpg", "CC BY-SA 3.0", "Infrogmation of New Orleans", 1280, "room", "door", "heavy",
     "Battleground Baptist Church, Lower 9th Ward, New Orleans: interior view of a rusty door"),
    ("door_double_saint_louis.jpg", "Old Metal Door.jpg", "CC BY-SA 3.0", "Adjoajo", 1280, "exterior", "door", "heavy",
     "Old metal door, Saint-Louis, Senegal"),
    ("door_school_kenya.jpg", "Damaged door of UDDT. (6914546427).jpg", "CC BY 2.0", "SuSanA Secretariat", 1280, "exterior", "door", "heavy",
     "Damaged door of a toilet block, Khaimba Primary School"),
    ("door_church_tyrvaa.jpg", "Burnt door of Saint Olav - Tyrvää 03.jpg", "CC BY-SA 4.0", "Periegetes", 1280, "room", "door", "heavy",
     "Burnt door of the church of Saint Olav, Tyrvää"),
    ("door_garage_geograph.jpg", "Peeling paint on a garage door - geograph.org.uk - 7826547.jpg", "CC BY-SA 2.0", "Neil Owen", 1920, "exterior", "door", "heavy",
     "Peeling paint on a garage door"),
    ("window_bars_castelazo.jpg", "Broken window large.jpg", "CC BY-SA 3.0", "Tomas Castelazo", 1920, "close_up", "window", "heavy",
     "Broken window"),
    ("window_industrial_brick.jpg", "Window cracked glass.jpg", "Public domain", "Titus Tscharntke", 1920, "exterior", "window", "heavy",
     "Window, cracked glass"),
    ("window_yellow_frame_portugal.jpg", "Old broken window, Castelo de Vide, Portugal (approx. GPS location) julesvernex2.jpg", "CC BY-SA 4.0", "Jules Verne Times Two", 1280, "exterior", "window", "heavy",
     "Old broken window, Castelo de Vide, Portugal"),
    ("sign_mining_park.jpg", "Damaged sign in You Bet, California.jpg", "CC BY-SA 4.0", "Cullen328", 1920, "exterior", "signage", "heavy",
     "A sign damaged by gunfire in You Bet, California"),
    ("sign_caution_cliffs.jpg", "Caution sign (5509604343).jpg", "CC BY 2.0", "studio tdes from Auckland, New Zealand", 1920, "exterior", "signage", "heavy",
     "Caution sign by the sea, New Zealand"),
    ("urinal_kharkov.jpg", "Old, broken urinal.jpg", "Public domain", "Канопус Киля", 1920, "room", "plumbing", "heavy",
     "An old broken urinal in a university building, Kharkiv"),
    ("toilets_abandoned_spain.jpg", "Broken toilet seats.jpg", "CC BY-SA 3.0", "Tiia Monto", 1920, "room", "plumbing", "heavy",
     "Broken toilet seats inside an abandoned building, Spain"),
    ("sink_wall_lek.jpg", "Broken sink.JPG", "CC BY-SA 4.0", "Steven Lek", 1920, "room", "plumbing", "heavy",
     "A broken washbasin"),
    ("light_fixture_floor.jpg", "Shattered light fixture 1.jpg", "CC0", "W.carter", 1920, "close_up", "fixture", "heavy",
     "A shattered ceiling light fixture on a bamboo floor mat"),
    ("bookcase_new_orleans.jpg", "WestendGGrandadBookcase.jpg", "CC BY 2.5", "Infrogmation", 1280, "room", "shelving", "heavy",
     "New Orleans after Hurricane Katrina: a family heirloom bookcase in a flood-damaged house"),
    ("refrigerator_biloxi.jpg", "Post-Katrina Refrigerator Biloxi.jpg", "CC BY 2.0", "Chris Metcalf", 0, "exterior", "appliance", "heavy",
     "A refrigerator in Biloxi after Hurricane Katrina"),
    # ---- picked as small or moderate damage
    ("window_louvre_puerto_rico.jpg", "Broken Windows.jpg", "CC BY-SA 4.0", "Mulasa1", 1280, "room", "window", "small",
     "Windows broken by Hurricane Maria in Aguas Buenas"),
    ("window_bars_brussels.jpg", "Bruselas, ventana.jpg", "CC BY-SA 4.0", "LBM1948", 1280, "exterior", "window", "small",
     "Window of an abandoned building, Brussels"),
    ("sign_roadwork_ground.jpg", "Damaged roadwork warning sign laying on the ground in Finland, 2020.jpg", "CC BY 2.0", "Henry Söderlund", 1920, "close_up", "signage", "small",
     "Roadworks warning sign left on the ground, Finland"),
    ("door_blue_yellow_wall.jpg", "Baby blue door and yellow walls (Unsplash).jpg", "CC0", "André Branco", 1920, "exterior", "door", "small",
     "Baby blue door and yellow walls"),
    ("door_apartment_orange.jpg", "Wohnungstür durch Ramme beschädigt 165505.jpg", "CC BY-SA 4.0", "GeorgHH", 1280, "close_up", "door", "small",
     "An apartment door damaged by a one-man door ram"),
    ("window_double_pane.jpg", "Broken window.jpg", "CC0", "Votpuske", 1280, "exterior", "window", "small",
     "Broken double-pane window"),
    ("window_shutters_verona.jpg", "Old window in Verona.jpg", "CC BY 4.0", "sagesolar", 1920, "exterior", "window", "small",
     "Old window with faded blue shutters, Verona"),
    ("door_green_sydney.jpg", "The Door (515951667).jpg", "CC BY 2.0", "aussiegall from sydney, Australia", 0, "exterior", "door", "small",
     "A door with peeling paint and rust"),
    ("door_green_portugal.jpg", "Green door with peeling paint partially in the shadow of a nearby house, Castelo de Vide, Portugal julesvernex2.jpg",
     "CC BY-SA 4.0", "Jules Verne Times Two", 1280, "exterior", "door", "small", "Green door with peeling paint, Castelo de Vide, Portugal"),
    ("door_cottage_kencot.jpg", "Kencot distressed cottage door West Oxfordshire England 01.jpg", "CC BY-SA 4.0", "Acabashi", 1280, "exterior", "door", "small",
     "Distressed cottage door at Kencot, West Oxfordshire"),
    ("sink_art_school.jpg", "Abandoned Art School 85 Sink.jpg", "CC BY 2.0", "Tiffany Bailey", 1280, "room", "plumbing", "small",
     "New Orleans: sink and soap dispenser in a school vacant since the levee failures"),
    ("door_gallery_tiberias.jpg", "Door to \"Rivka's\" Art Gallery 1201 (511276771).jpg", "CC BY 2.0", "James Emery from Douglasville, United States", 1280, "exterior", "door", "small",
     "Door to an art gallery, Tiberias"),
    ("door_arched_geograph.jpg", "A damaged door - geograph.org.uk - 7702392.jpg", "CC BY-SA 2.0", "Neil Owen", 1280, "exterior", "door", "small",
     "A damaged door"),
    ("door_milan.jpg", "The door (Unsplash).jpg", "CC0", "Chris Barbalis", 1920, "exterior", "door", "small",
     "A door in Milan"),
    # ---- picked as clean
    ("door_greenhouse.jpg", "Door (9120617343).jpg", "CC BY 2.0", "eileenmak", 1280, "exterior", "door", "clean", "Door"),
    ("door_fire_station.jpg", "Woolwich Fire Station - Red Door (9655572512).jpg", "CC BY-SA 2.0", "Amanda Slater from Coventry, West Midlands, UK", 1280, "exterior", "door", "clean",
     "Woolwich Fire Station, red door"),
    ("sign_falling_rock.jpg", "Falling rock warning.jpg", "CC BY-SA 3.0", "Tiia Monto", 1920, "exterior", "signage", "clean",
     "A falling rock sign on a hiking trail"),
    ("sink_public_toilet.jpg", "San Francisco public toilet sink.JPG", "CC BY-SA 4.0", "BrokenSphere", 1920, "room", "plumbing", "clean",
     "Sink in a San Francisco public toilet"),
    ("toilet_sloan.jpg", "Toilet with Sloan dual-function handle.JPG", "CC BY-SA 3.0", "BrokenSphere", 1280, "room", "plumbing", "clean",
     "A toilet with a dual-function flush handle"),
    ("sink_casa_loma.jpg", "Antique porcelain sink - Casa Loma.jpg", "CC BY 2.0", "Thomas Quine", 1920, "room", "plumbing", "clean",
     "Antique porcelain sink, Casa Loma, Toronto"),
    ("light_recessed_cfl.jpg", "Recessed 4 socket CFL ceiling light.JPG", "CC BY-SA 3.0", "BrokenSphere", 1920, "close_up", "fixture", "clean",
     "A recessed 4-socket CFL ceiling light in a bathroom"),
    ("light_recessed_u.jpg", "Recessed U fluorescent bulb ceiling lighting with guard.JPG", "CC BY-SA 3.0", "BrokenSphere", 1920, "close_up", "fixture", "clean",
     "A recessed U fluorescent ceiling light panel in an office building"),
    ("cupboard_malbork.jpg", "Cupboard in Malbork.jpg", "CC BY-SA 3.0", "DerHexer", 1280, "room", "cabinet_counter", "clean", "Cupboard, Malbork"),
    ("washer_arcelik.jpg", "ArçelikWashingMachine.jpg", "CC BY-SA 4.0", "Metuboy", 1280, "room", "appliance", "clean", "A washing machine"),
    ("cabinets_kitchen_nj.jpg", "Kitchen cabinet display in 2009 in NJ.jpg", "Public domain", "Tomwsulcer", 1920, "room", "cabinet_counter", "clean",
     "Kitchen cabinet display, New Jersey"),
]


ROOMS_DEST = HERE / "photos_rooms"
# The rooms-v1 showcase photos (2 Dec 2026, seed/generate_rooms.py): each was looked at before its caption was written.
# The showcase also prints photos_claims/room_laundry_panorama.jpg and photos_scope/light_recessed_cfl.jpg.
ROOMS = [  # local name, Commons file name, licence, author, px (0 = the original), view, what it shows
    ("bedroom2_carpet_stain.jpg", "Stained Paprika carpet at the Yale School of Architecture, 2018.jpg", "CC BY-SA 4.0",
     "RukshanV", 0, "close_up", "red carpet with one dark stain about a hand wide and a few small spots; a white plinth "
     "at the right"),
    ("bedroom2_ceiling_light.jpg", "A Ceiling Lamp.jpg", "CC0", "Wikiediter2029", 1280, "part_of_room",
     "one pendant ceiling light with a fabric shade; only part of the ceiling and a curtain rod are in view"),
    ("utility_water_heater.jpg", "Hot water heater with pipe.jpg", "CC0", "Tomwsulcer", 0, "close_up",
     "one tank water heater in a basement corner, its base and the floor around it in view"),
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


def scope() -> None:
    """The scope-v1 held-out photos (SCOPE): downloaded once, with sources.json and ATTRIBUTION.md. Their texts and
    labels are in app/eval/scope_texts.py and app/eval/photo_texts_scope.py, written by looking at each photo before
    any check ran on it."""
    SCOPE_DEST.mkdir(parents=True, exist_ok=True)
    rows, lines = [], ["# Scope-check test photo attribution", "", "Openly licensed photos from Wikimedia Commons "
                       "(thumbnails made by Wikimedia's own resizer, or the original where it is smaller; otherwise "
                       "unmodified), used only as local test inputs for the scope-v1 and claims-v2 evals "
                       "(app/eval/scope.py, app/eval/photo_texts_scope.py). Not photos of any claim property.", "",
                       "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    for name, title, lic, author, px, scene, item, group, what in SCOPE:
        f = SCOPE_DEST / name
        url = commons_url(title, px)
        if not f.exists():
            _curl(url, f)
        page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(title.replace(" ", "_"))
        print(f"{name:34s} {f.stat().st_size / 1e6:5.2f} MB")
        rows.append({"file": name, "title": title, "source": page, "url": url, "author": author, "license": lic,
                     "scene": scene, "item": item, "group": group, "notes": what})
        lines.append(f"| {name} | {title} | {lic} | {author} | {page} |")
    (SCOPE_DEST / "sources.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    (SCOPE_DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} photos -> {SCOPE_DEST}")


def rooms() -> None:
    """The rooms-v1 showcase photos (ROOMS), with sources.json and ATTRIBUTION.md."""
    ROOMS_DEST.mkdir(parents=True, exist_ok=True)
    rows, lines = [], ["# Rooms showcase photo attribution", "", "Openly licensed photos from Wikimedia Commons "
                       "(thumbnails made by Wikimedia's own resizer, or the original where it is smaller; otherwise "
                       "unmodified), printed in the synthetic showcase claim CLM-78600 (seed/generate_rooms.py). Not "
                       "photos of any claim property.", "",
                       "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    for name, title, lic, author, px, view, what in ROOMS:
        f = ROOMS_DEST / name
        url = commons_url(title, px)
        if not f.exists():
            _curl(url, f)
        page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(title.replace(" ", "_"))
        print(f"{name:34s} {f.stat().st_size / 1e6:5.2f} MB")
        rows.append({"file": name, "title": title, "source": page, "url": url, "author": author, "license": lic,
                     "view": view, "notes": what})
        lines.append(f"| {name} | {title} | {lic} | {author} | {page} |")
    (ROOMS_DEST / "sources.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    (ROOMS_DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} photos -> {ROOMS_DEST}")


# ---------------------------------------------------------------- the rooms-v1 eval sets (plan A3 part 7, 3 Dec 2026)
EVAL_DEST = HERE / "photos_rooms_eval"
API = "https://commons.wikimedia.org/w/api.php"
# Where the candidates come from: (set, subject, "cat" | "search", category or query, subcategory depth, most kept).
# The count set holds rooms and fixtures (lights, recessed lights, fans, water heaters, toilets) in whole-room and
# partial views; the condition set holds carpets, walls and ceilings from clean to heavily damaged. A candidate is not
# yet a set member: each one is screened, then labelled blind from the photo and the rubric (app/eval/rooms_photo.py).
EVAL_SOURCES = [
    ("count", "light", "cat", "Ceiling light fixtures", 1, 70),
    ("count", "light", "cat", "Pendant lights", 0, 30),
    ("count", "room", "cat", "Bedrooms in the United States", 1, 60),
    ("count", "room", "cat", "Hotel rooms in the United States", 1, 60),
    ("count", "room", "cat", "Hotel rooms", 1, 40),
    ("count", "room", "cat", "Living rooms in the United States", 1, 30),
    ("count", "room", "cat", "Kitchens in the United States", 1, 30),
    ("count", "room", "cat", "Laundry rooms", 1, 30),
    ("count", "room", "cat", "Basements", 1, 30),
    ("count", "recessed_light", "cat", "Recessed light fixtures", 1, 50),
    ("count", "recessed_light", "cat", "Downlights", 0, 25),
    ("count", "fan", "cat", "Ceiling fans in the United States", 1, 40),
    ("count", "fan", "cat", "Ceiling fans by number of blades", 1, 40),
    ("count", "fan", "cat", "Ceiling fans in Pakistan", 0, 20),
    ("count", "water_heater", "cat", "Hot water storage tanks", 1, 35),
    ("count", "water_heater", "cat", "Water heating devices", 1, 45),
    ("count", "water_heater", "search", '"water heater" basement OR garage OR closet OR utility', 0, 40),
    ("count", "toilet", "cat", "Flush toilets", 1, 40),
    ("count", "toilet", "cat", "Bathrooms in the United States", 1, 50),
    ("count", "toilet", "cat", "Hotel bathrooms", 1, 40),
    ("condition", "ceiling", "cat", "Damaged ceilings", 1, 60),
    ("condition", "ceiling", "cat", "Dropped ceilings", 1, 40),
    ("condition", "ceiling", "search", 'ceiling "water damage" OR "water stain" OR "water stained" OR leak', 0, 60),
    ("condition", "wall", "cat", "Peeling paint", 1, 60),
    ("condition", "wall", "cat", "Efflorescence", 1, 20),
    ("condition", "wall", "search", 'interior wall "water damage" OR mold OR mould OR damp OR stain', 0, 50),
    ("condition", "carpet", "cat", "Fitted carpets", 1, 50),
    ("condition", "carpet", "cat", "Carpet cleaning", 1, 40),
    ("condition", "carpet", "search", 'carpet stain OR stained OR "water damage" OR flooded', 0, 50),
    ("condition", "mixed", "cat", "Abandoned interiors", 1, 60),
    ("condition", "mixed", "cat", "Water damage", 1, 40),
    ("condition", "mixed", "cat", "Stains", 1, 30),
]
EVAL_PX = 1280  # a standard thumbnail width (the reader sends 1024 on the long side)
HELD_SHARE = 60  # % of candidates in the held-out split (plan: count 120 dev / 180 held, condition 100 / 160)
LICENCE_OK = re.compile(r"^(?:cc0(?: 1\.0)?|public domain|pd\b.*|cc[- ]by(?:-sa)?[- ][1-4]\.[05](?: [a-z]{2,3})?)$",
                        re.IGNORECASE)
SKIP_TITLE = re.compile(r"\b(?:logo|diagram|drawing|floor ?plan|map|scheme|schematic|advert\w*|poster|catalog\w*|"
                        r"postcard|painting|illustration|icon|render\w*|cgi|3d|sketch|patent|manual|brochure|"
                        r"screenshot|miniature|museum|exhibit\w*|toy|dollhouse)\b", re.IGNORECASE)
TAG = re.compile(r"<[^>]+>")


def _api(params: dict) -> dict:
    """One Commons API call (a POST: 50 long file titles overflow a GET address), spaced 2 s apart, backing off on a
    429."""
    body = urllib.parse.urlencode({**params, "format": "json", "formatversion": 2, "maxlag": 5}).encode()
    for k in range(6):
        time.sleep(2)
        try:
            req = urllib.request.Request(API, data=body, headers={"User-Agent": UA,
                                                                   "Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(req, timeout=90) as r:
                d = json.load(r)
            if "error" in d and d["error"].get("code") == "maxlag":
                time.sleep(10 * (k + 1))
                continue
            return d
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            time.sleep(30 * (k + 1))
    raise RuntimeError("Commons API: rate limited")


def _members(cat: str, kind: str) -> list[str]:
    out, cont = [], {}
    while True:
        d = _api({"action": "query", "list": "categorymembers", "cmtitle": "Category:" + cat, "cmtype": kind,
                  "cmlimit": 500, **cont})
        out += [m["title"] for m in d.get("query", {}).get("categorymembers", [])]
        if "continue" not in d or len(out) >= 2000:
            return out
        cont = {"cmcontinue": d["continue"]["cmcontinue"]}


def _files_in(cat: str, depth: int) -> list[str]:
    """The files of a category and, to `depth`, of its subcategories (at most 30 per level)."""
    files = _members(cat, "file")
    if depth > 0:
        for sub in _members(cat, "subcat")[:30]:
            files += _files_in(sub.split(":", 1)[1], depth - 1)
    return files


def _search(query: str, n: int) -> list[str]:
    d = _api({"action": "query", "list": "search", "srnamespace": 6, "srlimit": min(500, n),
              "srsearch": f"{query} filemime:image/jpeg"})
    return [x["title"] for x in d.get("query", {}).get("search", [])]


def _info(titles: list[str]) -> dict[str, dict]:
    """imageinfo of each title (50 per call): size, mime, sha1, licence, author, restrictions, a 1280 px thumbnail."""
    out = {}
    for i in range(0, len(titles), 50):
        d = _api({"action": "query", "titles": "|".join(titles[i:i + 50]), "prop": "imageinfo",
                  "iiprop": "url|size|mime|sha1|extmetadata", "iiurlwidth": EVAL_PX,
                  "iiextmetadatafilter": "LicenseShortName|Artist|Restrictions|UsageTerms"})
        for p in d.get("query", {}).get("pages", []):
            if p.get("imageinfo"):
                out[p["title"]] = p["imageinfo"][0]
    return out


def _fit(ii: dict) -> str | None:
    """Why a candidate is left out, or None: a JPEG photo at least 900 x 600, not a panorama, openly licensed, with no
    personality or trademark restriction."""
    md = ii.get("extmetadata") or {}
    lic = TAG.sub("", (md.get("LicenseShortName") or {}).get("value", "")).strip()
    w, h = ii.get("width", 0), ii.get("height", 0)
    if ii.get("mime") != "image/jpeg":
        return "not a JPEG"
    if max(w, h) < 900 or min(w, h) < 600:
        return "too small"
    if max(w, h) > 2.2 * min(w, h):
        return "panorama"
    if not LICENCE_OK.match(lic):
        return f"licence {lic!r}"
    if TAG.sub("", (md.get("Restrictions") or {}).get("value", "")).strip():
        return "restrictions"
    return None


def harvest() -> list[dict]:
    """The candidates of EVAL_SOURCES, each source's own files shuffled by their SHA-1 (so a rerun picks the same ones)
    and cut to its cap; a file already taken by an earlier source is skipped. -> photos_rooms_eval/candidates.json"""
    taken, rows, why = set(), [], {}
    for set_, subject, kind, name, depth, cap in EVAL_SOURCES:
        titles = _files_in(name, depth) if kind == "cat" else _search(name, cap * 4)
        titles = [t for t in dict.fromkeys(titles) if t not in taken and not SKIP_TITLE.search(t)]
        info = _info(titles)
        keep = []
        for t in sorted(info, key=lambda t: info[t]["sha1"]):
            ii = info[t]
            if (r := _fit(ii)) or ii["sha1"] in {x["sha1"] for x in rows}:
                why[r or "a copy"] = why.get(r or "a copy", 0) + 1
                continue
            keep.append(t)
            if len(keep) >= cap:
                break
        for t in keep:
            ii, md = info[t], info[t].get("extmetadata") or {}
            taken.add(t)
            rows.append({"set": set_, "subject": subject, "from": f"{kind}:{name}", "title": t[5:], "sha1": ii["sha1"],
                         "split": "held" if int(ii["sha1"][:8], 16) % 100 < HELD_SHARE else "dev",
                         "width": ii["width"], "height": ii["height"], "url": ii.get("thumburl") or ii["url"],
                         "source": ii["descriptionurl"],
                         "license": TAG.sub("", (md.get("LicenseShortName") or {}).get("value", "")).strip(),
                         "author": TAG.sub("", (md.get("Artist") or {}).get("value", "")).strip()[:120]})
        print(f"{set_:9s} {subject:14s} {kind}:{name[:44]:44s} {len(titles):5d} found, {len(keep):3d} kept")
    print("left out:", json.dumps(why))
    EVAL_DEST.mkdir(parents=True, exist_ok=True)
    (EVAL_DEST / "candidates.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return rows


def rooms_eval() -> None:
    """Harvest the rooms-v1 eval candidates (once: candidates.json pins them), then download each one's 1280 px
    thumbnail to photos_rooms_eval/<set>/, with sources.json and ATTRIBUTION.md."""
    f = EVAL_DEST / "candidates.json"
    rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else harvest()
    lines = ["# Rooms eval photo attribution", "",
             ("Openly licensed photos from Wikimedia Commons (thumbnails made by Wikimedia's own resizer, otherwise "
              "unmodified), used only as test inputs for the rooms-v1 photo reader (app/eval/rooms_photo.py). Not "
              "photos of any claim property."), "",
             "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    for r in rows:
        r["file"] = f"{r['set']}/{r['set'][:2]}_{r['sha1'][:12]}.jpg"
        p = EVAL_DEST / r["file"]
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            try:
                _curl(r["url"], p)
            except (subprocess.CalledProcessError, RuntimeError) as e:
                print("skipped", r["title"], e)
                r["file"] = None
                continue
        lines.append(f"| {r['file']} | {r['title']} | {r['license']} | {r['author'].replace('|', '/')} | {r['source']} |")
    got = [r for r in rows if r.get("file")]
    (EVAL_DEST / "sources.json").write_text(json.dumps(got, indent=1, ensure_ascii=False), encoding="utf-8")
    (EVAL_DEST / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(got)} of {len(rows)} candidates -> {EVAL_DEST}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("bakeoff", "triage", "claims", "scope", "rooms", "rooms_eval"), default="bakeoff")
    a = ap.parse_args()
    {"triage": triage, "claims": claims, "scope": scope, "rooms": rooms, "rooms_eval": rooms_eval}.get(a.set, bakeoff)()


if __name__ == "__main__":
    main()

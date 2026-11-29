"""Held-out test texts for the claim check (claims-v2, 28 Nov 2026): 41 Wikimedia Commons photos that photo-v5
was never tuned on (seed/photos_claims, `python -m seed.fetch_photos --set claims`; attribution in ATTRIBUTION.md
there): elevator cars, doors, pits and car tops, machine-room equipment, electrical gear and damaged rooms.

Labels follow photo_texts.py (true / false / unseen / none, for the whole text) with the owner's 28 Nov choices: "no X"
is false only on a visible state, "no water" only against pooled water or wet material, a cause is never seen. Agents
labelled each text independently of the tool: a writer who looked at the photo and wrote the text with its label; two
blind labellers who saw only the photos and the texts, never a label (the first in the writer's order; the second with
the texts shuffled and opaque ids, because in the first pass a text's place under its photo gave its label away); and
an auditor per batch who viewed every photo and checked every label against the rules. All three labellers agreed on
all 252 texts and the auditors changed none (28 Nov, 22:50). The comment on each line says how its label was settled.
Score this split once, with the thresholds fitted on dev (the eval refuses a split other than dev without them):
`python -m app.eval.claim_check --stage score --split test --th data/eval/claim_check/thresholds_fit.json`.
No text comes from a real claim.

Texts: 246 (true 101, false 98, unseen 41, none 6); sets: 6;
settled: agreed 252; dropped: 1.
"""
from __future__ import annotations

CLAIMS = "photos_claims"

# photo -> (folder, what it shows)
PHOTOS: dict[str, tuple[str, str]] = {
    'elev_car_between_floors.jpg': (CLAIMS, "graffiti-marked landing doors partly open, showing a car's door operator and a rusty bar through the gap"),
    'elev_hospital_new_orleans.jpg': (CLAIMS, 'closed landing doors and lobby wall with horizontal tide lines, dark mottled staining and floor debris'),
    'elev_car_top_otis.jpg': (CLAIMS, 'overhead view of a technician at the car-top inspection station, with black flat belts and clean white hoistway walls'),
    'elev_open_doors_hotel.jpg': (CLAIMS, 'open elevator entrance showing a clean cab with red wall panels, a lit center panel and a handrail'),
    'elev_door_operator.jpg': (CLAIMS, 'a dust-caked door mechanism with a round terminal cover, exposed in a cut-out of a beige steel frame'),
    'elev_buttons_panel.jpg': (CLAIMS, 'a scratched car operating panel with melted, scorched floor buttons, a speaker grille and a red stop button'),
    'elev_pit_bottom.jpg': (CLAIMS, 'view down into a dry elevator pit with spring buffers on concrete blocks, guide rails and scattered litter'),
    'elev_ropes_car_top.jpg': (CLAIMS, 'hoist ropes ending in rope sockets on a car crosshead beside a car-top light and red guardrail'),
    'elev_hydraulic.jpg': (CLAIMS, 'a polished hydraulic plunger entering its cylinder in a grated pit, flanked by buffers, seen through glass'),
    'elev_vintage_car_controller.jpg': (CLAIMS, 'inside a car with closed stainless doors, a lit grid ceiling, beige side panels and an operating panel'),
    'elev_fort_sainte_agnes.jpg': (CLAIMS, 'an old elevator entrance with a gray collapsible lattice gate, wire-mesh enclosure and a rusted stair handrail'),
    'elev_derelict_lift.jpg': (CLAIMS, 'two closed green landing doors with paper notices in a stripped lobby with a stained ceiling and dusty floor'),
    'elev_machine_room_1960s.jpg': (CLAIMS, 'close view of an old relay controller: rows of relays with lettered tags and contact arms, no visible damage'),
    'elev_motor_wtc.jpg': (CLAIMS, 'a heavily rusted traction machine on museum display, with loose tangled metal strips spilling from its armature end'),
    'elev_control_board.jpg': (CLAIMS, 'a green circuit board with surface-mount parts; one chip has a small burnt crater in its top'),
    'elev_lift_motor.jpg': (CLAIMS, 'a clean, painted traction machine with yellow handwheel, brake and spoked sheave carrying hoist ropes; no damage visible'),
    'elev_governor.jpg': (CLAIMS, 'black-and-white close-up of a cast equipment cover with raised lettering, a painted 1 and chipped paint'),
    'elev_brake.jpg': (CLAIMS, 'a new traction machine with a bright, clean grooved sheave on a factory workbench, workers in orange coveralls'),
    'elev_engine_dismantled.jpg': (CLAIMS, 'black-and-white view of a grimy old traction sheave with empty grooves, exposed bearing and peeling paint'),
    'equip_water_electrical_box.jpg': (CLAIMS, 'two open electrical enclosures on a plywood wall, a fused disconnect and breaker panel, with rust and green corrosion'),
    'equip_flood_breakers.jpg': (CLAIMS, 'a long electrical room with louvered cabinets on the left and pulled-out units lined up on a dry tile floor'),
    'equip_pcb_corrosion.jpg': (CLAIMS, 'close-up of an old circuit board heavily coated in green corrosion, with brown residue around a round outline'),
    'equip_burnt_panel.jpg': (CLAIMS, 'an open distribution panel with soot-blackened door and upper interior; breaker rows intact, neighbouring cabinet clean'),
    'equip_burnt_motor.jpg': (CLAIMS, 'inside an opened motor stator: copper winding end turns bound with tan tape, empty laminated bore, end bell behind'),
    'equip_rusty_controls.jpg': (CLAIMS, 'a heavily rusted two-button control station on a white plaster wall with a crack and a rust-ringed hole'),
    'room_museum_floor.jpg': (CLAIMS, "a museum gallery's wood strip floor with a drying unit beside a pillar and broken-up boards at its base"),
    'room_flooded_basement.jpg': (CLAIMS, 'looking down an open cellar bulkhead into a basement filled with muddy brown floodwater'),
    'room_burned_classroom.jpg': (CLAIMS, 'a gutted brick room with graffiti, empty window openings and a floor covered in debris'),
    'room_clinic_corridor.jpg': (CLAIMS, 'a clean clinic corridor with red chairs, carpet tiles and an intact suspended tile ceiling'),
    'room_homes_in_need.jpg': (CLAIMS, 'a wall-ceiling corner with a long ceiling crack and vertical cracks separating the walls'),
    'room_bathroom.jpg': (CLAIMS, 'a ceiling corner around an extractor fan covered in dense dark mould spotting'),
    'room_dishwasher.jpg': (CLAIMS, 'a burned-out dishwasher with melted racks inside charred cabinets, burned debris above and below'),
    'room_hotel_ceiling_fan.jpg': (CLAIMS, 'a tidy hotel room with a ceiling fan, made bed, armchairs, desk and curtained windows'),
    'room_mall_ceiling.jpg': (CLAIMS, 'a mall atrium with fallen ceiling boards on the floor and a crowd behind cordon tape'),
    'room_cream_walls.jpg': (CLAIMS, 'an abandoned room with cracked walls, a stained peeling ceiling and floorboards removed over the joists'),
    'room_window_glass.jpg': (CLAIMS, 'a weathered timber wall with a white six-pane window whose panes are mostly cracked or broken'),
    'room_laundry_panorama.jpg': (CLAIMS, 'an undamaged basement laundry and mechanical room with exposed joists, ductwork, boiler and appliances'),
    'room_roof_shingles.jpg': (CLAIMS, 'asphalt roof shingles with many cracked, creased and torn tabs'),
    'room_hotel_ceiling.jpg': (CLAIMS, 'a black-and-white ceiling corner with blistered, flaking paint patches above textured wallpaper'),
    'room_stairwell.jpg': (CLAIMS, 'a stair landing with damask wallpaper, a half-round transom window and wooden stairs'),
    'room_tornado_house.jpg': (CLAIMS, 'a house reduced to a pile of lumber, drywall and brick, its roof gone'),
}

# (photo, kind, text, label)
TEXTS: list[tuple[str, str, str, str]] = [
    # ---- Photo 1: elev_car_between_floors.jpg
    ('elev_car_between_floors.jpg', 'caption', 'Photo 1: Graffiti-marked landing doors stand partly open, with the car door operator visible through the gap.', 'true'),  # agreed
    ('elev_car_between_floors.jpg', 'report', 'Surface rust is visible on the horizontal steel member directly below the car door operator (Photo 1).', 'true'),  # agreed
    ('elev_car_between_floors.jpg', 'report', 'The hall call button plate has been pried off, leaving bare wires in the wall (Photo 1).', 'false'),  # agreed
    ('elev_car_between_floors.jpg', 'report', 'The landing door panels are clean, with no graffiti or markings (Photo 1).', 'false'),  # agreed
    ('elev_car_between_floors.jpg', 'report', 'The car operating panel inside the cab has been vandalized (Photo 1).', 'unseen'),  # agreed
    ('elev_car_between_floors.jpg', 'report', 'Firefighters released the trapped passenger after responding to the alarm call (Photo 1).', 'none'),  # agreed
    # ---- Photo 3: elev_hospital_new_orleans.jpg
    ('elev_hospital_new_orleans.jpg', 'caption', 'Photo 3: Closed center-opening landing doors with horizontal tide lines and mottled staining across the doors, frame and lobby wall.', 'true'),  # agreed
    ('elev_hospital_new_orleans.jpg', 'report', 'Dark mottled staining is visible on both entrance jambs (Photo 3).', 'true'),  # agreed
    ('elev_hospital_new_orleans.jpg', 'report', 'Fire has charred the landing door panels (Photo 3).', 'false'),  # agreed
    ('elev_hospital_new_orleans.jpg', 'report', 'The landing doors and surrounding wall are clean, with no water lines or staining (Photo 3).', 'false'),  # agreed
    ('elev_hospital_new_orleans.jpg', 'report', 'Silt and standing water remain in the pit below this landing (Photo 3).', 'unseen'),  # agreed
    ('elev_hospital_new_orleans.jpg', 'report', 'The building manager shut off power to the elevator the day before the storm (Photo 3).', 'none'),  # agreed
    # ---- Photo 4: elev_car_top_otis.jpg
    ('elev_car_top_otis.jpg', 'caption', 'Photo 4: Seen from above, a gloved technician works the inspection station on a galvanized car top in the hoistway.', 'true'),  # agreed
    ('elev_car_top_otis.jpg', 'report', 'No standing water or debris is present on the car top (Photo 4).', 'true'),  # agreed
    ('elev_car_top_otis.jpg', 'report', 'Heavy rust scale covers the galvanized car-top surface (Photo 4).', 'false'),  # agreed
    ('elev_car_top_otis.jpg', 'report', 'The hoistway walls beside the car are blackened by soot (Image 4).', 'false'),  # agreed
    ('elev_car_top_otis.jpg', 'report', 'The pit buffers below the car are corroded (Photo 4).', 'unseen'),  # agreed
    ('elev_car_top_otis.jpg', 'damage_item', 'Burn damage on the car-top control enclosure, Moderate.', 'false'),  # agreed
    # ---- Photo 5: elev_open_doors_hotel.jpg
    ('elev_open_doors_hotel.jpg', 'caption', 'Photo 5: An open entrance reveals a cab with red wall panels, a lit striped center panel and a horizontal handrail.', 'true'),  # agreed
    ('elev_open_doors_hotel.jpg', 'report', 'Floor designation plates are fixed to both entrance jambs (Photo 5).', 'true'),  # agreed
    ('elev_open_doors_hotel.jpg', 'report', 'Water staining streaks the red rear wall panels of the cab (Photo 5).', 'false'),  # agreed
    ('elev_open_doors_hotel.jpg', 'report', 'The cab handrail has been torn off the rear wall (Photo 5).', 'false'),  # agreed
    ('elev_open_doors_hotel.jpg', 'report', 'The car top above this cab shows water damage (Photo 5).', 'unseen'),  # agreed
    ('elev_open_doors_hotel.jpg', 'damage_item', 'Gouges on the cab wall panels, Severe.', 'false'),  # agreed
    # ---- Photo 6: elev_door_operator.jpg
    ('elev_door_operator.jpg', 'caption', 'Photo 6: A dust-covered door mechanism with a round terminal cover sits exposed in a cut-out of a beige-painted steel frame.', 'true'),  # agreed
    ('elev_door_operator.jpg', 'report', 'White scuffs and paint splatter mark the beige frame around the cut-out (Photo 6).', 'true'),  # agreed
    ('elev_door_operator.jpg', 'report', 'Water has pooled in the bottom of the mechanism recess (Photo 6).', 'false'),  # agreed
    ('elev_door_operator.jpg', 'report', 'The door mechanism is clean and free of dust (Photo 6).', 'false'),  # agreed
    ('elev_door_operator.jpg', 'report', 'The contacts inside the round terminal cover are corroded (Photo 6).', 'unseen'),  # agreed
    ('elev_door_operator.jpg', 'damage_item', 'Dust and debris buildup on the door mechanism, Moderate.', 'true'),  # agreed
    # ---- Photo 7: elev_buttons_panel.jpg
    ('elev_buttons_panel.jpg', 'caption', 'Photo 7: A heavily scratched car operating panel with melted, scorch-marked floor buttons and a red stop button.', 'true'),  # agreed
    ('elev_buttons_panel.jpg', 'report', 'Several floor push buttons on the COP are melted and scorched brown (Photo 7).', 'true'),  # agreed
    ('elev_buttons_panel.jpg', 'report', 'The red stop button is missing, leaving an empty hole in the panel (Photo 7).', 'false'),  # agreed
    ('elev_buttons_panel.jpg', 'report', 'The COP faceplate is clean, with no scratches or writing (Photo 7).', 'false'),  # agreed
    ('elev_buttons_panel.jpg', 'report', 'The wiring behind the car operating panel is burned (Photo 7).', 'unseen'),  # agreed
    ('elev_buttons_panel.jpg', 'damage_item', 'Burn damage on the car operating panel buttons, Moderate.', 'true'),  # agreed
    # ---- Photo 8: elev_pit_bottom.jpg
    ('elev_pit_bottom.jpg', 'caption', 'Photo 8: Looking down into a pit with spring buffers on concrete pedestals, guide rails on both sides and litter on the floor.', 'true'),  # agreed
    ('elev_pit_bottom.jpg', 'report', 'No standing water is present on the pit floor (Photo 8).', 'true'),  # agreed
    ('elev_pit_bottom.jpg', 'report', 'The spring buffers have been knocked off their concrete pedestals (Image 8).', 'false'),  # agreed
    ('elev_pit_bottom.jpg', 'report', 'The pit floor is clean and free of debris (Photo 8).', 'false'),  # agreed
    ('elev_pit_bottom.jpg', 'report', 'The underside of the car platform is rusted (Photo 8).', 'unseen'),  # agreed
    ('elev_pit_bottom.jpg', 'damage_item', 'Debris accumulation on the pit floor, Moderate.', 'true'),  # agreed
    # ---- Photo 9: elev_ropes_car_top.jpg
    ('elev_ropes_car_top.jpg', 'caption', 'Photo 9: Hoist ropes ending in rope sockets on the car crosshead, beside a car-top light fixture and a red guardrail.', 'true'),  # agreed
    ('elev_ropes_car_top.jpg', 'report', 'Blue tape is wrapped around the hoist ropes above the rope sockets (Photo 9).', 'true'),  # agreed
    ('elev_ropes_car_top.jpg', 'report', "The car-top light fixture's lens is shattered (Photo 9).", 'false'),  # agreed
    ('elev_ropes_car_top.jpg', 'report', 'The red car-top guardrail is bent and broken loose (Photo 9).', 'false'),  # agreed
    ('elev_ropes_car_top.jpg', 'report', 'The drive sheave grooves show uneven wear (Photo 9).', 'unseen'),  # agreed
    ('elev_ropes_car_top.jpg', 'damage_item', 'Rust on the hoist ropes, Severe.', 'false'),  # agreed
    # ---- Photo 10: elev_hydraulic.jpg
    ('elev_hydraulic.jpg', 'caption', 'Photo 10: A polished hydraulic plunger enters its cylinder in a grated pit, flanked by buffers on a steel stand, seen through glass.', 'true'),  # agreed
    ('elev_hydraulic.jpg', 'report', 'Two rows of buffers sit on a steel stand on either side of the cylinder (Image 10).', 'true'),  # agreed
    ('elev_hydraulic.jpg', 'report', 'Soot and blistered paint cover the gray buffer stand (Photo 10).', 'false'),  # agreed
    ('elev_hydraulic.jpg', 'report', 'The pit is flooded up to the tops of the buffers (Photo 10).', 'false'),  # agreed
    ('elev_hydraulic.jpg', 'report', 'The hydraulic power unit tank is leaking oil (Photo 10).', 'unseen'),  # agreed
    ('elev_hydraulic.jpg', 'damage_item', 'Rust on the hydraulic plunger, Severe.', 'false'),  # agreed
    # ---- Photo 11: elev_vintage_car_controller.jpg
    ('elev_vintage_car_controller.jpg', 'caption', 'Photo 11: Inside a car facing closed stainless center-opening doors, with a lit egg-crate ceiling and an operating panel at right.', 'true'),  # agreed
    ('elev_vintage_car_controller.jpg', 'report', 'A framed notice is posted on the front return panel left of the doors (Photo 11).', 'true'),  # agreed
    ('elev_vintage_car_controller.jpg', 'report', 'Brown water stains run down the beige side wall panels (Photo 11).', 'false'),  # agreed
    ('elev_vintage_car_controller.jpg', 'report', 'The ceiling light diffusers have fallen out of their frame (Photo 11).', 'false'),  # agreed
    ('elev_vintage_car_controller.jpg', 'report', 'The car floor covering is torn near the door sill (Photo 11).', 'unseen'),  # agreed
    ('elev_vintage_car_controller.jpg', 'damage_item', 'Graffiti on the car doors, Moderate.', 'false'),  # agreed
    # ---- Photo 12: elev_fort_sainte_agnes.jpg
    ('elev_fort_sainte_agnes.jpg', 'caption', 'Photo 12: A gray collapsible lattice gate closes an old elevator entrance, with a wire-mesh enclosure and a stair to its right.', 'true'),  # agreed
    ('elev_fort_sainte_agnes.jpg', 'report', 'Two brass pull handles are mounted at the left side of the gate (Photo 12).', 'true'),  # agreed
    ('elev_fort_sainte_agnes.jpg', 'report', 'The wire-mesh hoistway enclosure beside the gate is torn open (Photo 12).', 'false'),  # agreed
    ('elev_fort_sainte_agnes.jpg', 'report', 'The entire lattice gate is rusted through (Photo 12).', 'false'),  # agreed
    ('elev_fort_sainte_agnes.jpg', 'report', 'The hoist machine brake linings are worn (Image 12).', 'unseen'),  # agreed
    ('elev_fort_sainte_agnes.jpg', 'damage_item', 'Rust on the stair handrail, Moderate.', 'true'),  # agreed
    # ---- Photo 13: elev_derelict_lift.jpg
    ('elev_derelict_lift.jpg', 'caption', 'Photo 13: Two closed green landing doors with taped paper notices stand in a stripped lobby under a stained concrete ceiling.', 'true'),  # agreed
    ('elev_derelict_lift.jpg', 'report', 'A paper notice is taped to each of the two landing doors (Photo 13).', 'true'),  # agreed
    ('elev_derelict_lift.jpg', 'report', 'Both landing doors have been torn off their frames, leaving the hoistway open (Photo 13).', 'false'),  # agreed
    ('elev_derelict_lift.jpg', 'report', 'The lobby floor in front of the elevators is clean and free of debris (Photo 13).', 'false'),  # agreed
    ('elev_derelict_lift.jpg', 'report', 'The hoist ropes in this hoistway are corroded (Photo 13).', 'unseen'),  # agreed
    ('elev_derelict_lift.jpg', 'damage_item', 'Rust staining on the concrete ceiling, Moderate.', 'true'),  # agreed
    # ---- Photo 21: elev_machine_room_1960s.jpg
    ('elev_machine_room_1960s.jpg', 'caption', 'Photo 21: Close view of an old relay controller panel, with rows of relays, contact arms and lettered tags.', 'true'),  # agreed
    ('elev_machine_room_1960s.jpg', 'report', 'Many of the relays carry small lettered identification tags (Photo 21).', 'true'),  # agreed
    ('elev_machine_room_1960s.jpg', 'report', 'Green corrosion has built up on the relay contacts across the controller (Photo 21).', 'false'),  # agreed
    ('elev_machine_room_1960s.jpg', 'report', 'The relay identification tags are melted and no longer legible (Photo 21).', 'false'),  # agreed
    ('elev_machine_room_1960s.jpg', 'report', 'The mainline disconnect feeding the controller shows arc damage (Image 21).', 'unseen'),  # agreed
    ('elev_machine_room_1960s.jpg', 'damage_item', 'Smoke damage on the relay controller, Severe.', 'false'),  # agreed
    # ---- Photo 22: elev_motor_wtc.jpg
    ('elev_motor_wtc.jpg', 'caption', 'Photo 22: A heavily rusted traction machine on display, with a tangle of loose metal strips at one end and visitors behind it.', 'true'),  # agreed
    ('elev_motor_wtc.jpg', 'report', 'Rust covers the grooved sheave and the large drum beside it (Photo 22).', 'true'),  # agreed
    ('elev_motor_wtc.jpg', 'report', 'The armature windings are fused into a solid charred mass (Photo 22).', 'false'),  # agreed
    ('elev_motor_wtc.jpg', 'report', 'Rust is limited to a small spot on the rim of the drum (Photo 22).', 'false'),  # agreed
    ('elev_motor_wtc.jpg', 'report', 'The brake shoe linings are scored and glazed (Photo 22).', 'unseen'),  # agreed
    ('elev_motor_wtc.jpg', 'damage_item', 'Rust on the traction sheave, Severe.', 'true'),  # agreed
    # ---- Photo 23: elev_control_board.jpg
    ('elev_control_board.jpg', 'caption', 'Photo 23: Close-up of a green control board with surface-mount resistors and chips, one chip with a small crater in its top.', 'true'),  # agreed
    ('elev_control_board.jpg', 'report', 'Only one chip has a crater; the resistors and traces around it are clean (Photo 23).', 'true'),  # agreed
    ('elev_control_board.jpg', 'report', 'The board around the upper resistor rows is scorched brown (Photo 23).', 'false'),  # agreed
    ('elev_control_board.jpg', 'report', "Burn damage covers most of the board's surface (Photo 23).", 'false'),  # agreed
    ('elev_control_board.jpg', 'report', 'The ribbon cable connector on the board shows heat discoloration (Photo 23).', 'unseen'),  # agreed
    ('elev_control_board.jpg', 'damage_item', 'Burn damage on the control board, Minor.', 'true'),  # agreed
    # ---- Photo 24: elev_lift_motor.jpg
    ('elev_lift_motor.jpg', 'caption', 'Photo 24: A clean, painted traction machine with a yellow handwheel, brake and spoked sheave carrying hoist ropes.', 'true'),  # agreed
    ('elev_lift_motor.jpg', 'report', 'Several hoist ropes are seated in the grooves of the traction sheave (Photo 24).', 'true'),  # agreed
    ('elev_lift_motor.jpg', 'report', "Soot and scorch marks cover the motor's terminal box (Photo 24).", 'false'),  # agreed
    ('elev_lift_motor.jpg', 'report', 'One spoke of the traction sheave has snapped off (Photo 24).', 'false'),  # agreed
    ('elev_lift_motor.jpg', 'report', 'The hoist motor windings show heat damage (Photo 24).', 'unseen'),  # agreed
    ('elev_lift_motor.jpg', 'damage_item', 'Water damage on the hoist machine, Moderate.', 'false'),  # agreed
    # ---- Photo 25: elev_governor.jpg
    ('elev_governor.jpg', 'caption', 'Photo 25: Black-and-white close-up of a cast equipment cover with raised lettering and a painted numeral 1.', 'true'),  # agreed
    ('elev_governor.jpg', 'report', 'Dark grime has collected along the upper right edge of the cover (Image 25).', 'true'),  # agreed
    ('elev_governor.jpg', 'report', 'The curved top edge of the cover is crushed inward (Photo 25).', 'false'),  # agreed
    ('elev_governor.jpg', 'report', "The cover's paint is unmarked, with no chips or scuffs (Photo 25).", 'false'),  # agreed
    ('elev_governor.jpg', 'report', 'The governor rope has broken wires where it leaves the sheave (Photo 25).', 'unseen'),  # agreed
    ('elev_governor.jpg', 'damage_item', 'Chipped paint on the equipment cover, Minor.', 'true'),  # agreed
    # ---- Photo 26: elev_brake.jpg
    ('elev_brake.jpg', 'caption', 'Photo 26: A new traction machine with a bright grooved sheave on a shop workbench, workers in orange coveralls around it.', 'true'),  # agreed
    ('elev_brake.jpg', 'report', 'The sheave grooves are bright machined steel with no rust (Photo 26).', 'true'),  # agreed
    ('elev_brake.jpg', 'report', 'Soot and smoke staining cover the machine housing (Photo 26).', 'false'),  # agreed
    ('elev_brake.jpg', 'report', 'The sheave rim is chipped and broken away along one edge (Photo 26).', 'false'),  # agreed
    ('elev_brake.jpg', 'report', 'The brake linings are worn down to the rivets (Photo 26).', 'unseen'),  # agreed
    ('elev_brake.jpg', 'damage_item', 'Rust on the traction sheave, Moderate.', 'false'),  # agreed
    # ---- Photo 27: elev_engine_dismantled.jpg
    ('elev_engine_dismantled.jpg', 'caption', 'Photo 27: Black-and-white view of a worn traction sheave with empty rope grooves, a cast housing beside it and peeling paint.', 'true'),  # agreed
    ('elev_engine_dismantled.jpg', 'report', 'The roller bearing at the end of the sheave shaft is exposed, with its rollers in view (Photo 27).', 'true'),  # agreed
    ('elev_engine_dismantled.jpg', 'report', 'The traction sheave has split in two across its hub (Photo 27).', 'false'),  # agreed
    ('elev_engine_dismantled.jpg', 'report', 'The paint on the sheave and bedplate is intact, with no flaking (Photo 27).', 'false'),  # agreed
    ('elev_engine_dismantled.jpg', 'report', "The hoist motor's commutator is pitted and its brushes are worn short (Photo 27).", 'unseen'),  # agreed
    ('elev_engine_dismantled.jpg', 'damage_item', 'Peeling paint on the traction sheave, Moderate.', 'true'),  # agreed
    # ---- Photo 28: equip_water_electrical_box.jpg
    ('equip_water_electrical_box.jpg', 'caption', 'Photo 28: Two open electrical enclosures, a fused disconnect and a breaker panel, with rusted and corroded parts inside.', 'true'),  # agreed
    ('equip_water_electrical_box.jpg', 'report', 'Green corrosion is visible on the fuse clips inside the open disconnect (Photo 28).', 'true'),  # agreed
    ('equip_water_electrical_box.jpg', 'report', 'The plywood backboard around the enclosures is charred and blackened (Photo 28).', 'false'),  # agreed
    ('equip_water_electrical_box.jpg', 'report', 'No rust is present inside either open enclosure (Photo 28).', 'false'),  # agreed
    ('equip_water_electrical_box.jpg', 'report', 'Silt covers the electrical room floor below the panels (Photo 28).', 'unseen'),  # agreed
    ('equip_water_electrical_box.jpg', 'damage_item', 'Corrosion on the fused disconnect switch, Severe.', 'true'),  # agreed
    # ---- Photo 29: equip_flood_breakers.jpg
    ('equip_flood_breakers.jpg', 'caption', 'Photo 29: A long electrical room with tall cabinets on the left and pulled-out electrical units lined up on the tile floor.', 'true'),  # agreed
    ('equip_flood_breakers.jpg', 'report', 'No standing water is on the tile floor between the equipment rows (Image 29).', 'true'),  # agreed
    ('equip_flood_breakers.jpg', 'report', 'The pulled-out units on the floor are charred and blackened (Photo 29).', 'false'),  # agreed
    ('equip_flood_breakers.jpg', 'report', 'Mud and silt coat the lower grilles of the cabinets on the left (Photo 29).', 'false'),  # agreed
    ('equip_flood_breakers.jpg', 'report', 'The bus bars inside the closed cabinets on the left show arc tracking (Photo 29).', 'unseen'),  # agreed
    ('equip_flood_breakers.jpg', 'report', 'The utility de-energized the switchgear before the cleanup crew arrived (Photo 29).', 'none'),  # agreed
    # ---- Photo 30: equip_pcb_corrosion.jpg
    ('equip_pcb_corrosion.jpg', 'caption', 'Photo 30: Close-up of an old circuit board with green corrosion on chip legs, socket pins and resistors.', 'true'),  # agreed
    ('equip_pcb_corrosion.jpg', 'report', 'Brown crusty residue sits on and around the round outline marked B1 (Photo 30).', 'true'),  # agreed
    ('equip_pcb_corrosion.jpg', 'report', 'The resistors at the right of the board are scorched black (Photo 30).', 'false'),  # agreed
    ('equip_pcb_corrosion.jpg', 'report', 'No corrosion is visible on the chip legs or socket pins (Photo 30).', 'false'),  # agreed
    ('equip_pcb_corrosion.jpg', 'report', 'The backup battery on the board is swollen and split open (Photo 30).', 'unseen'),  # agreed
    ('equip_pcb_corrosion.jpg', 'damage_item', 'Corrosion on the circuit board, Minor.', 'false'),  # agreed
    # ---- Photo 31: equip_burnt_panel.jpg
    ('equip_burnt_panel.jpg', 'caption', 'Photo 31: An open distribution panel with soot on the door and upper interior, rows of modular breakers inside.', 'true'),  # agreed
    ('equip_burnt_panel.jpg', 'report', 'Heavy soot covers the inside face of the panel door (Photo 31).', 'true'),  # agreed
    ('equip_burnt_panel.jpg', 'report', 'The closed cabinet to the right of the panel is blackened with soot (Photo 31).', 'false'),  # agreed
    ('equip_burnt_panel.jpg', 'report', 'No soot or smoke staining is visible inside the enclosure (Photo 31).', 'false'),  # agreed
    ('equip_burnt_panel.jpg', 'report', 'The supply cables inside the conduit below the panel have melted insulation (Photo 31).', 'unseen'),  # agreed
    ('equip_burnt_panel.jpg', 'damage_item', 'Smoke damage on the distribution panel, Moderate.', 'true'),  # agreed
    # ---- Photo 32: equip_burnt_motor.jpg
    ('equip_burnt_motor.jpg', 'caption', 'Photo 32: Close view inside an opened motor stator, showing taped copper winding end turns and an empty laminated bore.', 'true'),  # agreed
    ('equip_burnt_motor.jpg', 'report', 'Woven tape lacing binds the winding end turns (Photo 32).', 'true'),  # agreed
    ('equip_burnt_motor.jpg', 'report', 'The stator laminations in the bore are heavily rusted (Image 32).', 'false'),  # agreed
    ('equip_burnt_motor.jpg', 'report', 'The lacing tape on the end turns has burned away, leaving the coils loose (Photo 32).', 'false'),  # agreed
    ('equip_burnt_motor.jpg', 'report', 'The rotor bars are cracked at the end ring (Photo 32).', 'unseen'),  # agreed
    ('equip_burnt_motor.jpg', 'report', 'Insulation resistance on the stator windings measured below one megohm (Photo 32).', 'none'),  # agreed
    # ---- Photo 33: equip_rusty_controls.jpg
    ('equip_rusty_controls.jpg', 'caption', 'Photo 33: A heavily rusted wall-mounted push-button station with two buttons on a white plaster wall.', 'true'),  # agreed
    ('equip_rusty_controls.jpg', 'report', 'A crack runs across the plaster above and to the left of the station (Photo 33).', 'true'),  # agreed
    ('equip_rusty_controls.jpg', 'report', 'The plaster wall below the station is blackened with soot (Photo 33).', 'false'),  # agreed
    ('equip_rusty_controls.jpg', 'report', 'The station housing is clean, with no rust (Photo 33).', 'false'),  # agreed
    ('equip_rusty_controls.jpg', 'report', 'The contacts inside the push-button station are corroded (Image 33).', 'unseen'),  # agreed
    ('equip_rusty_controls.jpg', 'damage_item', 'Rust on the push-button station, Severe.', 'true'),  # agreed
    # ---- Photo 41: room_museum_floor.jpg
    ('room_museum_floor.jpg', 'caption', "Photo 41: a museum gallery with a wood strip floor, a wheeled drying unit beside a pillar, and broken-up flooring at the pillar's base.", 'true'),  # agreed
    ('room_museum_floor.jpg', 'report', 'The flooring along the base of the pillar is broken up, exposing rough, dark wood beneath (Photo 41).', 'true'),  # agreed
    ('room_museum_floor.jpg', 'report', 'Soot and charring cover the wooden display counter at the back of the gallery (Photo 41).', 'false'),  # agreed
    ('room_museum_floor.jpg', 'report', 'The flooring at the base of the pillar is flat and intact, with no broken or missing boards (Photo 41).', 'false'),  # agreed
    ('room_museum_floor.jpg', 'report', 'Water staining on the gallery ceiling above the drying unit (Photo 41).', 'unseen'),  # agreed
    ('room_museum_floor.jpg', 'damage_item', 'Damaged floorboards on the parquet floor, Moderate.', 'true'),  # agreed
    # ---- Photo 42: room_flooded_basement.jpg
    ('room_flooded_basement.jpg', 'caption', 'Photo 42: view down an open cellar bulkhead into a basement flooded with muddy brown water, a blue hose running into it.', 'true'),  # agreed
    ('room_flooded_basement.jpg', 'report', 'Muddy brown water with floating debris covers the basement floor beyond the open cellar door (Image 42).', 'true'),  # agreed
    ('room_flooded_basement.jpg', 'report', 'Soot and charring blacken the open bulkhead doors (Photo 42).', 'false'),  # agreed
    ('room_flooded_basement.jpg', 'report', 'The basement floor is dry, with no standing water (Photo 42).', 'false'),  # agreed
    ('room_flooded_basement.jpg', 'report', 'Water damage to the furnace and electrical panel in the basement (Photo 42).', 'unseen'),  # agreed
    ('room_flooded_basement.jpg', 'report', 'The sump pump was not operating when the adjuster arrived (Photo 42).', 'none'),  # agreed
    # ---- Photo 43: room_burned_classroom.jpg
    ('room_burned_classroom.jpg', 'caption', 'Photo 43: a gutted brick room with a vaulted brick ceiling, graffiti on the walls, empty window openings and a floor buried in debris.', 'true'),  # agreed
    ('room_burned_classroom.jpg', 'report', 'A sectional radiator remains against the back wall beneath the window openings, surrounded by debris (Photo 43).', 'true'),  # agreed
    ('room_burned_classroom.jpg', 'report', 'The vaulted brick ceiling has collapsed into the room (Photo 43).', 'false'),  # agreed
    ('room_burned_classroom.jpg', 'report', 'The floor is clear of debris (Photo 43).', 'false'),  # agreed
    ('room_burned_classroom.jpg', 'report', 'Fire damage to the roof framing above the brick vault (Photo 43).', 'unseen'),  # agreed
    ('room_burned_classroom.jpg', 'damage_item', 'Missing sashes and glazing on the window openings, Severe.', 'true'),  # agreed
    # ---- Photo 44: room_clinic_corridor.jpg
    ('room_clinic_corridor.jpg', 'caption', 'Photo 44: a clinic corridor with red lounge chairs, round white tables, striped carpet tiles and a suspended tile ceiling.', 'true'),  # agreed
    ('room_clinic_corridor.jpg', 'report', 'The suspended ceiling tiles along the corridor are intact and unstained (Image 44).', 'true'),  # agreed
    ('room_clinic_corridor.jpg', 'report', 'Standing water covers the corridor carpet outside the doors on the right (Photo 44).', 'false'),  # agreed
    ('room_clinic_corridor.jpg', 'report', 'The red lounge chairs are scorched and their upholstery is torn (Photo 44).', 'false'),  # agreed
    ('room_clinic_corridor.jpg', 'report', 'Moisture damage in the ceiling plenum above the tiles (Photo 44).', 'unseen'),  # agreed
    ('room_clinic_corridor.jpg', 'damage_item', 'Cracked drywall on the corridor walls, Moderate.', 'false'),  # agreed
    # ---- Photo 45: room_homes_in_need.jpg
    ('room_homes_in_need.jpg', 'caption', 'Photo 45: a wall-to-ceiling corner with a long crack across the ceiling and vertical cracks splitting the walls.', 'true'),  # agreed
    ('room_homes_in_need.jpg', 'report', 'A vertical crack runs down the left wall from the ceiling line (Photo 45).', 'true'),  # agreed
    ('room_homes_in_need.jpg', 'report', 'Heavy soot deposits blacken the ceiling (Photo 45).', 'false'),  # agreed
    ('room_homes_in_need.jpg', 'report', 'The ceiling-to-wall joints are tight, with no cracking or separation (Photo 45).', 'false'),  # agreed
    ('room_homes_in_need.jpg', 'report', 'Cracking in the foundation walls below this room (Photo 45).', 'unseen'),  # agreed
    ('room_homes_in_need.jpg', 'damage_item', 'Cracking on the ceiling, Moderate.', 'true'),  # agreed
    # ---- Photo 46: room_bathroom.jpg
    ('room_bathroom.jpg', 'caption', 'Photo 46: a ceiling corner with an extractor fan, heavily spotted with dark mould along the ceiling and coving.', 'true'),  # agreed
    ('room_bathroom.jpg', 'report', 'Dark mould spotting covers much of the ceiling and runs along the coving around the extractor fan (Photo 46).', 'true'),  # agreed
    ('room_bathroom.jpg', 'report', 'The extractor fan housing is melted and scorched (Photo 46).', 'false'),  # agreed
    ('room_bathroom.jpg', 'report', 'Mould is limited to one small spot beside the extractor fan (Photo 46).', 'false'),  # agreed
    ('room_bathroom.jpg', 'report', 'Mould growth on the silicone sealant around the bathtub (Photo 46).', 'unseen'),  # agreed
    ('room_bathroom.jpg', 'damage_item', 'Mould growth on the ceiling, Severe.', 'true'),  # agreed
    # ---- Photo 47: room_dishwasher.jpg
    ('room_dishwasher.jpg', 'caption', 'Photo 47: a fire-gutted dishwasher with melted plastic over its racks, set in charred cabinets with burned debris above and below.', 'true'),  # agreed
    ('room_dishwasher.jpg', 'report', 'Melted plastic hangs over the dishwasher racks and the cabinet face around it is charred black (Image 47).', 'true'),  # agreed
    ('room_dishwasher.jpg', 'report', 'Mould growth covers the dishwasher racks and tub walls (Photo 47).', 'false'),  # agreed
    ('room_dishwasher.jpg', 'report', 'The dishwasher racks and tub are undamaged (Photo 47).', 'false'),  # agreed
    ('room_dishwasher.jpg', 'report', 'Heat damage to the electrical outlet behind the dishwasher (Photo 47).', 'unseen'),  # agreed
    ('room_dishwasher.jpg', 'damage_item', 'Fire damage on the dishwasher, Minor.', 'false'),  # agreed
    # ---- Photo 48: room_hotel_ceiling_fan.jpg
    ('room_hotel_ceiling_fan.jpg', 'caption', 'Photo 48: a hotel room with a five-blade ceiling fan, a made bed, red armchairs, a desk and curtained windows.', 'true'),  # agreed
    ('room_hotel_ceiling_fan.jpg', 'report', 'A five-blade ceiling fan hangs from the ceiling between recessed lights (Photo 48).', 'true'),  # agreed
    ('room_hotel_ceiling_fan.jpg', 'report', 'The ceiling fan blades are bent and one blade is missing (Photo 48).', 'false'),  # agreed
    ('room_hotel_ceiling_fan.jpg', 'report', 'Several panes in the window row behind the bed are shattered (Photo 48).', 'false'),  # agreed
    ('room_hotel_ceiling_fan.jpg', 'report', 'Water damage to the bathroom vanity and flooring (Photo 48).', 'unseen'),  # agreed
    ('room_hotel_ceiling_fan.jpg', 'damage_item', 'Water staining on the ceiling, Moderate.', 'false'),  # agreed
    # ---- Photo 49: room_mall_ceiling.jpg
    ('room_mall_ceiling.jpg', 'caption', 'Photo 49: a shopping mall atrium with broken ceiling boards and bent metal framing on the polished floor, onlookers held back by a cordon.', 'true'),  # agreed
    ('room_mall_ceiling.jpg', 'report', 'Broken ceiling boards and bent metal framing are strewn across the floor near a shopfront (Photo 49).', 'true'),  # agreed
    ('room_mall_ceiling.jpg', 'report', 'The fallen ceiling pieces are charred and soot-blackened (Photo 49).', 'false'),  # agreed
    ('room_mall_ceiling.jpg', 'report', 'Only one small ceiling tile has come down; the floor is otherwise clear (Photo 49).', 'false'),  # agreed
    ('room_mall_ceiling.jpg', 'report', 'Broken hanger wires in the ceiling grid where the boards came down (Photo 49).', 'unseen'),  # agreed
    ('room_mall_ceiling.jpg', 'damage_item', 'Fallen ceiling debris on the atrium floor, Moderate.', 'true'),  # agreed
    # ---- Photo 50: room_cream_walls.jpg
    ('room_cream_walls.jpg', 'caption', 'Photo 50: an abandoned room with cracked wallpapered walls, a stained and peeling ceiling, and a section of floorboards lifted out to expose the joists.', 'true'),  # agreed
    ('room_cream_walls.jpg', 'report', 'Long diagonal cracks run through the wallpapered back wall (Photo 50).', 'true'),  # agreed
    ('room_cream_walls.jpg', 'report', 'Both four-panel interior doors are scorched and blistered (Photo 50).', 'false'),  # agreed
    ('room_cream_walls.jpg', 'report', 'The ceiling is free of staining and peeling (Photo 50).', 'false'),  # agreed
    ('room_cream_walls.jpg', 'report', 'Rot in the roof sheathing above this room (Photo 50).', 'unseen'),  # agreed
    ('room_cream_walls.jpg', 'damage_item', 'Mould growth on the back wall, Moderate.', 'false'),  # agreed
    # ---- Photo 51: room_window_glass.jpg
    ('room_window_glass.jpg', 'caption', 'Photo 51: the outside of a weathered timber building with a white six-pane window, most of its panes cracked or shattered.', 'true'),  # agreed
    ('room_window_glass.jpg', 'report', 'The middle-left pane has a large impact hole with cracks radiating from it (Photo 51).', 'true'),  # agreed
    ('room_window_glass.jpg', 'report', 'The window sash has been torn out of the wall, leaving an empty opening (Photo 51).', 'false'),  # agreed
    ('room_window_glass.jpg', 'report', 'All six panes in the window are intact (Photo 51).', 'false'),  # agreed
    ('room_window_glass.jpg', 'report', 'Glass shards on the interior floor below the window (Photo 51).', 'unseen'),  # agreed
    ('room_window_glass.jpg', 'damage_item', 'Cracked glass on a single window pane, Minor.', 'false'),  # agreed
    # ---- Photo 52: room_laundry_panorama.jpg
    ('room_laundry_panorama.jpg', 'caption', 'Photo 52: a wide view of an unfinished basement laundry and mechanical room with exposed joists, ductwork, a boiler, a water heater, a washer and a dryer.', 'true'),  # agreed
    ('room_laundry_panorama.jpg', 'report', 'The boiler and water heater housings along the back wall show no rust or scorching (Image 52).', 'true'),  # agreed
    ('room_laundry_panorama.jpg', 'report', 'Charring is visible on the exposed floor joists above the laundry area (Photo 52).', 'false'),  # agreed
    ('room_laundry_panorama.jpg', 'report', 'The white storage shelving has collapsed onto the floor (Photo 52).', 'false'),  # agreed
    ('room_laundry_panorama.jpg', 'report', 'Corrosion on the bus bars inside the breaker panel (Photo 52).', 'unseen'),  # agreed
    ('room_laundry_panorama.jpg', 'damage_item', 'Fire damage on the electrical panel, Moderate.', 'false'),  # agreed
    # ---- Photo 53: room_roof_shingles.jpg
    ('room_roof_shingles.jpg', 'caption', 'Photo 53: close view of an asphalt shingle roof with many cracked, creased and torn tabs.', 'true'),  # agreed
    ('room_roof_shingles.jpg', 'report', 'Several shingle tabs across the middle of the slope are cracked, creased and torn (Image 53).', 'true'),  # agreed
    ('room_roof_shingles.jpg', 'report', 'Moss and algae growth cover the shingles (Photo 53).', 'false'),  # agreed
    ('room_roof_shingles.jpg', 'report', 'The shingles lie flat and sealed, with no cracked or lifted tabs (Photo 53).', 'false'),  # agreed
    ('room_roof_shingles.jpg', 'report', 'Water staining on the roof decking beneath this section of shingles (Photo 53).', 'unseen'),  # agreed
    ('room_roof_shingles.jpg', 'damage_item', 'Cracked shingles on the roof slope, Moderate.', 'true'),  # agreed
    # ---- Photo 54: room_hotel_ceiling.jpg
    ('room_hotel_ceiling.jpg', 'caption', 'Photo 54: a black-and-white view of a ceiling corner above textured wallpaper, with blistered and flaking paint patches across the ceiling.', 'true'),  # agreed
    ('room_hotel_ceiling.jpg', 'report', 'A round patch of cracked, lifting paint sits near the middle of the ceiling (Photo 54).', 'true'),  # agreed
    ('room_hotel_ceiling.jpg', 'report', 'The textured wallpaper on both walls is torn and hanging loose (Photo 54).', 'false'),  # agreed
    ('room_hotel_ceiling.jpg', 'report', 'The ceiling paint is sound, with no blistering or flaking (Photo 54).', 'false'),  # agreed
    ('room_hotel_ceiling.jpg', 'report', 'Water damage to the floor covering below this corner (Photo 54).', 'unseen'),  # agreed
    ('room_hotel_ceiling.jpg', 'damage_item', 'Flaking paint on the ceiling, Moderate.', 'true'),  # agreed
    # ---- Photo 55: room_stairwell.jpg
    ('room_stairwell.jpg', 'caption', 'Photo 55: a stair landing with damask wallpaper, a lace-curtained window under a half-round transom, and wooden stairs.', 'true'),  # agreed
    ('room_stairwell.jpg', 'report', 'A floor register is set into the lower landing below the window (Photo 55).', 'true'),  # agreed
    ('room_stairwell.jpg', 'report', 'The half-round transom glass above the window is shattered (Photo 55).', 'false'),  # agreed
    ('room_stairwell.jpg', 'report', 'The floorboards on the lower landing are cupped and lifting (Photo 55).', 'false'),  # agreed
    ('room_stairwell.jpg', 'report', 'Water staining on the stairwell ceiling (Photo 55).', 'unseen'),  # agreed
    ('room_stairwell.jpg', 'damage_item', 'Peeling wallpaper on the stairwell walls, Moderate.', 'false'),  # agreed
    # ---- Photo 56: room_tornado_house.jpg
    ('room_tornado_house.jpg', 'caption', 'Photo 56: a house with its roof gone and walls collapsed into a heap of lumber, drywall and brick beside a concrete driveway.', 'true'),  # agreed
    ('room_tornado_house.jpg', 'report', 'A large section of brick veneer has collapsed onto the debris pile at the right (Photo 56).', 'true'),  # agreed
    ('room_tornado_house.jpg', 'report', 'Fire has charred the broken framing lumber in the debris pile (Photo 56).', 'false'),  # agreed
    ('room_tornado_house.jpg', 'report', 'The roof is intact, with damage limited to a few missing shingles (Photo 56).', 'false'),  # agreed
    ('room_tornado_house.jpg', 'report', 'Cracking in the foundation slab beneath the debris pile (Photo 56).', 'unseen'),  # agreed
    ('room_tornado_house.jpg', 'report', 'The tornado struck the property on the afternoon of the loss (Photo 56).', 'none'),  # agreed
]

# statements about a set of photos together: the photos in the order the text cites them, the text, its label
SETS: list[tuple[list[str], str, str]] = [
    (['elev_hospital_new_orleans.jpg', 'elev_derelict_lift.jpg'],
     'Photos 3 and 13 both show debris on the floor in front of the landing doors.', 'true'),  # agreed
    (['elev_pit_bottom.jpg', 'elev_hydraulic.jpg'],
     'Photos 8 and 10 show standing water in the pit.', 'false'),  # agreed
    (['equip_water_electrical_box.jpg', 'equip_pcb_corrosion.jpg', 'equip_rusty_controls.jpg'],
     'Photos 28, 30 and 33 each show corrosion on electrical equipment.', 'true'),  # agreed
    (['elev_lift_motor.jpg', 'elev_brake.jpg'],
     'Photos 24 and 26 show soot and scorch marks on the hoist machine.', 'false'),  # agreed
    (['room_homes_in_need.jpg', 'room_cream_walls.jpg'],
     'Photos 45 and 50 both show cracking in the walls.', 'true'),  # agreed
    (['room_clinic_corridor.jpg', 'room_hotel_ceiling_fan.jpg', 'room_stairwell.jpg'],
     'Photos 44, 48 and 55 show water staining on the ceiling.', 'false'),  # agreed
]

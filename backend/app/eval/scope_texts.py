"""Texts for the whole-item scope check (scope-v1, EVD.scope_photo), 1 Dec 2026.

Each text states an amount of work or damage on an item (a door, window, sign, fixture, cabinet, appliance or piece of
equipment, plumbing fixture, shelving): a lot (replace, R&R, the entire item, most of it, severe) or a little (repair,
patch, touch-up, a small area, minor). Its label says what the photo of that item shows (docs/scope_v1/prereg.md):
- "smaller": the photo shows the whole item, and clearly less damage on it than the text asks for;
- "larger": the photo shows the whole item, and clearly more damage on it than the text says;
- "fits": the photo shows the whole item, and its damage agrees with the amount the text states;
- "unseen": the photo cannot settle it (the item is not in frame, only part of it is, or it is too small to judge).
Sets: dev = photos of app.eval.photo_texts (the claims-v2 tuning photos; the thresholds are fitted here), test = the
30 Nov photos (app.eval.photo_texts_test), scope = the 1 Dec photos (app.eval.photo_texts_scope); test and scope are
held out and scored once. Photos with none of the items carry one text about an item not in frame (unseen).
Agents labelled each text independently of the tool: a writer who looked at the photo and wrote the text with its
label; a blind labeller who saw only the photos and the texts, shuffled under random ids, never a label; and a decider
for each disagreement (the two labels unnamed: pick one, or drop the text); then an audit of every decision against
the rules, which changed the ones that did not follow them on what the photo shows. The comment on each line says how
its label was settled. No text comes from a real claim.

Texts: 181 (smaller 50, larger 24, fits 79, unseen 28); by set: dev 51, test 48, scope 82;
settled: agreed 171, decided 7, audited 3; dropped 5.
"""
from __future__ import annotations

# photo -> (folder, what it shows)
PHOTOS: dict[str, tuple[str, str]] = {
    'door_school_nepal.jpg': ('photos_scope', 'Wooden-framed door clad in metal sheet with a large hole in the upper panel and torn middle and lower panels'),
    'door_church_new_orleans.jpg': ('photos_scope', 'Steel door heavily rusted with drip streaks, corroded bottom edge and a door closer at the top'),
    'door_double_saint_louis.jpg': ('photos_scope', 'Pair of rusted steel doors in a cracked wall, chained and padlocked, with graffiti'),
    'door_school_kenya.jpg': ('photos_scope', 'Close view of blue-painted plank door with wide gaps between boards, chipped paint and a diagonal brace behind'),
    'door_church_tyrvaa.jpg': ('photos_scope', 'Wooden door planks charred black by fire, standing on a display stand inside a stone church'),
    'door_garage_geograph.jpg': ('photos_scope', 'White-painted wooden double doors in a brick wall, paint flaking heavily on the lower half'),
    'window_bars_castelazo.jpg': ('photos_scope', 'Window behind rusty iron bars with shattered glass and several round holes'),
    'window_industrial_brick.jpg': ('photos_scope', 'Large industrial steel-frame window in a brick wall, most panes broken and frame bars bent'),
    'window_yellow_frame_portugal.jpg': ('photos_scope', 'Wooden casement window in a yellow stone surround with most glass missing and one broken remnant'),
    'sign_mining_park.jpg': ('photos_scope', 'Roadside sign panel on two posts with many round holes with rust halos and rust spots'),
    'sign_caution_cliffs.jpg': ('photos_scope', 'White caution sign on a post with a piece broken off its left edge, some text missing'),
    'urinal_kharkov.jpg': ('photos_scope', 'Wall-mounted urinal bowl on white tiles with a broken section of the rim on the left, rusty trap below'),
    'toilets_abandoned_spain.jpg': ('photos_scope', 'Two floor toilets with broken rims, one with a large hole at the rear, on a dusty floor with rubble'),
    'sink_wall_lek.jpg': ('photos_scope', 'Wall-hung sink with right side broken away, trap below, ceramic pieces on the floor'),
    'light_fixture_floor.jpg': ('photos_scope', 'Three-bulb light fixture lying on a bamboo mat with all glass shades shattered and shards around it'),
    'bookcase_new_orleans.jpg': ('photos_scope', 'Stacked glass-front bookcase with mud staining on the lower sections, two glass doors tilted open, mud on wall and floor'),
    'refrigerator_biloxi.jpg': ('photos_scope', 'Refrigerator broken apart on the ground by a chain-link fence, shelves and liners with muddy food containers and bottles spilled around'),
    'window_louvre_puerto_rico.jpg': ('photos_scope', 'Aluminum louvered window, left sash with bent blades and broken lower blades, right sash intact'),
    'window_bars_brussels.jpg': ('photos_scope', 'Dusty window behind scaffold poles with a broken area in the lower part of the left pane'),
    'sign_roadwork_ground.jpg': ('photos_scope', 'Road-work warning sign set into asphalt, scratched and chipped, split along the lower edge'),
    'door_blue_yellow_wall.jpg': ('photos_scope', 'Light blue wooden front door numbered 38 in a yellow wall, paint peeling in patches'),
    'door_apartment_orange.jpg': ('photos_scope', 'Close view of orange door near the lock side with a hole beside the knob, cracked paint and scratches'),
    'window_double_pane.jpg': ('photos_scope', 'Part of a window with a cracked pane showing radial cracks around an impact point'),
    'window_shutters_verona.jpg': ('photos_scope', 'Closed weathered blue-grey wooden shutters with iron hinge straps in a stone frame with hairline cracks'),
    'door_green_sydney.jpg': ('photos_scope', 'Green riveted steel double door in a stucco wall with scattered rust spots and flaking paint'),
    'door_green_portugal.jpg': ('photos_scope', 'Green wooden double door in a granite frame with ironwork above, paint peeled off large areas'),
    'door_cottage_kencot.jpg': ('photos_scope', 'Grey-painted plank door with iron straps in a stone wall, paint cracked and flaking, door intact'),
    'sink_art_school.jpg': ('photos_scope', 'Wall-mounted sink with flaked paint and plaster debris in the basin, peeling wall paint and a rusty soap dispenser'),
    'door_gallery_tiberias.jpg': ('photos_scope', 'Arched steel-framed glazed door with many broken glass panes, plants in front'),
    'door_arched_geograph.jpg': ('photos_scope', 'Arched wooden church door in stone, green paint peeling and lower half darkened, with scrawled message and ironwork'),
    'door_milan.jpg': ('photos_scope', 'Weathered wooden door in a crumbling plaster wall with red steps, paint worn off in patches'),
    'door_greenhouse.jpg': ('photos_scope', 'Grey metal door with a window in a greenhouse wall, light rust at the window frame edges, otherwise sound'),
    'door_fire_station.jpg': ('photos_scope', 'Red wooden double doors with white grille transom in a black brick arch, paint chipped at the lower edges'),
    'sign_falling_rock.jpg': ('photos_scope', 'Rockfall warning sign on an orange post with chipped red border paint, mountain background'),
    'sink_public_toilet.jpg': ('photos_scope', 'Automated public washbasin unit in speckled composite with grate, trash slot and grab rails, grimy surfaces'),
    'toilet_sloan.jpg': ('photos_scope', 'Clean wall-hung toilet with open-front seat and chrome flush valve on a tiled wall, no visible damage'),
    'sink_casa_loma.jpg': ('photos_scope', 'Porcelain console sink on two turned legs against a marble wall with faucet, taps and glass shelf; fine glaze crazing, intact'),
    'light_recessed_cfl.jpg': ('photos_scope', 'Round recessed ceiling light with cross-bar trim and a lit compact fluorescent bulb, no visible damage'),
    'light_recessed_u.jpg': ('photos_scope', 'Recessed ceiling light panel with aluminum louver grid and U-shaped fluorescent tubes, intact'),
    'cupboard_malbork.jpg': ('photos_scope', 'Dark wood dish rack and sliding-door cupboard against a brick wall holding pottery, intact'),
    'washer_arcelik.jpg': ('photos_scope', 'White front-loading washing machine, clear door and control panel intact, no visible damage'),
    'cabinets_kitchen_nj.jpg': ('photos_scope', 'Maple kitchen cabinets with glass-front upper doors, granite counter, double sink and stainless drawer, no visible damage'),
    'clean_elevator_door.jpg': ('photos_triage', 'Closed stainless elevator doors in a marble frame, clean and undamaged'),
    'clean_lift_doors_logo.jpg': ('photos_triage', 'Closed brushed-steel elevator doors with OXO logo, clean'),
    'clean_elevator_car_panel.jpg': ('photos_triage', 'Elevator car operating panel in steel, intact, with handrail'),
    'clean_elevator_buttons.jpg': ('photos_triage', 'Elevator button panel with many floor buttons, light scratches, cropped top and bottom'),
    'clean_elevator_certificate.jpg': ('photos_triage', 'Framed elevator certificate in a steel frame, clean'),
    'clean_lift_lobby_sign.jpg': ('photos_triage', 'Metal number signs 40 and 33 mounted on a marble wall, clean'),
    'clean_breaker_panel.jpg': ('photos_triage', 'Open grey breaker panel with labelled breakers, undamaged'),
    'clean_meter_cabinet.jpg': ('photos_triage', 'Outdoor white electrical cabinet by a street, slightly dirty'),
    'clean_nameplate.jpg': ('photos_triage', 'Black equipment data plate with text screwed to a white cabinet, intact'),
    'clean_drop_ceiling_vent.jpg': ('photos_triage', 'Soot-grey ceiling air diffuser next to a light panel'),
    'clean_drop_ceiling_lights.jpg': ('photos_triage', 'Lit recessed ceiling light fixture with air diffuser beside it'),
    'clean_door_203.jpg': ('photos_triage', 'Closed painted interior wood door with transom window and number plate'),
    'clean_doors_2056.jpg': ('photos_triage', 'Entrance with a red door, beveled leaded sidelights and transom'),
    'clean_house_number.jpg': ('photos_triage', 'Blue street number sign on a white stucco wall, undamaged'),
    'clean_plaque.jpg': ('photos_triage', 'Dark commemorative plaque on a stone wall, intact'),
    'clean_school_hallway.jpg': ('photos_triage', 'School hallway with white interior doors and a roller shutter, clean'),
    'clean_hotel_lobby.jpg': ('photos_triage', 'Lobby with a chandelier, console tables and framed pictures, undamaged'),
    'damage_broken_window.jpg': ('photos_triage', 'Close-up of a broken glass pane with jagged edges in a flaking frame'),
    'damage_shattered_glass.jpg': ('photos_triage', 'Glass pane crazed into small fragments across the whole view'),
    'damage_burnt_interior.jpg': ('photos_triage', 'Burnt room with a soot-marked tiled stove, charred beams'),
    'damage_window_corner_mould.jpg': ('photos_triage', 'Mold-spotted wall corner with an outlet and a window cut off at top right'),
    'damage_ceiling_mould.jpg': ('photos_triage', 'Room with a ceiling fan and globe light over a heavily stained ceiling'),
    'damage_store_ceiling_stain.jpg': ('photos_triage', 'Water-stained mold ceiling corner above a clothing rail, rail cropped'),
    'navy_flooded_storage_room.jpg': ('photos_src', 'Flooded, muddy room with stacked rack-mounted computer units and a printer'),
    'elev_car_between_floors.jpg': ('photos_claims', 'Old elevator with graffiti, a poster and a half-open door, dark'),
    'elev_hospital_new_orleans.jpg': ('photos_claims', 'Closed elevator doors with mud staining and a flood line'),
    'elev_open_doors_hotel.jpg': ('photos_claims', 'Inside a red elevator car with a bright handrail and lit panel'),
    'elev_door_operator.jpg': ('photos_claims', 'Dusty elevator door-lock equipment box inside a cut-out in a door'),
    'elev_buttons_panel.jpg': ('photos_claims', 'Very worn elevator button panel with scratches, stickers and burnt buttons'),
    'elev_vintage_car_controller.jpg': ('photos_claims', 'Elevator car interior with ceiling light panels, doors and button panel'),
    'elev_fort_sainte_agnes.jpg': ('photos_claims', 'Old grey steel collapsible lift gate, painted and intact'),
    'elev_derelict_lift.jpg': ('photos_claims', 'Two closed green elevator doors in a bare, derelict lobby'),
    'elev_machine_room_1960s.jpg': ('photos_claims', 'Close-up of rows of relay switches on a dark equipment rack, cropped'),
    'elev_motor_wtc.jpg': ('photos_claims', 'Museum piece: twisted hoist drum with frayed steel strands, cut off at edges'),
    'elev_control_board.jpg': ('photos_claims', 'Macro of a circuit board with a burn hole in a chip'),
    'elev_lift_motor.jpg': ('photos_claims', 'Elevator machine-room traction motor with yellow wheels, clean and intact'),
    'elev_brake.jpg': ('photos_claims', 'New traction machine on a workbench with technicians working on it'),
    'equip_water_electrical_box.jpg': ('photos_claims', 'Two open rusty electrical switch cabinets with aged wiring'),
    'equip_flood_breakers.jpg': ('photos_claims', 'Electrical switchgear room with drawers pulled out onto the floor'),
    'equip_burnt_panel.jpg': ('photos_claims', 'Open grey electrical cabinet with soot on the inside of doors and breakers intact'),
    'equip_burnt_motor.jpg': ('photos_claims', 'Close-up inside an electric motor: copper windings and stator slots'),
    'equip_rusty_controls.jpg': ('photos_claims', 'Old wall-mounted push-button switch box, rusted over most of its casing'),
    'room_dishwasher.jpg': ('photos_claims', 'Burnt kitchen with a fire-ravaged dishwasher, melted plastic and charred cabinets'),
    'room_hotel_ceiling_fan.jpg': ('photos_claims', 'Bedroom with a black ceiling fan, windows, TV and a door'),
    'room_window_glass.jpg': ('photos_claims', 'Wooden house window with 6 panes: 2 cracked or broken, 1 boarded, 3 intact'),
    'room_laundry_panorama.jpg': ('photos_claims', 'Basement with a white plastic shelf unit, panel, water heater, boiler and laundry'),
    'room_stairwell.jpg': ('photos_claims', 'Staircase landing window with arched transom and lace curtain, undamaged'),
    'damage_brick_crack.jpg': ('photos_triage', 'Cracked red brick wall under a coping'),
    'damage_collapsed_ceiling.jpg': ('photos_triage', 'Bedroom with a collapsed ceiling, dresser, computer and a person'),
    'ceiling_sheetrock_peeling.jpg': ('photos_src', 'Close-up of peeling paint patches on a ceiling'),
    'clean_shingle_roof.jpg': ('photos_triage', 'Close-up of asphalt roof shingles with pine needles'),
    'room_bathroom.jpg': ('photos_claims', 'Ceiling corner with mold and a white exhaust fan'),
    'room_flooded_basement.jpg': ('photos_claims', 'Flooded basement entrance with muddy water and an open wood door'),
    'room_roof_shingles.jpg': ('photos_claims', 'Worn and curling asphalt roof shingles'),
    'room_homes_in_need.jpg': ('photos_claims', 'Corner of a wall and ceiling with thin cracks'),
}

# (photo, set, kind, text, label)
TEXTS: list[tuple[str, str, str, str, str]] = [
    # ---- P61 (scope): door_school_nepal.jpg
    ('door_school_nepal.jpg', 'scope', 'estimate_line', 'R&R Door - wood frame with metal cladding', 'fits'),  # agreed
    ('door_school_nepal.jpg', 'scope', 'report', 'Repair - patch the small hole in the upper door panel and touch up (Photo 61).', 'larger'),  # agreed
    # ---- P62 (scope): door_church_new_orleans.jpg
    ('door_church_new_orleans.jpg', 'scope', 'estimate_line', 'R&R Steel door - 3\' x 6\'8", with closer reset', 'fits'),  # agreed
    ('door_church_new_orleans.jpg', 'scope', 'report', 'The door has minor surface rust in one small area and needs a spot touch-up only (Photo 62).', 'larger'),  # agreed
    # ---- P63 (scope): door_double_saint_louis.jpg
    ('door_double_saint_louis.jpg', 'scope', 'estimate_line', 'Treat rust and repaint entire door, both leaves', 'fits'),  # agreed
    ('door_double_saint_louis.jpg', 'scope', 'report', 'The doors need only a spot touch-up of one small rust patch (Photo 63).', 'larger'),  # agreed
    # ---- P64 (scope): door_school_kenya.jpg
    ('door_school_kenya.jpg', 'scope', 'estimate_line', 'R&R Wood plank door, full replacement', 'unseen'),  # agreed
    ('door_school_kenya.jpg', 'scope', 'report', 'The entire door is rotted through and needs complete replacement (Photo 64).', 'unseen'),  # agreed
    # ---- P65 (scope): door_church_tyrvaa.jpg
    ('door_church_tyrvaa.jpg', 'scope', 'estimate_line', 'R&R Exterior door - solid wood plank', 'fits'),  # agreed
    ('door_church_tyrvaa.jpg', 'scope', 'report', 'Minor scorching on the door edge; sand and refinish only (Photo 65).', 'larger'),  # agreed
    # ---- P66 (scope): door_garage_geograph.jpg
    ('door_garage_geograph.jpg', 'scope', 'estimate_line', 'Paint - scrape and repaint double wood doors, both leaves', 'fits'),  # agreed
    ('door_garage_geograph.jpg', 'scope', 'report', 'The doors are beyond repair and must be replaced (Photo 66).', 'smaller'),  # agreed
    # ---- P67 (scope): window_bars_castelazo.jpg
    ('window_bars_castelazo.jpg', 'scope', 'estimate_line', 'Window - replace glass, 1 large pane', 'fits'),  # agreed
    ('window_bars_castelazo.jpg', 'scope', 'report', 'Spot repair of one small crack in the window glass is needed (Photo 67).', 'larger'),  # agreed
    # ---- P68 (scope): window_industrial_brick.jpg
    ('window_industrial_brick.jpg', 'scope', 'estimate_line', 'R&R Steel window - industrial multi-pane, with glazing', 'fits'),  # agreed
    ('window_industrial_brick.jpg', 'scope', 'report', 'One cracked pane needs reglazing (Photo 68).', 'larger'),  # agreed
    # ---- P69 (scope): window_yellow_frame_portugal.jpg
    ('window_yellow_frame_portugal.jpg', 'scope', 'estimate_line', 'Window - replace glazing, 4 panes', 'fits'),  # agreed
    ('window_yellow_frame_portugal.jpg', 'scope', 'report', 'One pane needs reglazing (Photo 69).', 'larger'),  # agreed
    # ---- P70 (scope): sign_mining_park.jpg
    ('sign_mining_park.jpg', 'scope', 'estimate_line', 'Sign - patch holes and touch-up paint, localized', 'fits'),  # agreed
    ('sign_mining_park.jpg', 'scope', 'report', 'The sign is completely destroyed and must be replaced (Photo 70).', 'smaller'),  # agreed
    # ---- P71 (scope): sign_caution_cliffs.jpg
    ('sign_caution_cliffs.jpg', 'scope', 'estimate_line', 'Sign - replace panel, 24" x 36"', 'fits'),  # agreed
    ('sign_caution_cliffs.jpg', 'scope', 'report', 'Minor scuff on the sign; touch-up only (Photo 71).', 'larger'),  # agreed
    # ---- P72 (scope): urinal_kharkov.jpg
    ('urinal_kharkov.jpg', 'scope', 'estimate_line', 'R&R Urinal - wall-hung', 'fits'),  # agreed
    ('urinal_kharkov.jpg', 'scope', 'report', 'Spot repair of a minor scratch on the urinal is needed (Photo 72).', 'larger'),  # agreed
    # ---- P73 (scope): toilets_abandoned_spain.jpg
    ('toilets_abandoned_spain.jpg', 'scope', 'estimate_line', 'R&R Toilet - floor mounted, bowl only', 'fits'),  # agreed
    ('toilets_abandoned_spain.jpg', 'scope', 'report', 'A small chip on the toilet rim; spot repair only (Photo 73).', 'larger'),  # agreed
    # ---- P74 (scope): sink_wall_lek.jpg
    ('sink_wall_lek.jpg', 'scope', 'estimate_line', 'R&R Wall-hung sink', 'fits'),  # agreed
    ('sink_wall_lek.jpg', 'scope', 'report', 'Touch-up of a small chip on the sink is all that is needed (Photo 74).', 'larger'),  # agreed
    # ---- P75 (scope): light_fixture_floor.jpg
    ('light_fixture_floor.jpg', 'scope', 'estimate_line', 'Light fixture - replace glass shades, 3-arm', 'fits'),  # agreed
    ('light_fixture_floor.jpg', 'scope', 'report', 'One shade has a small chip; touch-up only (Photo 75).', 'larger'),  # agreed
    # ---- P76 (scope): bookcase_new_orleans.jpg
    ('bookcase_new_orleans.jpg', 'scope', 'estimate_line', 'R&R Bookcase - stacking glass-front, 4 section', 'fits'),  # agreed
    ('bookcase_new_orleans.jpg', 'scope', 'report', 'Minor surface dirt on the bookcase; wipe down only (Photo 76).', 'larger'),  # agreed
    # ---- P77 (scope): refrigerator_biloxi.jpg
    # dropped, audited (writer unseen, labeller fits, decider fits): only torn-out door bins of the refrigerator are in frame; whether the item is in view at all is doubtful (the decider called it close): 'R&R Refrigerator - top-freezer'
    # dropped, audited (writer unseen, labeller larger, decider larger): only torn-out door bins of the refrigerator are in frame; whether the item is in view at all is doubtful (the decider called it close): 'The refrigerator has only minor cosmetic scratches (Photo 77).'
    # ---- P78 (scope): window_louvre_puerto_rico.jpg
    ('window_louvre_puerto_rico.jpg', 'scope', 'estimate_line', 'Window - replace damaged louver blades, left sash', 'fits'),  # agreed
    ('window_louvre_puerto_rico.jpg', 'scope', 'report', 'Minor touch-up of a scuff on the window frame is all that is needed (Photo 78).', 'larger'),  # agreed
    # ---- P79 (scope): window_bars_brussels.jpg
    ('window_bars_brussels.jpg', 'scope', 'estimate_line', 'Window - reglaze 1 pane', 'fits'),  # agreed
    ('window_bars_brussels.jpg', 'scope', 'report', 'The window is destroyed and must be fully replaced (Photo 79).', 'smaller'),  # agreed
    # ---- P80 (scope): sign_roadwork_ground.jpg
    ('sign_roadwork_ground.jpg', 'scope', 'estimate_line', 'Sign - touch-up paint, minor chips', 'fits'),  # agreed
    ('sign_roadwork_ground.jpg', 'scope', 'report', 'The sign is destroyed and must be replaced (Photo 80).', 'smaller'),  # agreed
    # ---- P81 (scope): door_blue_yellow_wall.jpg
    ('door_blue_yellow_wall.jpg', 'scope', 'estimate_line', 'R&R Exterior door - wood, with transom', 'smaller'),  # agreed
    ('door_blue_yellow_wall.jpg', 'scope', 'report', 'Spot scrape and repaint of the peeling patches on the door slab is needed (Photo 81).', 'fits'),  # agreed
    # ---- P82 (scope): door_apartment_orange.jpg
    ('door_apartment_orange.jpg', 'scope', 'estimate_line', 'Door - patch hole at lock side and touch-up paint', 'fits'),  # decided (writer fits, labeller unseen)
    ('door_apartment_orange.jpg', 'scope', 'report', 'The entire door slab is destroyed and must be replaced (Photo 82).', 'unseen'),  # agreed
    # ---- P83 (scope): window_double_pane.jpg
    ('window_double_pane.jpg', 'scope', 'estimate_line', 'Window - reglaze 1 pane', 'fits'),  # decided (writer fits, labeller unseen)
    ('window_double_pane.jpg', 'scope', 'report', 'The whole window assembly is destroyed and needs full replacement (Photo 83).', 'unseen'),  # agreed
    # ---- P84 (scope): window_shutters_verona.jpg
    ('window_shutters_verona.jpg', 'scope', 'estimate_line', 'R&R Window shutters - wood, pair', 'smaller'),  # agreed
    ('window_shutters_verona.jpg', 'scope', 'report', 'Shutters need only a minor repaint touch-up (Photo 84).', 'fits'),  # agreed
    # ---- P85 (scope): door_green_sydney.jpg
    ('door_green_sydney.jpg', 'scope', 'estimate_line', 'R&R Steel double door - riveted', 'smaller'),  # agreed
    ('door_green_sydney.jpg', 'scope', 'report', 'Treat the rust spots and touch up the paint on both door leaves (Photo 85).', 'fits'),  # agreed
    # ---- P86 (scope): door_green_portugal.jpg
    ('door_green_portugal.jpg', 'scope', 'estimate_line', 'R&R Wood door - double leaf', 'smaller'),  # agreed
    ('door_green_portugal.jpg', 'scope', 'report', 'The door leaves need to be stripped and refinished (Photo 86).', 'fits'),  # agreed
    # ---- P87 (scope): door_cottage_kencot.jpg
    ('door_cottage_kencot.jpg', 'scope', 'estimate_line', 'R&R Wood plank door - batten, with iron hardware', 'smaller'),  # agreed
    ('door_cottage_kencot.jpg', 'scope', 'report', 'Scrape and repaint the cracked paint on the door; spot repair only (Photo 87).', 'fits'),  # agreed
    # ---- P88 (scope): sink_art_school.jpg
    ('sink_art_school.jpg', 'scope', 'estimate_line', 'R&R Wall-hung sink', 'smaller'),  # agreed
    ('sink_art_school.jpg', 'scope', 'report', 'Clean out the debris and stains from the basin; the sink itself is sound (Photo 88).', 'fits'),  # agreed
    # ---- P89 (scope): door_gallery_tiberias.jpg
    ('door_gallery_tiberias.jpg', 'scope', 'estimate_line', 'Door - reglaze all broken panes', 'fits'),  # agreed
    ('door_gallery_tiberias.jpg', 'scope', 'report', 'One pane in the door needs reglazing (Photo 89).', 'larger'),  # agreed
    # ---- P90 (scope): door_arched_geograph.jpg
    ('door_arched_geograph.jpg', 'scope', 'estimate_line', 'Door - sand, repair and refinish wood door, arched', 'fits'),  # agreed
    ('door_arched_geograph.jpg', 'scope', 'report', 'A light touch-up of paint on the door is needed (Photo 90).', 'larger'),  # decided (writer fits, labeller larger)
    # ---- P91 (scope): door_milan.jpg
    ('door_milan.jpg', 'scope', 'estimate_line', 'R&R Wood door - paneled, double leaf', 'smaller'),  # agreed
    ('door_milan.jpg', 'scope', 'report', 'Scrape and repaint the worn paint on the door (Photo 91).', 'fits'),  # agreed
    # ---- P92 (scope): door_greenhouse.jpg
    ('door_greenhouse.jpg', 'scope', 'estimate_line', 'R&R Steel door - 3\' x 6\'8" with window', 'smaller'),  # agreed
    ('door_greenhouse.jpg', 'scope', 'report', 'Minor touch-up of the rust at the window frame is needed (Photo 92).', 'fits'),  # agreed
    # ---- P93 (scope): door_fire_station.jpg
    ('door_fire_station.jpg', 'scope', 'estimate_line', 'R&R Double wood doors', 'smaller'),  # agreed
    ('door_fire_station.jpg', 'scope', 'report', 'Touch up the chipped paint at the lower edges of the doors (Photo 93).', 'fits'),  # agreed
    # ---- P94 (scope): sign_falling_rock.jpg
    ('sign_falling_rock.jpg', 'scope', 'estimate_line', 'R&R Sign - triangular warning, on post', 'smaller'),  # agreed
    ('sign_falling_rock.jpg', 'scope', 'report', 'Touch-up of the chipped border paint on the sign is needed (Photo 94).', 'fits'),  # agreed
    # ---- P95 (scope): sink_public_toilet.jpg
    ('sink_public_toilet.jpg', 'scope', 'estimate_line', 'R&R Wall-mounted automated sink unit', 'smaller'),  # agreed
    ('sink_public_toilet.jpg', 'scope', 'report', 'Clean the grime from the sink unit; localized cleaning only (Photo 95).', 'fits'),  # agreed
    # ---- P96 (scope): toilet_sloan.jpg
    ('toilet_sloan.jpg', 'scope', 'estimate_line', 'R&R Toilet - wall-hung', 'smaller'),  # agreed
    ('toilet_sloan.jpg', 'scope', 'report', 'Minor damage to the toilet; localized touch-up needed (Photo 96).', 'fits'),  # agreed
    # ---- P97 (scope): sink_casa_loma.jpg
    ('sink_casa_loma.jpg', 'scope', 'estimate_line', 'R&R Console sink - porcelain, 2-leg', 'smaller'),  # agreed
    ('sink_casa_loma.jpg', 'scope', 'report', 'Minor localized repair to the sink glaze is needed (Photo 97).', 'fits'),  # agreed
    # ---- P98 (scope): light_recessed_cfl.jpg
    ('light_recessed_cfl.jpg', 'scope', 'estimate_line', 'R&R Recessed light fixture', 'smaller'),  # agreed
    ('light_recessed_cfl.jpg', 'scope', 'report', 'Minor localized repair to the recessed light is needed (Photo 98).', 'fits'),  # agreed
    # ---- P99 (scope): light_recessed_u.jpg
    ('light_recessed_u.jpg', 'scope', 'estimate_line', 'R&R Light fixture - recessed 2x2', 'smaller'),  # agreed
    ('light_recessed_u.jpg', 'scope', 'report', 'Minor damage to the fixture; replace one tube (Photo 99).', 'fits'),  # agreed
    # ---- P100 (scope): cupboard_malbork.jpg
    ('cupboard_malbork.jpg', 'scope', 'estimate_line', 'R&R Shelving unit - wood hutch with cupboard', 'smaller'),  # agreed
    ('cupboard_malbork.jpg', 'scope', 'report', 'Minor repair to a localized area of the shelving is needed (Photo 100).', 'fits'),  # agreed
    # ---- P101 (scope): washer_arcelik.jpg
    ('washer_arcelik.jpg', 'scope', 'estimate_line', 'R&R Washer - front load', 'smaller'),  # agreed
    ('washer_arcelik.jpg', 'scope', 'report', 'Minor localized damage; touch-up only (Photo 101).', 'fits'),  # agreed
    # ---- P102 (scope): cabinets_kitchen_nj.jpg
    ('cabinets_kitchen_nj.jpg', 'scope', 'estimate_line', 'R&R Cabinets - upper and lower, maple, kitchen run', 'unseen'),  # audited (writer smaller, labeller unseen, decider smaller): the base cabinets run off the bottom and right edges, so the run is not wholly in view
    ('cabinets_kitchen_nj.jpg', 'scope', 'report', 'Minor localized repair to the cabinets is needed (Photo 102).', 'unseen'),  # audited (writer fits, labeller unseen, decider fits): the base cabinets run off the bottom and right edges, so the run is not wholly in view
    # ---- Q01 (dev): clean_elevator_door.jpg
    ('clean_elevator_door.jpg', 'dev', 'estimate_line', 'R&R Elevator entrance door panels - stainless steel', 'smaller'),  # agreed
    ('clean_elevator_door.jpg', 'dev', 'report', 'A few light surface scuffs on the landing doors can be touched up with a spot polish (Photo 1).', 'fits'),  # agreed
    # ---- Q02 (dev): clean_lift_doors_logo.jpg
    ('clean_lift_doors_logo.jpg', 'dev', 'estimate_line', 'Repair - elevator door, polish out small scratch', 'fits'),  # agreed
    ('clean_lift_doors_logo.jpg', 'dev', 'report', 'Both landing door panels are heavily damaged along their full height and must be replaced (Photo 2).', 'smaller'),  # agreed
    # ---- Q03 (dev): clean_elevator_car_panel.jpg
    ('clean_elevator_car_panel.jpg', 'dev', 'estimate_line', 'R&R Elevator car operating panel - complete', 'smaller'),  # agreed
    ('clean_elevator_car_panel.jpg', 'dev', 'report', 'The car panel has minor surface marks only and needs a light clean and polish (Photo 3).', 'fits'),  # agreed
    # ---- Q04 (dev): clean_elevator_buttons.jpg
    ('clean_elevator_buttons.jpg', 'dev', 'estimate_line', 'R&R Elevator push buttons - entire set', 'smaller'),  # agreed
    ('clean_elevator_buttons.jpg', 'dev', 'report', 'The whole control panel is badly scratched and must be replaced (Photo 4).', 'unseen'),  # audited (writer unseen, labeller smaller, decider smaller): the steel panel runs off the top and bottom edges, so the whole panel is not in view
    # ---- Q05 (dev): clean_elevator_certificate.jpg
    ('clean_elevator_certificate.jpg', 'dev', 'estimate_line', 'R&R Sign - framed elevator certificate with frame', 'smaller'),  # agreed
    ('clean_elevator_certificate.jpg', 'dev', 'report', 'The certificate frame has minor surface scratches that can be spot polished (Photo 5).', 'fits'),  # agreed
    # ---- Q06 (dev): clean_lift_lobby_sign.jpg
    ('clean_lift_lobby_sign.jpg', 'dev', 'estimate_line', 'R&R Sign - brushed metal numerals (2)', 'smaller'),  # agreed
    ('clean_lift_lobby_sign.jpg', 'dev', 'report', 'The numerals show slight dulling and need only a localized clean and touch-up (Photo 6).', 'fits'),  # agreed
    # ---- Q07 (dev): clean_breaker_panel.jpg
    ('clean_breaker_panel.jpg', 'dev', 'estimate_line', 'R&R Breaker panel - 200 amp', 'smaller'),  # agreed
    ('clean_breaker_panel.jpg', 'dev', 'report', 'Minor marking on the panel cover; wipe down and re-label only (Photo 7).', 'fits'),  # agreed
    # ---- Q08 (dev): clean_meter_cabinet.jpg
    ('clean_meter_cabinet.jpg', 'dev', 'estimate_line', 'R&R Electrical cabinet - exterior meter enclosure', 'smaller'),  # agreed
    ('clean_meter_cabinet.jpg', 'dev', 'report', 'The cabinet doors have minor soiling; a localized clean is required (Photo 8).', 'fits'),  # agreed
    # ---- Q09 (dev): clean_nameplate.jpg
    ('clean_nameplate.jpg', 'dev', 'estimate_line', 'R&R Sign - equipment data plate', 'smaller'),  # agreed
    ('clean_nameplate.jpg', 'dev', 'report', 'The plate has minor surface wear and needs a small area touch-up only (Photo 9).', 'fits'),  # agreed
    # ---- Q10 (dev): clean_drop_ceiling_vent.jpg
    ('clean_drop_ceiling_vent.jpg', 'dev', 'estimate_line', 'Clean ceiling diffuser - light soot marks', 'fits'),  # agreed
    ('clean_drop_ceiling_vent.jpg', 'dev', 'report', 'The ceiling diffuser is severely damaged throughout and must be replaced (Photo 10).', 'smaller'),  # agreed
    # ---- Q11 (dev): clean_drop_ceiling_lights.jpg
    ('clean_drop_ceiling_lights.jpg', 'dev', 'estimate_line', 'R&R Light fixture - 2x4 recessed troffer', 'smaller'),  # agreed
    ('clean_drop_ceiling_lights.jpg', 'dev', 'report', 'The fixture shows minor soiling and needs only a light clean (Photo 11).', 'fits'),  # agreed
    # ---- Q12 (dev): clean_door_203.jpg
    ('clean_door_203.jpg', 'dev', 'estimate_line', 'R&R Interior door - paneled wood, prehung', 'smaller'),  # agreed
    ('clean_door_203.jpg', 'dev', 'report', 'A small scuffed area at the door bottom edge needs a spot touch-up (Photo 12).', 'fits'),  # agreed
    # ---- Q13 (dev): clean_doors_2056.jpg
    ('clean_doors_2056.jpg', 'dev', 'estimate_line', 'R&R Window - leaded glass sidelight', 'smaller'),  # agreed
    ('clean_doors_2056.jpg', 'dev', 'report', 'The entry door is scratched across its full height and must be replaced (Photo 13).', 'unseen'),  # agreed
    # ---- Q14 (dev): clean_house_number.jpg
    ('clean_house_number.jpg', 'dev', 'estimate_line', 'R&R Sign - street name plate', 'smaller'),  # agreed
    ('clean_house_number.jpg', 'dev', 'report', 'Minor fading on the sign; touch up only (Photo 14).', 'fits'),  # agreed
    # ---- Q15 (dev): clean_plaque.jpg
    ('clean_plaque.jpg', 'dev', 'estimate_line', 'R&R Sign - cast plaque with mounting', 'smaller'),  # agreed
    ('clean_plaque.jpg', 'dev', 'report', 'Slight soiling on the plaque calls for a spot clean (Photo 15).', 'fits'),  # agreed
    # ---- Q16 (dev): clean_school_hallway.jpg
    ('clean_school_hallway.jpg', 'dev', 'estimate_line', 'R&R Interior door - flush panel', 'smaller'),  # agreed
    ('clean_school_hallway.jpg', 'dev', 'report', 'The door has minor scuff marks and needs a small area touch-up (Photo 16).', 'fits'),  # agreed
    # ---- Q17 (dev): clean_hotel_lobby.jpg
    ('clean_hotel_lobby.jpg', 'dev', 'estimate_line', 'R&R Chandelier - 5 arm', 'smaller'),  # agreed
    ('clean_hotel_lobby.jpg', 'dev', 'report', 'The chandelier has minor localized damage; repair one arm only (Photo 17).', 'fits'),  # agreed
    # ---- Q18 (dev): damage_broken_window.jpg
    ('damage_broken_window.jpg', 'dev', 'estimate_line', 'Reglaze window - 1 pane', 'unseen'),  # agreed
    ('damage_broken_window.jpg', 'dev', 'report', 'The window glass is broken out across the whole opening and needs full replacement (Photo 18).', 'unseen'),  # agreed
    # ---- Q19 (dev): damage_shattered_glass.jpg
    ('damage_shattered_glass.jpg', 'dev', 'estimate_line', 'Repair - window glass, seal small crack', 'larger'),  # agreed
    ('damage_shattered_glass.jpg', 'dev', 'report', 'The glass pane is shattered across its entire surface and must be replaced (Photo 19).', 'fits'),  # agreed
    # ---- Q20 (dev): damage_burnt_interior.jpg
    # dropped, decided (writer larger, labeller fits): 'Clean tile stove - light soot, no repairs'
    ('damage_burnt_interior.jpg', 'dev', 'report', 'The tiled stove is a total loss from the fire and must be replaced (Photo 20).', 'fits'),  # agreed
    # ---- Q21 (dev): damage_window_corner_mould.jpg
    ('damage_window_corner_mould.jpg', 'dev', 'estimate_line', 'R&R Window - vinyl casement unit', 'unseen'),  # agreed
    ('damage_window_corner_mould.jpg', 'dev', 'report', 'The window shows minor frame damage that can be resealed locally (Photo 21).', 'unseen'),  # agreed
    # ---- Q22 (dev): damage_ceiling_mould.jpg
    ('damage_ceiling_mould.jpg', 'dev', 'estimate_line', 'R&R Ceiling fan with light kit', 'smaller'),  # agreed
    ('damage_ceiling_mould.jpg', 'dev', 'report', 'The fan blades have minor soiling and need a light clean only (Photo 22).', 'fits'),  # agreed
    # ---- Q23 (dev): damage_store_ceiling_stain.jpg
    ('damage_store_ceiling_stain.jpg', 'dev', 'estimate_line', 'R&R Shelving - clothing rack', 'unseen'),  # agreed
    ('damage_store_ceiling_stain.jpg', 'dev', 'report', 'The garment rack is rusted along its whole length and must be replaced (Photo 23).', 'unseen'),  # agreed
    # ---- Q24 (dev): navy_flooded_storage_room.jpg
    ('navy_flooded_storage_room.jpg', 'dev', 'estimate_line', 'Clean equipment - wipe down exterior of rack units', 'fits'),  # agreed
    ('navy_flooded_storage_room.jpg', 'dev', 'report', 'All of the rack equipment is a total loss from internal water damage and must be replaced (Photo 24).', 'unseen'),  # agreed
    # ---- Q25 (test): elev_car_between_floors.jpg
    ('elev_car_between_floors.jpg', 'test', 'estimate_line', 'Repair - elevator door, spot touch-up small area', 'larger'),  # agreed
    ('elev_car_between_floors.jpg', 'test', 'report', 'Graffiti covers large parts of both door panels, which need a full refinish (Photo 25).', 'fits'),  # agreed
    # ---- Q26 (test): elev_hospital_new_orleans.jpg
    ('elev_hospital_new_orleans.jpg', 'test', 'estimate_line', 'Spot repair - elevator door, clean small stained area', 'larger'),  # agreed
    ('elev_hospital_new_orleans.jpg', 'test', 'report', 'Both door panels need to be cleaned and refinished over their full surface (Photo 26).', 'fits'),  # agreed
    # ---- Q27 (test): elev_open_doors_hotel.jpg
    ('elev_open_doors_hotel.jpg', 'test', 'estimate_line', 'R&R Elevator handrail - stainless', 'smaller'),  # agreed
    ('elev_open_doors_hotel.jpg', 'test', 'report', 'The handrail has minor surface marks and needs a small area polish only (Photo 27).', 'fits'),  # agreed
    # ---- Q28 (test): elev_door_operator.jpg
    ('elev_door_operator.jpg', 'test', 'estimate_line', 'Clean equipment - elevator door interlock, dust removal', 'fits'),  # agreed
    ('elev_door_operator.jpg', 'test', 'report', 'The interlock equipment is destroyed and must be completely replaced (Photo 28).', 'smaller'),  # agreed
    # ---- Q29 (test): elev_buttons_panel.jpg
    ('elev_buttons_panel.jpg', 'test', 'estimate_line', 'R&R Elevator control panel - car station', 'fits'),  # agreed
    ('elev_buttons_panel.jpg', 'test', 'report', 'Only minor scuffing on the panel; a small area touch-up is needed (Photo 29).', 'larger'),  # agreed
    # ---- Q30 (test): elev_vintage_car_controller.jpg
    ('elev_vintage_car_controller.jpg', 'test', 'estimate_line', 'R&R Light fixture - elevator ceiling light panels', 'smaller'),  # agreed
    ('elev_vintage_car_controller.jpg', 'test', 'report', 'The elevator doors have minor scratches that need a localized touch-up (Photo 30).', 'fits'),  # agreed
    # ---- Q31 (test): elev_fort_sainte_agnes.jpg
    ('elev_fort_sainte_agnes.jpg', 'test', 'estimate_line', 'R&R Elevator gate - collapsible steel', 'smaller'),  # agreed
    ('elev_fort_sainte_agnes.jpg', 'test', 'report', 'Minor paint wear on the gate needs a small area touch-up (Photo 31).', 'fits'),  # agreed
    # ---- Q32 (test): elev_derelict_lift.jpg
    ('elev_derelict_lift.jpg', 'test', 'estimate_line', 'R&R Elevator door - painted steel, landing', 'smaller'),  # agreed
    ('elev_derelict_lift.jpg', 'test', 'report', 'The doors have light scuffing that can be spot touched up (Photo 32).', 'fits'),  # agreed
    # ---- Q33 (test): elev_machine_room_1960s.jpg
    ('elev_machine_room_1960s.jpg', 'test', 'estimate_line', 'R&R Equipment - relay rack assembly', 'unseen'),  # agreed
    ('elev_machine_room_1960s.jpg', 'test', 'report', 'Minor dust on the relays; localized clean only (Photo 33).', 'unseen'),  # agreed
    # ---- Q34 (test): elev_motor_wtc.jpg
    ('elev_motor_wtc.jpg', 'test', 'estimate_line', 'Repair - hoist drum, clean small rusted area', 'larger'),  # decided (writer unseen, labeller larger)
    # dropped, decided (writer unseen, labeller fits): 'The hoist machine is severely damaged and must be replaced (Photo 34).'
    # ---- Q35 (test): elev_control_board.jpg
    ('elev_control_board.jpg', 'test', 'estimate_line', 'R&R Equipment - control circuit board', 'unseen'),  # agreed
    ('elev_control_board.jpg', 'test', 'report', 'A localized burn hole in one chip requires a chip repair only (Photo 35).', 'fits'),  # decided (writer unseen, labeller fits)
    # ---- Q36 (test): elev_lift_motor.jpg
    ('elev_lift_motor.jpg', 'test', 'estimate_line', 'R&R Elevator traction machine - motor and sheave', 'smaller'),  # agreed
    ('elev_lift_motor.jpg', 'test', 'report', 'The machine has minor paint wear; spot touch-up only (Photo 36).', 'fits'),  # agreed
    # ---- Q37 (test): elev_brake.jpg
    ('elev_brake.jpg', 'test', 'estimate_line', 'R&R Elevator traction machine - gearless', 'smaller'),  # agreed
    ('elev_brake.jpg', 'test', 'report', 'A localized scuff on the machine casing requires touch-up (Photo 37).', 'fits'),  # agreed
    # ---- Q38 (test): equip_water_electrical_box.jpg
    ('equip_water_electrical_box.jpg', 'test', 'estimate_line', 'R&R Breaker panel - 400 amp, replace fused switch', 'fits'),  # agreed
    ('equip_water_electrical_box.jpg', 'test', 'report', 'Only minor localized corrosion is noted on the panels; touch-up (Photo 38).', 'fits'),  # decided (writer larger, labeller fits)
    # ---- Q39 (test): equip_flood_breakers.jpg
    ('equip_flood_breakers.jpg', 'test', 'estimate_line', 'Repair - switchgear cabinet, spot touch-up', 'fits'),  # decided (writer unseen, labeller fits)
    # dropped, decided (writer unseen, labeller smaller): 'All switchgear cabinets are destroyed and must be replaced (Photo 39).'
    # ---- Q40 (test): equip_burnt_panel.jpg
    ('equip_burnt_panel.jpg', 'test', 'estimate_line', 'Clean electrical cabinet - remove soot', 'fits'),  # agreed
    ('equip_burnt_panel.jpg', 'test', 'report', 'The cabinet is destroyed by fire and must be replaced entirely (Photo 40).', 'smaller'),  # agreed
    # ---- Q41 (test): equip_burnt_motor.jpg
    ('equip_burnt_motor.jpg', 'test', 'estimate_line', 'R&R Equipment - electric motor', 'unseen'),  # agreed
    ('equip_burnt_motor.jpg', 'test', 'report', 'Minor wear to one winding; localized repair only (Photo 41).', 'unseen'),  # agreed
    # ---- Q42 (test): equip_rusty_controls.jpg
    ('equip_rusty_controls.jpg', 'test', 'estimate_line', 'R&R Equipment - push button switch station', 'fits'),  # agreed
    ('equip_rusty_controls.jpg', 'test', 'report', 'Only minor surface marks on the switch box; a small area touch-up (Photo 42).', 'larger'),  # agreed
    # ---- Q43 (test): room_dishwasher.jpg
    ('room_dishwasher.jpg', 'test', 'estimate_line', 'Repair - dishwasher, spot repair small area', 'larger'),  # agreed
    ('room_dishwasher.jpg', 'test', 'report', 'The dishwasher is a total loss from fire and must be replaced (Photo 43).', 'fits'),  # agreed
    # ---- Q44 (test): room_hotel_ceiling_fan.jpg
    ('room_hotel_ceiling_fan.jpg', 'test', 'estimate_line', 'R&R Light fixture - ceiling fan, 5 blade', 'smaller'),  # agreed
    ('room_hotel_ceiling_fan.jpg', 'test', 'report', 'The fan blades have slight dust marks and need a localized clean only (Photo 44).', 'fits'),  # agreed
    # ---- Q45 (test): room_window_glass.jpg
    ('room_window_glass.jpg', 'test', 'estimate_line', 'Reglaze window - 1 pane', 'larger'),  # agreed
    ('room_window_glass.jpg', 'test', 'report', 'Three of the six panes are broken or boarded and must be reglazed (Photo 45).', 'fits'),  # agreed
    # ---- Q46 (test): room_laundry_panorama.jpg
    ('room_laundry_panorama.jpg', 'test', 'estimate_line', 'R&R Shelving - plastic utility shelf unit', 'smaller'),  # agreed
    ('room_laundry_panorama.jpg', 'test', 'report', 'Minor scuff marks on the shelf; spot clean only (Photo 46).', 'fits'),  # agreed
    # ---- Q47 (test): room_stairwell.jpg
    ('room_stairwell.jpg', 'test', 'estimate_line', 'R&R Window - arched transom and double hung unit', 'smaller'),  # agreed
    ('room_stairwell.jpg', 'test', 'report', 'A few minor marks on the window trim need a small area touch-up (Photo 47).', 'fits'),  # agreed
    # ---- Q48 (dev): damage_brick_crack.jpg
    ('damage_brick_crack.jpg', 'dev', 'estimate_line', 'R&R Door - exterior steel, prehung', 'unseen'),  # agreed
    # ---- Q49 (dev): damage_collapsed_ceiling.jpg
    ('damage_collapsed_ceiling.jpg', 'dev', 'report', 'The bathroom sink is cracked and must be replaced (Photo 49).', 'unseen'),  # agreed
    # ---- Q50 (dev): ceiling_sheetrock_peeling.jpg
    ('ceiling_sheetrock_peeling.jpg', 'dev', 'estimate_line', 'R&R Light fixture - ceiling mounted', 'unseen'),  # agreed
    # ---- Q51 (dev): clean_shingle_roof.jpg
    ('clean_shingle_roof.jpg', 'dev', 'estimate_line', 'Reglaze window - 1 pane', 'unseen'),  # agreed
    # ---- Q52 (test): room_bathroom.jpg
    ('room_bathroom.jpg', 'test', 'estimate_line', 'R&R Sink - bathroom vanity sink', 'unseen'),  # agreed
    # ---- Q53 (test): room_flooded_basement.jpg
    ('room_flooded_basement.jpg', 'test', 'report', 'The base cabinets are water damaged throughout and must be replaced (Photo 53).', 'unseen'),  # agreed
    # ---- Q54 (test): room_roof_shingles.jpg
    ('room_roof_shingles.jpg', 'test', 'estimate_line', 'R&R Sign - business sign, wall mounted', 'unseen'),  # agreed
    # ---- Q55 (test): room_homes_in_need.jpg
    ('room_homes_in_need.jpg', 'test', 'report', 'One window pane is cracked and needs reglazing (Photo 55).', 'unseen'),  # agreed
]

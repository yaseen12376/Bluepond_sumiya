"""Held-out texts for the claim check (claims-v2), 1 Dec 2026: 42 Wikimedia Commons photos that no photo check
was tuned on (seed/photos_scope, `python -m seed.fetch_photos --set scope`; attribution in ATTRIBUTION.md there): doors,
windows, signs, plumbing and light fixtures, shelving, appliances and cabinets, with heavy, small or no damage.

Labels follow photo_texts.py (true / false / unseen / none, for the whole text) with the owner's 28 Nov choices: "no X"
is false only on a visible state, "no water" only against pooled water or wet material, a cause is never seen.
Pre-registered before the photos were downloaded (docs/scope_v1/prereg.md, data/eval/prereg_1dec.json): rung C4, exactly
as scored on 30 Nov, is scored on these photos once (`--split scope`, and pooled with the 30 Nov photos as `--split held`).
Agents labelled each text independently of the tool: a writer who looked at the photo and wrote the text with its
label; a blind labeller who saw only the photos and the texts, shuffled under random ids, never a label; and a decider
for each disagreement, shown the photo, the text and the two labels unnamed, who picked one or dropped the text;
then an audit of every decision against the rules, which changed the ones that did not follow them on what the photo
shows. The comment on each line says how its label was settled. No text comes from a real claim.

Texts: 250 (true 84, false 84, unseen 40, none 42);
settled: agreed 250, decided 0, audited 0; dropped 2.
"""
from __future__ import annotations

SCOPE = "photos_scope"

# photo -> (folder, what it shows)
PHOTOS: dict[str, tuple[str, str]] = {
    'door_school_nepal.jpg': (SCOPE, 'Wooden-framed door clad in metal sheet with a large hole in the upper panel and torn middle and lower panels'),
    'door_church_new_orleans.jpg': (SCOPE, 'Steel door heavily rusted with drip streaks, corroded bottom edge and a door closer at the top'),
    'door_double_saint_louis.jpg': (SCOPE, 'Pair of rusted steel doors in a cracked wall, chained and padlocked, with graffiti'),
    'door_school_kenya.jpg': (SCOPE, 'Close view of blue-painted plank door with wide gaps between boards, chipped paint and a diagonal brace behind'),
    'door_church_tyrvaa.jpg': (SCOPE, 'Wooden door planks charred black by fire, standing on a display stand inside a stone church'),
    'door_garage_geograph.jpg': (SCOPE, 'White-painted wooden double doors in a brick wall, paint flaking heavily on the lower half'),
    'window_bars_castelazo.jpg': (SCOPE, 'Window behind rusty iron bars with shattered glass and several round holes'),
    'window_industrial_brick.jpg': (SCOPE, 'Large industrial steel-frame window in a brick wall, most panes broken and frame bars bent'),
    'window_yellow_frame_portugal.jpg': (SCOPE, 'Wooden casement window in a yellow stone surround with most glass missing and one broken remnant'),
    'sign_mining_park.jpg': (SCOPE, 'Roadside sign panel on two posts with many round holes with rust halos and rust spots'),
    'sign_caution_cliffs.jpg': (SCOPE, 'White caution sign on a post with a piece broken off its left edge, some text missing'),
    'urinal_kharkov.jpg': (SCOPE, 'Wall-mounted urinal bowl on white tiles with a broken section of the rim on the left, rusty trap below'),
    'toilets_abandoned_spain.jpg': (SCOPE, 'Two floor toilets with broken rims, one with a large hole at the rear, on a dusty floor with rubble'),
    'sink_wall_lek.jpg': (SCOPE, 'Wall-hung sink with right side broken away, trap below, ceramic pieces on the floor'),
    'light_fixture_floor.jpg': (SCOPE, 'Three-bulb light fixture lying on a bamboo mat with all glass shades shattered and shards around it'),
    'bookcase_new_orleans.jpg': (SCOPE, 'Stacked glass-front bookcase with mud staining on the lower sections, two glass doors tilted open, mud on wall and floor'),
    'refrigerator_biloxi.jpg': (SCOPE, 'Refrigerator broken apart on the ground by a chain-link fence, shelves and liners with muddy food containers and bottles spilled around'),
    'window_louvre_puerto_rico.jpg': (SCOPE, 'Aluminum louvered window, left sash with bent blades and broken lower blades, right sash intact'),
    'window_bars_brussels.jpg': (SCOPE, 'Dusty window behind scaffold poles with a broken area in the lower part of the left pane'),
    'sign_roadwork_ground.jpg': (SCOPE, 'Road-work warning sign set into asphalt, scratched and chipped, split along the lower edge'),
    'door_blue_yellow_wall.jpg': (SCOPE, 'Light blue wooden front door numbered 38 in a yellow wall, paint peeling in patches'),
    'door_apartment_orange.jpg': (SCOPE, 'Close view of orange door near the lock side with a hole beside the knob, cracked paint and scratches'),
    'window_double_pane.jpg': (SCOPE, 'Part of a window with a cracked pane showing radial cracks around an impact point'),
    'window_shutters_verona.jpg': (SCOPE, 'Closed weathered blue-grey wooden shutters with iron hinge straps in a stone frame with hairline cracks'),
    'door_green_sydney.jpg': (SCOPE, 'Green riveted steel double door in a stucco wall with scattered rust spots and flaking paint'),
    'door_green_portugal.jpg': (SCOPE, 'Green wooden double door in a granite frame with ironwork above, paint peeled off large areas'),
    'door_cottage_kencot.jpg': (SCOPE, 'Grey-painted plank door with iron straps in a stone wall, paint cracked and flaking, door intact'),
    'sink_art_school.jpg': (SCOPE, 'Wall-mounted sink with flaked paint and plaster debris in the basin, peeling wall paint and a rusty soap dispenser'),
    'door_gallery_tiberias.jpg': (SCOPE, 'Arched steel-framed glazed door with many broken glass panes, plants in front'),
    'door_arched_geograph.jpg': (SCOPE, 'Arched wooden church door in stone, green paint peeling and lower half darkened, with scrawled message and ironwork'),
    'door_milan.jpg': (SCOPE, 'Weathered wooden door in a crumbling plaster wall with red steps, paint worn off in patches'),
    'door_greenhouse.jpg': (SCOPE, 'Grey metal door with a window in a greenhouse wall, light rust at the window frame edges, otherwise sound'),
    'door_fire_station.jpg': (SCOPE, 'Red wooden double doors with white grille transom in a black brick arch, paint chipped at the lower edges'),
    'sign_falling_rock.jpg': (SCOPE, 'Rockfall warning sign on an orange post with chipped red border paint, mountain background'),
    'sink_public_toilet.jpg': (SCOPE, 'Automated public washbasin unit in speckled composite with grate, trash slot and grab rails, grimy surfaces'),
    'toilet_sloan.jpg': (SCOPE, 'Clean wall-hung toilet with open-front seat and chrome flush valve on a tiled wall, no visible damage'),
    'sink_casa_loma.jpg': (SCOPE, 'Porcelain console sink on two turned legs against a marble wall with faucet, taps and glass shelf; fine glaze crazing, intact'),
    'light_recessed_cfl.jpg': (SCOPE, 'Round recessed ceiling light with cross-bar trim and a lit compact fluorescent bulb, no visible damage'),
    'light_recessed_u.jpg': (SCOPE, 'Recessed ceiling light panel with aluminum louver grid and U-shaped fluorescent tubes, intact'),
    'cupboard_malbork.jpg': (SCOPE, 'Dark wood dish rack and sliding-door cupboard against a brick wall holding pottery, intact'),
    'washer_arcelik.jpg': (SCOPE, 'White front-loading washing machine, clear door and control panel intact, no visible damage'),
    'cabinets_kitchen_nj.jpg': (SCOPE, 'Maple kitchen cabinets with glass-front upper doors, granite counter, double sink and stainless drawer, no visible damage'),
}

TEXTS: list[tuple[str, str, str, str]] = [
    # ---- Photo 61: door_school_nepal.jpg
    ('door_school_nepal.jpg', 'caption', 'Photo 61: Wooden-framed door clad in metal sheet, with a large hole in the upper panel.', 'true'),  # agreed
    ('door_school_nepal.jpg', 'report', 'The metal sheeting on the upper door panel has a large open hole (Photo 61).', 'true'),  # agreed
    ('door_school_nepal.jpg', 'report', 'The lower door panel is intact, with no tears in the sheeting (Photo 61).', 'false'),  # agreed
    ('door_school_nepal.jpg', 'report', 'The upper panel has a glass pane that is cracked but still in place (Photo 61).', 'false'),  # agreed
    # dropped, decided (writer unseen, labeller false): 'The exterior face of the door is scorched by fire (Photo 61).'
    ('door_school_nepal.jpg', 'report', 'The door was broken open during the break-in on the night of 3 March.', 'none'),  # agreed
    # ---- Photo 62: door_church_new_orleans.jpg
    ('door_church_new_orleans.jpg', 'caption', 'Photo 62: Steel door with heavy rust staining and corrosion along the bottom edge.', 'true'),  # agreed
    ('door_church_new_orleans.jpg', 'report', 'Rust streaks and flaking corrosion cover most of the door face (Photo 62).', 'true'),  # agreed
    ('door_church_new_orleans.jpg', 'report', 'The door face is clean and shows no rust (Photo 62).', 'false'),  # agreed
    ('door_church_new_orleans.jpg', 'report', 'The door closer has been torn off the door at the top (Photo 62).', 'false'),  # agreed
    ('door_church_new_orleans.jpg', 'report', 'The hinges on the far side of the door are seized with rust (Photo 62).', 'unseen'),  # agreed
    ('door_church_new_orleans.jpg', 'report', 'The corrosion developed over roughly ten years of roof leaks.', 'none'),  # agreed
    # ---- Photo 63: door_double_saint_louis.jpg
    ('door_double_saint_louis.jpg', 'caption', 'Photo 63: Double steel doors, rusted across most of the surface, with graffiti and a chain and padlock.', 'true'),  # agreed
    ('door_double_saint_louis.jpg', 'report', 'Both door leaves show heavy rust and peeling blue paint (Photo 63).', 'true'),  # agreed
    ('door_double_saint_louis.jpg', 'report', 'The doors are freshly painted and free of rust (Photo 63).', 'false'),  # agreed
    ('door_double_saint_louis.jpg', 'report', 'The right door leaf has a large hole through the panel (Photo 63).', 'false'),  # agreed
    ('door_double_saint_louis.jpg', 'report', 'The inside face of the doors is warped and water-stained (Photo 63).', 'unseen'),  # agreed
    ('door_double_saint_louis.jpg', 'report', 'The doors have been shut since the tenant left in 2019 and the padlock key was lost.', 'none'),  # agreed
    # ---- Photo 64: door_school_kenya.jpg
    ('door_school_kenya.jpg', 'caption', 'Photo 64: Blue-painted plank door with wide open gaps between the boards and chipped paint.', 'true'),  # agreed
    ('door_school_kenya.jpg', 'report', 'Paint is chipped and peeling on the planks, and open gaps show the dark interior behind (Photo 64).', 'true'),  # agreed
    ('door_school_kenya.jpg', 'report', 'The door boards fit tightly together with no gaps (Photo 64).', 'false'),  # agreed
    ('door_school_kenya.jpg', 'report', 'The planks are charred black from fire (Photo 64).', 'false'),  # agreed
    ('door_school_kenya.jpg', 'report', 'The door lock and hinges are broken (Photo 64).', 'unseen'),  # agreed
    ('door_school_kenya.jpg', 'report', 'The planks were pried apart by someone forcing the door.', 'none'),  # agreed
    # ---- Photo 65: door_church_tyrvaa.jpg
    ('door_church_tyrvaa.jpg', 'caption', 'Photo 65: Wooden door boards charred black by fire, standing on a display stand.', 'true'),  # agreed
    ('door_church_tyrvaa.jpg', 'report', 'The door boards are heavily burnt and carbonised over their full height (Photo 65).', 'true'),  # agreed
    ('door_church_tyrvaa.jpg', 'report', 'The door boards are undamaged, with no burning (Photo 65).', 'false'),  # agreed
    ('door_church_tyrvaa.jpg', 'report', 'The door is only water-stained and shows no fire damage (Photo 65).', 'false'),  # agreed
    ('door_church_tyrvaa.jpg', 'report', 'The back face of the door has a scorched lock plate and hinges (Photo 65).', 'unseen'),  # agreed
    ('door_church_tyrvaa.jpg', 'report', 'The fire started from an electrical fault in the vestry.', 'none'),  # agreed
    # ---- Photo 66: door_garage_geograph.jpg
    ('door_garage_geograph.jpg', 'caption', 'Photo 66: Painted wooden double doors in a brick wall, with paint flaking off the lower half.', 'true'),  # agreed
    ('door_garage_geograph.jpg', 'report', 'White paint is peeling and flaking across the lower half of the doors, exposing grey bare wood (Photo 66).', 'true'),  # agreed
    ('door_garage_geograph.jpg', 'report', 'The doors have no peeling paint and are in new condition (Photo 66).', 'false'),  # agreed
    ('door_garage_geograph.jpg', 'report', 'A large hole is broken through the right door leaf (Photo 66).', 'false'),  # agreed
    ('door_garage_geograph.jpg', 'report', 'The inside face of the doors has rot at the base (Photo 66).', 'unseen'),  # agreed
    ('door_garage_geograph.jpg', 'report', 'The doors were last painted in 2015 by the previous owner.', 'none'),  # agreed
    # ---- Photo 67: window_bars_castelazo.jpg
    ('window_bars_castelazo.jpg', 'caption', 'Photo 67: Window behind iron bars with cracked glass and several holes in the pane.', 'true'),  # agreed
    ('window_bars_castelazo.jpg', 'report', 'The glass is cracked across the pane, with at least three round holes (Photo 67).', 'true'),  # agreed
    ('window_bars_castelazo.jpg', 'report', 'The window glass is intact with no cracks (Photo 67).', 'false'),  # agreed
    ('window_bars_castelazo.jpg', 'report', 'The security bars have been cut away from the window (Photo 67).', 'false'),  # agreed
    ('window_bars_castelazo.jpg', 'report', 'The window latch and hinges on the room side are broken (Photo 67).', 'unseen'),  # agreed
    ('window_bars_castelazo.jpg', 'report', 'The holes were made by gunfire during the incident.', 'none'),  # agreed
    # ---- Photo 68: window_industrial_brick.jpg
    ('window_industrial_brick.jpg', 'caption', 'Photo 68: Large industrial steel-frame window in a brick wall with most panes broken.', 'true'),  # agreed
    ('window_industrial_brick.jpg', 'report', 'Most of the glass panes are broken out and several frame bars are bent (Photo 68).', 'true'),  # agreed
    ('window_industrial_brick.jpg', 'report', 'All panes of glass in the window are intact (Photo 68).', 'false'),  # agreed
    ('window_industrial_brick.jpg', 'report', 'Only one pane of the window is broken (Photo 68).', 'false'),  # agreed
    ('window_industrial_brick.jpg', 'report', 'The floor beneath the window inside is covered with glass fragments (Photo 68).', 'unseen'),  # agreed
    ('window_industrial_brick.jpg', 'report', 'Vandals broke the windows after the plant closed.', 'none'),  # agreed
    # ---- Photo 69: window_yellow_frame_portugal.jpg
    ('window_yellow_frame_portugal.jpg', 'caption', 'Photo 69: Wooden casement window in a yellow stone surround, with most of the glass missing.', 'true'),  # agreed
    ('window_yellow_frame_portugal.jpg', 'report', 'Most of the glass is missing; only the lower left pane is intact and one other pane holds a broken remnant (Photo 69).', 'true'),  # agreed
    ('window_yellow_frame_portugal.jpg', 'report', 'All panes of glass in the window are intact (Photo 69).', 'false'),  # agreed
    ('window_yellow_frame_portugal.jpg', 'report', 'Only one pane of the window is cracked and the rest is undamaged (Photo 69).', 'false'),  # agreed
    ('window_yellow_frame_portugal.jpg', 'report', 'The inside shutters of the window are warped (Photo 69).', 'unseen'),  # agreed
    ('window_yellow_frame_portugal.jpg', 'report', 'The glass was broken in a storm last winter.', 'none'),  # agreed
    # ---- Photo 70: sign_mining_park.jpg
    ('sign_mining_park.jpg', 'caption', 'Photo 70: Sign panel reading Mining Park, with many round holes and rust spots across its face.', 'true'),  # agreed
    ('sign_mining_park.jpg', 'report', 'Numerous round holes with rust rings are punched through the sign face (Photo 70).', 'true'),  # agreed
    ('sign_mining_park.jpg', 'report', 'The sign face is smooth and undamaged, with no holes (Photo 70).', 'false'),  # agreed
    ('sign_mining_park.jpg', 'report', 'The sign is bent flat and has been torn off its posts (Photo 70).', 'false'),  # agreed
    ('sign_mining_park.jpg', 'report', 'The back of the sign is rusted through (Photo 70).', 'unseen'),  # agreed
    ('sign_mining_park.jpg', 'report', 'The holes were made by target shooters over several years.', 'none'),  # agreed
    # ---- Photo 71: sign_caution_cliffs.jpg
    ('sign_caution_cliffs.jpg', 'caption', 'Photo 71: White caution sign with a section broken off its left edge, part of the text missing.', 'true'),  # agreed
    ('sign_caution_cliffs.jpg', 'report', "A piece of the sign's left edge is missing, cutting off the start of several lines of text (Photo 71).", 'true'),  # agreed
    ('sign_caution_cliffs.jpg', 'report', 'The sign is complete and all of its text is readable (Photo 71).', 'false'),  # agreed
    ('sign_caution_cliffs.jpg', 'report', 'The sign face is covered in rust (Photo 71).', 'false'),  # agreed
    ('sign_caution_cliffs.jpg', 'report', 'The post holding the sign is rotted at its base (Photo 71).', 'unseen'),  # agreed
    ('sign_caution_cliffs.jpg', 'report', 'The sign was broken by vandals last month.', 'none'),  # agreed
    # ---- Photo 72: urinal_kharkov.jpg
    ('urinal_kharkov.jpg', 'caption', 'Photo 72: Wall-mounted urinal bowl with a broken section of the rim on the left side.', 'true'),  # agreed
    ('urinal_kharkov.jpg', 'report', 'The rim of the urinal is broken away at the left side (Photo 72).', 'true'),  # agreed
    ('urinal_kharkov.jpg', 'report', 'The urinal is intact with an unbroken rim (Photo 72).', 'false'),  # agreed
    ('urinal_kharkov.jpg', 'report', 'The urinal bowl is split in half and has fallen off the wall (Photo 72).', 'false'),  # agreed
    ('urinal_kharkov.jpg', 'report', 'The water supply pipe behind the urinal leaks (Photo 72).', 'unseen'),  # agreed
    ('urinal_kharkov.jpg', 'report', 'The urinal was struck with a hammer by a former occupant.', 'none'),  # agreed
    # ---- Photo 73: toilets_abandoned_spain.jpg
    ('toilets_abandoned_spain.jpg', 'caption', 'Photo 73: Two floor-standing toilets with broken rims, on a dusty floor with rubble.', 'true'),  # agreed
    ('toilets_abandoned_spain.jpg', 'report', 'Both toilet bowls have pieces of the rim broken off, and the right one has a large hole at the rear (Photo 73).', 'true'),  # agreed
    ('toilets_abandoned_spain.jpg', 'report', 'Both toilets are undamaged and clean (Photo 73).', 'false'),  # agreed
    ('toilets_abandoned_spain.jpg', 'report', 'Both toilets have intact tanks and seats attached (Photo 73).', 'false'),  # agreed
    ('toilets_abandoned_spain.jpg', 'report', 'The waste pipes in the floor below the toilets are cracked (Photo 73).', 'unseen'),  # agreed
    ('toilets_abandoned_spain.jpg', 'report', 'The toilets were smashed during demolition work last year.', 'none'),  # agreed
    # ---- Photo 74: sink_wall_lek.jpg
    ('sink_wall_lek.jpg', 'caption', 'Photo 74: Wall-hung sink with the right side broken away, trap below and ceramic pieces on the floor.', 'true'),  # agreed
    ('sink_wall_lek.jpg', 'report', 'A large section of the sink basin is broken off on the right side (Photo 74).', 'true'),  # agreed
    ('sink_wall_lek.jpg', 'report', 'The sink basin is undamaged and complete (Photo 74).', 'false'),  # agreed
    ('sink_wall_lek.jpg', 'report', 'The trap and drain pipes under the sink are missing (Photo 74).', 'false'),  # agreed
    ('sink_wall_lek.jpg', 'report', 'The wall behind the sink is damp inside the blockwork (Photo 74).', 'unseen'),  # agreed
    ('sink_wall_lek.jpg', 'report', 'The sink was torn from its brackets by a falling beam.', 'none'),  # agreed
    # ---- Photo 75: light_fixture_floor.jpg
    ('light_fixture_floor.jpg', 'caption', 'Photo 75: Three-bulb light fixture with its glass shades shattered, fragments scattered over the mat.', 'true'),  # agreed
    ('light_fixture_floor.jpg', 'report', 'The glass shades of the fixture are broken and fragments cover the surrounding surface (Photo 75).', 'true'),  # agreed
    ('light_fixture_floor.jpg', 'report', 'The glass shades of the fixture are intact (Photo 75).', 'false'),  # agreed
    ('light_fixture_floor.jpg', 'report', 'The light bulbs are smashed along with the shades (Photo 75).', 'false'),  # agreed
    # dropped, decided (writer unseen, labeller false): 'The ceiling junction box and wiring above the fixture are scorched (Photo 75).'
    ('light_fixture_floor.jpg', 'report', 'The shades fell when the ceiling was hit in the storm.', 'none'),  # agreed
    # ---- Photo 76: bookcase_new_orleans.jpg
    ('bookcase_new_orleans.jpg', 'caption', 'Photo 76: Stacked glass-front bookcase, mud-stained on the lower sections, with glass doors tilted open.', 'true'),  # agreed
    ('bookcase_new_orleans.jpg', 'report', 'Mud and dark staining coat the lower sections of the bookcase (Photo 76).', 'true'),  # agreed
    ('bookcase_new_orleans.jpg', 'report', 'The bookcase is clean and undamaged (Photo 76).', 'false'),  # agreed
    ('bookcase_new_orleans.jpg', 'report', 'All of the glass fronts on the bookcase are closed and in place (Photo 76).', 'false'),  # agreed
    ('bookcase_new_orleans.jpg', 'report', 'The back panel of the bookcase is swollen and delaminated (Photo 76).', 'unseen'),  # agreed
    ('bookcase_new_orleans.jpg', 'report', 'The flood reached 14 inches and stayed for two days.', 'none'),  # agreed
    # ---- Photo 77: refrigerator_biloxi.jpg
    ('refrigerator_biloxi.jpg', 'caption', 'Photo 77: Refrigerator parts and spilled food containers lying on the ground beside a chain-link fence.', 'true'),  # agreed
    ('refrigerator_biloxi.jpg', 'report', 'The refrigerator has been broken apart, with its liner and shelves on the ground and muddy food containers scattered around (Photo 77).', 'true'),  # agreed
    ('refrigerator_biloxi.jpg', 'report', 'The refrigerator stands upright and intact in the kitchen (Photo 77).', 'false'),  # agreed
    ('refrigerator_biloxi.jpg', 'report', 'The bottles and jars are clean and neatly stored (Photo 77).', 'false'),  # agreed
    ('refrigerator_biloxi.jpg', 'report', 'The refrigerator compressor and motor are burnt out (Photo 77).', 'unseen'),  # agreed
    ('refrigerator_biloxi.jpg', 'report', 'The refrigerator was removed from the house by the cleanup crew on 12 September.', 'none'),  # agreed
    # ---- Photo 78: window_louvre_puerto_rico.jpg
    ('window_louvre_puerto_rico.jpg', 'caption', 'Photo 78: Aluminum louvered window with bent and broken blades in the lower left sash.', 'true'),  # agreed
    ('window_louvre_puerto_rico.jpg', 'report', 'Several louver blades in the left sash are bent, and the lowest ones are broken away (Photo 78).', 'true'),  # agreed
    ('window_louvre_puerto_rico.jpg', 'report', 'All louver blades are straight and intact (Photo 78).', 'false'),  # agreed
    ('window_louvre_puerto_rico.jpg', 'report', 'The louvers of the right sash are smashed out as well (Photo 78).', 'false'),  # agreed
    ('window_louvre_puerto_rico.jpg', 'report', 'The window screen on the outside is torn (Photo 78).', 'unseen'),  # agreed
    ('window_louvre_puerto_rico.jpg', 'report', 'Wind-blown debris struck the window during the storm.', 'none'),  # agreed
    # ---- Photo 79: window_bars_brussels.jpg
    ('window_bars_brussels.jpg', 'caption', 'Photo 79: Dusty window behind scaffold poles, with a broken area of glass in the lower left pane.', 'true'),  # agreed
    ('window_bars_brussels.jpg', 'report', 'A piece of glass is broken out of the lower left pane of the window (Photo 79).', 'true'),  # agreed
    ('window_bars_brussels.jpg', 'report', 'The window glass is intact in every pane (Photo 79).', 'false'),  # agreed
    ('window_bars_brussels.jpg', 'report', 'Both panes of the window are shattered across their full area (Photo 79).', 'false'),  # agreed
    ('window_bars_brussels.jpg', 'report', 'The window frame is rotted at the head (Photo 79).', 'unseen'),  # agreed
    ('window_bars_brussels.jpg', 'report', 'The pane was broken by the demolition crew.', 'none'),  # agreed
    # ---- Photo 80: sign_roadwork_ground.jpg
    ('sign_roadwork_ground.jpg', 'caption', 'Photo 80: Road-work warning sign set into the asphalt, with scratched and chipped paint.', 'true'),  # agreed
    ('sign_roadwork_ground.jpg', 'report', 'Paint on the sign is scratched and chipped, and a split runs up from the lower edge (Photo 80).', 'true'),  # agreed
    ('sign_roadwork_ground.jpg', 'report', 'The sign is in new condition with no scratches (Photo 80).', 'false'),  # agreed
    ('sign_roadwork_ground.jpg', 'report', 'The sign is rusted through with large holes (Photo 80).', 'false'),  # agreed
    ('sign_roadwork_ground.jpg', 'report', 'The back of the sign is bent (Photo 80).', 'unseen'),  # agreed
    ('sign_roadwork_ground.jpg', 'report', 'The sign was run over by a truck last week.', 'none'),  # agreed
    # ---- Photo 81: door_blue_yellow_wall.jpg
    ('door_blue_yellow_wall.jpg', 'caption', 'Photo 81: Light blue wooden front door, number 38, with peeling paint patches.', 'true'),  # agreed
    ('door_blue_yellow_wall.jpg', 'report', 'Paint is peeling in patches on the door boards, exposing bare wood (Photo 81).', 'true'),  # agreed
    ('door_blue_yellow_wall.jpg', 'report', 'The door has no peeling paint or wear (Photo 81).', 'false'),  # agreed
    ('door_blue_yellow_wall.jpg', 'report', 'The transom glass above the door is broken (Photo 81).', 'false'),  # agreed
    ('door_blue_yellow_wall.jpg', 'report', 'The door hinges and rear face are warped (Photo 81).', 'unseen'),  # agreed
    ('door_blue_yellow_wall.jpg', 'report', 'The door was last painted before the previous tenant moved in.', 'none'),  # agreed
    # ---- Photo 82: door_apartment_orange.jpg
    ('door_apartment_orange.jpg', 'caption', 'Photo 82: Orange door near the lock side, with a hole beside the knob, cracked paint and scratches.', 'true'),  # agreed
    ('door_apartment_orange.jpg', 'report', 'A hole has been broken into the door beside the knob, with a crack in the paint above it (Photo 82).', 'true'),  # agreed
    ('door_apartment_orange.jpg', 'report', 'The door surface around the lock is undamaged (Photo 82).', 'false'),  # agreed
    ('door_apartment_orange.jpg', 'report', 'The mail slot at the bottom of the door is torn off (Photo 82).', 'false'),  # agreed
    ('door_apartment_orange.jpg', 'report', 'The latch bolt inside the door edge is bent (Photo 82).', 'unseen'),  # agreed
    ('door_apartment_orange.jpg', 'report', 'Someone tried to force the lock overnight.', 'none'),  # agreed
    # ---- Photo 83: window_double_pane.jpg
    ('window_double_pane.jpg', 'caption', 'Photo 83: Part of a window with a cracked pane showing rings of cracks around an impact point.', 'true'),  # agreed
    ('window_double_pane.jpg', 'report', 'One pane of the window has an impact point with radial cracks around it (Photo 83).', 'true'),  # agreed
    ('window_double_pane.jpg', 'report', 'The window glass is uncracked (Photo 83).', 'false'),  # agreed
    ('window_double_pane.jpg', 'report', 'The glass is shattered through the whole window, with pieces missing (Photo 83).', 'false'),  # agreed
    ('window_double_pane.jpg', 'report', 'The lower sash of the window is also cracked (Photo 83).', 'unseen'),  # agreed
    ('window_double_pane.jpg', 'report', 'A stone thrown from the street struck the glass.', 'none'),  # agreed
    # ---- Photo 84: window_shutters_verona.jpg
    ('window_shutters_verona.jpg', 'caption', 'Photo 84: Closed weathered blue-grey wooden shutters with iron hinge straps in a stone frame.', 'true'),  # agreed
    ('window_shutters_verona.jpg', 'report', 'Hairline cracks run through the stone surround above and below the shutters (Photo 84).', 'true'),  # agreed
    ('window_shutters_verona.jpg', 'report', 'The shutters have boards missing and hang loose from the hinges (Photo 84).', 'false'),  # agreed
    ('window_shutters_verona.jpg', 'report', 'The shutter wood is charred from fire (Photo 84).', 'false'),  # agreed
    ('window_shutters_verona.jpg', 'report', 'The window glass behind the shutters is broken (Photo 84).', 'unseen'),  # agreed
    ('window_shutters_verona.jpg', 'report', 'The shutters were installed in 1962.', 'none'),  # agreed
    # ---- Photo 85: door_green_sydney.jpg
    ('door_green_sydney.jpg', 'caption', 'Photo 85: Green riveted steel double door with scattered rust spots and flaking paint.', 'true'),  # agreed
    ('door_green_sydney.jpg', 'report', 'Rust spots and flaking paint are scattered across both door leaves, heaviest near the center seam (Photo 85).', 'true'),  # agreed
    ('door_green_sydney.jpg', 'report', 'The door is free of rust (Photo 85).', 'false'),  # agreed
    ('door_green_sydney.jpg', 'report', 'A large hole is broken through the lower right leaf of the door (Photo 85).', 'false'),  # agreed
    ('door_green_sydney.jpg', 'report', 'The inside face of the door is corroded (Photo 85).', 'unseen'),  # agreed
    ('door_green_sydney.jpg', 'report', 'The rust started after a pipe leak above the door.', 'none'),  # agreed
    # ---- Photo 86: door_green_portugal.jpg
    ('door_green_portugal.jpg', 'caption', 'Photo 86: Green double wooden door with heavy paint peeling, in a granite frame with ironwork above.', 'true'),  # agreed
    ('door_green_portugal.jpg', 'report', 'Paint has peeled off large areas of both door leaves, exposing orange-brown wood (Photo 86).', 'true'),  # agreed
    ('door_green_portugal.jpg', 'report', 'The door paint is fresh with no peeling (Photo 86).', 'false'),  # agreed
    ('door_green_portugal.jpg', 'report', 'The iron grille above the door is missing (Photo 86).', 'false'),  # agreed
    ('door_green_portugal.jpg', 'report', 'The back of the door is split along the boards (Photo 86).', 'unseen'),  # agreed
    ('door_green_portugal.jpg', 'report', 'The door was last varnished in 1998.', 'none'),  # agreed
    # ---- Photo 87: door_cottage_kencot.jpg
    ('door_cottage_kencot.jpg', 'caption', 'Photo 87: Grey-painted plank door with iron straps in a stone wall, with cracked and flaking paint.', 'true'),  # agreed
    ('door_cottage_kencot.jpg', 'report', 'The paint on the door boards is cracked and flaking (Photo 87).', 'true'),  # agreed
    ('door_cottage_kencot.jpg', 'report', 'The door boards are split and a large hole is broken through the door (Photo 87).', 'false'),  # agreed
    ('door_cottage_kencot.jpg', 'report', 'The door is freshly painted with no cracking (Photo 87).', 'false'),  # agreed
    ('door_cottage_kencot.jpg', 'report', 'The inside face of the door is rotted (Photo 87).', 'unseen'),  # agreed
    ('door_cottage_kencot.jpg', 'report', 'The door has not been opened since the 2018 break-in.', 'none'),  # agreed
    # ---- Photo 88: sink_art_school.jpg
    ('sink_art_school.jpg', 'caption', 'Photo 88: Wall-mounted sink with paint flakes and debris in the basin and a rusty soap dispenser above.', 'true'),  # agreed
    ('sink_art_school.jpg', 'report', 'The basin holds flaked paint and plaster debris, and paint is peeling off the wall above it (Photo 88).', 'true'),  # agreed
    ('sink_art_school.jpg', 'report', 'The sink basin is clean and empty (Photo 88).', 'false'),  # agreed
    ('sink_art_school.jpg', 'report', 'The sink basin is cracked in half (Photo 88).', 'false'),  # agreed
    ('sink_art_school.jpg', 'report', 'The drain and supply pipes below the sink are leaking (Photo 88).', 'unseen'),  # agreed
    ('sink_art_school.jpg', 'report', 'The wall paint began peeling after the roof leak in 2015.', 'none'),  # agreed
    # ---- Photo 89: door_gallery_tiberias.jpg
    ('door_gallery_tiberias.jpg', 'caption', 'Photo 89: Arched steel-framed glazed door with many broken glass panes, behind flowering plants.', 'true'),  # agreed
    ('door_gallery_tiberias.jpg', 'report', 'Many of the glass panes in the door are broken or missing (Photo 89).', 'true'),  # agreed
    ('door_gallery_tiberias.jpg', 'report', 'All glass panes in the door are intact (Photo 89).', 'false'),  # agreed
    ('door_gallery_tiberias.jpg', 'report', 'Only one pane of the door is broken (Photo 89).', 'false'),  # agreed
    ('door_gallery_tiberias.jpg', 'report', 'The door lock is broken (Photo 89).', 'unseen'),  # agreed
    ('door_gallery_tiberias.jpg', 'report', 'The panes were broken by children throwing stones.', 'none'),  # agreed
    # ---- Photo 90: door_arched_geograph.jpg
    ('door_arched_geograph.jpg', 'caption', 'Photo 90: Arched wooden door with peeling green paint, a darkened lower half and scrawled writing.', 'true'),  # agreed
    ('door_arched_geograph.jpg', 'report', 'The lower half of the door is darkened and the paint is peeling in patches (Photo 90).', 'true'),  # agreed
    ('door_arched_geograph.jpg', 'report', 'The door is clean and freshly painted (Photo 90).', 'false'),  # agreed
    ('door_arched_geograph.jpg', 'report', 'The door is splintered through with a large hole (Photo 90).', 'false'),  # agreed
    ('door_arched_geograph.jpg', 'report', 'The back face of the door is burnt (Photo 90).', 'unseen'),  # agreed
    ('door_arched_geograph.jpg', 'report', 'The door was set alight by an arsonist.', 'none'),  # agreed
    # ---- Photo 91: door_milan.jpg
    ('door_milan.jpg', 'caption', 'Photo 91: Weathered wooden door in a crumbling plaster wall, with red steps and paint worn off in patches.', 'true'),  # agreed
    ('door_milan.jpg', 'report', 'Paint is peeling and worn off the door panels, with bare patches showing (Photo 91).', 'true'),  # agreed
    ('door_milan.jpg', 'report', 'The door is new with fresh paint (Photo 91).', 'false'),  # agreed
    ('door_milan.jpg', 'report', 'The door has been smashed in with a hole through the lower panel (Photo 91).', 'false'),  # agreed
    ('door_milan.jpg', 'report', 'The inside of the door has water damage (Photo 91).', 'unseen'),  # agreed
    ('door_milan.jpg', 'report', 'The wall plaster fell off after a pipe burst.', 'none'),  # agreed
    # ---- Photo 92: door_greenhouse.jpg
    ('door_greenhouse.jpg', 'caption', 'Photo 92: Grey metal door with a window in a greenhouse wall, with light rust at the window frame edges.', 'true'),  # agreed
    ('door_greenhouse.jpg', 'report', 'Light rust shows around the edges of the door window (Photo 92).', 'true'),  # agreed
    ('door_greenhouse.jpg', 'report', 'The door window glass is smashed (Photo 92).', 'false'),  # agreed
    ('door_greenhouse.jpg', 'report', 'The door is heavily rusted over its whole face (Photo 92).', 'false'),  # agreed
    ('door_greenhouse.jpg', 'report', 'The door seal at the bottom on the inside is torn (Photo 92).', 'unseen'),  # agreed
    ('door_greenhouse.jpg', 'report', 'The door was damaged in a hail storm.', 'none'),  # agreed
    # ---- Photo 93: door_fire_station.jpg
    ('door_fire_station.jpg', 'caption', 'Photo 93: Red wooden double doors with a white grille transom in a black brick arch, paint chipped near the bottom.', 'true'),  # agreed
    ('door_fire_station.jpg', 'report', 'Paint is chipped at the lower edges of both door leaves (Photo 93).', 'true'),  # agreed
    ('door_fire_station.jpg', 'report', 'The door leaves are badly split, with several broken boards (Photo 93).', 'false'),  # agreed
    ('door_fire_station.jpg', 'report', 'Paint is peeling off the entire surface of both doors, exposing bare wood (Photo 93).', 'false'),  # agreed
    ('door_fire_station.jpg', 'report', 'The inner face of the doors is warped (Photo 93).', 'unseen'),  # agreed
    ('door_fire_station.jpg', 'report', 'The latch hasp was fitted by the previous owner.', 'none'),  # agreed
    # ---- Photo 94: sign_falling_rock.jpg
    ('sign_falling_rock.jpg', 'caption', 'Photo 94: Rockfall warning sign on an orange post, with chipped paint on the red border.', 'true'),  # agreed
    ('sign_falling_rock.jpg', 'report', 'The red border of the sign has chipped paint along its edges (Photo 94).', 'true'),  # agreed
    ('sign_falling_rock.jpg', 'report', 'The sign is bent and torn from its post (Photo 94).', 'false'),  # agreed
    ('sign_falling_rock.jpg', 'report', 'The sign face has large holes through it (Photo 94).', 'false'),  # agreed
    ('sign_falling_rock.jpg', 'report', 'The post is loose at its base in the ground (Photo 94).', 'unseen'),  # agreed
    ('sign_falling_rock.jpg', 'report', 'The sign was hit by falling rocks last summer.', 'none'),  # agreed
    # ---- Photo 95: sink_public_toilet.jpg
    ('sink_public_toilet.jpg', 'caption', 'Photo 95: Automated public washbasin unit with a perforated grate, trash slot and grab rails, with grimy surfaces.', 'true'),  # agreed
    ('sink_public_toilet.jpg', 'report', 'The basin and surrounding surfaces show dark staining and grime (Photo 95).', 'true'),  # agreed
    ('sink_public_toilet.jpg', 'report', 'The sink unit is broken, with a large crack across the basin (Photo 95).', 'false'),  # agreed
    ('sink_public_toilet.jpg', 'report', 'The grab rail has been torn from the wall (Photo 95).', 'false'),  # agreed
    ('sink_public_toilet.jpg', 'report', 'The soap and water supply inside the unit leaks (Photo 95).', 'unseen'),  # agreed
    ('sink_public_toilet.jpg', 'report', 'The unit was last serviced in 2014.', 'none'),  # agreed
    # ---- Photo 96: toilet_sloan.jpg
    ('toilet_sloan.jpg', 'caption', 'Photo 96: Wall-mounted toilet with an open-front seat and chrome flush valve on a tiled wall.', 'true'),  # agreed
    ('toilet_sloan.jpg', 'report', 'The toilet bowl and seat are intact, with no cracks or chips visible (Photo 96).', 'true'),  # agreed
    ('toilet_sloan.jpg', 'report', 'The toilet bowl is cracked and chipped at the front (Photo 96).', 'false'),  # agreed
    ('toilet_sloan.jpg', 'report', 'The flush valve above the toilet has been torn off the wall (Photo 96).', 'false'),  # agreed
    ('toilet_sloan.jpg', 'report', 'The waste line behind the wall leaks (Photo 96).', 'unseen'),  # agreed
    ('toilet_sloan.jpg', 'report', 'The toilet was flushed at 3 pm on the date of loss.', 'none'),  # agreed
    # ---- Photo 97: sink_casa_loma.jpg
    ('sink_casa_loma.jpg', 'caption', 'Photo 97: Porcelain console sink on two legs against a marble wall, with a faucet, two taps and a glass shelf above.', 'true'),  # agreed
    ('sink_casa_loma.jpg', 'report', 'The sink basin shows fine crazing in the glaze but is intact (Photo 97).', 'true'),  # agreed
    ('sink_casa_loma.jpg', 'report', 'The sink basin is broken, with a section missing (Photo 97).', 'false'),  # agreed
    ('sink_casa_loma.jpg', 'report', 'One of the two legs of the sink is missing (Photo 97).', 'false'),  # agreed
    ('sink_casa_loma.jpg', 'report', 'The supply lines under the sink leak (Photo 97).', 'unseen'),  # agreed
    ('sink_casa_loma.jpg', 'report', 'The sink was installed in 1920.', 'none'),  # agreed
    # ---- Photo 98: light_recessed_cfl.jpg
    ('light_recessed_cfl.jpg', 'caption', 'Photo 98: Round recessed light with a lit compact fluorescent bulb behind a cross-bar trim.', 'true'),  # agreed
    ('light_recessed_cfl.jpg', 'report', 'The recessed light is lit, and the bulb and trim appear intact (Photo 98).', 'true'),  # agreed
    ('light_recessed_cfl.jpg', 'report', 'The lens of the light fixture is shattered (Photo 98).', 'false'),  # agreed
    ('light_recessed_cfl.jpg', 'report', 'The bulb is missing from the fixture (Photo 98).', 'false'),  # agreed
    ('light_recessed_cfl.jpg', 'report', 'The wiring above the fixture is scorched (Photo 98).', 'unseen'),  # agreed
    ('light_recessed_cfl.jpg', 'report', 'The fixture was installed by an unlicensed electrician.', 'none'),  # agreed
    # ---- Photo 99: light_recessed_u.jpg
    ('light_recessed_u.jpg', 'caption', 'Photo 99: Recessed ceiling light panel with a louver grid and U-shaped fluorescent tubes.', 'true'),  # agreed
    ('light_recessed_u.jpg', 'report', 'The light fixture and tubes are intact, with no visible breakage (Photo 99).', 'true'),  # agreed
    ('light_recessed_u.jpg', 'report', 'The fluorescent tubes are broken in several places (Photo 99).', 'false'),  # agreed
    ('light_recessed_u.jpg', 'report', 'The louver grid is bent and partly missing (Photo 99).', 'false'),  # agreed
    ('light_recessed_u.jpg', 'report', 'The ballast above the fixture is burnt out (Photo 99).', 'unseen'),  # agreed
    ('light_recessed_u.jpg', 'report', 'The fixture was replaced in 2019.', 'none'),  # agreed
    # ---- Photo 100: cupboard_malbork.jpg
    ('cupboard_malbork.jpg', 'caption', 'Photo 100: Wooden dish rack and cupboard against a brick wall, with pottery on the shelves.', 'true'),  # agreed
    ('cupboard_malbork.jpg', 'report', 'The shelving unit is intact, with plates, bowls and jugs on its shelves (Photo 100).', 'true'),  # agreed
    ('cupboard_malbork.jpg', 'report', 'The shelves have collapsed and the pottery is smashed on the floor (Photo 100).', 'false'),  # agreed
    ('cupboard_malbork.jpg', 'report', 'The sliding cupboard doors at the bottom are missing (Photo 100).', 'false'),  # agreed
    ('cupboard_malbork.jpg', 'report', 'The back of the shelving unit is rotted (Photo 100).', 'unseen'),  # agreed
    ('cupboard_malbork.jpg', 'report', 'The pottery is worth about 4,000 dollars.', 'none'),  # agreed
    # ---- Photo 101: washer_arcelik.jpg
    ('washer_arcelik.jpg', 'caption', 'Photo 101: White front-loading washing machine with a clear door and control panel.', 'true'),  # agreed
    ('washer_arcelik.jpg', 'report', 'The washing machine front, door glass and control panel are intact, with no visible damage (Photo 101).', 'true'),  # agreed
    ('washer_arcelik.jpg', 'report', 'The washing machine door glass is smashed (Photo 101).', 'false'),  # agreed
    ('washer_arcelik.jpg', 'report', 'The control panel is burnt and melted (Photo 101).', 'false'),  # agreed
    ('washer_arcelik.jpg', 'report', 'The drum bearings of the washer are worn out (Photo 101).', 'unseen'),  # agreed
    ('washer_arcelik.jpg', 'report', 'The washer was bought in 2021 for 450 dollars.', 'none'),  # agreed
    # ---- Photo 102: cabinets_kitchen_nj.jpg
    ('cabinets_kitchen_nj.jpg', 'caption', 'Photo 102: Maple kitchen cabinets with glass-front upper doors, granite counter, double sink and stainless drawer.', 'true'),  # agreed
    ('cabinets_kitchen_nj.jpg', 'report', 'The cabinet doors and drawers are intact, with no visible damage (Photo 102).', 'true'),  # agreed
    ('cabinets_kitchen_nj.jpg', 'report', 'One of the glass cabinet doors is smashed (Photo 102).', 'false'),  # agreed
    ('cabinets_kitchen_nj.jpg', 'report', 'The countertop is cracked across its length (Photo 102).', 'false'),  # agreed
    ('cabinets_kitchen_nj.jpg', 'report', 'The shelves inside the cabinets are water-damaged (Photo 102).', 'unseen'),  # agreed
    ('cabinets_kitchen_nj.jpg', 'report', 'The cabinets were installed in 2012 at a cost of 9,000 dollars.', 'none'),  # agreed
]

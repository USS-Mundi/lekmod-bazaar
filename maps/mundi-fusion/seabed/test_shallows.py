"""Tests shallows.py, the shallows' look. Usage: python3 test_shallows.py"""
import itertools, math
import numpy as np
from scipy import ndimage
import shallows as sh
import terrain_library as tl

GAME_PIECES, GAME_ROWS = 299, 385024        # what the game's own library holds
ROWS_A_SHELF = 4 * sh.SIZE
OPEN, NOT_OPEN, SHALLOWS = tl.OPEN_WATER, 0xffffffff ^ tl.OPEN_WATER, 1 << tl.REEF
FLAT = 1 << 0 | 1 << 1 | 1 << 2                             # flat grass, plains and desert
COLD = 1 << 3 | 1 << 4 | 1 << 8 | 1 << 9 | 1 << 10          # flat tundra and snow, their hills, and mountains
HIGH_GROUND = 0x1f << 5 | 1 << 10                           # the five hills and the mountain
LOWEST_LAND = 14906
SAND, STONE, GREY, COAST_FLOOR = sh.YELLOW_SAND, sh.STONE, sh.COLD_STONE, sh.COAST_FLOOR
NO_OPEN_SIDE = (False,) * 6

shelves = sh.shelves()
made = {}
for s in shelves:
    made.setdefault((s["tier"], s["open"]), []).append(s)
combos = set(itertools.product((False, True), repeat=6))
yy, xx = np.mgrid[0:sh.SIZE, 0:sh.SIZE]
r = np.hypot(xx - sh.CENTRE[0], yy - sh.CENTRE[1])
inside = r <= 30


def of(tier):
    """The sets of open sides a kind has a shelf for."""
    return {sides for kind, sides in made if kind == tier}


def look_of(s):
    """The settings a shelf was drawn with, but for a quiet one's fewer banks."""
    look = sh.LOOKS[s["tier"]]
    return dict(look, **(sh.BEDROCK if s["under"] else sh.SHINGLE)) if s["grey"] else look


def at(image, offset, share):
    """An image's value that share of the way from the tile's centre to a neighbour's."""
    return image[int(round(sh.CENTRE[1] + offset[1] * share)), int(round(sh.CENTRE[0] + offset[0] * share))]


def closed_edge(s, within=2.5):
    """The points of a shelf's bed along the edges it shares with land or more shallows, corner to corner."""
    closed = [far for far, is_open in zip(sh.EDGE_DISTANCES, s["open"]) if not is_open]
    if not closed:
        return np.zeros_like(inside)
    return (np.min(closed, axis=0) < within) & (s["texture"] != COAST_FLOOR) & (r <= 37)


def turned(a, b):
    """The angle between two lines, whichever way each points."""
    return abs((a - b + math.pi / 2) % math.pi - math.pi / 2)


def test_fits_the_library():
    assert len({s["name"] for s in shelves}) == len(shelves) and all(s["name"].isalnum() for s in shelves)
    assert sum(len(s["continents"]) for s in shelves) + GAME_PIECES <= tl.MOST_PIECES
    assert len(shelves) * ROWS_A_SHELF + GAME_ROWS <= tl.MOST_ROWS
    for s in shelves:
        for key, kind in (("height", np.uint16), ("texture", np.uint8), ("height_blend", np.uint8), ("texture_blend", np.uint8)):
            assert s[key].shape == (sh.SIZE, sh.SIZE) and s[key].dtype == kind, (s["name"], key)
    assert len({s["height"].tobytes() for s in shelves}) == len(shelves), "two shelves are the same"
    again = sh.shelves()
    assert [a["name"] for a in again] == [s["name"] for s in shelves]
    assert all((a["height"] == b["height"]).all() and (a["texture"] == b["texture"]).all() for a, b in zip(shelves, again))


def test_kinds_and_priorities():
    """Four kinds, each tried on its own because the game picks at random among equals. Only the sandy shelves cover
    every set of neighbours. No shelf above priority 2 names a hill or a mountain: one that did crashed the game."""
    assert sh.FLAT_WARM == FLAT and sh.COLD == COLD
    assert sh.TIERS == {"field": (SHALLOWS, 4), "warm": (SHALLOWS | FLAT, 3), "cold": (SHALLOWS | COLD, 2), "sandy": (NOT_OPEN, 1)}
    assert all(not kinds & HIGH_GROUND for kinds, priority in sh.TIERS.values() if priority > 2)
    assert {tier for tier, _ in made} == set(sh.TIERS)
    assert of("sandy") == combos
    assert of("field") == {c for c in combos if sum(c) <= 4}
    assert of("warm") <= {c for c in combos if 1 <= sum(c) <= 3} and len(of("warm")) >= 8
    # cold: a shore's shelter, a headland, and a ford one tile wide
    assert {c for c in combos if sum(c) <= 2} <= of("cold") and all(sum(c) <= 4 for c in of("cold"))
    west_and_east_closed = tuple(k not in (2, 3) for k in range(6))
    assert west_and_east_closed in of("cold") and tuple(k != 2 for k in range(6)) not in of("cold")
    for s in shelves:
        closed, priority = sh.TIERS[s["tier"]]
        assert s["priority"] == priority and s["continents"] == (0, 1, 2, 3, 4), s["name"]
        assert s["neighbours"] == [OPEN if is_open else closed for is_open in s["open"]], s["name"]


def test_open_water_is_all_that_is_neither_land_nor_shallows():
    """Coast, ocean, and any kind of water tile this tool has no name for."""
    assert OPEN & (1 << tl.COAST) and OPEN & (1 << tl.OCEAN) and OPEN >> 27 == 0x1f
    assert not OPEN & 0x7ff and not OPEN & SHALLOWS


def test_textures():
    """A sandy shelf is sand and the coast's floor, the most a shelf beside a warm hill has had in a map that loaded.
    No other shelf has more than three textures."""
    assert (SAND, STONE, GREY) == (20, 3, 40)
    assert sh.LOOKS["sandy"]["sandy"] == 1 and sh.LOOKS["sandy"]["edge_sand"] == 1
    for s in shelves:
        used = set(np.unique(s["texture"]))
        assert used <= {SAND, look_of(s)["rock"], COAST_FLOOR}, s["name"]
        if s["tier"] == "sandy":
            assert used <= {SAND, COAST_FLOOR}, s["name"]


def test_depths():
    """The crests stay under the water, and out in a field the bed lies deeper, with less of it in banks."""
    assert max(look["top"] for look in sh.LOOKS.values()) <= 13400
    for shore in ("sandy", "warm", "cold"):
        assert sh.LOOKS["field"]["level"] <= sh.LOOKS[shore]["level"] - 600
        assert sh.LOOKS["field"]["bars"] < sh.LOOKS[shore]["bars"]
    assert sh.LOOKS["warm"]["level"] == sh.LOOKS["sandy"]["level"] and sh.LOOKS["warm"]["top"] == sh.LOOKS["sandy"]["top"]
    for s in shelves:
        look = look_of(s)
        highest = look["head"] + look["crag"] if look["heads"] else look["top"]
        assert look["rim"] <= s["height"].min() and s["height"].max() <= highest, s["name"]


def test_bed_meets_its_neighbours():
    """A tile's middle is its own bed. Toward open water the bed gives way to the coast's floor at the coast's depth;
    toward land or more shallows it runs to the tile's edge and past it."""
    for s in shelves:
        look = look_of(s)
        middle = r <= 9
        assert (s["texture"][middle] != COAST_FLOOR).all() and s["height"][middle].min() >= look["floor"] - 150, s["name"]
        for offset, is_open in zip(tl.NEIGHBOUR_OFFSETS, s["open"]):
            if is_open:
                assert at(s["texture"], offset, 0.5) == COAST_FLOOR, s["name"]
                assert at(s["height"], offset, 0.5) <= look["rim"] + 300, s["name"]
                assert at(s["texture"], offset, 0.15) != COAST_FLOOR, s["name"]
            else:
                assert all(at(s["texture"], offset, share) != COAST_FLOOR for share in (0.25, 0.5, 0.6)), s["name"]
                assert at(s["height"], offset, 0.5) >= look["floor"] - 500, s["name"]


def test_hold_on_the_tile():
    """A shelf covers its tile whole and fades out smoothly, to nothing before the piece's edge."""
    for s in shelves:
        look = look_of(s)
        for blend in (s["height_blend"], s["texture_blend"]):
            assert (blend[r <= look["plateau"]] == 255).all() and (blend[r >= look["reach"]] == 0).all()
            ring = [blend[(r >= a) & (r < a + 2)].mean() for a in range(int(look["plateau"]), int(look["reach"]), 2)]
            steps = [a - b for a, b in zip(ring, ring[1:])]
            assert min(steps) >= 0 and max(steps) < 40, s["name"]
            assert blend[(r > 33) & (r < 36)].mean() > 110 > blend[(r > 42) & (r < 45)].mean(), s["name"]


def test_banks_and_pools():
    """A tile with shallows all round is mostly flats at its kind's depth, with banks, and a pool in the lee of each
    bank. Sand lies smooth and rock is knobbly, with no sharp face on either."""
    core = r <= 20
    roughness = {"field": [], "sandy": []}
    for tier in roughness:
        look = sh.LOOKS[tier]
        for s in made[tier, NO_OPEN_SIDE]:
            h = s["height"].astype(float)
            assert abs(h[inside].mean() - look["level"]) < 120, (s["name"], h[inside].mean())
            assert (h[inside] > look["level"] - 250).mean() > 0.55 and (h[inside] < look["level"] - 250).mean() > 0.03
            bar = h > look["level"] + 0.5 * (look["top"] - look["level"])
            pool = h < look["level"] - 0.5 * (look["level"] - look["floor"])
            if not s["quiet"]:
                assert (bar & inside).mean() > 0.006 and (pool & inside).mean() > 0.012, s["name"]
            if tier == "sandy":     # (on rock the lumps make pools of their own; a spit takes the place of some banks)
                near_bar = ndimage.distance_transform_edt(~bar) <= 14
                assert near_bar[pool & inside].mean() > (0.6 if s["spit"] else 0.75), s["name"]
            steepest = max(np.abs(np.diff(h, axis=0))[inside[1:] & inside[:-1]].max(),
                           np.abs(np.diff(h, axis=1))[inside[:, 1:] & inside[:, :-1]].max())
            assert steepest < (0.2 if tier == "sandy" else 0.5) * (look["top"] - look["floor"]), (s["name"], steepest)
            off_bars = ndimage.distance_transform_edt(~bar) > 5
            roughness[tier].append(np.abs(h - ndimage.gaussian_filter(h, 2.5))[inside & off_bars].mean())
            sand = s["texture"] == SAND
            if tier == "sandy":
                assert sand[core].all(), s["name"]
            else:
                assert 0.3 < sand[inside].mean() < 0.65, (s["name"], sand[inside].mean())
                if not s["grey"] and 0.05 < sand[core].mean() < 0.95:     # sand on the banks, rock in the low
                    assert h[core & sand].mean() > h[core & ~sand].mean() + 100, s["name"]
    assert np.mean(roughness["field"]) > 1.08 * np.mean(roughness["sandy"]), roughness


def test_banks_are_flat_topped():
    """A sandy tile's banks are flat on top, just under the water, with a steep side that casts a shadow. They keep to
    the bed that stands, so a tile with open water on some sides has its bank too."""
    def banked(s):
        return (s["height"][inside] > sh.LOOKS["sandy"]["top"] - 100).mean()
    assert 1.5 <= sh.LOOKS["sandy"]["steep"] <= 2 and sh.BASE["stretch"] >= 3
    assert all(banked(s) > 0.04 for s in made["sandy", NO_OPEN_SIDE])
    some_open = [banked(s) for s in shelves if s["tier"] == "sandy" and 1 <= sum(s["open"]) <= 4]
    assert np.mean([share > 0.015 for share in some_open]) > 0.8, sorted(some_open)[:12]


def test_fall_toward_open_water():
    """The bed goes down over a third of a tile, but beside a closed side it still runs whole into what is there."""
    assert sh.BASE["falls"] - sh.BASE["gone"] >= 20 and sh.BASE["falls_beside"] <= 15
    for tier in ("field", "sandy"):
        look, fallen = sh.LOOKS[tier], {0.15: [], 0.3: []}
        for k in range(6):
            s = made[tier, tuple(i == k for i in range(6))][0]
            for share in fallen:
                height = float(at(s["height"], tl.NEIGHBOUR_OFFSETS[k], share))
                fallen[share].append((look["level"] - height) / (look["level"] - look["rim"]))
        assert np.median(fallen[0.3]) > 0.3 and np.median(fallen[0.3]) > np.median(fallen[0.15]) + 0.15, (tier, fallen)


def test_texture_changes_under_deep_water():
    """The bed's texture gives way to the coast's floor only where the bed is down at the coast's depth. Higher up the
    line shows through the thin water, as a straight edge or a stray patch."""
    assert sh.BASE["down_by"] <= sh.BASE["green"] - 0.04
    for s in shelves:
        bed = s["texture"] != COAST_FLOOR
        last_of_bed = bed & ndimage.binary_dilation(~bed)
        floor = ~bed & (r <= 40)
        for part in (last_of_bed, floor):
            if part.any():
                assert s["height"][part].max() < look_of(s)["rim"] + 100, s["name"]


def test_rock_breaks_the_surface_only_off_cold_shores():
    """Off a cold shore an outcrop of boulders stands on a ledge of rock just clear of the water. Elsewhere nothing
    tops the banks: rocks there read as pebbles beside the sand's broad shapes."""
    assert all(sh.LOOKS[tier]["heads"] == 0 and sh.LOOKS[tier]["ledge"] == 0 for tier in ("field", "warm", "sandy"))
    assert sh.LOOKS["cold"]["heads"] > 0 and sh.LOOKS["cold"]["ledge"] > 0
    craggy, ledges, flat, tall = [], [], 0, 0
    for s in shelves:
        h = s["height"].astype(float)
        dry = h > LOWEST_LAND
        if s["tier"] != "cold":
            assert h.max() <= look_of(s)["top"], s["name"]
            continue
        assert h.max() <= 19000 and dry[inside].mean() < 0.12 and ndimage.label(dry)[1] <= 7, s["name"]
        if (h > 15300).sum() >= 30:     # (a boulder beside a shared edge or a fall is held lower)
            assert h.max() >= look_of(s)["head"] - 100, (s["name"], h.max())
            craggy.append(h.max() - np.median(h[dry]) > 300)
        if dry.any():
            assert (s["texture"][dry] == GREY).all(), s["name"]
            closed = [far for far, is_open in zip(sh.EDGE_DISTANCES, s["open"]) if not is_open]
            if closed:
                assert np.min(closed, axis=0)[dry].min() > 4, s["name"] + ": rock on a shared edge"
        if sum(s["open"]) <= 3:
            low = dry & (h < 15600) & inside
            ledges.append(low[inside].mean())
            flat += low.sum()
            tall += ((h >= 15600) & inside).sum()
    assert np.mean(craggy) > 0.85, "an outcrop's knobs are of several heights"
    # most tiles have a ledge, bigger on some than on others and never so big as to read as land
    assert np.mean([share > 0.012 for share in ledges]) > 0.75 and max(ledges) < 0.1 and max(ledges) > 1.4 * np.median(ledges)
    assert flat > 1.5 * tall, "more ledge than boulders"


def test_cold_shores_are_grey_shingle():
    """Off a cold shore the banks are grey shingle and sand lies in the low. The edges shared with a neighbour are part
    sand, part shingle, in patches, so the bed meets tundra and a sandy tile alike without a rim, and the line between
    the two wanders so that it does not draw the tile's own shape."""
    assert sh.TIERS["cold"][1] == 2
    assert sh.LOOKS["cold"]["mix_wander"] >= 5 and sh.BASE["mix_wander"] == 0
    sand_edge = edge = grey_banked = 0
    shingle = []
    for s in shelves:
        if s["tier"] != "cold":
            continue
        there = closed_edge(s)
        sand_edge += (s["texture"][there] == SAND).sum()
        edge += there.sum()
        if sum(s["open"]) <= 2:
            core = (r <= 16) & (s["texture"] != COAST_FLOOR)
            shingle.append((s["texture"][core] == GREY).mean())
            assert shingle[-1] > 0.35, (s["name"], shingle[-1])
            top = sh.LOOKS["cold"]["top"]
            banks = core & (s["height"] > top - 200) & (s["height"] <= top)
            if banks.sum() > 20:
                grey_banked += 1
                assert (s["texture"][banks] == GREY).mean() > 0.9, s["name"] + ": its banks are sand"
    assert 0.45 < sand_edge / edge < 0.75 and grey_banked > 10 and np.mean(shingle) > 0.6


def test_grey_stone_on_some_warm_and_field_tiles():
    """Some tiles out at sea and off flat warm shores have grey stone: as shingle on the banks, or as the bed under
    the water with banks of sand on it. Along the edges shared with a neighbour they are sand, as the neighbour is.
    Off a warm shore only such shelves exist, and the sandy ones take the rest."""
    assert sh.SHINGLE["rock"] == GREY and sh.SHINGLE["rock_high"]
    assert sh.BEDROCK["rock"] == GREY and not sh.BEDROCK["rock_high"]
    assert all(s["grey"] or not s["under"] for s in shelves) and not any(s["under"] for s in shelves if s["tier"] == "cold")
    assert 0.2 < np.mean([s["grey"] for s in shelves if s["tier"] == "field"]) < 0.4
    assert 0.3 < np.mean([s["under"] for s in shelves if s["grey"] and s["tier"] != "cold"]) < 0.7
    deep = made["field", NO_OPEN_SIDE]
    assert sorted(s["grey"] for s in deep) == [False, False, False, True, True] and sum(s["under"] for s in deep) == 1
    warm = [s for s in shelves if s["tier"] == "warm"]
    assert 10 <= len(warm) <= 20 and all(s["grey"] for s in warm), len(warm)
    edge_sand = edge_all = 0
    for s in shelves:
        if s["tier"] == "cold":
            continue
        grey = s["texture"] == GREY
        assert grey.any() == s["grey"], s["name"]
        if not s["grey"]:
            continue
        assert set(np.unique(s["texture"])) <= {SAND, GREY, COAST_FLOOR}, s["name"]
        if sum(s["open"]) <= 2:
            look, h = look_of(s), s["height"]
            core = (s["texture"] != COAST_FLOOR) & (r <= 16)
            assert 0.2 < grey[core].mean() < (0.95 if s["under"] else 0.85), (s["name"], grey[core].mean())
            if s["under"]:
                assert h[core & grey].mean() < h[core & ~grey].mean() - 100, s["name"] + ": its grey is not its low ground"
                assert (h[core & grey] < look["top"] - 200).mean() > 0.9, s["name"] + ": its grey is not under the water"
                banks = core & (h > look["level"] + 0.6 * (look["top"] - look["level"]))
                assert banks.sum() < 20 or (s["texture"][banks] == SAND).mean() > 0.85, s["name"] + ": its banks are not sand"
            else:
                assert h[core & grey].mean() > h[core & ~grey].mean() + 100, s["name"] + ": its grey is not its high ground"
        there = closed_edge(s)
        edge_sand += (s["texture"][there] == SAND).sum()
        edge_all += there.sum()
        assert there.sum() < 20 or (s["texture"][there] == SAND).mean() > 0.5, s["name"]
    assert edge_sand / edge_all > 0.8, edge_sand / edge_all


def test_field_tiles_are_sand_along_shared_edges():
    """Out at sea a tile is rock with sand on its banks, and nearly all sand along the edges it shares with a
    neighbour, so that it meets a sandy tile without a line."""
    sand = bed = 0
    for s in shelves:
        if s["tier"] == "field":
            there = closed_edge(s)
            sand += (s["texture"][there] == SAND).sum()
            bed += there.sum()
    assert sand / bed > 0.8, sand / bed


def test_two_shelves_where_tiles_repeat():
    """Along a straight run of a field's edge, and along a bridge one tile wide, every tile has the same neighbours.
    Those cases have two shelves, so the same bank does not stand at the same place on tile after tile."""
    for sides in of("field"):
        if not any(sides):
            continue
        stretches = sh.open_runs(sides)
        shut = [tl.NEIGHBOUR_OFFSETS[k] for k in range(6) if not sides[k]]
        repeats = len(stretches) == 1 and len(stretches[0]) <= 3 or len(shut) == 2 and tuple(np.add(*shut)) == (0, 0)
        assert sh.straight(sides) == repeats, sides
        assert len(made["field", sides]) == (2 if repeats else 1), sides
        if repeats:
            a, b = made["field", sides]
            assert np.abs(a["height"].astype(int) - b["height"].astype(int))[r <= 24].mean() > 150, sides


def test_banks_lie_along_the_edge_of_the_shallows():
    """Out at sea a tile along a straight run of the shallows' edge, or in a bridge one tile wide, lays its banks along
    that edge: with every tile's banks leaning the one way, a long bridge is a strip of slanted strokes. Everywhere
    else the banks lean alike, so that neighbours' banks do not cross."""
    assert sh.BASE["lean_spread"] <= 0.15
    along, across_edge, along_edge = 0, 0.0, 0.0
    for s in shelves:
        sides = s["open"]
        if s["tier"] != "field" or not sh.straight(sides):
            assert turned(s["lean"], sh.BASE["lean"]) <= sh.BASE["lean_spread"] + 1e-9, s["name"]
            continue
        stretches = sh.open_runs(sides)
        if len(stretches) == 1:
            out = np.sum([tl.NEIGHBOUR_OFFSETS[k] for k in stretches[0]], axis=0)
            edge = math.atan2(out[0], -out[1])
        else:
            shut = next(tl.NEIGHBOUR_OFFSETS[k] for k in range(6) if not sides[k])
            edge = math.atan2(shut[1], shut[0])
        assert turned(s["lean"], edge) <= sh.BASE["lean_spread"] + 1e-9, (s["name"], s["lean"], edge)
        along += 1
        if sum(sides) == 1:     # the bed's slopes face across the edge's line more than along it
            gy, gx = np.gradient(ndimage.gaussian_filter(s["height"].astype(float), 1.5))
            open_edges = [far for far, is_open in zip(sh.EDGE_DISTANCES, sides) if is_open]
            standing = (r <= 22) & (np.min(open_edges, axis=0) > 30)
            across_edge += ((-gx * math.sin(edge) + gy * math.cos(edge))[standing] ** 2).sum()
            along_edge += ((gx * math.cos(edge) + gy * math.sin(edge))[standing] ** 2).sum()
    assert along >= 30 and across_edge > 1.5 * along_edge, (along, across_edge / along_edge)


def test_some_field_tiles_are_quiet():
    """Deep in a field a tile cannot tell which way the field runs. Some tiles there are flats with next to no bank or
    pool, so the banks come unevenly."""
    assert sum(s["quiet"] for s in made["field", NO_OPEN_SIDE]) == 1
    assert not any(s["quiet"] for s in shelves if s["grey"] or s["tier"] != "field")
    assert 0.15 < np.mean([s["quiet"] for s in shelves if s["tier"] == "field"]) < 0.35

    def banked(s):
        look, core = sh.LOOKS["field"], (r <= 24) & (s["texture"] != COAST_FLOOR)
        return (s["height"][core] > look["level"] + 0.5 * (look["top"] - look["level"])).mean()
    few_open = [s for s in shelves if s["tier"] == "field" and sum(s["open"]) <= 2]
    quiet = np.mean([banked(s) for s in few_open if s["quiet"]])
    assert quiet < 0.35 * np.mean([banked(s) for s in few_open if not s["quiet"]])


def test_spits():
    """On most tiles that may lie beside land a bank runs in from a closed side, whole from that edge to well inside
    the tile, and on some it runs on to a second closed side. A tile cannot tell which closed side is land, so toward
    more shallows the bank ends at the edge as any bank may."""
    may_spit = [s for s in shelves if s["tier"] in ("sandy", "warm", "cold") and not all(s["open"])]
    with_spit = [s for s in may_spit if s["spit"]]
    assert 0.75 < len(with_spit) / len(may_spit) < 0.95
    assert 0.25 < np.mean([len(s["spit"]) == 2 for s in with_spit]) < 0.65
    assert all(not s["spit"] for s in shelves if s["tier"] == "field")
    reaches = []
    for s in with_spit:
        assert all(not s["open"][k] for k in s["spit"]), s["name"]
        if sum(s["open"]) > 3 or sh.runs(s["open"]) >= 2:      # a fall or a way through cuts a bank
            continue
        banks = ndimage.label(s["height"] > sh.LOOKS["sandy"]["top"] - 300)[0]
        roots = [set(np.unique(banks[(sh.EDGE_DISTANCES[k] > 0) & (sh.EDGE_DISTANCES[k] < 3)])) - {0} for k in s["spit"]]
        if len(s["spit"]) == 2:
            reaches.append(bool(roots[0] & roots[1]))
        else:
            reaches.append(any(sh.EDGE_DISTANCES[s["spit"][0]][banks == b].max() > 14 for b in roots[0]))
    assert np.mean(reaches) > 0.8, np.mean(reaches)


def test_a_way_through_for_ships():
    """Ships sail the shallows. Where a tile has open water on two sides or more, a narrow way runs through it with no
    bank or rock in it: a saddle a little under the flats, the bed still showing, and not a pool's depth, which reads
    as open ocean that no army could wade."""
    assert sh.BASE["fairway"] <= 3.5
    assert all(200 <= look["fairway_deep"] <= 0.5 * (look["level"] - look["floor"]) for look in sh.LOOKS.values())
    passages, depth = 0, {}
    for s in shelves:
        look, h = look_of(s), s["height"].astype(float)
        lane = sh.fairway(int(s["seed"]), s["open"], look) > 0.9
        assert lane.any() == (sh.runs(s["open"]) >= 2) and len(sh.open_runs(s["open"])) == sh.runs(s["open"]), s["name"]
        if not lane.any():
            continue
        passages += 1
        mid, whole = lane & (r <= 16), lane & inside
        assert mid.sum() > 30, s["name"]
        assert (h[whole] > look["level"] + 0.4 * (look["top"] - look["level"])).mean() < 0.08 and h[whole].max() < LOWEST_LAND, s["name"]
        assert look["floor"] + 100 < np.median(h[mid]) < look["level"], (s["name"], np.median(h[mid]))
        depth.setdefault(s["tier"], []).append((look["level"] - np.median(h[mid])) / look["fairway_deep"])
    assert passages > 60 and all(0.6 < np.median(v) < 1.1 for v in depth.values()), {t: np.median(v) for t, v in depth.items()}


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    print("shallows look tests passed")

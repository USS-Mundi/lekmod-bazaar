"""Tests terrain_library.py against a copy of the game's own library. Says so, and tests nothing, if there is none.
Usage: python3 test_terrain_library.py [LIBRARY]"""
import os, sys
import numpy as np
import terrain_library as tl

path = sys.argv[1] if len(sys.argv) > 1 else tl.GAME_LIBRARY
if not os.path.isfile(path):
    sys.exit("no terrain library at %s; nothing tested" % path)
raw = open(path, "rb").read()
lib = tl.parse(raw)
if tl.has_shallows(lib):
    lib = tl.strip_shallows(lib)
    raw = tl.serialize(lib)
GAME_PIECES = 299
PICTURES = [key for key, _ in tl.PICTURES]
coast = tl.piece(lib, tl.find(lib, "Coast 21.csv"))


def shelf(tag, level, **more):
    across = np.arange(128, dtype=np.uint16)[None, :]
    down = np.arange(128)[:, None]
    return dict(name=tag, height=np.full((128, 128), level, np.uint16) + across,
                texture=np.where(down < 40, 27, 37).astype(np.uint8) * np.ones((1, 128), np.uint8),
                height_blend=coast["height_blend"], texture_blend=coast["texture_blend"][::-1].copy(), **more)


def refused(shelves, library=None):
    try:
        tl.add_shallows(lib if library is None else library, shelves)
    except ValueError as error:
        return str(error)
    return None


def test_read_and_written_back_the_same():
    assert tl.serialize(tl.parse(raw)) == raw


def test_the_games_own_library():
    """Its pieces, and the coast and reef the shallows are built from."""
    assert len(lib["records"]) == GAME_PIECES
    assert coast["kind"] == tl.COAST and coast["water"] == 1 and coast["height"].min() == coast["height"].max() == 9766
    assert sorted(set(coast["texture"].flatten().tolist())) == [0, 37]
    reefs = [tl.fields(r) for r in lib["records"] if tl.fields(r)["kind"] == tl.REEF]
    assert len(reefs) == 4 and all(r["priority"] == 4 for r in reefs)
    assert not any(tl.NEVER & 1 << tl.fields(r)["kind"] for r in lib["records"])


def test_shelves_are_added_as_one_tile_reef_pieces():
    shelves = [shelf("A", 13000, continents=(0, 1, 2, 3, 4)),
               shelf("B", 14000, priority=4, neighbours=[tl.OPEN_WATER, 1 << tl.REEF, tl.ANY, tl.OPEN_WATER, tl.ANY ^ tl.OPEN_WATER, 1 << tl.REEF])]
    out = tl.add_shallows(lib, shelves)
    assert tl.has_shallows(out) and not tl.has_shallows(lib), "adding must not change the library it was given"
    back = tl.parse(tl.serialize(out))
    added = [tl.piece(back, i) for i in range(GAME_PIECES, len(back["records"]))]
    # filed once for each continent a shelf names, and for any continent if it names none
    assert sorted(p["name"] for p in added) == sorted(["MF_Shallows_A_%d.csv" % c for c in range(5)] + ["MF_Shallows_B_0.csv"])
    assert all(p["continent"] == int(p["name"][-5]) for p in added)
    assert len(back["offsets"]) == len(lib["offsets"]) + 2 * 4 * 128
    assert [tl.fields(r)["index"] for r in back["records"]] == list(range(len(back["records"])))
    for p in added:
        want = shelves["AB".index(p["name"].split("_")[2])]
        assert p["kind"] == tl.REEF and p["water"] == 1, p["name"]
        assert [p["rows"][k + 1] - p["rows"][k] for k in range(3)] == [128, 128, 128], p["name"]
        for key in PICTURES:
            assert p[key].shape == (128, 128) and (p[key] == want[key]).all(), (p["name"], key)
        # its neighbours and priority as asked: any neighbours and priority 2 if the shelf says neither
        around = [p["grid"][y * 10 + x][0] for y, x in tl.NEIGHBOUR_CELLS]
        assert around == want.get("neighbours", [tl.ANY] * 6) and p["priority"] == want.get("priority", 2), p["name"]
        # its own tile marked as the game's pieces mark theirs, and nothing asked of any other cell
        assert [(i, m, f) for i, (m, f, _) in enumerate(p["grid"]) if f] == [(11, 1 << tl.REEF, 0x100 | p["continent"])]
        assert all(m == tl.ANY for i, (m, _, _) in enumerate(p["grid"]) if i != 11 and divmod(i, 10) not in tl.NEIGHBOUR_CELLS)
    return back


def test_the_games_reef_pieces_fit_no_tile():
    """They are tried last and ask for neighbours of a kind no tile is, so a shelf is always the piece picked. Every
    other piece of the game's is untouched."""
    back = test_shelves_are_added_as_one_tile_reef_pieces()
    around = [y * 10 + x for y, x in tl.NEIGHBOUR_CELLS]
    for was, now in zip(lib["records"], back["records"]):
        if tl.fields(was)["kind"] != tl.REEF:
            assert now == was
            continue
        assert tl.fields(now) == dict(tl.fields(was), priority=1)
        before, after = tl.grid(was), tl.grid(now)
        assert all(before[c][0] == tl.REEF_AROUND and after[c] == (tl.NEVER,) + before[c][1:] for c in around)
        assert all(after[c] == before[c] for c in range(100) if c not in around)
    for i in (0, 60, 120, 249, 250, 274, 298):
        a, b = tl.piece(lib, i), tl.piece(back, i)
        assert all((a[key] == b[key]).all() for key in PICTURES), i


def test_a_bad_shelf_is_refused():
    good = shelf("A", 13000)
    for bad in (dict(good, height=good["height"][:64]), dict(good, name="A_1"), dict(good, neighbours=[tl.ANY] * 5),
                dict(good, priority=0), dict(good, priority=5), dict(good, continents=(5,))):
        assert refused([bad]), "took a bad shelf"


def test_no_more_than_the_game_is_known_to_take():
    assert (tl.MOST_PIECES, tl.MOST_ROWS) == (1284, 485888)
    many = [shelf("M%d" % i, 13000, continents=(0, 1, 2, 3, 4)) for i in range(198)]
    assert "more than the game is known to take" in refused(many)
    assert refused(many[:197]) is None


def test_added_once_and_stripped_back_to_the_games_own():
    out = tl.add_shallows(lib, [shelf("A", 13000, continents=(0, 1, 2, 3, 4)), shelf("B", 14000, priority=4)])
    assert refused([shelf("C", 13000)], out), "added twice"
    assert tl.serialize(tl.strip_shallows(tl.parse(tl.serialize(out)))) == raw


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    print("terrain library tests passed")

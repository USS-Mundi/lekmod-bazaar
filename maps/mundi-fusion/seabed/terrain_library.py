"""Reads and writes Civilization V's compiled terrain library (Resource/Common/TerrainPiecesLibrary.fxsb), and adds the
shallows' seabed to it: shelves of sand just under the water, drawn by shallows.py. The game then draws them under its
own moving water and blends them into the tiles around, as it does a coast.

The game picks a seabed piece for each tile by the tile's kind and continent, from a fixed list of kinds that a mod
cannot add to. So the shelves are filed as one-tile reef pieces, the game's own reef pieces are made to fit no tile,
and the game's DLL tells the graphics engine that a shallows tile is a reef.

The file's layout, found by comparing it with the loose source pieces under Assets/terrain/pieces:

    u32 20, u32 rows, u32 offset[rows], u32 bytes, 8-bit stream, u32 words, 16-bit stream, u32 pieces, records

A piece has four pictures of 128 or 512 rows each: heights, texture numbers, height blend and texture blend. Every row
is run-length coded as (count, value) pairs. Heights are in the 16-bit stream with their offsets in words; the rest are
in the 8-bit stream with their offsets in bytes.

A record is 1388 bytes:

    156 bytes   the same in every piece
    800 bytes   a 10 by 10 grid of tiles, each a u32 mask of the kinds it may be, a u16 of flags (0x100 plus the
                continent on the piece's own tiles) and a u16
     46 bytes   index, 10, 10, priority (1 low to 4 high), two u32 not used, the four pictures' first rows, water
                (0 land, 1 coast, 2 ocean), kind, continent (0 any, 1 America, 2 Asia, 3 Africa, 4 Europe)
    384 bytes   six 64-byte names
      2 bytes

Usage: terrain_library.py add IN OUT | strip IN OUT | list IN"""
import os, struct, sys
import numpy as np

GAME_LIBRARY = os.path.expanduser("~/Library/Application Support/CrossOver/Bottles/Steam/drive_c/Program Files (x86)/Steam/"
                                  "steamapps/common/Sid Meier's Civilization V/Resource/Common/TerrainPiecesLibrary.fxsb")
RECORD, GRID, FIELDS, NAMES = 1388, 156, 956, 1002
FIELD_FORMAT = "<IIIIII4IHHH"
PICTURES = (("height", True), ("texture", False), ("height_blend", False), ("texture_blend", False))   # name, 16-bit
COAST, OCEAN, REEF = 13, 14, 20
# The kinds that are land: flat ground, hills and mountains (0 to 10) and the land wonders. Open water is every other
# kind but the reef's, so that a kind of water this tool has no name for counts as open water, not as land.
LAND = 0x7ff | 1 << 11 | 0x1f << 15 | 0x3f << 21
OPEN_WATER = 0xffffffff ^ LAND ^ 1 << REEF
ANY = 0xffffffff
# A one-tile piece's tile is cell (1, 1) of its grid. Its six neighbours' cells, and where each one's centre lies from
# the tile's in the piece's pictures: a column is 64 across, a row 62 down, even rows half a column to the left.
NEIGHBOUR_CELLS = [(0, 1), (0, 2), (1, 0), (1, 2), (2, 1), (2, 2)]
NEIGHBOUR_OFFSETS = [(-32, -62), (32, -62), (-64, 0), (64, 0), (-32, 62), (32, 62)]
MARK = "MF_Shallows"         # every shelf's piece is named MARK_<shelf>_<continent>
NEVER = 1 << 31              # as a neighbour's kinds: a kind no tile is (the kinds run 0 to 26), so nothing fits it
REEF_AROUND = 0xffffff       # what the game's own reef pieces ask of each of their six neighbours
# The most the game has been seen to load cleanly. With 3825 pieces and 2.2 million rows it drew stretches of open
# ocean as flat striped slabs; which of the two counts it choked on is not known.
MOST_PIECES, MOST_ROWS = 1284, 485888


def parse(raw):
    magic, rows = struct.unpack_from("<II", raw, 0)
    if magic != 20:
        raise ValueError("not a terrain library this tool knows: it starts with %d, not 20" % magic)
    offsets = np.frombuffer(raw, "<u4", rows, 8).astype(np.int64)
    p = 8 + 4 * rows
    n8 = struct.unpack_from("<I", raw, p)[0]
    bytes8 = raw[p + 4:p + 4 + n8]
    p += 4 + n8
    n16 = struct.unpack_from("<I", raw, p)[0]
    words16 = raw[p + 4:p + 4 + 2 * n16]
    p += 4 + 2 * n16
    pieces = struct.unpack_from("<I", raw, p)[0]
    p += 4
    if p + pieces * RECORD != len(raw):
        raise ValueError("the library's size does not match its %d pieces" % pieces)
    return dict(offsets=offsets, bytes8=bytes8, words16=words16,
                records=[raw[p + i * RECORD:p + (i + 1) * RECORD] for i in range(pieces)])


def serialize(lib):
    return b"".join([struct.pack("<II", 20, len(lib["offsets"])), lib["offsets"].astype("<u4").tobytes(),
                     struct.pack("<I", len(lib["bytes8"])), lib["bytes8"],
                     struct.pack("<I", len(lib["words16"]) // 2), lib["words16"],
                     struct.pack("<I", len(lib["records"]))] + lib["records"])


def name(record):
    return record[NAMES:NAMES + 64].split(b"\0")[0].decode("latin1")


def grid(record):
    return [struct.unpack_from("<IHH", record, GRID + 8 * i) for i in range(100)]


def with_grid(record, cells):
    return record[:GRID] + b"".join(struct.pack("<IHH", *c) for c in cells) + record[GRID + 800:]


def fields(record):
    f = struct.unpack_from(FIELD_FORMAT, record, FIELDS)
    return dict(index=f[0], priority=f[3], rows=list(f[6:10]), water=f[10], kind=f[11], continent=f[12])


def with_fields(record, **new):
    f = list(struct.unpack_from(FIELD_FORMAT, record, FIELDS))
    for key, at in (("index", 0), ("priority", 3), ("water", 10), ("kind", 11), ("continent", 12)):
        if key in new:
            f[at] = new[key]
    if "rows" in new:
        f[6:10] = new["rows"]
    return record[:FIELDS] + struct.pack(FIELD_FORMAT, *f) + record[NAMES:]


def with_neighbours(record, masks):
    """The record asking these kinds of its six neighbours."""
    cells = grid(record)
    for (y, x), mask in zip(NEIGHBOUR_CELLS, masks):
        cells[y * 10 + x] = (mask,) + cells[y * 10 + x][1:]
    return with_grid(record, cells)


def find(lib, wanted):
    hits = [i for i, r in enumerate(lib["records"]) if name(r) == wanted]
    if len(hits) != 1:
        raise ValueError("%d pieces named %s" % (len(hits), wanted))
    return hits[0]


def row(stream, at, width, wide):
    """One row's values, and the bytes it takes in its stream."""
    size, code = (4, "<HH") if wide else (2, "<BB")
    out, p = [], at
    while len(out) < width:
        count, value = struct.unpack_from(code, stream, p)
        out += [value] * count
        p += size
    if len(out) != width:
        raise ValueError("a row runs to %d values, not %d" % (len(out), width))
    return out, p - at


def coded(values, wide):
    """A row run-length coded: (count, value) pairs, a count of at most 255."""
    values = np.asarray(values)
    starts = np.concatenate(([0], np.nonzero(values[1:] != values[:-1])[0] + 1, [len(values)]))
    out = []
    for a, b in zip(starts[:-1], starts[1:]):
        while b - a > 255:
            out.append((255, int(values[a])))
            a += 255
        out.append((int(b - a), int(values[a])))
    return struct.pack("<" + ("HH" if wide else "BB") * len(out), *[v for pair in out for v in pair])


def piece(lib, i):
    """A piece read out whole: its fields, name, grid and four pictures."""
    record = lib["records"][i]
    f = fields(record)
    first = f["rows"]
    size = first[1] - first[0]

    def picture(which, wide):
        stream = lib["words16"] if wide else lib["bytes8"]
        return np.array([row(stream, int(lib["offsets"][first[which] + y]) * (2 if wide else 1), size, wide)[0]
                         for y in range(size)], dtype=np.uint16 if wide else np.uint8)

    return dict(f, name=name(record), grid=grid(record),
                **{key: picture(which, wide) for which, (key, wide) in enumerate(PICTURES)})


def has_shallows(lib):
    return any(name(r).startswith(MARK) for r in lib["records"])


def add_shallows(lib, shelves):
    """The library with each shelf added as a one-tile reef piece, its tile where the coast piece's is. The game's own
    reef pieces are given priority 1 and made to fit no tile, so that a shelf is always the piece picked.

    A shelf is a dict:
        name            a plain tag
        height          128 by 128, u16
        texture         128 by 128, the texture's number at each point
        height_blend, texture_blend     128 by 128, 0 to 255
        neighbours      optional: for each of the six neighbours (NEIGHBOUR_CELLS) a mask of the kinds it may be
        priority        optional: 1 to 4, higher tried first (2 if not given)
        continents      optional: the continents it is filed for (0, any, if not given)"""
    if has_shallows(lib):
        raise ValueError("this library already has the shallows; strip them first")
    coast = lib["records"][find(lib, "Coast 21.csv")]
    first = fields(coast)["rows"]
    size = first[1] - first[0]
    offsets, bytes8, words16 = [lib["offsets"]], [lib["bytes8"]], [lib["words16"]]
    at_row, at8, at16 = len(lib["offsets"]), len(lib["bytes8"]), len(lib["words16"]) // 2
    records = []
    for r in lib["records"]:
        if fields(r)["kind"] == REEF:
            if [grid(r)[y * 10 + x][0] for y, x in NEIGHBOUR_CELLS] != [REEF_AROUND] * 6:
                raise ValueError("%s is not the game's reef piece as this tool knows it" % name(r))
            r = with_neighbours(with_fields(r, priority=1), [NEVER] * 6)
        records.append(r)
    for shelf in shelves:
        tag = shelf["name"]
        around = shelf.get("neighbours", [ANY] * 6)
        priority, continents = shelf.get("priority", 2), shelf.get("continents", (0,))
        if not tag.isalnum():
            raise ValueError("a shelf's name is a plain tag, not %r" % tag)
        if len(around) != 6:
            raise ValueError("%s names %d neighbours, not 6" % (tag, len(around)))
        if priority not in (1, 2, 3, 4):
            raise ValueError("%s's priority is %r, not 1 to 4" % (tag, priority))
        if not continents or any(c not in (0, 1, 2, 3, 4) for c in continents):
            raise ValueError("%s's continents are %r, not some of 0 to 4" % (tag, continents))
        # a piece's four pictures take their rows one after another, as the game's own do
        new, starts = [], [at_row + k * size for k in range(4)]
        for key, wide in PICTURES:
            picture = np.asarray(shelf[key])
            if picture.shape != (size, size):
                raise ValueError("%s's %s is %s, not %d by %d" % (tag, key, picture.shape, size, size))
            for y in range(size):
                data = coded(picture[y], wide)
                if wide:
                    new.append(at16)
                    words16.append(data)
                    at16 += len(data) // 2
                else:
                    new.append(at8)
                    bytes8.append(data)
                    at8 += len(data)
        offsets.append(np.array(new, dtype=np.int64))
        at_row += len(new)
        for continent in continents:
            r = with_fields(coast, index=len(records), priority=priority, water=1, kind=REEF, continent=continent, rows=starts)
            # the piece's own tile is a reef on this continent, as the game's pieces mark theirs
            cells = [(1 << REEF, 0x100 | continent, tag_) if flags else (mask, flags, tag_) for mask, flags, tag_ in grid(r)]
            for (y, x), mask in zip(NEIGHBOUR_CELLS, around):
                cells[y * 10 + x] = (mask, 0, cells[y * 10 + x][2])
            r = with_grid(r, cells)
            base = "%s_%s_%d" % (MARK, tag, continent)
            files = (base + ".csv", base + ".csv", base + "_H.dds", base + "_T1.dds", base + "_H_BLEND.dds", base + "_T_BLEND.dds")
            names = b"".join(n.encode("ascii").ljust(64, b"\0") for n in files)
            records.append(r[:NAMES] + names + r[NAMES + 384:])
    if len(records) > MOST_PIECES or at_row > MOST_ROWS:
        raise ValueError("%d pieces and %d rows: more than the game is known to take (%d pieces, %d rows)"
                         % (len(records), at_row, MOST_PIECES, MOST_ROWS))
    return dict(offsets=np.concatenate(offsets), bytes8=b"".join(bytes8), words16=b"".join(words16), records=records)


def strip_shallows(lib):
    """The library with the shallows' pieces taken out again and the game's reef pieces fitting their tiles again."""
    mine = [i for i, r in enumerate(lib["records"]) if name(r).startswith(MARK)]
    if not mine:
        return lib
    if mine != list(range(mine[0], len(lib["records"]))):
        raise ValueError("the shallows' pieces are not the library's last")
    heights = min(fields(lib["records"][i])["rows"][0] for i in mine)   # the first shelf's first row of heights
    textures = heights + 128                                            # and its first row in the 8-bit stream
    def restored(r):
        return with_neighbours(with_fields(r, priority=4), [REEF_AROUND] * 6) if fields(r)["kind"] == REEF else r
    return dict(offsets=lib["offsets"][:heights], bytes8=lib["bytes8"][:int(lib["offsets"][textures])],
                words16=lib["words16"][:2 * int(lib["offsets"][heights])],
                records=[restored(r) for r in lib["records"][:mine[0]]])


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("add", "strip", "list"):
        sys.exit(__doc__)
    library = parse(open(sys.argv[2], "rb").read())
    if sys.argv[1] == "list":
        for i, rec in enumerate(library["records"]):
            print(i, name(rec), fields(rec))
        sys.exit(0)
    library = strip_shallows(library)
    if sys.argv[1] == "add":
        import shallows
        library = add_shallows(library, shallows.shelves())
    data = serialize(library)
    parse(data)
    with open(sys.argv[3], "wb") as out:
        out.write(data)
    print("%s: %d pieces, %d bytes%s" % (sys.argv[3], len(library["records"]), len(data),
                                         ", with the shallows" if sys.argv[1] == "add" else ""))

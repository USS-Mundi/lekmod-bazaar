"""Draws the seabed of the shallows: the one-tile pieces ("shelves") that terrain_library.py files in the game's
terrain library.

A shelf is a tile of sand under shallow water: flat-topped banks that the water thins over, a pool in the lee of each
bank, and flats between. Where a tile faces open water its bed falls, along a wandering line, to the coast's own floor
at the coast's own depth, so the shallows end as a shoal does and not along the tile's edge.

What the game does with a seabed:
- Heights: the ocean's floor is 0, the coast's 9766, the lowest land 14906 and flat land 15300. The water is clear at
  its surface and thickens with depth, so a bed above about 13300 reads as dry sand.
- Under the water every pale bed takes the water's colour. Ground shows its own colour only near the surface, so
  variety comes from the banks and from a texture's grain, not from the colour of the deep bed.
- Where two tiles' textures differ, the game cuts between them along the tile's edge. Within one piece a change of
  texture follows the piece's own picture. So a shelf is sand along the edges it shares with a neighbour, is the
  coast's floor on its rim toward open water, and changes material only inside the tile.
- A tile is matched to a piece by its six neighbours' kinds. It cannot tell which closed neighbour is land, nor where
  on the map it lies.
- Among the pieces that fit a tile the game takes the highest priority, and picks at random among equals.
- A shelf of three textures whose closed sides could be hills, tried at priority 3, crashed the game while it built a
  new map's terrain. The cause is not known. So no shelf above priority 2 names a hill or a mountain.
- The library has room for about 197 shelves (terrain_library.MOST_PIECES, MOST_ROWS).

The four kinds of shelf, in the order the game tries them:
- field: every closed side is more shallows. The bed lies deeper, pale rock with sand on its banks.
- warm: beside flat grass, plains or desert. Only its shelves with grey stone exist; the sandy ones take the rest.
- cold: beside tundra, snow, their hills or a mountain. Banks of grey shingle, sand in the low, and a ledge of rock
  with boulders just clear of the water.
- sandy: any other shore. Sand and nothing else.

Variety within a kind:
- Some field and warm shelves have grey stone: as shingle on the banks, or as the bed under the water with banks of
  sand standing on it.
- Some field shelves are quiet: flats with next to no bank or pool.
- A field tile along a straight run of the shallows' edge, or in a bridge one tile wide, lays its banks along that
  edge. Elsewhere every tile's banks lean the one way, so that neighbours' banks do not cross.
- A tile with open water on two sides or more keeps a narrow way through for ships, a little under its flats.

Usage: shallows.py PREVIEW.png"""
import itertools, math, sys
import numpy as np
from terrain_library import NEIGHBOUR_OFFSETS, OPEN_WATER, REEF

SIZE = 128
CENTRE = (63.0, 61.0)        # the tile's centre in a one-tile piece, as in the game's coast piece
# Textures by their numbers in the game's pieces.
COAST_FLOOR = 37             # the coast's own floor, green
YELLOW_SAND = 20             # the Asian desert's pale sand
STONE = 3                    # Gibraltar's pale stone
COLD_STONE = 40              # the grey of a tundra hill

# What every kind of shelf shares. Distances are in the piece's points; a tile is 64 across.
BASE = dict(
    sand=YELLOW_SAND, rock=STONE,
    rim=9800,                # the depth a bed falls to toward open water: the coast's floor
    # Banks and pools
    lean=0.5,                # the way the banks lie, in radians
    lean_spread=0.12,        # how far a tile's banks may turn from that: little, so neighbours' banks do not cross
    along=0.0,               # if not 0, banks lie along a straight edge of the shallows, this many times longer
    stretch=3.2,             # how many times longer than wide a bank is
    lee=9.0,                 # how far to the side of a bank its pool lies
    swell=110,               # how far the flats between the banks rise and fall
    soft=2.6,                # how far the bed is smoothed, so no bank has a crisp ridge
    spits=0.0, crosses=0.0,  # how many tiles have a bank running in from a closed side, and how many of those across
    fairway=3.0,             # half the width of the way through a tile with open water on two sides or more
    fairway_deep=650,        # how far under the flats that way lies
    # Sand and rock
    mixes=12.0,              # how far in from a shared edge a tile's bed becomes its own mix of sand and rock
    mix_wander=0.0,          # how far that line wanders in and out
    rock_high=False,         # whether rock takes the high ground and sand the low, or the other way about
    of_its_bed=False,        # whether high and low are judged on the standing bed only, leaving out its fall
    shingle=0.0,             # how many of a kind's shelves have grey stone
    quiet=0.0,               # how many of the rest are quiet
    # Rock that breaks the surface
    head=16200, crag=1800,   # how high a boulder stands, and how much higher its tallest knob
    foot=1.6, slope=0.75,    # how broad a boulder is for the rock that stands, and how much of that is sloping foot
    gathers=2.6,             # how closely a tile's boulders gather into one outcrop
    big=(0.6, 2.6),          # an outcrop's size, tile by tile, as a share of the usual
    ledge=0.0, ledge_at=15000,   # how much of a tile is a ledge of rock under its outcrop, and how high it lies
    # Toward open water. The bed starts to fall `falls` from the open edge and is gone by `gone`, and the line wanders
    # by `ragged_sand`. Within `beside` of a closed side it starts only `falls_beside` out and wanders by
    # `ragged_beside`, so the bed still runs whole into the land or the shallows there.
    falls=26.0, falls_beside=15.0, beside=20.0, gone=3.0, ragged_sand=6.0, ragged_beside=1.5,
    down_by=0.82,            # how far along its fall a bed is down at the coast's depth
    green=0.88,              # how far along it the texture gives way to the coast's floor: where the water hides it
    # The shelf's hold on its tile: whole out to `plateau`, half at `edge`, gone by `reach`. The rim wanders by
    # `ragged`, so it is no arc of a circle.
    plateau=22.0, edge=39.0, reach=56.0, ragged=4.0,
)
# Each kind's own settings:
#   level, top, floor   a tile's average depth, the banks' crests, and the pools' floors
#   bars, channels      how much of a tile is bank, and how much is pool
#   steep               how soon a bank reaches its crest: 1 is a soft swell, more is a flat top with a steep side
#   sandy, edge_sand    how much of the bed is sand, inside the tile and along the edges it shares with a neighbour
#   lies                how loosely sand and rock follow the bed's height
#   rough               how knobbly the bed is: 0 for sand, which lies smooth
#   heads               how much of a tile is boulders that break the surface
#   inner, sided        how many shelves for a tile with shallows all round, and for each other set of neighbours
SHORE = dict(BASE, level=12100, top=13400, floor=10300, bars=0.22, channels=0.26, steep=1.8, sandy=1.0, edge_sand=1.0,
             lies=0.5, rough=0.0, heads=0.0, swell=170, spits=0.85, crosses=0.5, sided=1)
LOOKS = {
    "field": dict(BASE, level=11200, top=13000, floor=10000, bars=0.17, channels=0.3, steep=1.6, sandy=0.4,
                  edge_sand=0.9, lies=0.25, rough=0.4, heads=0.0, shingle=0.3, quiet=0.3, along=1.0, fairway_deep=450,
                  inner=5, sided=1),
    "warm": dict(SHORE, shingle=0.38, inner=0),
    "cold": dict(SHORE, rock=COLD_STONE, rock_high=True, bars=0.24, steep=1.7, sandy=0.2, edge_sand=0.6, rough=0.45,
                 heads=0.011, ledge=0.07, mixes=14.0, mix_wander=7.0, inner=1),
    "sandy": dict(SHORE, inner=2),
}
# A shelf with grey stone has it as shingle on its banks, with sand in the low...
SHINGLE = dict(rock=COLD_STONE, rock_high=True, sandy=0.5, edge_sand=0.92, mix_wander=5.0, of_its_bed=True)
# ...or as its bed under the water, with banks of sand standing on it. There the split follows the bed's height
# closely, so that no bank's flank is stone.
BEDROCK = dict(SHINGLE, rock_high=False, sandy=0.35, lies=0.12)
QUIET = (0.25, 0.3)          # a quiet tile's banks and pools, as a share of its kind's

# Which kinds of tile a shelf's closed sides may be, and its priority. Each kind has a priority of its own because the
# game picks at random among equals. Hills and mountains are named only at priorities 1 and 2.
FLAT_WARM = 1 << 0 | 1 << 1 | 1 << 2                           # flat grass, plains, desert
COLD = 1 << 3 | 1 << 4 | 1 << 8 | 1 << 9 | 1 << 10             # flat tundra and snow, their hills, mountains
TIERS = {
    "field": (1 << REEF, 4),
    "warm": (1 << REEF | FLAT_WARM, 3),
    "cold": (1 << REEF | COLD, 2),
    "sandy": (0xffffffff ^ OPEN_WATER, 1),
}
SEEDS = {"field": 4100, "warm": 5100, "sandy": 6100, "cold": 8100}
# The six neighbours in order round the tile.
RING = sorted(range(6), key=lambda k: math.atan2(NEIGHBOUR_OFFSETS[k][1], NEIGHBOUR_OFFSETS[k][0]))


def smooth(t):
    """A soft step: 0 at 0, 1 at 1, level at both ends."""
    return t * t * (3 - 2 * t)


def runs(sides):
    """How many separate stretches of open water lie round a tile."""
    around = [sides[k] for k in RING]
    return sum(1 for i in range(6) if around[i] and not around[i - 1]) or (1 if all(around) else 0)


def open_runs(sides):
    """The separate stretches of open water round a tile, each as the neighbours in it."""
    around = [k for k in RING if sides[k]]
    if len(around) in (0, 6):
        return [around] if around else []
    start = next(i for i in range(6) if sides[RING[i]] and not sides[RING[i - 1]])
    out = []
    for i in range(start, start + 6):
        k = RING[i % 6]
        if not sides[k]:
            continue
        if sides[RING[(i - 1) % 6]] and out:
            out[-1].append(k)
        else:
            out.append([k])
    return out


def straight(sides):
    """Whether a tile lies along a straight run of the shallows' edge or in a bridge one tile wide: the cases that come
    many in a row, each tile with the same neighbours as the last."""
    stretches = open_runs(sides)
    shut = [NEIGHBOUR_OFFSETS[k] for k in range(6) if not sides[k]]
    one_edge = len(stretches) == 1 and len(stretches[0]) <= 3
    bridge = len(shut) == 2 and shut[0][0] == -shut[1][0] and shut[0][1] == -shut[1][1]
    return one_edge or bridge


def lie_of(sides, look):
    """The way a tile's banks lie, in radians: along the edge of the shallows or the bridge the tile is part of, where
    the look asks for that and the tile is on one; otherwise the look's own lean."""
    if not look["along"] or not straight(sides):
        return look["lean"]
    stretches = open_runs(sides)
    if len(stretches) == 1:
        out = np.sum([NEIGHBOUR_OFFSETS[k] for k in stretches[0]], axis=0)
        return math.atan2(out[0], -out[1])
    shut = next(NEIGHBOUR_OFFSETS[k] for k in range(6) if not sides[k])
    return math.atan2(shut[1], shut[0])


def wanted(tier, sides):
    """Whether a kind has a shelf for these neighbours. Only the sandy ones cover every case, for want of room: a tile
    open nearly all round is mostly fall whatever it is made of, and a cold shelf is for a shore's shelter, a headland
    and a ford one tile wide."""
    k = sum(sides)
    if tier == "field":
        return k <= 4
    if tier == "warm":
        return 1 <= k <= 3
    if tier == "cold":
        return k <= 2 or (k == 3 and runs(sides) == 1) or (k == 4 and runs(sides) == 2)
    return True


def field(rng, size, scale, octaves=3, lean=0.0, stretch=1.0):
    """Smooth noise of zero mean and unit spread: shapes about `scale` across, `stretch` times as long along `lean`."""
    out = np.zeros((size, size))
    fy, fx = np.meshgrid(np.fft.fftfreq(size), np.fft.fftfreq(size), indexing="ij")
    along = fx * math.cos(lean) + fy * math.sin(lean)
    across = -fx * math.sin(lean) + fy * math.cos(lean)
    f2 = (along * stretch) ** 2 + across ** 2
    for o in range(octaves):
        sigma = scale / (2.0 ** o) / 2.5
        noise = np.fft.fft2(rng.standard_normal((size, size)))
        one = np.fft.ifft2(noise * np.exp(-2 * (math.pi * sigma) ** 2 * f2)).real
        out += one / one.std() / (1.8 ** o)
    return (out - out.mean()) / out.std()


def share_by_rank(values, among):
    """Each point's rank among the points in `among`, 0 for the lowest to 1 for the highest."""
    return np.searchsorted(np.sort(values[among]), values) / float(among.sum())


def to_segment(dx, dy, a, b):
    """For every point, how far along the segment from a to b its nearest point lies (0 to 1), and how far off it is."""
    t = np.clip(((dx - a[0]) * (b[0] - a[0]) + (dy - a[1]) * (b[1] - a[1])) / ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2), 0, 1)
    return t, np.hypot(dx - a[0] - t * (b[0] - a[0]), dy - a[1] - t * (b[1] - a[1]))


def shared_edges():
    """For each neighbour, the two ends of the edge the tile shares with it."""
    def corner(a, b):   # the point as far from the tile's centre as from the centres at a and at b
        m = np.array([[2 * a[0], 2 * a[1]], [2 * b[0], 2 * b[1]]], float)
        return np.linalg.solve(m, np.array([a[0] ** 2 + a[1] ** 2, b[0] ** 2 + b[1] ** 2], float))
    ends = {}
    for i, k in enumerate(RING):
        before, after = NEIGHBOUR_OFFSETS[RING[i - 1]], NEIGHBOUR_OFFSETS[RING[(i + 1) % 6]]
        ends[k] = (corner(NEIGHBOUR_OFFSETS[k], before), corner(NEIGHBOUR_OFFSETS[k], after))
    return [ends[k] for k in range(6)]


def edge_distances():
    """For each neighbour, how far every point of the piece lies from the edge shared with it (0 beyond that edge)."""
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    dx, dy = xx - CENTRE[0], yy - CENTRE[1]
    out = []
    for (a, b), (ox, oy) in zip(shared_edges(), NEIGHBOUR_OFFSETS):
        _, far = to_segment(dx, dy, a, b)
        out.append(np.where(dx * ox + dy * oy > (ox * ox + oy * oy) / 2, 0, far))
    return out


SHARED_EDGES = shared_edges()
EDGE_DISTANCES = edge_distances()


def blend(rng, r, theta, look):
    """A shelf's hold on its tile: 255 across the tile, falling smoothly to 0 across a rim that wanders with direction."""
    wander = sum(rng.uniform(0.5, 1.0) / k * np.cos(k * theta + rng.uniform(0, 2 * math.pi)) for k in (2, 3, 5, 7))
    half = look["edge"] + look["ragged"] * wander / np.abs(wander).max()
    inner, outer = look["plateau"], look["reach"]
    t = np.where(r <= half,
                 0.5 * (r - inner) / np.maximum(half - inner, 1e-6),
                 0.5 + 0.5 * (r - half) / np.maximum(outer - half, 1e-6))
    return np.rint(255 * (0.5 + 0.5 * np.cos(math.pi * np.clip(t, 0, 1)))).astype(np.uint8)


def fairway(seed, sides, look):
    """Where a ship passes a tile with open water on two sides or more: 1 along a way from each stretch of open water
    to a point near the tile's middle, 0 away from it."""
    lane = np.zeros((SIZE, SIZE))
    stretches = open_runs(sides)
    if len(stretches) < 2:
        return lane
    rng = np.random.default_rng(seed + 733)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    hub = np.array(CENTRE) + rng.uniform(-4, 4, 2)
    far = np.full((SIZE, SIZE), 1e9)
    for run in stretches:
        a = math.atan2(sum(NEIGHBOUR_OFFSETS[k][1] for k in run), sum(NEIGHBOUR_OFFSETS[k][0] for k in run))
        end = np.array(CENTRE) + 44 * np.array([math.cos(a), math.sin(a)])
        far = np.minimum(far, to_segment(xx, yy, hub, end)[1])
    far = far + 2.0 * np.clip(field(rng, SIZE, 14, 1), -1.5, 1.5)
    return smooth(np.clip(1 - (far - look["fairway"]) / 3.0, 0, 1))


def spit(rng, sides, look):
    """A bank from a closed side into the tile, or across it to a second closed side: which sides, and how much of a
    bank every point of the piece is, 0 to 1. A tile cannot tell which closed side is land, so some spits reach a
    shore and some reach more shallows."""
    closed = [k for k in range(6) if not sides[k]]
    if not closed or rng.random() >= look["spits"]:
        return (), np.zeros((SIZE, SIZE))
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    dx, dy = xx - CENTRE[0], yy - CENTRE[1]

    def root(k):   # a point on the edge shared with that neighbour, one a little beyond it, and the way out
        a, b = SHARED_EDGES[k]
        on = a + rng.uniform(0.38, 0.62) * (b - a)
        out = np.array(NEIGHBOUR_OFFSETS[k], float)
        out /= np.hypot(*out)
        return on, on + 14 * out, out

    first = closed[rng.integers(len(closed))]
    on, beyond, out = root(first)
    used, path = (first,), [beyond, on]
    others = [k for k in closed if k != first]
    if others and rng.random() < look["crosses"]:
        # across to the closed side most nearly opposite, by way of a point off the straight line
        second = max(others, key=lambda k: -np.dot(NEIGHBOUR_OFFSETS[k], NEIGHBOUR_OFFSETS[first]) + rng.uniform(0, 1e-3))
        on2, beyond2, _ = root(second)
        path += [0.5 * (on + on2) * 0.6 + rng.uniform(-9, 9, 2), on2, beyond2]
        used, wide = (first, second), (3.6, 3.6)
    else:
        turn = rng.uniform(-0.45, 0.45)
        inward = -np.array([out[0] * math.cos(turn) - out[1] * math.sin(turn),
                            out[0] * math.sin(turn) + out[1] * math.cos(turn)])
        path += [on + rng.uniform(22, 34) * inward]
        wide = (4.6, 1.8)
    lengths = [np.hypot(*(b - a)) for a, b in zip(path, path[1:])]
    far, along, done = np.full((SIZE, SIZE), 1e9), np.zeros((SIZE, SIZE)), 0.0
    for (a, b), length in zip(zip(path, path[1:]), lengths):
        t, d = to_segment(dx, dy, a, b)
        along = np.where(d < far, (done + t * length) / sum(lengths), along)
        far = np.minimum(far, d)
        done += length
    # it swells and thins along its length, never to a break, and its sides wander
    half = (wide[0] + (wide[1] - wide[0]) * along) * (1 + 0.4 * np.clip(field(rng, SIZE, 14, 1), -0.6, 1.5))
    far = far + 1.5 * np.clip(field(rng, SIZE, 9, 2), -1.5, 1.2)
    return used, np.clip(1 - (far - half) / 4.0, 0, 1)


def shelf(name, seed, sides, look):
    """One shelf. `sides` says, for each of the six neighbours, whether it is open water."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    dx, dy = xx - CENTRE[0], yy - CENTRE[1]
    r, theta = np.hypot(dx, dy), np.arctan2(dy, dx)
    inside = r <= 30
    closed_edges = [far for far, is_open in zip(EDGE_DISTANCES, sides) if not is_open]
    to_edge = np.min(closed_edges or [np.full((SIZE, SIZE), 1e9)], axis=0)

    # Toward open water: how far gone the bed is, 0 where it stands to 1 at the coast's floor. The line wanders midway
    # down the fall: not at the edge, where the bed is always down, nor where the fall starts, near the tile's middle.
    away = np.zeros((SIZE, SIZE))
    clear = smooth(np.clip(to_edge / look["beside"], 0, 1))     # 0 beside a closed side
    falls = look["falls_beside"] + clear * (look["falls"] - look["falls_beside"])
    ragged = look["ragged_beside"] + clear * (look["ragged_sand"] - look["ragged_beside"])
    wander = ragged * np.clip(field(rng, SIZE, 16, 2), -1.6, 1.6)
    for far, is_open in zip(EDGE_DISTANCES, sides):
        if is_open:
            line = far + wander * np.sin(math.pi * np.clip(far / falls, 0, 1))
            away = np.maximum(away, smooth(np.clip((falls - line) / (falls - look["gone"]), 0, 1)))

    # Banks and pools: long soft shapes that lie one way, each pool in the lee of a bank as a trough lies beside a dune.
    def top_share(f, share):   # 0 below the tile's top share of f, rising evenly by rank to 1 at its very top
        return np.clip((share_by_rank(f, inside) - (1 - share)) / share, 0, 1)

    lean = lie_of(sides, look) + rng.uniform(-look["lean_spread"], look["lean_spread"])
    longer = look["along"] if look["along"] and straight(sides) else 1
    ridges = field(rng, SIZE, 20, 2, lean, look["stretch"] * longer)
    tied, tongue = spit(np.random.default_rng(seed + 50021), sides, look)
    # banks keep to the bed that stands; a tile with a spit has fewer of its own, so it is no shallower than the rest
    bars = top_share(ridges - 2.5 * away, look["bars"] * (0.45 if tied else 1))
    bars = np.maximum(bars, tongue * np.clip(1 - 2.5 * away, 0, 1))
    bars = np.sin(0.5 * math.pi * np.clip(look["steep"] * bars, 0, 1)) ** 1.2
    lane = fairway(seed, sides, look)       # no bank across the way through, and no pool in it
    bars = bars * (1 - lane)
    step = np.rint(look["lee"] * np.array([-math.sin(lean), math.cos(lean)])).astype(int)
    lee = np.roll(ridges, (step[1], step[0]), axis=(0, 1))      # the banks' shapes, moved to one side
    channels = top_share(lee + 0.25 * field(rng, SIZE, 22, 2, lean, 2.2) - 2.0 * bars, look["channels"])
    channels = smooth(channels) * (1 - lane)
    flats = look["level"] + look["swell"] * field(rng, SIZE, 14)
    height = flats + bars * (look["top"] - flats) - channels * (flats - look["floor"]) - lane * look["fairway_deep"]
    for _ in range(4):   # the flats give back what the banks and pools add, so every tile is as deep on average
        height -= (height[inside].mean() - look["level"]) * (1 - bars) * (1 - channels)
    height = np.clip(height, look["floor"], look["top"])
    fy, fx = np.meshgrid(np.fft.fftfreq(SIZE), np.fft.fftfreq(SIZE), indexing="ij")
    height = np.fft.ifft2(np.fft.fft2(height) * np.exp(-2 * (math.pi * look["soft"]) ** 2 * (fx * fx + fy * fy))).real
    # give the crests and floors back what the smoothing took off them
    height = np.clip(look["level"] + 1.25 * (height - look["level"]), look["floor"], look["top"])

    # Rock is knobbly, and its highest lumps may stand out of the water as boulders gathered into an outcrop. They keep
    # clear of the edges shared with a neighbour, where the game would cut them, of the fall, and of the way through.
    stands, ledge = np.zeros((SIZE, SIZE)), np.zeros((SIZE, SIZE))
    if look["rough"] or look["heads"]:
        lumps = 500 * field(rng, SIZE, 10, 1) + 270 * field(rng, SIZE, 5, 1)
        height = height + look["rough"] * lumps * (1 - 0.8 * bars)      # the banks lie smoother
        height = np.clip(height - (height[inside].mean() - look["level"]), look["floor"], look["top"])
        if look["heads"]:
            clear = smooth(np.clip((to_edge - 5.0) / 6.0, 0, 1)) * (1 - away) * (1 - lane)
            gather = field(rng, SIZE, 26, 1, lean, 1.8)
            score = lumps / lumps[inside].std() + look["gathers"] * gather
            zone = inside & (clear > 0.6)
            if zone.sum() >= 24:
                room = inside.sum() / float(zone.sum())
                low, high = look["big"]
                big = math.exp(np.random.default_rng(seed + 77).uniform(math.log(low), math.log(high)))
                stand = smooth(np.clip((clear - 0.3) / 0.3, 0, 1)) * np.clip(1 - away / 0.1, 0, 1)
                share = min(0.5, look["foot"] * big * look["heads"] * room)
                t = np.clip((share_by_rank(score, zone) - (1 - share)) / (look["slope"] * share), 0, 1)
                stands = smooth(t) * stand
                # each knob has its own height, so an outcrop is crags and not a dome
                crags = np.clip(0.5 + 0.45 * field(np.random.default_rng(seed + 31), SIZE, 4, 1), 0, 1)
                if look["ledge"]:    # the rock the boulders stand on: low, flat and a little uneven
                    wide = min(0.6, math.sqrt(big) * look["ledge"] * room)
                    lies_on = 0.3 * lumps / lumps[inside].std() + 2.6 * gather
                    u = np.clip((share_by_rank(lies_on, zone) - (1 - wide)) / (0.4 * wide), 0, 1)
                    ledge = smooth(u) * stand
                    height = height + ledge * (look["ledge_at"] + 260 * crags - height)
                height = height + stands * (look["head"] + look["crag"] * crags - height)

    # Sand and rock. One takes the high ground and the other the low, by the kind's share of sand inside the tile and
    # the common share along its closed edges. Rock that tops the sand stays rock.
    lie = (height - height[inside].mean()) / height[inside].std() + look["lies"] * field(rng, SIZE, 12, 2)
    if look["rock_high"]:
        lie = -lie
    standing = inside & (away < 0.5)
    among = standing if look["of_its_bed"] and standing.sum() >= 50 else inside
    ranked = share_by_rank(lie, among)
    inland = to_edge
    if look["mix_wander"]:
        wobble = np.clip(field(np.random.default_rng(seed + 91), SIZE, 18, 2), -1.3, 1.3)
        inland = to_edge * (1 + look["mix_wander"] / look["mixes"] * wobble)
    own = smooth(np.clip(inland / look["mixes"], 0, 1))
    share = look["edge_sand"] + own * (look["sandy"] - look["edge_sand"])
    proud = ((stands > 0) | (ledge > 0)) & (height > look["top"] + 60)
    sandy = (ranked >= 1 - share) & (share > 0) & ~proud

    # The fall, and the coast's floor only where the bed all about is down at the coast's depth, so that no change of
    # texture shows through thin water.
    height = height + np.clip(away / look["down_by"], 0, 1) * (look["rim"] - height)
    padded = np.pad(away, 1, mode="edge")
    about = np.minimum.reduce([padded[1 + j:SIZE + 1 + j, 1 + i:SIZE + 1 + i] for j in (-1, 0, 1) for i in (-1, 0, 1)])
    bed = np.where(sandy, look["sand"], look["rock"])
    texture = np.where((away < look["green"]) | (about < look["down_by"]), bed, COAST_FLOOR).astype(np.uint8)
    hold = blend(rng, r, theta, look)
    return dict(name=name, height=np.rint(height).astype(np.uint16), texture=texture, height_blend=hold,
                texture_blend=hold.copy(), spit=tied, lean=lean)


def shelves(looks=None):
    """Every shelf, as terrain_library.add_shallows takes them."""
    looks = LOOKS if looks is None else looks
    made = []
    for tier, (closed, priority) in TIERS.items():
        look = looks[tier]
        for number, sides in enumerate(itertools.product((False, True), repeat=6)):
            if not wanted(tier, sides):
                continue
            deep = tier == "field" and not any(sides)       # shallows all round
            count = look["inner"] if not any(sides) else 2 if tier == "field" and straight(sides) else look["sided"]
            for variant in range(count):
                seed = SEEDS[tier] + 10 * number + variant

                def chance(salt, share):
                    return bool(np.random.default_rng(seed + salt).random() < share)

                # Deep in a field, where a tile has several shelves, set ones are grey or quiet; elsewhere by chance.
                grey = variant in (1, 4) if deep else chance(977, look["shingle"])
                under = grey and (variant == 4 if deep else chance(983, 0.5))
                quiet = not grey and (variant == 2 if deep else chance(991, look["quiet"]))
                if tier == "warm" and not grey:
                    continue
                mine = dict(look, **(BEDROCK if under else SHINGLE)) if grey else look
                if quiet:
                    mine = dict(mine, bars=mine["bars"] * QUIET[0], channels=mine["channels"] * QUIET[1])
                one = shelf("%s%02dv%d" % (tier[0].upper(), number, variant), seed, sides, mine)
                made.append(dict(one, tier=tier, open=sides, seed=seed, grey=grey, under=under, quiet=quiet,
                                 priority=priority, continents=(0, 1, 2, 3, 4),
                                 neighbours=[OPEN_WATER if o else closed for o in sides]))
    return made


if __name__ == "__main__":
    from PIL import Image
    made = [s for s in shelves() if s["name"].endswith("v0")][::9]
    sheet = Image.new("L", (SIZE * len(made) * 2, SIZE * 2 * 2))
    for i, s in enumerate(made):
        depth = ((s["height"].astype(float) - 9800) / (13400 - 9800) * 255).astype(np.uint8)
        ground = np.where(s["texture"] == COAST_FLOOR, 0, np.where(s["texture"] == BASE["sand"], 255, 110)).astype(np.uint8)
        for j, picture in enumerate((depth, ground)):
            sheet.paste(Image.fromarray(picture).resize((SIZE * 2, SIZE * 2)), (i * SIZE * 2, j * SIZE * 2))
    sheet.save(sys.argv[1])

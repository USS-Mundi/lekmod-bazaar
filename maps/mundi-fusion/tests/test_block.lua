-- Run from the mundi-fusion folder: luajit tests/test_block.lua [seed] [show|map]
BLOCK = "src/pulled_apart_block.lua"
-- Stand-ins for Civ's map API, enough to run the Pulled Apart block outside the game.
math.randomseed(tonumber(arg[1] or "7"))
RAND_STATE = tonumber(arg[1] or "7")
PlotTypes = { PLOT_MOUNTAIN = 0, PLOT_HILLS = 1, PLOT_LAND = 2, PLOT_OCEAN = 3 }
local W, H = 64, 58
local LEKMAP_OPTIONS = 30
CHOICES = {}
Map = {
  GetGridSize = function() return W, H end,
  IsWrapX = function() return true end,
  -- The game's Map.Rand (CvRandom::get as the game runs it): the range is kept to 16 bits, so Map.Rand(65536) asks
  -- for a range of 0 and always gives 0. The two game maps of 2026-11-27 carved as this does, not as a 32-bit range.
  Rand = function(n)
    RAND_STATE = (214013 * RAND_STATE + 2531011) % 4294967296
    local hi = math.floor(RAND_STATE / 65536) % 65536
    return math.floor(hi * (n % 65536) / 65536)
  end,
  GetCustomOption = function(i) return CHOICES[i] end,
  GetFractalFlags = function() return 1 end,
}
local function smooth(t) return t * t * (3 - 2 * t) end
Fractal = { Create = function(w, h, grain)
  local cells = 2 ^ grain
  local g = {}
  for j = 0, cells + 1 do g[j] = {} for k = 0, cells do g[j][k] = math.random() end end
  return { GetHeight = function(self, x, y)
    local fx, fy = x / w * cells, y / h * cells
    local i0, j0 = math.floor(fx), math.floor(fy)
    local tx, ty = smooth(fx - i0), smooth(fy - j0)
    local a, b = i0 % cells, (i0 + 1) % cells
    local v = (g[j0][a] * (1 - tx) + g[j0][b] * tx) * (1 - ty) + (g[j0 + 1][a] * (1 - tx) + g[j0 + 1][b] * tx) * ty
    return math.floor(v * 255)
  end }
end }
function GetMapScriptInfo()
  local o = {}
  for k = 1, LEKMAP_OPTIONS do o[k] = { Name = "lek" .. k } end
  -- three of Lekmap's own, where Lekmap v6.3 has them, with its values and defaults
  local size = { "Default -8 tiles", "Default -6 tiles", "Default -4 tiles", "Default -2 tiles", "Default", "Default +2 tiles",
    "Default +4 tiles", "Default +6 tiles", "Default +8 tiles", "Default +10 tiles", "Default +12 tiles" }
  o[13] = { Name = "TXT_KEY_MAP_OPTION_SEA_LEVEL", Values = { "TXT_KEY_MAP_OPTION_LOW", "TXT_KEY_MAP_OPTION_MEDIUM", "TXT_KEY_MAP_OPTION_HIGH", "TXT_KEY_MAP_OPTION_RANDOM" }, DefaultValue = 2 }
  o[20] = { Name = "Land Size X", Values = size, DefaultValue = 5 }
  o[21] = { Name = "Land Size Y", Values = size, DefaultValue = 5 }
  return { Name = "Lekmap v6.3", CustomOptions = o }
end
AssignStartingPlots = { GenerateRegions = function(self, args) return args.method end, PlaceResourcesAndCityStates = function() return false end }
dofile(BLOCK)

-- The setup screen's view of the options.
local info = GetMapScriptInfo()
assert(info.Name == "Lekmap Mundi Fusion")
for k = LEKMAP_OPTIONS + 1, #info.CustomOptions do
  local o = info.CustomOptions[k]
  CHOICES[k] = o.DefaultValue
  if arg[2] == "show" then print(string.format("%-26s default: %s  (%d values)", o.Name, o.Values[o.DefaultValue], #o.Values)) end
end
assert(info.CustomOptions[LEKMAP_OPTIONS + 6].Values[#info.CustomOptions[LEKMAP_OPTIONS + 6].Values] == "10.5 tiles", "width tops out at 10.5")
assert(AssignStartingPlots:PlaceResourcesAndCityStates() == true)

-- A stand-in Pangaea: one blob of land, 33% of the map.
local plotTypes, vals = {}, {}
local f = Fractal.Create(W, H, 2)
for y = 0, H - 1 do for x = 0, W - 1 do
  local ex, ey = (x - W / 2) / (W * 0.4), (y - H / 2) / (H * 0.43)
  vals[#vals + 1] = { i = y * W + x + 1, v = f:GetHeight(x, y) / 255 - 0.55 * (ex * ex + ey * ey) ^ 1.2 - ((y < 2 or y > H - 3) and 9 or 0) }
end end
table.sort(vals, function(a, b) return a.v > b.v end)
for k, e in ipairs(vals) do plotTypes[e.i] = (k <= math.floor(W * H * 0.33)) and PlotTypes.PLOT_LAND or PlotTypes.PLOT_OCEAN end
PA_PullApart(plotTypes)
-- No landmass holds a civ alone (operator, 2026-12-02: "this map should be rerolled because we cannot have a single
-- isolated civ like that"): civs are shared over the landmasses as the game's continental method does (largest
-- quotient of land per civ first), and the rifts are made again while some landmass would get exactly one.
do
  local function same(a, b) for k = 1, math.max(#a, #b) do if a[k] ~= b[k] then return false end end return true end
  assert(same(PA_CivShares({ 280, 232, 100, 58, 45 }, 6), { 3, 2, 1, 0, 0 }), "his map of 2026-12-02 13:03: one civ alone on 100 tiles")
  assert(same(PA_CivShares({ 400, 300 }, 6), { 4, 2 }), "two big lands share six civs by their land")
  assert(same(PA_CivShares({ 500, 100 }, 6), { 5, 1 }), "a small land beside a big one gets one civ")
  assert(PA_LoneLandmasses({ 280, 232, 100, 58, 45 }, 6) == 1 and PA_LoneLandmasses({ 400, 300 }, 6) == 0 and PA_LoneLandmasses({ 500, 100 }, 6) == 1, "lone landmasses counted")
  assert(PA_LoneLandmasses(PA_LandmassSizes(plotTypes, W, H, true), PA_CivCount()) == 0 or PA_REMADE_LONE,
    "the rifts leave no landmass with one civ alone, or the log says they could not")
end
-- After the specks pass, no landmass under 4 tiles is left out of a city's reach of a big landmass.
PA_Magnetize(plotTypes, W, H, true)
do
  local id, sizes, n = {}, {}, 0
  for i = 1, W * H do
    if plotTypes[i] ~= PlotTypes.PLOT_OCEAN and not id[i] then
      n = n + 1
      local stack = { i }
      id[i] = n; sizes[n] = 0
      while #stack > 0 do
        local c = table.remove(stack)
        sizes[n] = sizes[n] + 1
        for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
          if plotTypes[j] ~= PlotTypes.PLOT_OCEAN and not id[j] then id[j] = n; stack[#stack + 1] = j end
        end
      end
    end
  end
  local near, queue, head = {}, {}, 1
  for i = 1, W * H do if id[i] and sizes[id[i]] >= PA_BIG_LANDMASS then near[i] = 0; queue[#queue + 1] = i end end
  while head <= #queue do
    local c = queue[head]; head = head + 1
    if near[c] < PA_SPECK_REACH then
      for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do if near[j] == nil then near[j] = near[c] + 1; queue[#queue + 1] = j end end
    end
  end
  local reached = {}
  for i = 1, W * H do if id[i] and near[i] then reached[id[i]] = true end end
  for k = 1, n do assert(sizes[k] >= PA_MIN_ISLAND or reached[k], "a speck of " .. sizes[k] .. " left out of reach") end
end
if arg[2] == "map" then
  for y = H - 1, 0, -1 do
    local row = (y % 2 == 1) and " " or ""
    for x = 0, W - 1 do row = row .. ((plotTypes[y * W + x + 1] == PlotTypes.PLOT_OCEAN) and "~" or "#") end
    print(row)
  end
end

-- The map dump, against a stand-in map with two starts.
GameDefines = { MAX_MAJOR_CIVS = 22, MAX_CIV_PLAYERS = 63 }
TerrainTypes = { TERRAIN_COAST = 5 }
local function plotAt(x, y)
  local t = plotTypes[y * W + x + 1]
  return { GetX = function() return x end, GetY = function() return y end,
    IsLake = function() return false end, IsWater = function() return t == PlotTypes.PLOT_OCEAN end,
    GetTerrainType = function() return 6 end, IsMountain = function() return t == PlotTypes.PLOT_MOUNTAIN end,
    IsHills = function() return t == PlotTypes.PLOT_HILLS end }
end
Map.GetPlot = plotAt
Players = { [0] = { IsEverAlive = function() return true end, GetStartingPlot = function() return plotAt(30, 30) end },
            [30] = { IsEverAlive = function() return true end, GetStartingPlot = function() return plotAt(10, 10) end } }
local printed = {}
local realPrint = print
print = function(s) printed[#printed + 1] = s end
GenerateMap = function() end
dofile(BLOCK)  -- re-load so GenerateMap wraps the stand-in
GenerateMap()
print = realPrint
assert(#printed == H + 1, "a header and one line per row, got " .. #printed)
assert(printed[2]:find("map 57: ", 1, true), "north row first")
assert(printed[H + 1 - 30]:sub(-64):sub(31, 31) == "A", "player 0's start marked A")
assert(printed[H + 1 - 10]:sub(-64):sub(11, 11) == "*", "a city-state start marked *")
print("map dump: ok (" .. #printed .. " lines)")

-- The start rules, on a stand-in world: landmass 1 is the block x 10..40, y 10..40, landmass 2 the
-- block x 50..55, y 10..15, everything else ocean.
PlotTypes.PLOT_HILLS = 1
local function areaOf(x, y)
  if x >= 10 and x <= 40 and y >= 10 and y <= 40 then return 1 end
  if x >= 50 and x <= 55 and y >= 10 and y <= 15 then return 2 end
  return -1
end
Map.GetPlot = function(x, y)
  local a = areaOf(x, y)
  return { GetArea = function() return a end,
    GetPlotType = function() return (a > 0) and PlotTypes.PLOT_LAND or PlotTypes.PLOT_OCEAN end }
end
local function idx(x, y) return y * W + x + 1 end

assert(PA_HexDistance(0, 0, 1, 0) == 1 and PA_HexDistance(0, 0, 0, 1) == 1 and PA_HexDistance(0, 1, 1, 0) == 1, "neighbours are 1 apart")
assert(PA_HexDistance(0, 0, 0, 6) == 6, "six rows north is 6")
assert(PA_HexDistance(0, 10, 63, 10) == 1, "the map wraps east to west")
assert(PA_StartGap(8, 791) == 9, "8 civs on 791 tiles start 9+ apart, got " .. PA_StartGap(8, 791))
assert(PA_StartGap(8, 120) == 5, "never under 5")

-- The game's own region division runs first; the rules are set from the land the regions hold.
AssignStartingPlots.GenerateRegions = function(self, args) self.regionData = { {10, 10, 31, 31, 1}, {50, 10, 6, 6, 2} } return args.method end
dofile(BLOCK)
local printed2 = {}
print = function(s) printed2[#printed2 + 1] = s end
assert(AssignStartingPlots:GenerateRegions({ method = 1 }) == 1, "the game's method passes through when the land is whole")
print = realPrint
assert(PA_START_GAP == PA_StartGap(2, 31 * 31 + 36), "gap from both landmasses' land, got " .. PA_START_GAP)
assert(printed2[1]:find("2 civs on 997 usable tiles", 1, true), printed2[1])

assert(PA_Land3(idx(25, 25)) == 36, "inland: all 36 tiles are land")
assert(PA_Land3(idx(10, 25)) < 36, "on the west shore some are sea")

PA_START_GAP = 9
local starts = { [1] = idx(20, 20) }
local function allowed(x, y, areaID, region) return PA_StartAllowed(Map.GetPlot(x, y), idx(x, y), areaID, 1, region, starts) end
assert(allowed(30, 20, 1, 2), "far enough, enough land, its own landmass")
assert(not allowed(24, 20, 1, 2), "4 tiles from another civ")
assert(allowed(24, 20, 1, 1), "a region's own earlier start does not count")
assert(not allowed(52, 12, 1, 2), "not its landmass")
assert(PA_Land3(idx(10, 10)) < 22 and not allowed(10, 10, 1, 2), "a corner spot with too little land around it")
assert(allowed(30, 20, -1, 2), "a region with no landmass of its own uses the biggest")

-- When nothing passed, the start goes to the spot farthest from the other civs (up to the gap), then the one with the most land.
assert(PA_PickStart(idx(30, 30), 5, 2, 10, 10, 31, 31, 1, 1, starts) == idx(30, 30), "a scored spot is kept")
print = function() end
local pick = PA_PickStart(idx(10, 10), 0, 2, 18, 18, 8, 8, 1, 1, starts)
print = realPrint
local px = (pick - 1) % W
local py = (pick - 1 - px) / W
assert(PA_HexDistance(px, py, 20, 20) >= 5 and PA_Land3(pick) == 36, "fallback moved off the other civ to full land, got " .. px .. "," .. py)
print("start rules: ok")

-- Start spread (operator, 2026-12-02: "everyone has basically 2 walkable neighbors, whether its land or these bridges";
-- "doesnt have to be next door, use the map uniformly. but still dont want to see one civ being surrounded and isolated
-- just by city states on a chunk of land"; "2 or more... depends on game size"). Fair: every civ's nearest civ by walk
-- is at least 0.7 of the spacing (the median of each civ's mean walk to its K nearest), its K-th nearest at most 1.4 of
-- it, and no two starts nearer than the gap.
do
  assert(PA_SpreadNeighbours(3) == 2 and PA_SpreadNeighbours(6) == 2 and PA_SpreadNeighbours(7) == 2, "two neighbours each up to 7 civs")
  assert(PA_SpreadNeighbours(8) == 3 and PA_SpreadNeighbours(12) == 3, "three from 8 civs")
  local function xy(i) local x = (i - 1) % W return x, (i - 1 - x) / W end
  local function at(x, y, land) assert(land(y * W + x + 1), "stand-in start on land at " .. x .. "," .. y) return y * W + x + 1 end
  local function all(land) local t = {} for i = 1, W * H do if land(i) then t[#t + 1] = i end end return t end
  local function fair(starts, land, gap, why)
    local keys = {}
    for k in pairs(starts) do keys[#keys + 1] = k end
    local N = #keys
    local K = PA_SpreadNeighbours(N)
    local walks, means = {}, {}
    for _, a in ipairs(keys) do
      local d = PA_WalkFrom(starts[a], W, H, true, land)
      local w = {}
      for _, b in ipairs(keys) do if b ~= a then w[#w + 1] = d[starts[b]] or 999 end end
      table.sort(w)
      walks[a] = w
      local m = 0
      for k = 1, K do m = m + w[k] end
      means[#means + 1] = m / K
    end
    table.sort(means)
    local T = means[math.floor((N + 1) / 2)]
    for _, a in ipairs(keys) do
      assert(walks[a][1] >= 0.7 * T, why .. ": civ " .. a .. " is jammed against another, nearest " .. walks[a][1] .. " of spacing " .. T)
      assert(walks[a][K] <= 1.4 * T, why .. ": civ " .. a .. " is stranded, its " .. K .. "th nearest " .. walks[a][K] .. " of spacing " .. T)
      for _, b in ipairs(keys) do
        if b ~= a then
          local x1, y1 = xy(starts[a]); local x2, y2 = xy(starts[b])
          assert(PA_HexDistance(x1, y1, x2, y2) >= gap, why .. ": no two starts nearer than the gap")
        end
      end
    end
  end
  local function spread(land, starts, cands, gap)
    local c = {}
    for k in pairs(starts) do c[k] = cands or all(land) end
    return PA_SpreadCore(W, H, true, land, starts, c, gap, all(land))
  end

  -- A band of land 9 to 15 tiles round a middle sea; six civs bunched in two triangles on opposite sides.
  local CX, CY = 32, 29
  local function band(i)
    local x, y = xy(i)
    local dx, dy = x + (y % 2) * 0.5 - CX, (y - CY) * 0.866
    local r = math.sqrt(dx * dx + dy * dy)
    return r >= 9 and r <= 15
  end
  local function onBand(angle)
    local y = math.floor(CY + 12 * math.sin(math.rad(angle)) / 0.866 + 0.5)
    local x = math.floor(CX + 12 * math.cos(math.rad(angle)) - (y % 2) * 0.5 + 0.5)
    return at(x, y, band)
  end
  local function bunched() local s = {} for r, a in ipairs({ 0, 22, 44, 180, 202, 224 }) do s[r] = onBand(a) end return s end
  local res = spread(band, bunched(), nil, 6)
  assert(res and res.moved >= 2, "bunched starts move, got " .. tostring(res and res.moved))
  fair(res.starts, band, 6, "a band round a sea")
  assert(PA_SpreadCover(W, H, true, band, all(band), res.starts) < PA_SpreadCover(W, H, true, band, all(band), bunched()), "the band is covered more evenly")
  assert(spread(band, res.starts, nil, 6).moved == 0, "a fair spread stays as it is")
  local twice = spread(band, bunched(), nil, 6)
  for r = 1, 6 do assert(twice.starts[r] == res.starts[r], "the same map gives the same starts") end
  local onlyOwn = {}
  for r = 1, 6 do onlyOwn[r] = { bunched()[r] } end
  assert(PA_SpreadCore(W, H, true, band, bunched(), onlyOwn, 6, all(band)).moved == 0, "a start moves only to a spot it may take")
  assert(spread(band, { onBand(0), onBand(180) }, nil, 6) == nil, "two civs need no spread")

  -- Two lands joined by a ford three tiles wide, as the rifts leave them; six civs bunched in pairs on the west land.
  local function twoLands(i)
    local x, y = xy(i)
    if y < 8 or y > 50 then return false end
    return (x >= 6 and x <= 26) or (x >= 38 and x <= 58) or (y >= 28 and y <= 30 and x > 26 and x < 38)
  end
  local pairs6 = { at(8, 12, twoLands), at(10, 12, twoLands), at(8, 30, twoLands), at(10, 31, twoLands), at(8, 46, twoLands), at(10, 46, twoLands) }
  res = spread(twoLands, pairs6, nil, 6)
  fair(res.starts, twoLands, 6, "two lands and a ford")
  local east = 0
  for _, i in pairs(res.starts) do if xy(i) >= 38 then east = east + 1 end end
  assert(east >= 2, "the east land is used, got " .. east .. " civs on it")

  -- No civ alone on its own landmass (operator, 2026-12-02: "we cannot have a single isolated civ like that"): a ford
  -- joins a smaller east land, where one civ starts by itself; landmass() tells the lands apart without the ford.
  local function landmass(i) local x = xy(i) return (x >= 38) and 2 or 1 end
  local function landOnly(i) local x, y = xy(i) return twoLands(i) and not (y >= 28 and y <= 30 and x > 26 and x < 38) end
  local alone = { at(46, 30, twoLands), at(8, 12, twoLands), at(22, 12, twoLands), at(8, 46, twoLands), at(22, 46, twoLands), at(15, 29, twoLands) }
  local c6 = {}
  for k = 1, 6 do c6[k] = all(landOnly) end
  res = PA_SpreadCore(W, H, true, twoLands, alone, c6, 6, all(twoLands), landmass)
  local on = { 0, 0 }
  for _, i in pairs(res.starts) do on[landmass(i)] = on[landmass(i)] + 1 end
  assert(on[1] ~= 1 and on[2] ~= 1, "no civ alone on its own land, got " .. on[1] .. " west and " .. on[2] .. " east")
  fair(res.starts, twoLands, 6, "a civ alone across a ford")
  assert(landOnly(res.starts[1]), "starts stay on land")

  -- A main land with a chunk at the end of a long thin arm; one civ starts alone out on the chunk.
  local function chunk(i)
    local x, y = xy(i)
    return (x >= 6 and x <= 34 and y >= 8 and y <= 50) or (y >= 28 and y <= 29 and x > 34 and x < 50) or (x >= 50 and x <= 58 and y >= 22 and y <= 36)
  end
  local lone = { at(54, 29, chunk), at(10, 12, chunk), at(28, 12, chunk), at(10, 46, chunk), at(28, 46, chunk), at(18, 30, chunk) }
  res = spread(chunk, lone, nil, 6)
  fair(res.starts, chunk, 6, "a chunk at the end of an arm")

  -- In the game: after Lekmap picks the starts, the spread moves them among spots Lekmap scores at 85% or more of its
  -- own pick, on the same kind of coast, then marks the start spacing again for the city-states and resources.
  local savedGetPlot = Map.GetPlot
  Map.GetPlot = function(x, y)
    local land = band(y * W + x + 1)
    return { GetPlotType = function() return land and PlotTypes.PLOT_LAND or PlotTypes.PLOT_OCEAN end,
      IsCoastalLand = function() return false end, GetArea = function() return land and 1 or -1 end }
  end
  local marks, layer = {}, {}
  for i = 1, W * H do layer[i] = 7 end
  local spots = bunched()
  AssignStartingPlots.ChooseLocations = function(self)
    self.startingPlots = {}
    for r, i in ipairs(spots) do self.startingPlots[r] = { (i - 1) % W, math.floor((i - 1) / W), 10 } end
  end
  dofile(BLOCK)
  PA_SPREAD, PA_CONNECT, PA_START_GAP, PA_LAND3, PA_FORD = true, false, 6, {}, {}
  local asp = { regionTypes = { 1, 1, 1, 1, 1, 1 },
    distanceData = { unpack(layer) }, playerCollisionData = { unpack(layer) }, cityStateData = { unpack(layer) },
    -- as Lekmap's own: a spot the start spacing marks scores lower and fails its minimums
    EvaluateCandidatePlot = function(self, i) return (i % 7 == 0) and 5 or 10, self.distanceData[i] == 0 end,
    PlaceImpactAndRipples = function(self, x, y) marks[#marks + 1] = y * W + x + 1 end }
  local said = {}
  print = function(s) said[#said + 1] = s end
  AssignStartingPlots.ChooseLocations(asp)
  print = realPrint
  assert(#marks == 6, "each start marked once after the spread, got " .. #marks)
  local final = {}
  for r = 1, 6 do
    local sp = asp.startingPlots[r]
    local i = sp[2] * W + sp[1] + 1
    assert(marks[r] == i and i % 7 ~= 0 and sp[3] == 10, "start " .. r .. " is where it was marked, on a spot scored 85%+ of Lekmap's")
    final[r] = i
  end
  assert(asp.distanceData[1] == 0 and asp.playerCollisionData[1] == false and asp.cityStateData[1] == 0, "the old spacing marks are cleared")
  assert(said[#said]:find("start spread:", 1, true), "the spread is written to Lua.log")
  fair(final, band, 6, "in the game")
  PA_SPREAD = false
  Map.GetPlot = savedGetPlot
end
print("start spread: ok")

-- Holes in the shallows (operator, 2026-12-02: "theres gaps"): open water with four shallows beside it, or hemmed in by
-- shallows and land (at least two shallows, five of its six neighbours shallows or land), becomes shallows too.
do
  local kind = {}
  local function set(x, y, k) kind[y * W + x + 1] = k end
  local function k(i) return kind[i] or "deep" end
  local function holes() return PA_ShallowHoles(W, H, true, function(i) return k(i) ~= "land" end, function(i) return k(i) == "shallows" end, function(i) return k(i) == "land" end) end
  local function has(list, x, y) for _, i in ipairs(list) do if i == y * W + x + 1 then return true end end return false end
  local function around(x, y)
    local o, t = y % 2, {}
    for _, d in ipairs({ { -1, 0 }, { 1, 0 }, { o - 1, -1 }, { o, -1 }, { o - 1, 1 }, { o, 1 } }) do t[#t + 1] = (y + d[2]) * W + (x + d[1]) % W + 1 end
    return t
  end
  -- a hole: (20,20) with all six neighbours shallows
  for _, n in ipairs(around(20, 20)) do kind[n] = "shallows" end
  -- the field's edge: (40,20) with three shallows neighbours and three deep
  local nb = around(40, 20)
  for j = 1, 3 do kind[nb[j]] = "shallows" end
  -- a bay of land and shallows: (10,40) with two shallows and three land neighbours
  local nb2 = around(10, 40)
  kind[nb2[1]], kind[nb2[2]], kind[nb2[3]], kind[nb2[4]], kind[nb2[5]] = "shallows", "shallows", "land", "land", "land"
  -- a notch: (30,40) with four shallows neighbours and two deep
  local nb3 = around(30, 40)
  for j = 1, 4 do kind[nb3[j]] = "shallows" end
  local got = holes()
  assert(has(got, 20, 20), "a hole in the shallows is filled")
  assert(not has(got, 40, 20), "the field's edge stays deep")
  assert(has(got, 10, 40), "a gap between shallows and the shore is filled")
  assert(has(got, 30, 40), "a notch with four shallows beside it is filled")
  assert(#got == 3, "nothing else is filled, got " .. #got)
end
print("shallow holes: ok")

-- Necks of land: a landmass big enough for a civ is joined to the biggest one; a small island is not.
local OCEAN_T, LAND_T = PlotTypes.PLOT_OCEAN, PlotTypes.PLOT_LAND
local function world(thread)
  local t = {}
  for i = 1, W * H do t[i] = OCEAN_T end
  for y = 20, 35 do for x = 10, 25 do t[idx(x, y)] = LAND_T end end   -- the biggest landmass
  for y = 20, 30 do for x = 35, 45 do t[idx(x, y)] = LAND_T end end   -- big enough for a civ
  for y = 40, 41 do for x = 55, 56 do t[idx(x, y)] = LAND_T end end   -- a small island
  if thread then for x = 26, 34 do t[idx(x, 27)] = LAND_T end end     -- joined only by a one-tile strip
  return t
end
local function reach(t, from, to, solidOnly)
  local function ok(i)
    if t[i] ~= LAND_T and t[i] ~= PlotTypes.PLOT_HILLS then return false end
    if not solidOnly then return true end
    local n = 0
    for _, j in ipairs(PA_NeighbourList(i, W, H, true)) do if t[j] == LAND_T or t[j] == PlotTypes.PLOT_HILLS then n = n + 1 end end
    return n >= 3
  end
  local seen, stack = { [from] = true }, { from }
  while #stack > 0 do
    local c = table.remove(stack)
    if c == to then return true end
    for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
      if not seen[j] and ok(j) then seen[j] = true; stack[#stack + 1] = j end
    end
  end
  return false
end
local function sea() local t = {} for i = 1, W * H do t[i] = OCEAN_T end return t end
local function fill(t, x1, x2, y1, y2) for y = y1, y2 do for x = x1, x2 do t[idx(x, y)] = LAND_T end end end
local function seaCount(tt)
  local seen, n = {}, 0
  for i = 1, W * H do
    if tt[i] == OCEAN_T and not seen[i] then
      local stack, size = { i }, 0
      seen[i] = true
      while #stack > 0 do
        local c = table.remove(stack)
        size = size + 1
        for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
          if tt[j] == OCEAN_T and not seen[j] then seen[j] = true; stack[#stack + 1] = j end
        end
      end
      if size >= PA_MIN_SEA then n = n + 1 end
    end
  end
  return n
end
do
  local t = world(false)
  local bridges, raised, canals, tiles = PA_Bridge(t, nil, W, H, true, 4, false)
  assert(bridges == 1 and raised > 0 and #canals == 0, "one solid bridge, got " .. bridges .. " bridges, " .. raised .. " tiles")
  assert(reach(t, idx(15, 25), idx(40, 25), false), "the two landmasses are joined by land")
  for _, j in ipairs(tiles) do
    assert(t[j] == LAND_T or t[j] == PlotTypes.PLOT_HILLS, "no mountain or sea on a bridge")
    local was = t[j]; t[j] = OCEAN_T
    assert(reach(t, idx(15, 25), idx(40, 25), false), "no single tile cuts the bridge")
    t[j] = was
  end
  assert(not reach(t, idx(15, 25), idx(55, 40), false), "the small island stays apart")
  assert(seaCount(t) == 1, "the sea stays one body")
  for x = 0, W - 1 do for _, y in ipairs({ 0, 1, H - 2, H - 1 }) do assert(t[idx(x, y)] == OCEAN_T, "polar rows stay sea") end end
end
do
  local t = world(false)
  local bridges, raised, canals = PA_Bridge(t, nil, W, H, true, 4, true)
  assert(bridges == 1 and #canals == 1, "with canal spots: one bridge, one spot")
  local c = canals[1]
  assert(t[c] == LAND_T, "the canal spot is flat land, for a city")
  local wet = 0
  for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do if t[j] == OCEAN_T then wet = wet + 1 end end
  assert(wet >= 2, "the sea touches the canal spot")
  t[c] = OCEAN_T
  assert(not reach(t, idx(15, 25), idx(40, 25), false), "the bridge is one tile wide there: a city on it is a canal")
end
-- A wall of mountains that cuts a landmass in two gets a pass of hills, so no civ is shut in.
do
  local t = sea()
  fill(t, 10, 40, 20, 35)
  for y = 20, 35 do t[idx(25, y)] = PlotTypes.PLOT_MOUNTAIN; t[idx(26, y)] = PlotTypes.PLOT_MOUNTAIN end
  assert(not reach(t, idx(15, 25), idx(35, 25), false))
  local bridges, raised, canals, tiles = PA_Bridge(t, nil, W, H, true, 4, false)
  assert(bridges == 1 and reach(t, idx(15, 25), idx(35, 25), false), "a pass joins the two halves")
  for _, j in ipairs(tiles) do assert(t[j] ~= PlotTypes.PLOT_MOUNTAIN, "no mountain on the pass") end
end
print("bridges: ok")

-- Shallow fords: the same crossing left as water, which land units walk and ships sail; the sea stays one body.
local function walkReach(t, ford, from, to, without)
  local function ok(i) return i ~= without and (t[i] == LAND_T or t[i] == PlotTypes.PLOT_HILLS or ford[i]) end
  local seen, stack = { [from] = true }, { from }
  while #stack > 0 do
    local c = table.remove(stack)
    if c == to then return true end
    for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
      if not seen[j] and ok(j) then seen[j] = true; stack[#stack + 1] = j end
    end
  end
  return false
end
local function clusters(set)
  local seen, n = {}, 0
  for i in pairs(set) do
    if not seen[i] then
      n = n + 1
      local stack = { i }
      seen[i] = true
      while #stack > 0 do
        local c = table.remove(stack)
        for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do if set[j] and not seen[j] then seen[j] = true; stack[#stack + 1] = j end end
      end
    end
  end
  return n
end
do
  local t = world(false)
  local land = 0
  for i = 1, W * H do if t[i] ~= OCEAN_T then land = land + 1 end end
  local crossings, raised, canals, tiles, fords = PA_Bridge(t, nil, W, H, true, 4, true, true, 1)
  assert(crossings == 1 and raised == 0 and #canals == 0 and #fords > 0, "one ford, nothing raised, no canal spot: got " .. crossings .. ", " .. raised .. ", " .. #canals .. ", " .. #fords)
  local ford, after = {}, 0
  for _, j in ipairs(fords) do ford[j] = true; assert(t[j] == OCEAN_T, "a ford stays water") end
  for i = 1, W * H do if t[i] ~= OCEAN_T then after = after + 1 end end
  assert(after == land, "no land is made")
  for _, j in ipairs(tiles) do assert(ford[j], "a ford's tiles are its shallows only") end
  assert(walkReach(t, ford, idx(15, 25), idx(40, 25)), "the two landmasses are joined over the shallows")
  for _, j in ipairs(fords) do assert(walkReach(t, ford, idx(15, 25), idx(40, 25), j), "no single tile cuts the ford") end
  assert(not walkReach(t, ford, idx(15, 25), idx(55, 40)), "the small island stays apart")
  assert(seaCount(t) == 1, "the sea stays one body")
end
-- Two crossings for each continent, apart from each other; the default is one.
do
  local t = sea()
  fill(t, 10, 25, 8, 48); fill(t, 31, 45, 8, 48)               -- two tall continents across a channel 5 tiles wide
  local one = PA_Bridge(t, nil, W, H, true, 4, false, true, 1)
  assert(one == 1, "one ford by default, got " .. one)
  t = sea()
  fill(t, 10, 25, 8, 48); fill(t, 31, 45, 8, 48)
  local two, _, _, _, fords = PA_Bridge(t, nil, W, H, true, 4, false, true, 2)
  local ford = {}
  for _, j in ipairs(fords) do ford[j] = true end
  assert(two == 2 and clusters(ford) == 2, "two fords, apart: got " .. two .. " in " .. clusters(ford) .. " groups")
  -- with land bridges, the second one would wall the channel between them off: it is not built
  t = sea()
  fill(t, 10, 25, 8, 48); fill(t, 31, 45, 8, 48)
  local bridges = PA_Bridge(t, nil, W, H, true, 4, false, false, 2)
  assert(bridges == 1 and seaCount(t) == 1, "a second bridge that walls water off is not built, got " .. bridges)
end
print("fords: ok")

-- Inland seas: a sea the land shuts in gets a channel to the ocean, the shortest way, never through a canal spot.
do
  local t = sea()
  fill(t, 15, 45, 15, 45)
  for y = 19, 41 do for x = 19, 41 do t[idx(x, y)] = OCEAN_T end end -- a sea shut in by a ring of land 4 tiles thick
  for x = 42, 45 do t[idx(x, 30)] = PlotTypes.PLOT_MOUNTAIN end         -- mountains on one of the ways east
  assert(seaCount(t) == 2)
  local cut, opened, left = PA_OpenSeaPlan(t, W, H, true, {})
  assert(opened == 1 and left == 0 and #cut >= 1 and #cut <= PA_CHANNEL_MAX, "one channel, " .. #cut .. " tiles")
  assert(seaCount(t) == 1, "the sea reaches the ocean")
  for _, j in ipairs(cut) do assert(t[j] == OCEAN_T, "the channel is water") end
  local thick = sea()
  fill(thick, 5, 55, 8, 50)
  for y = 27, 31 do for x = 27, 33 do thick[idx(x, y)] = OCEAN_T end end -- 35 tiles of sea, 20 tiles of land from the ocean
  local cut2, opened2, left2 = PA_OpenSeaPlan(thick, W, H, true, {})
  assert(#cut2 == 0 and opened2 == 0 and left2 == 1, "a sea far inland stays shut")
end
print("inland seas: ok")

-- River mouths: a shallows tile a river ends at goes back to open water wherever the walk across stays whole; where
-- it would not, the ford moves one tile over; where it cannot, the tile stays.
do
  -- which edge a river runs on: a plot is "west of" a river on its east edge, "north-west of" one on its south-east
  -- edge and "north-east of" one on its south-west edge; rows with odd y sit half a tile east
  local function only(X, Y) return function(x, y) return x == X and y == Y end end
  local no = function() return false end
  assert(PA_RiverBetween(5, 3, 6, 3, W, true, only(5, 3), no, no), "east: the west plot is west of the river")
  assert(PA_RiverBetween(6, 3, 5, 3, W, true, only(5, 3), no, no), "and from the other side")
  assert(not PA_RiverBetween(5, 3, 6, 3, W, true, only(6, 3), no, no))
  assert(PA_RiverBetween(5, 3, 6, 4, W, true, no, no, only(6, 4)), "odd row, north-east: that plot is north-east of the river")
  assert(PA_RiverBetween(5, 3, 5, 4, W, true, no, only(5, 4), no), "odd row, north-west")
  assert(PA_RiverBetween(5, 3, 6, 2, W, true, no, only(5, 3), no), "odd row, south-east")
  assert(PA_RiverBetween(5, 3, 5, 2, W, true, no, no, only(5, 3)), "odd row, south-west")
  assert(PA_RiverBetween(5, 2, 4, 3, W, true, no, only(4, 3), no), "even row, north-west")
  assert(PA_RiverBetween(5, 2, 5, 3, W, true, no, no, only(5, 3)), "even row, north-east")
  assert(PA_RiverBetween(5, 2, 5, 1, W, true, no, only(5, 2), no), "even row, south-east")
  assert(PA_RiverBetween(5, 2, 4, 1, W, true, no, no, only(5, 2)), "even row, south-west")
  assert(PA_RiverBetween(W - 1, 2, 0, 2, W, true, only(W - 1, 2), no, no), "across the map's seam")
  assert(not PA_RiverBetween(5, 2, 7, 2, W, true, function() return true end, function() return true end, function() return true end), "plots not side by side share no edge")

  local kind = {}
  local function set(x, y, k) kind[idx(x, y)] = k end
  local function k(i) return kind[i] or "deep" end
  local rivers = {}
  local function river(x1, y1, x2, y2) rivers[idx(x1, y1) .. ":" .. idx(x2, y2)] = true; rivers[idx(x2, y2) .. ":" .. idx(x1, y1)] = true end
  local function mouths()
    return PA_RiverMouths(W, H, true, function(i) return k(i) == "shallows" end, function(i) return k(i) == "land" end,
      function(a, b) return rivers[a .. ":" .. b] == true end)
  end
  local function has(list, x, y) for _, i in ipairs(list) do if i == idx(x, y) then return true end end return false end
  -- a strait: shallows along y = 20 from x = 10 to 16, land along y = 21 and y = 19
  for x = 8, 18 do set(x, 21, "land"); set(x, 19, "land") end
  for x = 10, 16 do set(x, 20, "shallows") end
  river(12, 21, 13, 21)          -- a river from the north ends at (13, 20): an even row's northern neighbours are x - 1 and x
  -- a ford one tile long: shallows at (30, 40), land north and south of it, open water east and west
  for x = 29, 31 do set(x, 41, "land"); set(x, 39, "land") end
  set(30, 40, "shallows")
  river(29, 41, 30, 41)
  -- another, where no tile beside it may become shallows
  for x = 49, 51 do set(x, 41, "land"); set(x, 39, "land") end
  set(50, 40, "shallows")
  river(49, 41, 50, 41)
  -- shallows beside land with no river, and a river between two plots that are both far from any shallows
  set(70, 20, "shallows"); set(69, 21, "land"); set(70, 21, "land")
  river(60, 60, 61, 60)
  local got = mouths()
  assert(has(got, 13, 20) and has(got, 30, 40) and has(got, 50, 40), "a shallows tile a river ends at is a mouth")
  assert(#got == 3, "and no other tile is, got " .. #got)

  local function walkable(i) return k(i) == "land" or k(i) == "shallows" end
  local function mayShallow(i) local x = (i - 1) % W return k(i) == "deep" and not (x >= 48 and x <= 52) end
  local opened, added = PA_MouthPlan(got, W, H, true, walkable, mayShallow)
  assert(has(opened, 13, 20), "in a strait the mouth opens: both shores are still joined on either side of it")
  assert(has(opened, 30, 40), "a ford one tile long opens too")
  assert(#added == 1 and (has(added, 29, 40) or has(added, 31, 40)), "and moves one tile over, so the walk stays whole")
  assert(not has(opened, 50, 40), "where it cannot move, the ford stays")
  assert(#opened == 2, "nothing else opens, got " .. #opened)
  -- the walk across each is whole afterwards
  for _, i in ipairs(opened) do kind[i] = "deep" end
  for _, i in ipairs(added) do kind[i] = "shallows" end
  local function walks(from, to)
    local seen, stack = { [from] = true }, { from }
    while #stack > 0 do
      local c = table.remove(stack)
      if c == to then return true end
      for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do if not seen[j] and walkable(j) then seen[j] = true; stack[#stack + 1] = j end end
    end
    return false
  end
  assert(walks(idx(13, 21), idx(13, 19)) and walks(idx(30, 41), idx(30, 39)) and walks(idx(50, 41), idx(50, 39)), "every crossing still crosses")
  assert(#mouths() == 1, "and only the ford that could not move is still a mouth")
end
print("river mouths: ok")

-- In the game: after Lekmap's features, each ford still open water gets the shallows feature on shallow water.
do
  local saved = { Map.GetPlot, FeatureTypes, GameDefines, AddFeatures }
  FeatureTypes = { NO_FEATURE = -1, FEATURE_SHALLOWS = 7 }
  GameDefines = { SHALLOW_WATER_TERRAIN = 5, DEEP_WATER_TERRAIN = 6, MAX_MAJOR_CIVS = 22, MAX_CIV_PLAYERS = 63 }
  local plots = {}
  local function plot(x, y)
    local i = y * W + x + 1
    if not plots[i] then
      local water = (x ~= 3)
      plots[i] = { terrain = 6, feature = -1, IsWater = function() return water end, IsLake = function() return x == 4 end,
        GetTerrainType = function(self) return self.terrain end, SetTerrainType = function(self, t) self.terrain = t end,
        SetFeatureType = function(self, f) self.feature = f end, GetFeatureType = function(self) return self.feature end }
    end
    return plots[i]
  end
  Map.GetPlot = plot
  local order = {}
  local lekmapAddFeatures = function() order[#order + 1] = "lekmap" end
  PA_FORD = { [idx(1, 10)] = true, [idx(2, 10)] = true, [idx(3, 10)] = true, [idx(4, 10)] = true }
  PA_LayFords()
  assert(plot(1, 10).feature == 7 and plot(1, 10).terrain == 5 and plot(2, 10).feature == 7, "open water gets shallows, on shallow water")
  assert(plot(3, 10).feature == -1 and plot(4, 10).feature == -1, "land and lakes do not")
  assert(PA_IsShallows(plot(1, 10)) and not PA_IsShallows(plot(3, 10)), "shallows are told apart")
  PA_FORD = {}
  Map.GetPlot, FeatureTypes, GameDefines, AddFeatures = saved[1], saved[2], saved[3], saved[4]
end
print("fords in the game: ok")

-- Specks: a landmass under 4 tiles that no city on a big landmass could work is moved whole onto the
-- nearest land; specks near each other gather into one island; one with no land near sinks; no land is made.
local function landCount(t) local n = 0 for i = 1, W * H do if t[i] ~= OCEAN_T then n = n + 1 end end return n end
local function massSizes(t)
  local seen, out = {}, {}
  for i = 1, W * H do
    if t[i] ~= OCEAN_T and not seen[i] then
      local stack, n = { i }, 0
      seen[i] = true
      while #stack > 0 do
        local c = table.remove(stack)
        n = n + 1
        for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
          if t[j] ~= OCEAN_T and not seen[j] then seen[j] = true; stack[#stack + 1] = j end
        end
      end
      out[#out + 1] = n
    end
  end
  table.sort(out)
  return out
end

local t = sea(); fill(t, 10, 25, 20, 35); fill(t, 50, 51, 45, 45)
assert(select(2, PA_Magnetize(t, W, H, true)) == 1 and landCount(t) == 16 * 16, "a lone speck with no land near sinks")

t = sea(); fill(t, 10, 25, 20, 35); fill(t, 28, 28, 27, 27)
local copy = {} for i = 1, W * H do copy[i] = t[i] end
assert(PA_Magnetize(t, W, H, true) == 0, "a speck a city on the big landmass could work stays")
for i = 1, W * H do assert(t[i] == copy[i], "and nothing else moves") end

t = sea(); fill(t, 10, 25, 20, 35); fill(t, 31, 33, 27, 27)
assert(PA_Magnetize(t, W, H, true) == 1 and landCount(t) == 16 * 16 + 3, "a speck out of reach is moved, no land made")
assert(t[idx(32, 27)] == OCEAN_T and reach(t, idx(15, 25), idx(26, 27), false) or reach(t, idx(15, 25), idx(26, 26), false) or reach(t, idx(15, 25), idx(26, 28), false),
  "it now touches the big landmass")
assert(#massSizes(t) == 1, "and is part of it")

t = sea(); fill(t, 44, 44, 40, 40); fill(t, 47, 47, 40, 40); fill(t, 45, 46, 43, 43)
local moved, sunk = PA_Magnetize(t, W, H, true)
assert(sunk == 0 and landCount(t) == 4, "specks near each other: none sunk, no land made")
assert(#massSizes(t) == 1 and massSizes(t)[1] == 4, "they gather into one island of 4, got " .. table.concat(massSizes(t), ","))

-- A speck must not wall water off: placed between two islands two tiles apart it would join them and close the sea between.
t = sea(); fill(t, 30, 34, 30, 34); fill(t, 37, 41, 30, 34); fill(t, 35, 36, 40, 40)
PA_Magnetize(t, W, H, true)
local function seaBodies(tt)
  local seen, n = {}, 0
  for i = 1, W * H do
    if tt[i] == OCEAN_T and not seen[i] then
      local stack, size = { i }, 0
      seen[i] = true
      while #stack > 0 do
        local c = table.remove(stack)
        size = size + 1
        for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
          if tt[j] == OCEAN_T and not seen[j] then seen[j] = true; stack[#stack + 1] = j end
        end
      end
      if size >= PA_MIN_SEA then n = n + 1 end
    end
  end
  return n
end
assert(seaBodies(t) == 1, "the sea stays one body")
local ring = sea(); fill(ring, 20, 40, 20, 40)
for y = 23, 37 do for x = 23, 37 do ring[idx(x, y)] = OCEAN_T end end
ring[idx(30, 20)] = OCEAN_T; ring[idx(30, 21)] = OCEAN_T; ring[idx(30, 22)] = OCEAN_T -- a channel into the inner sea
assert(seaBodies(ring) == 1)
ring[idx(30, 21)] = LAND_T
assert(PA_SplitsSea(ring, { [idx(30, 21)] = true }, W, H, true), "closing the channel walls the inner sea off")
ring[idx(30, 21)] = OCEAN_T
ring[idx(10, 10)] = LAND_T
assert(not PA_SplitsSea(ring, { [idx(10, 10)] = true }, W, H, true), "land in open sea walls nothing off")
for x = 0, W - 1 do for _, y in ipairs({ 0, 1, 2, H - 3, H - 2, H - 1 }) do assert(t[idx(x, y)] == OCEAN_T, "polar rows stay sea") end end
print("specks: ok")

-- PA_Rand spans [0, 1) through the game's Map.Rand: rift angles, places and strengths depend on it.
do
  local lo, hi = 1, 0
  for _ = 1, 2000 do local r = PA_Rand(); lo = math.min(lo, r); hi = math.max(hi, r) end
  assert(lo >= 0 and hi < 1 and lo < 0.05 and hi > 0.95, string.format("PA_Rand spans %.3f to %.3f", lo, hi))
end
print("random: ok")

-- At least two continents: land the rifts cut deepest sinks until a second landmass holds a quarter of the land.
do
  local t = sea()
  fill(t, 10, 25, 15, 35); fill(t, 30, 45, 15, 35); fill(t, 26, 29, 24, 26) -- two halves and a neck
  local depth = {}
  for i = 1, W * H do depth[i] = 0 end
  for y = 24, 26 do for x = 26, 29 do depth[idx(x, y)] = 0.9 end end
  local sunk, ok = PA_TwoContinents(t, depth, W, H, true, 6)
  assert(ok and sunk > 0 and sunk <= 12, "the neck sinks, got " .. tostring(sunk))
  local sizes = massSizes(t)
  assert(#sizes == 2 and sizes[1] >= 0.25 * (sizes[1] + sizes[2]), "two continents of a fair size")
  assert(PA_TwoContinents(t, depth, W, H, true, 6) == 0, "two continents already: nothing more sinks")
  -- Three continents of 54%, 23% and 23% are enough, though only the first holds a quarter; one landmass with
  -- nothing the rifts cut stays one, and says so.
  local three = sea()
  fill(three, 5, 24, 10, 30); fill(three, 30, 44, 10, 21); fill(three, 30, 44, 26, 37) -- 54%, 23%, 23%
  local s3, ok3 = PA_TwoContinents(three, depth, W, H, true, 6)
  assert(s3 == 0 and ok3, "three continents count as at least two, with nothing more sunk")
  local one = sea()
  fill(one, 5, 40, 10, 40); fill(one, 50, 54, 10, 14)
  local zero = {}
  for i = 1, W * H do zero[i] = 0 end
  local s2, ok2 = PA_TwoContinents(one, zero, W, H, true, 6)
  assert(s2 == 0 and not ok2, "one landmass with nothing to cut reports that it stays one")
end
print("two continents: ok")

-- Deep sea: water beside land is shallow; an island within reach of other land keeps a shallow way to it.
do
  local t = sea()
  fill(t, 5, 20, 10, 45); fill(t, 27, 45, 10, 45)          -- two continents, a channel 6 tiles wide
  fill(t, 12, 13, 5, 6)                                      -- an island 3 water tiles off the coast, out of its shallows
  fill(t, 55, 57, 25, 26)                                    -- an island far out in the ocean
  local shallow = PA_DeepWater(t, W, H, true, 6)
  assert(shallow[idx(21, 30)] and shallow[idx(26, 30)], "the coasts are shallow")
  assert(not shallow[idx(23, 30)] and not shallow[idx(24, 30)], "the middle of a wide channel is deep")
  local function reachable(from, to)
    local seen, stack = { [from] = true }, { from }
    while #stack > 0 do
      local c = table.remove(stack)
      if c == to then return true end
      for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
        if not seen[j] and (shallow[j] or t[j] ~= OCEAN_T) then seen[j] = true; stack[#stack + 1] = j end
      end
    end
    return false
  end
  assert(reachable(idx(12, 5), idx(15, 10)), "the island near the coast keeps a shallow way to it")
  assert(not reachable(idx(56, 25), idx(15, 10)), "the island far out needs deep water to reach")
end
print("deep sea: ok")

-- Defaults: canal spots on, continents as the rifts fall, deep sea on; the operator's style of 2026-11-23 (four wide
-- rifts on a bigger, lower-sea map, middle-sea islands of medium size); his pick of 2026-11-27: strength 85, spread 50%,
-- raggedness 6, three shallow fords for each continent, shut-in seas opened to the ocean; and of 2026-12-02: four rifts
-- at strength 60 with a 100% spread, 10.5 tiles wide, no raggedness, waviness 10 tiles, eight large middle-sea islands,
-- four outer islands, at least two continents.
do
  local info = GetMapScriptInfo()
  local want = { ["Connect all continents"] = "On, with a canal spot on each bridge", ["Continents"] = "At least two", ["Deep sea"] = "On",
    ["Rifts"] = "4", ["Rift Strength"] = "60", ["Rift Waviness"] = "10 tiles", ["Rift Strength Spread"] = "100%", ["Rift Width"] = "10.5 tiles", ["Rift Raggedness"] = "0 tiles",
    ["Middle-Sea Islands"] = "8", ["Middle-Sea Island Size"] = "Large (5-10 tiles)", ["Outer Islands"] = "4", ["TXT_KEY_MAP_OPTION_SEA_LEVEL"] = "TXT_KEY_MAP_OPTION_LOW",
    ["Land Size X"] = "Default +10 tiles", ["Land Size Y"] = "Default +10 tiles",
    ["Crossings"] = "Shallow fords", ["Crossings per Continent"] = "3", ["Rift Water"] = "Deep in the middle", ["Inland Seas"] = "Opened to the ocean",
    ["Start Spread"] = "Even, two or more neighbours each" }
  for _, o in ipairs(info.CustomOptions) do
    if want[o.Name] then assert(o.Values[o.DefaultValue] == want[o.Name], o.Name .. " defaults to " .. tostring(o.Values[o.DefaultValue])); want[o.Name] = nil end
  end
  assert(next(want) == nil, "every new option is offered")
end
print("defaults: ok")

-- With canal spots, every landmass big enough for a civ ends joined to the biggest: a bridge that finds no spot for
-- its canal is built without one rather than left out.
do
  local t = {}
  for i = 1, W * H do t[i] = plotTypes[i] end
  PA_Bridge(t, PA_DEPTH, W, H, true, 6, true)
  local seen, sizes, total = {}, {}, 0
  for i = 1, W * H do
    if (t[i] == LAND_T or t[i] == PlotTypes.PLOT_HILLS) and not seen[i] then
      local stack, n = { i }, 0
      seen[i] = true
      while #stack > 0 do
        local c = table.remove(stack); n = n + 1
        for _, j in ipairs(PA_NeighbourList(c, W, H, true)) do
          if not seen[j] and (t[j] == LAND_T or t[j] == PlotTypes.PLOT_HILLS) then seen[j] = true; stack[#stack + 1] = j end
        end
      end
      sizes[#sizes + 1] = n; total = total + n
    end
  end
  table.sort(sizes, function(a, b) return a > b end)
  local need = math.max(20, math.floor(total / 12))
  assert(not sizes[2] or sizes[2] < need, "a landmass of " .. tostring(sizes[2]) .. " tiles was left unjoined")
end
print("canal bridges join everything: ok")

-- Coastal mountains become hills before the bridges are planned, as Lekmap's feature step later makes them anyway:
-- a mountain beside open sea (10 tiles or more), not one beside a pocket of water.
do
  local t = sea()
  fill(t, 10, 30, 10, 30)
  t[idx(10, 20)] = PlotTypes.PLOT_MOUNTAIN                  -- on the open coast
  t[idx(20, 20)] = PlotTypes.PLOT_MOUNTAIN                  -- inland
  t[idx(21, 21)] = OCEAN_T                                  -- a one-tile pocket of water beside it
  t[idx(22, 22)] = PlotTypes.PLOT_MOUNTAIN
  local n = PA_FlattenCoastalMountains(t, W, H, true)
  assert(n == 1 and t[idx(10, 20)] == PlotTypes.PLOT_HILLS, "the coastal mountain becomes hills")
  assert(t[idx(20, 20)] == PlotTypes.PLOT_MOUNTAIN and t[idx(22, 22)] == PlotTypes.PLOT_MOUNTAIN, "inland mountains stay, a pocket of water is no coast")
end
print("coastal mountains: ok")

-- Lekmap lays its own shallows (ZonePinches) after the features, just before the starts are placed. The river mouths
-- are opened again after that: a tile that is not shallows yet when the features are made cannot be found as one.
do
  local order = {}
  local savedPinches = ZonePinches
  ZonePinches = function() order[#order + 1] = "lekmap" end
  dofile(BLOCK)
  PA_OpenRiverMouths = function() order[#order + 1] = "mouths" end
  ZonePinches()
  assert(#order == 2 and order[1] == "lekmap" and order[2] == "mouths", "after Lekmap's own shallows, the river mouths: got " .. table.concat(order, " "))
  PA_OpenRiverMouths = function() error("no map") end
  local realPrint, said = print, {}
  print = function(s) said[#said + 1] = s end
  ZonePinches()
  print = realPrint
  assert(#said == 1 and string.find(said[1], "WARNING could not open the river mouths", 1, true), "a failure there is said, and stops nothing")
  ZonePinches = savedPinches
  dofile(BLOCK)
end
print("river mouths after Lekmap's shallows: ok")

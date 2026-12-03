-- The art rows that go with the shallows' seabed. The game core shows a shallows tile to the graphics engine as a reef
-- (patches/lekmod-shallows-seabed.patch), whose seabed is a sand shelf, so a reef tile carries no model, and on the
-- strategic view it shows the shallows' icon. The Great Barrier Reef itself is shown as atolls.
DELETE FROM ArtDefine_Landmarks WHERE ResourceType IN ('ART_DEF_FEATURE_REEF', 'ART_DEF_FEATURE_FORD', 'ART_DEF_FEATURE_MF_SHALLOWS');
UPDATE ArtDefine_StrategicView SET Asset = 'SV_Shallows.dds' WHERE StrategicViewType = 'ART_DEF_FEATURE_REEF';

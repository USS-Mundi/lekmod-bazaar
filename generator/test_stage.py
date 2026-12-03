"""Run: python3 generator/test_stage.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stage  # noqa: E402

KW = dict(name="Test Mod", teaser="t", description="d", authors="a", deps=[], refs=[], blocks=[], actions=[],
          entry_points=[])


def staged_modinfo(sql):
    """The modinfo stage_mod writes for a mod holding one SQL file with this text."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "Art.sql")
        with open(src, "w", encoding="utf-8") as f:
            f.write(sql)
        folder = os.path.join(tmp, "mod")
        stage.stage_mod(folder, [(src, "Art.sql", 0)], "id", 1, **KW)
        with open(os.path.join(folder, "Test Mod (v 1).modinfo"), encoding="utf-8") as f:
            return f.read()


class ReloadFlags(unittest.TestCase):
    def test_new_landmark_art_reloads_the_landmark_system(self):
        info = staged_modinfo("INSERT INTO ArtDefine_Landmarks (Model) VALUES ('X.fxsxml');")
        self.assertIn("<ReloadLandmarkSystem>1</ReloadLandmarkSystem>", info)

    def test_new_strategic_view_art_reloads_the_strategic_view_system(self):
        info = staged_modinfo("INSERT INTO ArtDefine_StrategicView (Asset) VALUES ('X.dds');")
        self.assertIn("<ReloadStrategicViewSystem>1</ReloadStrategicViewSystem>", info)

    def test_a_mod_without_art_reloads_nothing(self):
        info = staged_modinfo("UPDATE Units SET Cost = 1;")
        self.assertIn("<ReloadLandmarkSystem>0</ReloadLandmarkSystem>", info)
        self.assertIn("<ReloadStrategicViewSystem>0</ReloadStrategicViewSystem>", info)


if __name__ == "__main__":
    unittest.main()

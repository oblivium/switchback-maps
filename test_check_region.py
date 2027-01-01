import datetime
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("check_region", pathlib.Path(__file__).parent / "check-region.py")
check_region = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_region)


class EditionTests(unittest.TestCase):
    """The app offers a map as newer when its edition comes later in the alphabet."""

    def edition(self, *time):
        return check_region.edition(datetime.datetime(*time, tzinfo=datetime.timezone.utc))

    def test_later_on_the_same_day_is_newer(self):
        self.assertLess(self.edition(2026, 12, 31, 9, 5), self.edition(2026, 12, 31, 20, 45))
        self.assertLess(self.edition(2026, 12, 31, 23, 59), self.edition(2027, 1, 1, 0, 0))

    def test_newer_than_a_map_that_only_has_a_date(self):
        self.assertLess("2026-12-31", self.edition(2026, 12, 31, 0, 0))
        self.assertLess(self.edition(2026, 12, 31, 23, 59), "2027-01-01")

    def test_can_be_part_of_a_web_address(self):
        self.assertEqual(self.edition(2026, 12, 31, 20, 45), "2026-12-31T2045")


class HeightTests(unittest.TestCase):
    def test_finds_road_tiles_without_heights(self):
        import io, tarfile, tempfile
        from valhalla.baldr import GraphTileHeader

        with tempfile.TemporaryDirectory() as folder:
            tar = pathlib.Path(folder, "tiles.tar")
            with tarfile.open(tar, "w") as archive:
                tile = tarfile.TarInfo("2/000/802/823.gph")
                data = GraphTileHeader().to_bytes() if hasattr(GraphTileHeader, "to_bytes") else bytes(272)
                tile.size = len(data)
                archive.addfile(tile, io.BytesIO(data))
            self.assertEqual(check_region.without_heights(tar), ["2/000/802/823.gph"])


if __name__ == "__main__":
    unittest.main()

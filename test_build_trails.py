"""Run: .venv/bin/python test_build_trails.py"""
import importlib.util
import pathlib
import random
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("trails", HERE / "build-trails.py")
trails = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trails)
TILES = HERE / "../../Regions/luxembourg.region/valhalla_tiles.tar"


def edge(*points, meters=300, kind="track"):
    return trails.Edge(kind, meters, [(49 + y / 1000, 6 + x / 1000) for x, y in points])


class Join(unittest.TestCase):
    def test_pieces_in_a_row_become_one_stretch(self):
        found = trails.join([edge((0, 3), (0, 6)), edge((0, 3), (0, 0)), edge((0, 6), (0, 9), kind="road")])
        self.assertEqual([(kind, meters, len(shape)) for kind, meters, shape in found], [("track", 900, 4)])

    def test_goes_straight_on_at_a_junction(self):
        found = trails.join([edge((0, 0), (0, 3)), edge((0, 3), (0, 6)), edge((0, 3), (3, 3), meters=500)])
        self.assertEqual(sorted(m for _, m, _ in found), [500, 600])

    def test_short_ones_are_left_out(self):
        self.assertEqual(trails.join([edge((0, 0), (0, 3))]), [])

    def test_long_ones_are_cut_and_nothing_is_lost(self):
        found = trails.join([edge((0, i), (0, i + 1), meters=1000) for i in range(10)])
        self.assertEqual([m for _, m, _ in found], [4000, 4000, 2000])

    def test_loop_is_ridden_once(self):
        ring = [(0, 0), (3, 0), (5, 2), (5, 4), (3, 6), (0, 6), (-2, 4), (-2, 2), (0, 0)]
        found = trails.join([edge(a, b) for a, b in zip(ring, ring[1:])])
        self.assertEqual(sum(m for _, m, _ in found), 2400)


class Sample(unittest.TestCase):
    def test_points_are_spread_and_off_the_ends(self):
        shape = edge((0, 0), (0, 9)).shape
        points = trails.sample(shape)
        self.assertEqual(len(points), 4)
        self.assertGreater(trails.distance(shape[0], points[0]), 15)
        self.assertGreater(trails.distance(shape[-1], points[-1]), 15)


class RealTiles(unittest.TestCase):
    """The fields are read straight from the file, so check them against the engine itself."""

    def test_engine_agrees(self):
        import valhalla
        from valhalla.config import get_config

        with tempfile.TemporaryDirectory() as folder:
            actor = valhalla.Actor(get_config(tile_extract=str(TILES), tile_dir=folder, verbose=False))
            stretches = random.Random(1).sample(trails.join(list(trails.read(TILES))), 150)
            for _, _, shape in stretches:
                points = trails.sample(shape)
                lat, lon = points[len(points) // 2]
                answer = actor.locate({"locations": [{"lat": lat, "lon": lon, "radius": 3}], "verbose": True, "costing": "motorcycle"})
                nearest = min(answer[0]["edges"], key=lambda e: e["distance"])["edge"]
                self.assertTrue(nearest["access"]["motorcycle"])
                self.assertIn(nearest["classification"]["surface"], ("compacted", "dirt", "gravel", "path"))


if __name__ == "__main__":
    unittest.main()

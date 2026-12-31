"""Run: .venv/bin/python test_build_places.py"""
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent


def node(i, lat, lon, **tags):
    inner = "".join(f'<tag k="{k.replace("__", ":")}" v="{v}"/>' for k, v in tags.items())
    return f'<node id="{i}" version="1" lat="{lat}" lon="{lon}">{inner}</node>'


class BuildPlaces(unittest.TestCase):
    def build(self, body):
        with tempfile.TemporaryDirectory() as folder:
            source, out = pathlib.Path(folder, "a.osm"), pathlib.Path(folder, "places.tsv")
            source.write_text(f'<?xml version="1.0"?><osm version="0.6">{body}</osm>')
            subprocess.run([sys.executable, HERE / "build-places.py", source, out], check=True)
            return [line.split("\t") for line in out.read_text().splitlines()]

    def test_points_with_names_and_hours(self):
        rows = self.build(
            node(1, 49.5, 6.1, amenity="fuel", name="Total", opening_hours="24/7")
            + node(2, 49.6, 6.2, amenity="toilets") + node(3, 49.7, 6.3, tourism="viewpoint", name="Look")
            + node(4, 49.8, 6.3, amenity="bench"))
        self.assertEqual(rows, [
            ["fuel", "4950000", "610000", "Total", "24/7"], ["toilets", "4960000", "620000", "", ""],
            ["viewpoint", "4970000", "630000", "Look", ""]])

    def test_brand_when_there_is_no_name(self):
        self.assertEqual(self.build(node(1, 49.5, 6.1, amenity="fuel", brand="Aral"))[0][3], "Aral")

    def test_buildings_count_once_at_their_middle(self):
        rows = self.build(
            node(1, 49, 6) + node(2, 49, 6.02) + node(3, 49.02, 6.02) + node(4, 49.02, 6)
            + '<way id="9" version="1">' + "".join(f'<nd ref="{n}"/>' for n in (1, 2, 3, 4, 1))
            + '<tag k="amenity" v="restaurant"/><tag k="name" v="Zur Post"/></way>')
        self.assertEqual(rows, [["restaurant", "4901000", "601000", "Zur Post", ""]])

    def test_speed_cameras_with_their_limit(self):
        rows = self.build(
            node(1, 49.5, 6.1, highway="speed_camera", maxspeed="70", name="Radar Nord")
            + node(2, 49.6, 6.2, highway="speed_camera") + node(3, 49.7, 6.3, highway="speed_camera", maxspeed="signals")
            + node(4, 49.8, 6.3, highway="crossing"))
        self.assertEqual(rows, [
            ["speed_camera", "4950000", "610000", "70", ""], ["speed_camera", "4960000", "620000", "", ""],
            ["speed_camera", "4970000", "630000", "", ""]])

    def test_leaves_out_private_places(self):
        self.assertEqual(self.build(
            node(1, 49.5, 6.1, amenity="toilets", access="private") + node(2, 49.5, 6.1, amenity="toilets", access="customers")
            + node(3, 49.5, 6.1, amenity="fuel", access="no")), [])

    def test_line_breaks_and_tabs_cannot_break_the_list(self):
        rows = self.build(node(1, 49.5, 6.1, amenity="cafe", name="A&#9;B&#10;C"))
        self.assertEqual(rows, [["cafe", "4950000", "610000", "A B C", ""]])


if __name__ == "__main__":
    unittest.main()

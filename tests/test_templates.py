"""Template specs and the builder, run against a fake AbletonOSC."""

import unittest

from acai import templates


class FakeLive:
    """Answers the queries build() makes and records everything sent."""

    def __init__(self, tracks=4, scenes=8, clips=False):
        self.sent = []
        self.tracks, self.scenes, self.clips = tracks, scenes, clips

    def send(self, address, *args):
        self.sent.append((address, *args))
        if address.startswith("/live/song/create_") and address.endswith("_track"):
            self.tracks += 1
        elif address == "/live/song/delete_track":
            self.tracks -= 1

    def sync(self):
        pass

    def query(self, address, *args):
        if address == "/live/song/get/num_tracks":
            return [self.tracks]
        if address == "/live/song/get/num_scenes":
            return [self.scenes]
        if address == "/live/track/get/clips/name":
            return [args[0], "Clip" if self.clips else None, None]
        if address.endswith("input_routing_types"):
            return [args[0], "Ext. In", "Resampling", "Master",
                    "Launchkey MK3 49 (LKMK3 MIDI Out)", "All Ins"]
        if address.endswith("output_routing_types"):
            return [args[0], "Master", "Ext. Out", "Launchkey_MK3 Output (Launchkey MK3 49 (LKMK3 DAW In))",
                    "Launchkey MK3 49 (LKMK3 MIDI In)", "No Output"]
        if address.endswith("routing_channels"):
            return [args[0], "1", "2", "3", "4", "5", "6", "1/2", "3/4"]
        return []


class TestSpecs(unittest.TestCase):
    def test_all_templates_validate(self):
        names = templates.list_templates()
        self.assertEqual(set(names), {"gig", "studio", "av", "band", "electronic-dj"})
        for name in names:
            templates.load_template(name)

    def test_bad_spec_is_rejected(self):
        with self.assertRaises(ValueError):
            templates.validate({"tracks": [{"name": "X", "type": "video"}]})
        with self.assertRaises(ValueError):
            templates.validate({"tracks": [{"name": "X", "monitor": "loud"}]})


class TestMatch(unittest.TestCase):
    def test_exact_then_substring(self):
        opts = ["Ext. In", "Launchkey MK3 49 (LKMK3 MIDI Out)", "Launchkey MK3 49 (LKMK3 DAW Out)"]
        self.assertEqual(templates.match_option("Ext. In", opts), "Ext. In")
        self.assertEqual(templates.match_option("lkmk3 midi", opts), opts[1])
        self.assertIsNone(templates.match_option("Minilogue", opts))


class TestBuild(unittest.TestCase):
    def test_builds_gig_without_warnings(self):
        live = FakeLive()
        spec = templates.load_template("gig")
        report = templates.build(live, spec)
        self.assertEqual(report.warnings, [])
        self.assertEqual(live.tracks, len(spec["tracks"]))
        names = [a[2] for a in live.sent if a[0] == "/live/track/set/name"]
        self.assertEqual(names, [t["name"] for t in spec["tracks"]])
        self.assertIn(("/live/track/set/input_routing_channel", 0, "1"), live.sent)
        midi = [t["name"] for t in spec["tracks"]].index("Minilogue MIDI")
        self.assertIn(("/live/track/set/output_routing_type", midi, "Launchkey MK3 49 (LKMK3 MIDI In)"), live.sent)
        self.assertIn(("/live/song/set/clip_trigger_quantization", 4), live.sent)

    def test_refuses_a_set_with_clips(self):
        with self.assertRaises(RuntimeError):
            templates.build(FakeLive(clips=True), templates.load_template("gig"))

    def test_missing_routing_is_a_warning(self):
        spec = {"tracks": [{"name": "Synth", "input": ["Minilogue"]}]}
        report = templates.build(FakeLive(), spec)
        self.assertEqual(len(report.warnings), 1)
        self.assertIn("Minilogue", report.warnings[0])


if __name__ == "__main__":
    unittest.main()

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "src" / "plugin.video.megastreamer" / "lib" / "megastreamer" / "subtitles.py"
SPEC = importlib.util.spec_from_file_location("megastreamer_subtitles", MODULE_PATH)
SUBTITLES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SUBTITLES)
find_sidecar_subtitles = SUBTITLES.find_sidecar_subtitles


def node(handle, parent, name, node_type=0):
    return {"h": handle, "p": parent, "t": node_type, "a": {"n": name}}


class SidecarSubtitleTests(unittest.TestCase):
    def test_same_folder_matches_basename_and_prioritizes_portuguese(self):
        files = {
            "v": node("v", "root", "Movie.mkv"),
            "en": node("en", "root", "Movie.en.srt"),
            "br": node("br", "root", "Movie.pt-BR.srt"),
            "wrong": node("wrong", "root", "Other.srt"),
        }
        self.assertEqual([n["h"] for n in find_sidecar_subtitles(files, "v")], ["br", "en"])

    def test_single_video_accepts_arbitrary_names_inside_subs(self):
        files = {
            "v": node("v", "root", "Movie.mkv"),
            "subs": node("subs", "root", "Subs", 1),
            "br": node("br", "subs", "Portuguese.srt"),
        }
        self.assertEqual([n["h"] for n in find_sidecar_subtitles(files, "v")], ["br"])

    def test_multiple_videos_do_not_mix_subfolder_subtitles(self):
        files = {
            "v1": node("v1", "root", "Show.S01E01.mkv"),
            "v2": node("v2", "root", "Show.S01E02.mkv"),
            "subs": node("subs", "root", "Legendas", 1),
            "s1": node("s1", "subs", "Show.S01E01.pt.srt"),
            "s2": node("s2", "subs", "Show.S01E02.pt.srt"),
        }
        self.assertEqual([n["h"] for n in find_sidecar_subtitles(files, "v1")], ["s1"])

    def test_unsupported_vobsub_is_ignored(self):
        files = {
            "v": node("v", "root", "Movie.mkv"),
            "sub": node("sub", "root", "Movie.sub"),
        }
        self.assertEqual(find_sidecar_subtitles(files, "v"), [])


if __name__ == "__main__":
    unittest.main()

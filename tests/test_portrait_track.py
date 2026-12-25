import subprocess
import tempfile
import unittest
from pathlib import Path

from editing.framing import montar_video_composto, validar_composicao
from editing.media import ff


class TestPortraitTrack(unittest.TestCase):
    def test_requires_ordered_screen_times(self):
        for points in ([], [[0, 100], [0, 200]], [[-1, 200]], [[10, -1]], [[101, 100]]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                validar_composicao({"cameras": [
                    {"id": "cam", "path": "cam.mp4", "face_track_x": points}
                ]}, 100)

    def test_portrait_follows_source_clock_across_cut(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            screen, cam, out = [root / f"{name}.mp4" for name in ("screen", "cam", "out")]
            for dest, color in [(screen, "gray"), (cam, "black")]:
                ff("-f", "lavfi", "-i", f"color={color}:s=320x180:r=30:d=3",
                   "-vf", "drawbox=x=160:y=0:w=160:h=180:c=white:t=fill", dest)
            comp = {
                "output": {"width": 320, "height": 180, "fps": 30},
                "cameras": [{"id": "cam", "path": str(cam),
                             "face_track_x": [[0, 50], [750, 50], [2100, 270], [3000, 270]]}],
                "segments": [{"start_ms": 0, "end_ms": 3000, "layout": "screen_pip",
                              "camera": "cam", "pip_size": [60, 108]}],
            }
            montar_video_composto({"fonte": screen, "video": 0, "duracao_ms": 3000},
                                   comp, [(1100, 1900)], [(0, 1100), (1900, 3000)],
                                   out, root / "filters.txt", root)
            data = subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", str(out), "-vf", "crop=2:2:266:90,format=gray",
                "-f", "rawvideo", "-"])
            self.assertLess(data[32 * 4], 20)
            self.assertGreater(data[33 * 4], 230)

            # Desativar a opção preserva a posição fixa mesmo com trilha anterior.
            comp["cameras"][0]["face_center"] = [50, 90]
            fixo = root / "fixo.mp4"
            montar_video_composto(dict(fonte=screen, video=0, duracao_ms=3000, rastreamento_facial=False),
                                  comp, [(1100, 1900)], [(0, 1100), (1900, 3000)],
                                  fixo, root / "fixo.txt", root)
            dados = subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", str(fixo), "-vf", "crop=2:2:266:90,format=gray",
                "-f", "rawvideo", "-"])
            self.assertEqual(len(dados), len(data))
            self.assertLess(max(dados), 20)

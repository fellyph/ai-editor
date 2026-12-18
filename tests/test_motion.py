import shutil
import tempfile
import unittest
from pathlib import Path

from editing.media import ff, sondar
from editing.motion import aplicar_camada, grafo_camada


class CamadaTests(unittest.TestCase):
    def setUp(self):
        self.base = dict(avg_frame_rate="30/1", width=320, height=180, nb_frames="120")
        self.layer = dict(self.base, nb_frames="60", pix_fmt="yuva444p12le")
        self.spec = dict(width=320, height=180, overlays=[
            dict(type="chapter-pill", start=.5, duration=1, title="Um", total=2, number=1),
            dict(type="ui-zoom", start=2, duration=1, zoom=[1.5, 0, 0],
                 ring=dict(x=100, y=100, w=30, h=20)),
        ])

    def test_incompatible(self):
        for change in (dict(nb_frames="59"), dict(pix_fmt="yuv420p"), dict(width=300)):
            with self.assertRaises(ValueError):
                grafo_camada(self.spec, self.base, dict(self.layer, **change))
        for change in (dict(zoom=[2, 321, 0]), dict(start=.7), dict(start=4)):
            with self.assertRaises(ValueError):
                grafo_camada(dict(self.spec, overlays=[self.spec["overlays"][0],
                              dict(self.spec["overlays"][1], **change)]), self.base, self.layer)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requer ffmpeg")
    def test_timing_and_zoom(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, layer, out, raw = [Path(tmp)/s for s in ("src.mp4", "alpha.mov", "out.mp4", "luma")]
            ff("-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=4,drawbox=x=80:y=50:w=20:h=20:c=white:t=fill",
               "-c:v", "libx264", src)
            ff("-f", "lavfi", "-i", "color=white@0:s=320x180:r=30:d=2,format=rgba,"
               "drawbox=x=0:y=0:w=30:h=30:c=white:t=fill:replace=1", "-c:v", "qtrle", layer)
            aplicar_camada(src, layer, self.spec, out)
            self.assertEqual(sondar(out)["streams"][0]["nb_frames"], "120")
            ff("-i", out, "-pix_fmt", "gray", "-f", "rawvideo", raw)
            pixels = raw.read_bytes()
            self.assertEqual([i for i in range(120) if pixels[i*320*180+10*320+10]>128],
                             [*range(15,45), *range(60,90)])
            self.assertLess(pixels[20*320*180+86*320+134], 30)
            self.assertGreater(pixels[75*320*180+86*320+134], 220)

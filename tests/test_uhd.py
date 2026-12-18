import tempfile
import unittest
from pathlib import Path

from editing.media import ff, sondar
from editing.uhd import preparar_uhd, renderizar_uhd


class TestUHD(unittest.TestCase):
    def setUp(self):
        self.spec = dict(width=1920, height=1080, overlays=[
            dict(type="ui-zoom", start=.1, duration=.2, zoom=[1.2, 300, 400],
                 ring=dict(x=100, y=100, w=30, h=20))])
        self.reg = dict(fonte=dict(duracao_ms=1000, video=0), mantidos=[(0,200),(600,1000)],
                        legendas=[], composicao=dict(
                            output=dict(width=1920,height=1080,fps=10),
                            cameras=[dict(id="cam",path="cam.mp4",face_center=[1334,780])],
                            segments=[dict(start_ms=0,end_ms=200,layout="fullscreen_cam",
                                           camera="cam",pip_size=[360,480]),
                                      dict(start_ms=600,end_ms=800,layout="screen_pip",
                                           camera="cam",pip_size=[570,760])],
                            blurs=[dict(start_ms=0,end_ms=1000,x=50,y=50,w=200,h=40,sigma=20)]))

    def test_scale_in_output_space_only(self):
        comp, fx = preparar_uhd(self.reg, self.spec)
        self.assertEqual(comp["cameras"], self.reg["composicao"]["cameras"])
        self.assertEqual(comp["segments"][1]["pip_size"], [1140,1520])
        self.assertEqual(self.reg["composicao"]["segments"][1]["pip_size"], [570,760])
        self.assertEqual(fx["overlays"][0]["zoom"], [1.2,600,800])
        self.assertEqual(comp["blurs"][0]["w"], 400)
        self.assertEqual(self.reg["composicao"]["blurs"][0]["w"], 200)

    def test_uhd_mux(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            base,layer,out=root/"base.mp4",root/"alpha.mov",root/"out.mp4"
            ff("-f","lavfi","-i","color=blue:s=1920x1080:r=10:d=0.6","-f","lavfi",
               "-i","anullsrc=d=0.6","-c:a","aac",base)
            ff("-f","lavfi","-i","color=green:s=3840x2160:r=10:d=1",root/"cam.mp4")
            ff("-f","lavfi","-i","color=black@0:s=3840x2160:r=10:d=0.2,format=argb",
               "-c:v","qtrle",layer)
            self.reg["legendas"]=[[0,500,"Legenda"]]
            (root/"legendas.srt").write_text("1\n00:00:00,000 --> 00:00:00,500\nLegenda\n")
            renderizar_uhd(self.reg,self.spec,root,base,layer,out,"por",root/"graph")
            video,audio,subs=sondar(out)["streams"]
            self.assertEqual((video["width"],video["height"],video["nb_frames"]),(3840,2160,"6"))
            self.assertEqual((audio["codec_name"],subs["codec_name"]),("aac","mov_text"))

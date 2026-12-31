"""Revisão, projeção, render incremental e QC local."""
import tempfile
import unittest
import threading
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse
from unittest.mock import patch

from editing.beats import carregar_beats, resolver
from editing.media import assinatura, codificar, ff, ler, medir, salvar, sondar, transcrever
from editing.motion import camada_incremental
from editing.overlays import carregar_tema_css, gerar_composicao_html
from editing.plan import item, revisao_projeto
from editing.quality import amostras, extrair_quadros
from editing.review import Revisao, servidor
from editing.sound import misturar, preparar_sons
from editing.speech import FalhaWhisper
from editing.storyboard import storyboard


def pill(**kw):
    return dict(type="chapter-pill", title="Teste", number=1, total=2, duration=1, **kw)


class Pasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tecnico = self.root/"_technical"
        self.tecnico.mkdir()
        self.rev = self.root/"assemblies"/"a"
        self.rev.mkdir(parents=True)
        self.video = self.rev/"montagem.mp4"


class Aceleracao(Pasta):
    @patch("editing.media.sys.platform", "darwin")
    def test_auto_tenta_hardware_sem_reusar_arquivo_parcial(self):
        def executar(*args):
            args[-1].write_bytes(b"partial" if "h264_videotoolbox" in args else b"ok")
            if "h264_videotoolbox" in args:
                raise ValueError("h264_videotoolbox indisponível")
        with patch("editing.media.ff", side_effect=executar) as mock:
            codificar(self.video, "auto", "-i", "video")
            self.assertEqual(self.video.read_bytes(), b"ok")
            self.assertIn("libx264", mock.call_args.args)
            self.assertEqual(mock.call_count, 2)
            with self.assertRaises(ValueError):
                codificar(self.rev/"vt.mp4", "videotoolbox")
            self.assertFalse((self.rev/"vt.mp4").exists())
            with self.assertRaises(ValueError):
                codificar(self.video, "libx264")
            self.assertEqual(mock.call_count, 3)

    def test_whisper_sem_gpu_so_se_falhar_ou_for_solicitado(self):
        salvar(self.tecnico/"whisper.json", {"transcription": [
            {"text":" Marca", "offsets":{"from":100, "to":400}}]})
        gpu = FalhaWhisper("ggml_metal_buffer_init: failed to allocate buffer")
        ok = SimpleNamespace(stderr="")
        for cpu, resultados in [(False,[ok]), (False,[gpu,ok]), (True,[ok])]:
            with patch("editing.media.ff"), patch("editing.media.executar", side_effect=resultados) as run:
                self.assertEqual(transcrever("x", 1, self.tecnico, "modelo", "pt", cpu)[0]["texto"], "Marca")
                self.assertEqual(["-ng" in call.args[0] for call in run.call_args_list],
                                 [False, True] if len(resultados) == 2 else [cpu])


class Ancoras(Pasta):
    def test_projeta_revisao_e_recusa_transcricao_alterada(self):
        palavras = [dict(inicio_ms=4500, fim_ms=4900, texto="Olá,"),
                    dict(inicio_ms=5000, fim_ms=5200, texto="Mundo!")]
        reg = dict(fonte={}, decisoes=[], mantidos=[[500,2000],[4000,8000]],
                   revisao=revisao_projeto({}, palavras, []))
        spec = dict(overlays=[pill(anchor_text="OLÁ mundo"), pill(source_ms=6000)])
        salvar(self.tecnico/"transcricao.json", palavras)
        salvar(self.rev/"overlays.json", spec)
        self.assertEqual([x["start"] for x in carregar_beats(self.rev, reg)["overlays"]], [2,3.5])
        self.assertEqual(ler(self.rev/"overlays.json"),spec)
        self.assertEqual(resolver(spec, [[0,8000]], palavras)["overlays"][0]["start"],4.5)
        salvar(self.tecnico/"transcricao.json", palavras[:1])
        with self.assertRaisesRegex(ValueError, "Transcrição"):
            carregar_beats(self.rev, reg)

    def test_ambiguidades_e_cortes(self):
        palavras = [dict(texto="teste", inicio_ms=10),dict(texto="Teste", inicio_ms=20)]
        for args in [dict(source_ms=True),dict(source_ms=500),dict(anchor_text="teste"),
                     dict(source_ms=0,start=0),dict(anchor_text="outro"),dict()]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                resolver({"overlays":[pill(**args)]}, [[0,500],[700,900]], palavras)

    def test_temas_e_transparencia(self):
        doc = gerar_composicao_html(1920,1080,1,None,overlays_spec=dict(theme="terminal",overlays=[pill(start=0)]))
        self.assertNotIn("<video",doc)
        self.assertNotIn("<audio",doc)
        self.assertIn("background: transparent",doc)
        self.assertIn(carregar_tema_css("terminal"),doc)
        self.assertNotEqual(carregar_tema_css("studio"),carregar_tema_css("terminal"))
        with self.assertRaises(ValueError):
            carregar_tema_css("../theme")

    def test_tempo_fracionario_nao_cria_quadro_extra(self):
        import math
        import re
        for fps in (24, 25, 30, 60, 30000/1001):
            for n in (1, 2, 32, 127):
                doc = gerar_composicao_html(1920, 1080, n/fps, None)
                duracao = float(re.search('data-duration="([0-9.]+)"', doc)[1])
                self.assertEqual(math.ceil(duracao*fps), n)


class TemasLocais(Pasta):
    def test_isola_revisoes_e_reserva_nomes_do_canal(self):
        outra = self.rev.with_name("b")
        for pasta in (self.rev, outra):
            graphics = pasta/"graphics"
            graphics.mkdir(parents=True)
            (graphics/"lesson.css").write_text(f"/* {pasta.name} */")
            for nome in ("default", "studio", "terminal"):
                (graphics/f"{nome}.css").write_text("/* local */")
                self.assertEqual(carregar_tema_css(nome, montagem=pasta), carregar_tema_css(nome))
            self.assertEqual(carregar_tema_css("lesson", montagem=pasta),
                             carregar_tema_css() + f"\n/* {pasta.name} */")
        with self.assertRaises(ValueError):
            carregar_tema_css("lesson")

    def test_impede_caminhos_links_e_fechamento_do_estilo(self):
        graphics = self.rev/"graphics"
        graphics.mkdir()
        externo = self.rev/"outside.css"
        externo.write_text("/* fora */")
        (graphics/"link.css").symlink_to(externo)
        (graphics/"html.css").write_text("</StYle><script></script>")
        for nome in ("../outside", str(externo.with_suffix("")), "link", "html", []):
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                carregar_tema_css(nome, montagem=self.rev)
        outra = self.rev.with_name("b")
        outra.mkdir()
        (outra/"graphics").symlink_to(self.rev, target_is_directory=True)
        with self.assertRaises(ValueError):
            carregar_tema_css("outside", montagem=outra)


class Player(Pasta):
    def setUp(self):
        super().setUp()
        self.video.write_bytes(b"mp4")
        self.dec = self.root/"decisoes.json"
        itens = [dict(item("pausa",100,500,"Motivo","Impacto"),decisao="cortar")]
        salvar(self.dec,itens)
        salvar(self.tecnico/"fonte.json",dict(duracao_ms=3000))
        salvar(self.tecnico/"transcricao.json",[])
        salvar(self.rev/"registro.json", dict(sha256_montagem=assinatura(self.video),legendas=[],
             decisoes=itens,mantidos=[[0,100],[500,3000]]))
        self.player = Revisao(self.video)

    def test_notas_e_edicao_otimista(self):
        self.player.gravar(dict(ms=100,nota="Ouvir o corte"))
        self.assertEqual(ler(self.rev/"review-notes.json")[0]["ms"],100)
        self.assertEqual(self.player.estado()["tempos"],[100])
        pedido = dict(versao=self.player.estado()["versao"],
                      mudancas=[dict(id=0,decisao="preservar",justificativa="Ação visível")])
        self.player.gravar(pedido)
        self.assertEqual(ler(self.dec)[0]["decisao"],"preservar")
        self.assertEqual(ler(self.rev/"registro.json")["decisoes"][0]["decisao"],"cortar")
        with self.assertRaises(ValueError):
            self.player.gravar(pedido)

    def test_nao_sobrescreve_edicao_externa(self):
        salvar(self.dec,[])
        with self.assertRaises(ValueError):
            self.player.gravar(dict(versao=self.player.estado()["versao"],mudancas=[]))
        self.assertEqual(ler(self.dec),[])
        for ms in [-1,3000,True]:
            with self.assertRaises(ValueError):
                self.player.gravar(dict(ms=ms,nota="x"))

    def test_servidor_local_limita_rotas_e_origem(self):
        try:
            http, url = servidor(self.player)
        except PermissionError:
            self.skipTest("Sandbox sem acesso ao loopback")
        self.addCleanup(http.server_close)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.shutdown)
        path = urlparse(url).path
        conn = HTTPConnection("127.0.0.1", http.server_port, timeout=3)
        self.addCleanup(conn.close)
        conn.request("GET", path+"video", headers={"Range":"bytes=1-2"})
        resposta = conn.getresponse()
        self.assertEqual((resposta.status, resposta.read()), (206, b"p4"))
        for rota in ("/state", path+"../registro.json"):
            conn.request("GET", rota)
            self.assertEqual(conn.getresponse().status, 404)
        for origem, status in [("https://example.org", 403), (url.removesuffix(path), 200)]:
            conn.request("POST", path+"state", b'{"ms":120,"nota":"Conferir"}',
                         {"Origin":origem,"Content-Type":"application/json"})
            self.assertEqual(conn.getresponse().status, status)
        self.assertEqual(len(self.player.estado()["notas"]), 1)


class Previa480p(Pasta):
    def test_storyboard_e_camada_4k_a_partir_da_previa_480p(self):
        from editor import efeitos

        video = self.rev/"montagem.mp4"
        ff("-f", "lavfi", "-i", "color=blue:s=854x480:r=30:d=1", video)
        salvar(self.rev/"registro.json", dict(mantidos=[[0, 1000]], sha256_montagem=assinatura(video)))
        (self.rev/"graphics").mkdir()
        css = ".card { --lesson: 42; }"
        (self.rev/"graphics"/"lesson.css").write_text(css)
        spec = dict(width=1920, height=1080, theme="lesson",
                    overlays=[dict(pill(start=.2), duration=.2, zoom=[1.15, 1320, 720])])
        salvar(self.rev/"overlays.json", spec)
        efeitos(SimpleNamespace(pasta=self.rev, overlays=None, camada=None, incremental=False,
                                somente_camada=False, uhd=False, burn_subtitles=False))
        self.assertIn(css, (self.rev/"hyperframes"/"index.html").read_text())

        def hf(*args):
            if args[0] == "--version":
                return SimpleNamespace(stdout="0.9.107")
            html = (args[1]/"index.html").read_text()
            self.assertIn('data-width="1920" data-height="1080"', html)
            self.assertIn(css, html)
            if args[0] == "snapshot":
                args[-1].mkdir()
                (args[1]/"0.png").rename(args[-1]/"at-0.3s.png")
                return
            self.assertEqual(args[args.index("--resolution")+1], "4k")
            ff("-f", "lavfi", "-i", "color=white@0:s=3840x2160:r=30:d=0.2,format=argb",
               "-c:v", "qtrle", args[-1])

        with patch("editing.storyboard.hyperframes", side_effect=hf):
            storyboard(SimpleNamespace(pasta=self.rev, overlays=None))
        with patch("editing.motion.hyperframes", side_effect=hf):
            mov = camada_incremental(self.rev, video, spec, uhd=True)
        v = sondar(mov)["streams"][0]
        self.assertEqual((v["width"], v["height"], v["nb_frames"]), (3840, 2160, "6"))


class Render(Pasta):
    def setUp(self):
        super().setUp()
        ff("-f","lavfi","-i","color=blue:s=320x180:r=30:d=5","-c:v","libx264",self.video)
        self.spec = dict(width=320,height=180,overlays=[pill(start=.2),pill(start=2)])
        self.spec["overlays"][1]["number"] = 2

    def test_cache_por_conteudo_e_integridade(self):
        renders = []
        def hf(*args):
            if args[0]=="--version":
                return SimpleNamespace(stdout="0.9.107")
            renders.append((args[1]/"index.html").read_text())
            ff("-f","lavfi","-i","color=white@0:s=320x180:r=30:d=1,format=argb","-c:v","qtrle",args[-1])
        def build():
            return camada_incremental(self.rev,self.video,self.spec)
        with patch("editing.motion.hyperframes",side_effect=hf):
            mov = build()
            self.assertEqual(sondar(mov)["streams"][0]["nb_frames"],"60")
            self.spec["overlays"][0].update(start=.5, sfx="tap.wav")
            self.assertEqual(build(),mov)
            self.assertEqual(len(renders),2)
            self.spec["overlays"][0]["title"]="Outro"
            self.assertNotEqual(build(),mov)
            self.assertEqual(len(renders),3)
            for x in mov.parent.glob("*.mov"):
                x.write_bytes(b"truncado")
            self.assertTrue(build().stat().st_size>100)
            self.assertEqual(len(renders),5)
            self.spec["theme"]="studio"
            build()
            self.assertEqual(len(renders),7)
            self.spec["overlays"][1]["start"]=1
            with self.assertRaises(ValueError):
                build()

    def test_storyboard_com_quadro_real(self):
        salvar(self.rev/"registro.json",dict(mantidos=[[0,5000]],sha256_montagem=assinatura(self.video)))
        salvar(self.rev/"overlays.json",self.spec)
        def hf(*args):
            self.assertEqual(args[0],"snapshot")
            self.assertIn('src="0.png"',(args[1]/"index.html").read_text())
            args[-1].mkdir()
            for i,t in enumerate([.7,2.5]):
                (args[1]/f"{i}.png").rename(args[-1]/f"at-{t}s.png")
        with patch("editing.storyboard.hyperframes",side_effect=hf) as render:
            for _ in range(2):
                storyboard(SimpleNamespace(pasta=self.rev,overlays=None))
            self.assertEqual(render.call_count,1)
        self.assertEqual((self.rev/"storyboard.html").read_text().count("<figure>"),2)

    def test_qc_com_mais_de_cem_quadros_e_cache(self):
        reg = dict(revisao="abc",mantidos=[[0,5000]],composicao=dict(
            signature=dict(enabled=True,duration_s=1),
            segments=[dict(start_ms=500,end_ms=4000,layout="screen_pip")],
            blurs=[dict(start_ms=i,end_ms=i+150) for i in range(0,4800,160)]))
        pasta, pretos = extrair_quadros(self.rev,self.video,reg,self.spec)
        self.assertFalse(pretos)
        frames = ler(pasta/"frames.json")["frames"]
        self.assertGreater(len(frames),100)
        self.assertEqual(frames[-1]["frame"],149)
        self.assertIn("primeira tela visível", str(frames))
        self.assertIn("Efeito 1 · meio", str(frames))
        self.assertIn("Assinatura · animação de entrada",str(frames))
        self.assertEqual(extrair_quadros(self.rev,self.video,reg,self.spec)[0],pasta)
        (pasta/"0001.png").write_bytes(b"alterado")
        with self.assertRaises(ValueError):
            extrair_quadros(self.rev,self.video,reg,self.spec)

    def test_qc_no_relogio_da_montagem(self):
        reg = dict(mantidos=[[500,1000],[1300,2900]],composicao=dict(
            blurs=[dict(start_ms=1400,end_ms=1700)]))
        pontos = amostras(reg,list(range(0,2100,100)))
        self.assertEqual([p["ms"] for p in pontos],[0,500,600,700,800,900,2000])


class Audio(Pasta):
    def test_validacao_de_sons(self):
        for x in [dict(sfx="../tap.wav"),dict(sfx="ausente.wav"),dict(sfx_db=-1),
                  dict(sfx="tap.wav",sfx_db=1),dict(sfx="tap.wav",sfx_db=True)]:
            with self.assertRaises(ValueError):
                preparar_sons(dict(overlays=[pill(start=1,**x)]),3)

    def test_mixagem_preserva_duracao_e_mede_aac(self):
        voz = self.root/"voz.wav"
        ff("-f","lavfi","-i","sine=frequency=330:sample_rate=48000:duration=5",voz)
        sons = preparar_sons(dict(overlays=[pill(start=2,sfx="confirm.wav")]),5)
        self.assertEqual(misturar(voz,[],self.root,5,1),voz)
        resultado = misturar(voz,sons,self.root,5,1)
        self.assertAlmostEqual(float(sondar(resultado)["streams"][0]["duration"]),5,delta=.025)
        medida = medir(resultado,0)
        self.assertAlmostEqual(float(medida["input_i"]),-14,delta=.5)
        self.assertLessEqual(float(medida["input_tp"]),-1)


class Entrega(Pasta):
    def test_recebe_mudanca_sonora_e_recusa_troca_visual(self):
        from editor import efeitos, finalizar
        ff("-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=4",
           "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=4",
           "-c:v", "libx264", "-c:a", "aac", self.video)
        layer = self.root/"alpha.mov"
        ff("-f", "lavfi", "-i", "color=white@0:s=320x180:r=30:d=1,format=argb",
           "-c:v", "qtrle", layer)
        reg = dict(sha256_montagem=assinatura(self.video), mantidos=[[0,4000]],
                   decisoes=[], legendas=[[0,800,"Teste"]],
                   fonte=dict(perfil="Educational",limiar_db=-35,dimensoes=[320,180],sar="1:1"))
        salvar(self.rev/"registro.json", reg)
        spec = dict(width=320,height=180,overlays=[pill(start=1)])
        arquivo = self.rev/"overlays.json"
        salvar(arquivo,spec)
        args = SimpleNamespace(pasta=self.rev, camada=layer, encoder="libx264", idioma_legenda="por",
                               camada_4k=False, overlays=None, incremental=False, somente_camada=False,
                               uhd=False, burn_subtitles=False)
        efeitos(args)
        efeitos(args)
        args.video = next((self.rev/"hyperframes").glob("efeitos-*.mp4"))
        args.overlays = arquivo
        spec["overlays"][0]["sfx"] = "tap.wav"
        salvar(arquivo,spec)
        finalizar(args)
        entrega = next((self.rev/"deliveries").iterdir())
        self.assertEqual(ler(entrega/"sfx.json")[0]["ms"], 1000)
        self.assertEqual(sondar(entrega/"final.mp4")["streams"][2]["codec_name"],"mov_text")
        spec["overlays"][0]["start"] = 2
        salvar(arquivo,spec)
        with self.assertRaisesRegex(ValueError, "visual mudou"):
            finalizar(args)
        args.overlays = None
        salvar(self.rev/"registro.json",dict(reg,sha256_montagem="0"*64))
        with self.assertRaisesRegex(ValueError, "referência mudou"):
            finalizar(args)

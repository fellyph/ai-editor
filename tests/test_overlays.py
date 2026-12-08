import unittest

from editing.overlays import (
    OVERLAY_REGISTRY,
    carregar_tema_css,
    gerar_composicao_html,
    renderizar_clips_overlay,
    validar_overlays,
)


class TestThemeCss(unittest.TestCase):
    def test_carregar_tema_css_contem_tokens_e_keyframes_do_canal(self):
        css = carregar_tema_css()
        for token in (
            "#0b0f19",
            "#3858e9",
            "#10b981",
            "#f59e0b",
            ".card",
            ".card.emerald",
            ".card.blue",
            ".card.amber",
            ".badge",
            ".ui-ring",
            ".chapter-card",
            ".chapter-pill",
            ".url-pill",
            ".progressive-list",
            ".comparison-card",
            "@keyframes enterUp",
            "@keyframes enterLeft",
            "@keyframes enterRight",
            "@keyframes fadeOut",
            "@keyframes ringPulse",
        ):
            self.assertIn(token, css)


class TestOverlaysRegistryERenderizacao(unittest.TestCase):
    def test_registry_possui_exatamente_os_6_tipos(self):
        self.assertEqual(
            set(OVERLAY_REGISTRY.keys()),
            {
                "chapter-card",
                "chapter-pill",
                "url-pill",
                "ui-zoom",
                "progressive-list",
                "comparison-card",
            },
        )

    def test_renderiza_todos_os_6_tipos_de_overlay(self):
        spec = {
            "width": 1920,
            "height": 1080,
            "overlays": [
                {
                    "type": "chapter-card",
                    "start": 0.0,
                    "duration": 4.5,
                    "number": 1,
                    "total": 5,
                    "title": "Nova Interface",
                    "subtitle": "Abas de preview e design system",
                    "accent": "emerald",
                },
                {
                    "type": "chapter-pill",
                    "start": 5.0,
                    "duration": 30.0,
                    "number": 2,
                    "total": 5,
                    "title": "Agent Skills",
                    "accent": "blue",
                },
                {
                    "type": "url-pill",
                    "start": 10.5,
                    "duration": 8.0,
                    "url": "surf-algarve.space.fast",
                    "badge": "Spacefast Live",
                    "highlight": "space.fast",
                    "accent": "emerald",
                    "position": "top-right",
                },
                {
                    "type": "ui-zoom",
                    "start": 20.0,
                    "duration": 6.5,
                    "ring": {"x": 300, "y": 642, "w": 324, "h": 204},
                    "label": "Visualize antes de iniciar",
                    "badge": "Preview instantaneo",
                    "accent": "amber",
                },
                {
                    "type": "progressive-list",
                    "start": 30.0,
                    "duration": 20.0,
                    "title": "Agent Skills + MCP",
                    "badge": "WordPress Studio",
                    "accent": "emerald",
                    "items": [
                        {"label": "Build Site", "tag": "Criacao", "delay": 1.5},
                        {"label": "Need for Speed", "delay": 4.0},
                    ],
                },
                {
                    "type": "comparison-card",
                    "start": 55.0,
                    "duration": 12.0,
                    "title": "Planos Spacefast",
                    "columns": [
                        {
                            "heading": "Personal",
                            "badge": "$0",
                            "points": ["Ate 20 sites", "Links privados"],
                            "accent": "emerald",
                        },
                        {
                            "heading": "Pro",
                            "badge": "$15/mes",
                            "points": ["500 espacos", "5 membros"],
                            "accent": "blue",
                        },
                    ],
                },
            ],
        }

        html_out = renderizar_clips_overlay(spec, track_index=4)
        linhas = html_out.splitlines()
        self.assertEqual(len(linhas), 6)

        # Todos os clips tem atributos HyperFrames esperados
        for linha in linhas:
            self.assertIn('class="clip ', linha)
            self.assertIn('data-track-index="4"', linha)

        # 1. chapter-card
        self.assertIn('data-start="0.000"', linhas[0])
        self.assertIn('data-duration="4.500"', linhas[0])
        self.assertIn("chapter-card", linhas[0])
        self.assertIn(">01<", linhas[0])
        self.assertIn("/ 05", linhas[0])
        self.assertIn("Nova Interface", linhas[0])
        self.assertIn("Abas de preview e design system", linhas[0])

        # 2. chapter-pill
        self.assertIn("chapter-pill blue", linhas[1])
        self.assertIn("02 / 05", linhas[1])
        self.assertIn("Agent Skills", linhas[1])

        # 3. url-pill
        self.assertIn("url-pill pos-top-right", linhas[2])
        self.assertIn("Spacefast Live", linhas[2])
        self.assertIn('surf-algarve.<span class="url-pill-highlight">space.fast</span>', linhas[2])

        # 4. ui-zoom
        self.assertIn("ui-ring amber", linhas[3])
        self.assertIn("left: 300.0px; top: 642.0px; width: 324.0px; height: 204.0px;", linhas[3])
        self.assertIn("Preview instantaneo", linhas[3])
        self.assertIn("Visualize antes de iniciar", linhas[3])

        # 5. progressive-list
        self.assertIn("progressive-list", linhas[4])
        self.assertIn("Agent Skills + MCP", linhas[4])
        self.assertIn("1.500s", linhas[4])
        self.assertIn("4.000s", linhas[4])
        self.assertIn("Criacao", linhas[4])

        # 6. comparison-card
        self.assertIn("comparison-card", linhas[5])
        self.assertIn("Planos Spacefast", linhas[5])
        self.assertIn("Personal", linhas[5])
        self.assertIn("500 espacos", linhas[5])

    def test_escapa_html_em_textos_do_usuario(self):
        xss = '<script>alert("xss")</script>'
        spec = {
            "width": 1920,
            "height": 1080,
            "overlays": [
                {
                    "type": "chapter-card",
                    "start": 0,
                    "duration": 3,
                    "number": 1,
                    "total": 2,
                    "title": xss,
                    "subtitle": "Sub <b>bold</b>",
                },
                {
                    "type": "url-pill",
                    "start": 4,
                    "duration": 3,
                    "url": f"https://example.com/{xss}",
                    "highlight": xss,
                    "badge": "<img src=x onerror=alert(1)>",
                },
            ],
        }
        html_out = renderizar_clips_overlay(spec)
        self.assertNotIn("<script>", html_out)
        self.assertNotIn("<img ", html_out)
        self.assertNotIn("<b>bold</b>", html_out)
        self.assertIn("&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;", html_out)


class TestValidacaoOverlays(unittest.TestCase):
    def test_rejeita_tipo_desconhecido(self):
        spec = {
            "width": 1920,
            "height": 1080,
            "overlays": [{"type": "ticker-tape", "start": 0, "duration": 2}],
        }
        with self.assertRaises(ValueError):
            validar_overlays(spec)

    def test_rejeita_duracao_negativa_ou_zero(self):
        for dur in (0, -1.5, True):
            spec = {
                "width": 1920,
                "height": 1080,
                "overlays": [
                    {
                        "type": "chapter-pill",
                        "start": 0,
                        "duration": dur,
                        "number": 1,
                        "total": 3,
                        "title": "Intro",
                    }
                ],
            }
            with self.assertRaises(ValueError):
                validar_overlays(spec)

    def test_rejeita_start_negativo(self):
        spec = {
            "width": 1920,
            "height": 1080,
            "overlays": [
                {
                    "type": "chapter-pill",
                    "start": -0.1,
                    "duration": 2.0,
                    "number": 1,
                    "total": 3,
                    "title": "Intro",
                }
            ],
        }
        with self.assertRaises(ValueError):
            validar_overlays(spec)

    def test_rejeita_campos_obrigatorios_ausentes_ou_invalidos(self):
        casos_invalidos = [
            {"type": "chapter-card", "start": 0, "duration": 3, "number": 4, "total": 3, "title": "Cap"},
            {"type": "url-pill", "start": 0, "duration": 3, "url": "   "},
            {"type": "url-pill", "start": 0, "duration": 3, "url": "a.com", "position": "center"},
            {"type": "ui-zoom", "start": 0, "duration": 3, "ring": {"x": 0, "y": 0, "w": 0, "h": 50}},
            {"type": "progressive-list", "start": 0, "duration": 3, "title": "Lista", "items": []},
            {
                "type": "progressive-list",
                "start": 0,
                "duration": 3,
                "title": "Lista",
                "items": [{"label": "Item", "delay": -1}],
            },
            {"type": "comparison-card", "start": 0, "duration": 3, "columns": []},
            {
                "type": "comparison-card",
                "start": 0,
                "duration": 3,
                "columns": [{"heading": "A", "points": []}],
            },
        ]
        for item in casos_invalidos:
            with self.subTest(item=item):
                with self.assertRaises(ValueError):
                    validar_overlays({"width": 1920, "height": 1080, "overlays": [item]})


class TestGerarComposicaoHtml(unittest.TestCase):
    def test_sem_legendas_e_sem_overlays(self):
        doc = gerar_composicao_html(2560, 1440, 123.456, video_src="video.mp4")
        self.assertIn('data-width="2560" data-height="1440"', doc)
        self.assertIn("width: 2560px;", doc)
        self.assertIn("height: 1440px;", doc)
        self.assertIn('src="video.mp4"', doc)
        self.assertIn('data-duration="123.456"', doc)
        self.assertIn("--accent-emerald: #10b981;", doc)
        self.assertNotIn('data-track-index="2"', doc)
        self.assertNotIn('data-track-index="3"', doc)

    def test_com_legendas_e_overlays(self):
        cues = [(500, 2500, "Ola <mundo> & amigos")]
        overlays = {
            "width": 1920,
            "height": 1080,
            "overlays": [
                {
                    "type": "chapter-pill",
                    "start": 1.0,
                    "duration": 5.0,
                    "number": 1,
                    "total": 3,
                    "title": "Abertura",
                }
            ],
        }
        doc = gerar_composicao_html(
            1920,
            1080,
            60.0,
            legendas_cues=cues,
            overlays_spec=overlays,
        )
        self.assertIn('data-track-index="2"', doc)
        self.assertIn('data-start="0.500" data-duration="2.000"', doc)
        self.assertIn("<span>Ola &lt;mundo&gt; &amp; amigos</span>", doc)
        self.assertIn('data-track-index="3"', doc)
        self.assertIn("chapter-pill emerald", doc)
        self.assertIn("Abertura", doc)

    def test_apenas_overlays_sem_legendas(self):
        overlays = {
            "width": 1920,
            "height": 1080,
            "overlays": [
                {
                    "type": "url-pill",
                    "start": 2.0,
                    "duration": 4.0,
                    "url": "wordpress.org",
                }
            ],
        }
        doc = gerar_composicao_html(1920, 1080, 30.0, legendas_cues=None, overlays_spec=overlays)
        self.assertNotIn('data-track-index="2"', doc)
        self.assertIn('data-track-index="3"', doc)
        self.assertIn("wordpress.org", doc)


if __name__ == "__main__":
    unittest.main()

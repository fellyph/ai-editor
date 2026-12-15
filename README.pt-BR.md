# AI Editor

[English](README.md) | **Português (Brasil)**

Fluxo local assistido por IA para editar tutoriais, demonstrações de interface e vídeos com apresentador. O `whisper.cpp` transcreve a fala, o FFmpeg detecta pausas, executa os cortes aprovados, desfoca dados sensíveis e mede a qualidade técnica, e o HyperFrames renderiza animações e destaques.

O guia editorial completo está em [EDITING-GUIDE.md](EDITING-GUIDE.md), e a Agent Skill pronta para uso fica em [`.agents/skills/edit-channel-video/SKILL.md`](.agents/skills/edit-channel-video/SKILL.md).

## Começar com uma gravação

Abra esta pasta no seu agente de código e peça, por exemplo: *"Analise o vídeo em `/caminho/tutorial.mov` com o perfil Educational e me apresente o plano de cortes."* Para usar diretamente pelo terminal na raiz do projeto:

```sh
python3 editor.py analisar "/caminho/tutorial.mov" projects/tutorial/work --perfil Educational
```

Mantenha os originais em `projects/<slug>/raw/`. A análise fica em `work/_technical/`, as revisões em `work/assemblies/<revisão>/` e as entregas em `deliveries/<hash>/` dentro da revisão. O editor continua lendo `_tecnico/`, `montagens/` e `entregas/` de projetos antigos. O relatório de versões inclui as duas estruturas.

O último argumento de caminho precisa ser uma pasta nova. A gravação original permanece intacta onde já está. Use `--idioma en` para inglês ou `--idioma auto` para detecção automática (padrão: português). Em arquivos com várias faixas de áudio, selecione a mixagem que deseja transcrever e exportar com `--audio 0`, `--audio 1` etc. A primeira trilha de vídeo com imagens em movimento é usada como base da montagem.

| Perfil | Pausa mínima candidata | Respiro total na emenda |
|---|---:|---:|
| Educational | 0,60 s | 0,20 s |
| Dynamic | 0,40 s | 0,15 s |
| Reels | 0,25 s | 0,12 s |

O limiar acústico inicial é `-35 dB`. Ajuste com `--limiar-db -40` ao analisar uma gravação com outro nível de ruído. O detector divide o respiro entre as extremidades da pausa.

Em `composition.json`, o modo `fullscreen_cam` mantém a imagem inteira da câmera, sem zoom nem espelhamento. O padrão `"framing": "fit"` preserva as proporções e acrescenta margens se necessário. Só a câmera lateral (`screen_pip`) usa `face_center` para centralizar o rosto no recorte vertical espelhado.

## Revisar o plano

1. Abra `projects/tutorial/work/plano.md`. A tabela mostra os intervalos candidatos, a duração de cada um, a remoção selecionada, o motivo, a confiança e o risco para a continuidade. Inicialmente todas as decisões estão pendentes.
2. Confira `_technical/transcricao.json` ouvindo o original. Cada entrada contém texto e tempos em milissegundos. Os limites estimados pelo Whisper podem avançar sobre o silêncio — corrija nomes, termos técnicos e alinhamento antes de aprovar. O WAV mono de 16 kHz e o JSON bruto do Whisper ficam em `_technical/`.
3. Assista aos trechos no vídeo original. Em `decisoes.json`, escolha `preservar` ou `cortar` e preencha `justificativa` para cada candidato. Preserve pausas de ênfase, leitura e demonstração. Os alertas de repetição comparam o início de frases e os de hesitação procuram vocalizações na transcrição; a escolha da tomada exige ouvir o contexto.
4. Adicione decisões editoriais manuais, se necessário. Os tempos se referem à gravação original. Para retirar uma tomada, use `"tipo": "repetição"` e marque os limites entre palavras. Para reduzir um ruído sem mudar a imagem, use um item como este:

```json
{
  "tipo": "atenuação",
  "inicio_ms": 12500,
  "fim_ms": 12680,
  "decisao": "atenuar",
  "ganho_db": -9,
  "motivo": "Respiração alta junto ao microfone.",
  "confianca": "alta",
  "impacto": "Conferir a entrada da palavra seguinte.",
  "justificativa": "Preservar a ação do cursor durante a respiração."
}
```

Gere e apresente o plano atualizado. O comando valida os limites temporais, os cortes sobrepostos e os cortes que atravessam palavras. O relatório mostra a duração original, a estimativa após os cortes, a redução percentual e o código da revisão:

```sh
python3 editor.py plano projects/tutorial/work
```

## Primeira montagem

Depois que o plano apresentado for aprovado explicitamente, substitua `CODIGO_DA_REVISAO` pelo código impresso:

```sh
python3 editor.py montar projects/tutorial/work --aprovar CODIGO_DA_REVISAO
```

Qualquer mudança nas decisões ou na transcrição altera o código. O editor também confere o SHA-256 do original. A montagem usa a faixa de áudio selecionada da gravação, aplica transições curtas nas emendas e mede o áudio editado antes da normalização (meta: `-14 LUFS`, true peak máximo de `-1 dBTP`). O editor mede o AAC exportado e tenta um ajuste adicional quando necessário.

A pasta `projects/tutorial/work/assemblies/CODIGO_DA_REVISAO/` reúne:

| Arquivo | Uso |
|---|---|
| `montagem.mp4` | Primeira montagem H.264/AAC para assistir e aprovar |
| `legendas.srt` e `legendas.vtt` | Texto revisado com tempos recalculados |
| `plano-aprovado.md` | Decisões da revisão executada |
| `registro.json` | Fonte, trechos mantidos, legendas e identificação da montagem |
| `qualidade.md` | Durações de áudio e vídeo, tolerância de sincronismo, LUFS, pico, pausas, imagem preta e geometria |

Complete a revisão audiovisual do relatório assistindo às emendas, ações de interface e legendas. Confira em tamanho real o primeiro e o último quadro de cada troca no navegador, incluindo o título da aba e a barra de endereço.

Para corrigir somente uma falha de mixagem, guarde o pacote anterior em uma pasta de trabalho separada e passe o caminho a `montar` com `--reusar-video PASTA`. O diretório de saída deve estar livre. O editor confere o código da revisão e o hash do MP4 antes de copiar a faixa de vídeo e refazer o áudio a partir do original. Mudanças nos cortes ou nas máscaras exigem nova renderização.

## Efeitos visuais e animações com HyperFrames

Após assistir e aprovar a primeira montagem, prepare a composição:

```sh
montagem=projects/tutorial/work/assemblies/CODIGO_DA_REVISAO
python3 editor.py efeitos "$montagem" --aprovar-montagem
cd "$montagem/hyperframes"
npx hyperframes@0.9.107 lint
npx hyperframes@0.9.107 preview
```

A composição inclui uma cópia da montagem e legendas posicionadas na linha do tempo. Ajuste o posicionamento em `index.html` para manter livres as áreas importantes da interface e adicione títulos, apontadores de comandos/códigos, listas progressivas, destaques nos slides ou zooms em sincronia com a narração. Para exportar, execute na pasta da composição na taxa de quadros da fonte:

```sh
npx hyperframes@0.9.107 render --fps 30 --output versao-com-efeitos.mp4
```

De volta à raiz do projeto, finalize a composição visual. Este passo combina a imagem renderizada com a faixa AAC aprovada, preservando a mixagem mesmo quando o HyperFrames converte uma gravação mono para estéreo (use em composições que conservam os tempos da montagem):

```sh
python3 editor.py finalizar "$montagem" "$montagem/hyperframes/versao-com-efeitos.mp4"
```

O vídeo final, as legendas e o relatório de qualidade ficam em uma pasta nova dentro de `deliveries/`. Para medir outro MP4, inclusive uma exportação com nova mixagem intencional, execute:

```sh
python3 editor.py qualidade "$montagem" /caminho/exportacao.mp4
```

O Higgsfield MCP é opcional e o uso de créditos depende de aprovação específica para o efeito proposto.

## Assets do canal e gestão de versões

- **Assinatura do canal:** guarde a animação oficial de abertura em `assets/` (ProRes 4444 com canal alfa).
- **Privacidade e dados sensíveis:** aplique blur em e-mails pessoais, chaves de API, tokens e notificações privadas já na primeira exportação em FFmpeg (`montagem.mp4`), acompanhando rolagens e zooms.
- **Janela de versões:** mantenha até três revisões por gravação e acompanhe o espaço em disco com:

```sh
python3 editor.py versoes projects/tutorial/work/assemblies
```

## Dependências

- Python 3.11+
- FFmpeg e FFprobe 8.x com `libx264`
- `whisper-cli` (`whisper.cpp`)
- Opcional (para efeitos): Node.js 22.19+ e [HyperFrames](https://github.com/heygen-com/hyperframes)

No macOS, instale as ferramentas de análise com Homebrew:

```sh
brew install ffmpeg whisper.cpp
```

O projeto está configurado para `models/ggml-base.bin`. Baixe o modelo multilíngue oficial em [Modelos oficiais do whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/master/models) e confira o SHA-1 publicado (ou passe `--modelo /caminho/modelo.bin` ao analisar):

```sh
mkdir -p models
curl -fL -o models/ggml-base.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin
shasum models/ggml-base.bin
# 465707469ff3a37a2b9b8d8f89f2f99de7299dac
```

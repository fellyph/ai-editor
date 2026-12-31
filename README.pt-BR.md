# AI Editor

[English](README.md) | **Português (Brasil)**

Fluxo local assistido por IA para editar tutoriais, demonstrações de interface e vídeos com apresentador. O `whisper.cpp` transcreve a fala, o FFmpeg detecta pausas, executa os cortes aprovados, desfoca dados sensíveis e mede a qualidade técnica, e o HyperFrames renderiza animações e destaques.

O guia editorial completo está em [EDITING-GUIDE.md](EDITING-GUIDE.md), e a Agent Skill pronta para uso fica em [`.agents/skills/edit-channel-video/SKILL.md`](.agents/skills/edit-channel-video/SKILL.md).


## Aceleração, revisão e prévias

O Whisper usa aceleração quando disponível. Se identificar falha de inicialização ou alocação na GPU, usa a CPU no restante da análise. Confira o backend, o tempo e o motivo resumido em `whisper` dentro de `_technical/analysis-timings.json`. A opção experimental `--reiniciar-apos-pausa` separa a transcrição dois segundos antes do fim da primeira pausa de pelo menos 15 segundos que termina no primeiro minuto. As duas partes preservam todas as amostras e os tempos originais. Confira os dois lados da divisão e mantenha a recuperação seletiva ativa. Para forçar a CPU, use `analisar --cpu`. Em `montar`, na aplicação de camadas com `efeitos` e na entrega 4K com `finalizar`, escolha `--encoder auto|videotoolbox|libx264`. O modo automático tenta o VideoToolbox no macOS e recorre ao libx264. A finalização comum copia o vídeo.

```sh
python3 editor.py revisar projects/tutorial/work
montagem=projects/tutorial/work/assemblies/REVISION_CODE
python3 editor.py revisar "$montagem"
```

A revisão local sincroniza texto, marcadores e vídeo. As notas ficam em `review-notes.json`. Exporte as decisões em JSON ou salve alterações validadas em `decisoes.json`. Gere e apresente o plano atualizado para aprovação. Use Ctrl+C para encerrar o servidor. Proteja a prévia da fonte em `_technical/`, que pode conter informações privadas.

Para tutoriais em paisagem, use `"preview_height": 480` na raiz de [composition.json](.agents/skills/edit-channel-video/references/composition.md#configure-the-first-assembly) antes de aprovar o plano. O comando `python3 editor.py sync projects/tutorial/work projects/tutorial/raw/camera.MP4` já inclui esse campo ao criar a configuração de um projeto Educational ou Dynamic. Para gravação só de tela, crie a configuração com esse campo. Projetos existentes mantêm a resolução configurada.

Use 1920 × 1080 como grade de coordenadas em `output` e `overlays.json`. A primeira montagem é gerada em 854 × 480. O editor ajusta o tamanho do retrato e os desfoques e mantém o recorte de tela e a posição do rosto em pixels dos originais. O terminal informa o tempo de cada comando de processamento. Em `sync`, mostra também os tempos de extração e alinhamento do áudio.

Depois da aprovação da montagem, use o [catálogo](.agents/skills/edit-channel-video/references/catalog.md) e o [exemplo de configuração](README.md#storyboard-and-incremental-rendering). Cada intervenção aceita `start` em segundos da montagem, `source_ms` em milissegundos da fonte ou `anchor_text` com uma frase única da transcrição aprovada. Escolha um único campo por intervenção.

Use `default` ou um [tema compartilhado](editing/templates/themes/). Para um tema exclusivo do vídeo, salve `graphics/lesson.css` dentro da montagem e defina `"theme": "lesson"` em `overlays.json`. Os nomes compartilhados têm prioridade. O storyboard, a prévia HTML e a renderização incremental usam o mesmo arquivo local. Use um arquivo regular, sem link simbólico, e informe apenas o nome do tema.

```sh
python3 editor.py storyboard "$montagem"
python3 editor.py efeitos "$montagem" --aprovar-montagem --incremental --uhd
# Defina camada com o caminho do MOV indicado por efeitos.
python3 editor.py finalizar "$montagem" "$camada" --camada-4k
python3 editor.py qualidade "$montagem" "$final" --frames
```

Confira `storyboard.html` antes de renderizar e defina `final` com o caminho do MP4 entregue. A renderização incremental reutiliza clipes transparentes verificados. O editor confere os originais e recompõe tela, câmeras, assinatura, desfoques e animações diretamente em 3840 × 2160, sem montagem Full HD intermediária. A prévia fornece os tempos e a narração aprovada. Escolha sons opcionais na [biblioteca local](assets/sfx/index.html) com `sfx` e `sfx_db` (padrão −18 dB). Peça a um revisor independente que confira os PNGs de `qc-frames/` e complete a revisão audiovisual antes da entrega.

Para vídeo vertical, use 1080 × 1920 na montagem e na grade de `overlays.json`. Os mesmos comandos de efeitos e finalização geram a entrega em 2160 × 3840 a partir dos originais. Para usar blocos de legenda mais curtos, acrescente `--legendas-revisadas "$montagem/montagem.srt"` a `finalizar`. A faixa selecionável e os dois arquivos de legenda mantêm os tempos e as quebras do SRT revisado. As palavras devem coincidir com as da montagem aprovada, na mesma ordem.

Na exportação 4K, o editor evita decodificar intervalos longos sem câmera, pula a ampliação da tela quando o apresentador ocupa todo o quadro e verifica quadros pretos durante a codificação. Para cenas personalizadas, preserve o MOV 4K e o JSON correspondente. Repita `finalizar --camada-4k` com o mesmo encoder após alterar apenas quebras de linha, idioma da legenda ou efeitos sonoros. O editor verifica os arquivos originais e a entrega anterior, copia a imagem e compara os dados e tempos de cada pacote H.264. A nova entrega passa por medições de áudio e sincronismo. Repetir um pedido idêntico retorna a entrega verificada.

Para validar uma otimização sem mudanças visuais, execute `python3 editor.py qualidade "$montagem" "$final" --comparar-video "$referencia"` com os dois MP4 em 4K. A comparação exige formato, cor, tempos de apresentação e pixels idênticos. O primeiro quadro divergente é indicado em contagem a partir de zero. O áudio da nova entrega passa pelas medições habituais. A comparação entre arquivos abrange apenas o vídeo. Consulte as [medições com o Antigravity](BENCHMARKS.md#full-length-antigravity-4k-export).

## Começar com uma gravação

Peça à [skill de edição](.agents/skills/edit-channel-video/SKILL.md#set-up-channel-assets) para **configurar seu canal** antes mesmo de gravar. Ela sugere criar seu próprio design system, suas transições e uma identificação animada de abertura. Para cada item, você pode criar, usar o que já tem ou seguir sem ele. A skill usa o [nome do canal, as cores, a tipografia e o estilo de movimento](.agents/skills/edit-channel-video/SKILL.md#channel-identity-for-hyperframes) nos recursos escolhidos.

O guia editável e as variáveis CSS ficam em `assets/design-system/<channel-slug>/`. O perfil em `assets/branding/` e as transições em `assets/transitions/` também ficam fora do Git. Faça um backup separado. Para conferir os recursos locais, execute `python3 .agents/skills/edit-channel-video/scripts/check_assets.py`. O [catálogo de música](assets/music/index.html) traz 16 faixas com [origem e licença](assets/music/LICENSES.md).

Ao começar uma edição, a [skill](.agents/skills/edit-channel-video/SKILL.md#ask-before-editing) reúne as perguntas sobre recursos ausentes, rastreamento do rosto e revisão de privacidade. As escolhas são independentes e valem para o projeto. Sem retrato lateral, a skill pula a pergunta de rastreamento.

- **Enquadramento fixo** usa um centro por câmera e dispensa o cálculo da trajetória. O rastreamento, quando solicitado, acompanha o rosto apenas no retrato lateral.
- **Revisão de privacidade** inclui a busca por dados sensíveis na tela, na fala e nas legendas. Ao dispensá-la, você pode deixar dados expostos. O editor preserva as proteções existentes e sinaliza exposições percebidas durante a revisão normal.

No terminal, este exemplo escolhe enquadramento fixo e revisão de privacidade. Ajuste cada opção com `sim` ou `nao`. Para gravar só a tela, omita `--cameras` e `--rastreamento-facial`.

```sh
python3 editor.py analisar projects/tutorial/raw/screen.mkv projects/tutorial/work --perfil Educational \
  --cameras projects/tutorial/raw/camera.MP4 --rastreamento-facial nao --privacidade sim
```

O comando registra as escolhas em `_technical/fonte.json` e no plano. A aplicação das escolhas visuais ocorre na etapa de composição da skill. O terminal continua aceitando análises sem essas opções. Ao retomar um projeto, reutilize o trabalho existente.

### Análise em paralelo

Informe todas as câmeras de uma vez. A transcrição, a busca de pausas, a verificação de integridade da fonte e a sincronização começam juntas. Os dados das câmeras ficam em `composition.json`. Use o comando separado `sync` se precisar sincronizar depois. A recuperação da fala aguarda a transcrição e as pausas. A verificação de cobertura dos desfoques, quando solicitada, depende dos cortes e dos enquadramentos.

Consulte os tempos em `_technical/analysis-timings.json`. O total considera a sobreposição das etapas. Use `--sequencial` em caso de disputa pelo disco ou para comparar o desempenho. Veja as [medições na gravação completa](BENCHMARKS.md#parallel-plan-preparation).

### Pastas do projeto

Use nomes de pastas em inglês, em minúsculas e com hífens, como `screen-tutorial`. Fora de `projects/`, mantenha o código reutilizável, testes, documentação, modelos, recursos do canal e temas compartilhados. Guarde o material de cada gravação no próprio projeto. Inclua `projects/` no backup das mídias, pois o Git ignora essa pasta.

```text
projects/<slug>/
├── raw/                         Gravações originais, somente leitura
└── work/                        Decisões, composição e plano
    ├── _technical/              Análise, prévia, scripts e miniatura
    └── assemblies/<revision>/   Montagem aprovada, registro, legendas e overlays.json
        ├── graphics/            CSS e artes editáveis da revisão
        ├── hyperframes/         Composição, camadas e cache
        ├── storyboards/         Prévias dos efeitos
        ├── qc-frames/           Quadros de controle e índices
        └── deliveries/<hash>/   MP4 final, legendas, recibo e relatório de qualidade
```

Dentro do repositório, `analisar` exige uma pasta nova em `projects/<slug>/work` ou uma subpasta nova, como `work/shorts`. Os destinos externos continuam disponíveis. Preserve originais existentes e caminhos antigos como `projetos/`, `edicao/`, `_tecnico/`, `montagens/` e `entregas/`. Os registros aprovados podem depender desses caminhos.

### Idioma e perfil

Use `--idioma en` para inglês ou `--idioma auto` para detecção automática. O padrão é português. Em arquivos com várias faixas de áudio, selecione a mixagem que deseja transcrever e exportar com `--audio 0`, `--audio 1` etc. A primeira trilha de vídeo com imagens em movimento é usada como base da montagem.

| Perfil | Pausa mínima candidata | Respiro total na emenda |
|---|---:|---:|
| Educational | 0,60 s | 0,20 s |
| Dynamic | 0,40 s | 0,15 s |
| Reels | 0,25 s | 0,12 s |

O limiar acústico inicial é `-35 dB`. Ajuste com `--limiar-db -40` ao analisar uma gravação com outro nível de ruído. O detector divide o respiro entre as extremidades da pausa.

Em `composition.json`, o modo `fullscreen_cam` mantém a imagem inteira da câmera, sem zoom nem espelhamento. O padrão `"framing": "fit"` preserva as proporções e acrescenta margens se necessário. Só a câmera lateral (`screen_pip`) usa `face_center` para centralizar o rosto no recorte vertical espelhado.

## Recuperação da fala e revisão em grupo

Em análises novas, o editor salva a primeira passagem em `_technical/words-initial.json` e reprocessa lacunas, marcadores e palavras longas com atividade sonora. Acrescente `--vocabulario "Antigravity CLI, GitHub"` ao comando `analisar` para orientar as tentativas com termos públicos. Use `--sem-recuperacao` para uma passagem única. Confira todos os intervalos de `_technical/recovery.json` no áudio. O estado `proposta` indica texto incorporado ao rascunho. Os estados `revisar` e `falha` mantêm o original para correção manual. O editor preserva os projetos existentes.

Assista primeiro à gravação inteira. Pressione N para anotar. Em **Decisões**, confira trechos sobrepostos juntos e use **Ouvir junção** para simular cada corte na fonte. A busca do navegador é aproximada. Confira as emendas reais na montagem. Com uma decisão em foco, pressione C para cortar ou P para preservar, escreva a justificativa e salve. Use `revisar projects/tutorial/work --listar-janelas` para obter tempos e índices em JSON, a partir de zero. Ajuste a margem de cada lado com `--contexto-ms 2000`.

## Privacidade antes da montagem

Use esta etapa para a revisão de privacidade solicitada. A escolha de pular a revisão dispensa a busca dedicada e a criação automática de novas máscaras.

No macOS com Swift e AVFoundation, selecione na prévia uma região de alto contraste com pelo menos 30 pixels de largura. Em `work/_technical/privacy.json`, registre o tempo original em milissegundos e as coordenadas em pixels nativos da **tela já recortada**, antes da escala de saída. Inclua uma referência para cada posição horizontal, tamanho ou tema. Omita o conteúdo privado.

```json
{"regions":[{"ms":15000,"x":120,"y":48,"w":220,"h":24}]}
```

```sh
work=projects/tutorial/work
python3 editor.py privacidade "$work" --referencias "$work/_technical/privacy.json"
```

A opção também funciona em `check_plan.py` da skill. Complete as decisões e a composição primeiro. O editor abre ou cria a prévia local, procura os padrões ao longo da vertical nos quadros mantidos com tela visível, inclusive com câmera lateral, e confere as máscaras ativas. Pontos expostos, padrões ausentes e leituras incompletas retornam código de erro. A verificação requer pixels quadrados, recorte par e a mesma proporção da saída. Inspecione os alertas e quadros vizinhos. Campos desconhecidos, deslocamentos horizontais, mudanças de escala e diferenças entre prévia e saída podem passar despercebidos. Confira também a fala, as legendas e o MP4 final.

### Legendas, prévia de celular e zoom de tela

Em uma nova análise, repita `--termo-legenda "Nome do Produto"` para priorizar nomes que devem ficar juntos. Para um vídeo de 30 segundos, por exemplo, use `--duracao-alvo-ms 30000`. O plano informa a diferença em milissegundos sem fazer cortes e lista os intervalos de câmera, proteção, transição e zoom após os cortes. Antes de gravar, confira o menor texto da interface em tamanho de celular e oculte controles flutuantes.

As novas montagens equilibram as linhas e o tempo de leitura. O controle de qualidade sinaliza legendas abaixo de um segundo, acima de 20 caracteres por segundo ou que ultrapassem duas linhas de 38 caracteres. Abra a montagem ou a entrega com `revisar` e ative **Prévia de celular** e **Legendas da revisão** para conferir as quebras e o espaço do rosto. Use `qualidade --guia-silencioso` apenas para uma guia intencionalmente silenciosa de narração. Esse modo sinaliza áudio inesperado. A entrega narrada mantém os controles de volume e pico.

Para revisar tempos e quebras, inclua `--legendas-revisadas caminho/revisada.srt` em `finalizar`. Preserve as palavras, a ordem e a pontuação. Os blocos devem caber na montagem sem sobreposição. A nova entrega contém SRT, VTT e uma faixa selecionável. O player e o controle de qualidade conferem os arquivos com o recibo. Mantendo imagem e codificador, a entrega UHD pode reaproveitar os pacotes de vídeo verificados.

Use `screen_zooms` na raiz de `composition.json` para a primeira prévia. Depois de aprovar a montagem, inclua apenas as **novas** curvas na raiz de `overlays.json`. Cada ponto segue `[ms_na_fonte, escala, âncora_x, âncora_y]`. A escala varia de 1 a 3 e deve começar e terminar em 1. As âncoras são frações de 0 a 1 da tela protegida, antes da inserção da câmera. Cada curva precisa de pelo menos três quadros distintos no mesmo trecho de tela mantido. Evite sobreposições, cortes, câmera cheia e zoom simultâneo da imagem inteira.

```json
{
  "width": 1920, "height": 1080, "overlays": [],
  "screen_zooms": [[[5000, 1, 0.3, 0.4], [5600, 2, 0.3, 0.4],
                    [7100, 2, 0.3, 0.4], [7700, 1, 0.3, 0.4]]]
}
```

Com esse `overlays.json` de zoom sem artes, rode `python3 editor.py storyboard "$montagem"` e depois `python3 editor.py finalizar "$montagem" --camada-4k`. Se houver artes, informe o MOV da camada UHD como de costume. Mantenha os originais e as transições registradas disponíveis para verificação. Montagens antigas sem hashes da câmera ou da assinatura podem precisar de uma nova montagem aprovada antes de receber o zoom. Confira o movimento, as máscaras e o retrato durante a reprodução e nos quadros de `qualidade --frames`.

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

Qualquer mudança nas decisões ou na transcrição altera o código. O editor também confere o SHA-256 do original. A montagem usa a faixa de áudio selecionada da gravação, suaviza o áudio nas emendas e mede o resultado antes da normalização (meta: `-14 LUFS`, true peak máximo de `-1 dBTP`). O editor mede o AAC exportado e tenta um ajuste adicional quando necessário.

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

### Transições automáticas do canal

`plano` lista os MOVs disponíveis no computador e os tempos na fonte e na montagem. `montar` aplica **Barras** na passagem da tela, com ou sem câmera lateral, para a câmera em tela cheia. Nos demais cortes internos que removem pelo menos 5 segundos, aplica **Pixels**. O editor escolhe a versão horizontal ou vertical e centraliza a animação na emenda, preservando a narração, as legendas e a duração. Abra a montagem com `revisar` e use a aba **Efeitos** para ir ao início de cada transição.

Sem uma biblioteca local, a edição mantém os cortes simples. O editor pula efeitos automáticos ausentes e exige o MOV de cada escolha explícita. Consulte [formatos, nomes e duração](.agents/skills/edit-channel-video/references/composition.md#save-and-configure-channel-assets). Para ajustar o limite ou mudar uma escolha, acrescente o campo opcional abaixo a `composition.json`. Use em `source_ms` o primeiro instante preservado na fonte, em milissegundos, após um corte ou na entrada de um segmento.

```json
{
  "channel_transitions": {
    "long_cut_ms": 8000,
    "overrides": [
      {"source_ms": 32500, "effect": "colchetes"},
      {"source_ms": 48000, "effect": "none"}
    ]
  }
}
```

Escolha `barras`, `pixels`, `colchetes`, `assinatura` ou `none`. Para desativar os MOVs, use `"channel_transitions": {"enabled": false}`. A assinatura de abertura continua independente. As escolhas manuais têm prioridade, seguidas pela volta à câmera e pelos cortes longos. O editor pula as transições automáticas sem espaço e evita sobrepor dissolvências de `transitions_ms` aos MOVs. Após ajustes, gere o plano novamente. A exportação 4K verifica os arquivos aprovados em `registro.json` e os aplica uma vez. Deixe essas transições fora de `overlays.json`.

## Efeitos visuais e animações com HyperFrames

Para cenas personalizadas em 4K, siga o [fluxo com camada transparente](.agents/skills/edit-channel-video/references/delivery.md#render-and-finalize). Os comandos abaixo servem para entregas na mesma resolução da montagem aprovada.

```sh
montagem=projects/tutorial/work/assemblies/CODIGO_DA_REVISAO
python3 editor.py efeitos "$montagem" --aprovar-montagem
cd "$montagem/hyperframes"
npx hyperframes@0.9.107 lint
npx hyperframes@0.9.107 preview
```

A composição inclui uma cópia da montagem e legendas posicionadas na linha do tempo. Ajuste o posicionamento em `index.html` para manter livres as áreas importantes da interface e adicione títulos, apontadores de comandos/códigos, listas progressivas, destaques nos slides ou zooms em sincronia com a narração. Para exportar, execute na pasta da composição na taxa de quadros da fonte:

```sh
npx hyperframes@0.9.107 render --fps 30 --output version-with-effects.mp4
```

De volta à raiz do projeto, finalize a composição visual. Este passo combina a imagem renderizada com a faixa AAC aprovada, preservando a mixagem mesmo quando o HyperFrames converte uma gravação mono para estéreo (use em composições que conservam os tempos da montagem):

```sh
python3 editor.py finalizar "$montagem" "$montagem/hyperframes/version-with-effects.mp4"
```

O vídeo final, as legendas e o relatório de qualidade ficam em uma pasta nova dentro de `deliveries/`. Para medir outro MP4, inclusive uma exportação com nova mixagem intencional, execute:

```sh
python3 editor.py qualidade "$montagem" /caminho/exportacao.mp4
```

O Higgsfield MCP é opcional e o uso de créditos depende de aprovação específica para o efeito proposto.

## Assets do canal e gestão de versões

- **Assinatura do canal:** guarde a animação oficial de abertura em `assets/` (ProRes 4444 com canal alfa).
- **Privacidade** · Aplique as proteções previstas desde a primeira montagem e confira as máscaras durante rolagens e zooms.

### Checagem de limpeza após a entrega

`finalizar` exibe um relatório somente de leitura ao exportar ou reutilizar a entrega UHD verificada. Após a revisão audiovisual e a conferência independente, marque os itens concluídos em `qualidade.md` da entrega e rode o relatório novamente.

```sh
python3 editor.py versoes projects/tutorial/work/assemblies
```

O inventário inclui as pastas antigas e conta arquivos com links físicos uma vez por revisão. Ao atingir três revisões, o relatório sinaliza a mais antiga para conferência. Acima disso, sinaliza as anteriores às três mais recentes. Ajuste esse aviso com `--limite`.

A checagem de limpeza funciona desde a primeira revisão. Ela exige revisão registrada e confere os hashes SHA-256 da montagem, do MP4 final e das duas legendas de cada entrega. Guarde o recibo `delivery.json` nas exportações com a resolução da montagem e `exportacao-4k.json` nas UHD. Se faltar uma entrega completa e verificável, a revisão fica sem sugestões.

Só entram na estimativa a prévia da fonte que pode ser recriada e os pacotes completos e verificados de `qc-frames/<hash>/`. Remover um pacote também remove o índice e interrompe os links do relatório até recriá-lo com `qualidade --frames`. Preserve originais, montagens aprovadas, entregas, arquivos do projeto, storyboards e camadas do HyperFrames, inclusive os MOVs no cache. **Nada é apagado automaticamente.** Cada remoção exige autorização explícita.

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

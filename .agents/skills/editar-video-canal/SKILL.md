---
name: editar-video-canal
description: Usar ao editar, revisar ou reeditar tutoriais e gravações do canal de Fellyph, desfocar ou ocultar dados sensíveis (como e-mail, chaves, tokens e notificações), sincronizar captura de tela com câmera, aplicar a assinatura animada, ajustar ritmo e legendas, gerenciar versões em projetos/ ou gerar títulos e descrições para o YouTube.
---

# Edição dos vídeos do canal

Trabalhe na pasta da gravação dentro de `projetos/`. Consulte o [guia editorial](../../../GUIA-DE-EDICAO.md) para os critérios de corte, áudio, enquadramento, privacidade e destaques. O [README](../../../README.md) documenta as entradas de `editor.py`.

## Da gravação à entrega

1. Identifique a captura de tela e a faixa que contém a narração. Transcreva essa faixa. Alinhe cada clipe da câmera pelo áudio de referência e verifique a sincronia no início e no fim. Inspecione a gravação de tela e a transcrição em busca de dados sensíveis, mesmo quando o usuário não mencionar privacidade no pedido. Registre desvios e ocorrências no projeto.
2. Apresente o plano com tempos de origem e da montagem, palavras nas emendas, motivos para preservar pausas, ocorrências de dados sensíveis (intervalo, tipo de dado e tratamento proposto) e duração prevista. Aguarde aprovação explícita antes de montar. Para uma alteração visual solicitada em uma versão já aprovada, use essa versão como base e conserve seus cortes.
3. Na abertura, use o apresentador em tela cheia e aplique a assinatura abaixo. Centralize o rosto do apresentador em todos os enquadramentos da câmera (tanto na câmera cheia da abertura/despedida quanto no recorte em retrato da câmera lateral), medindo a posição real do rosto em cada clipe ou subsegmento 4K para compensar mudanças de postura ao ler os slides. Nos slides e no aplicativo, espelhe apenas a câmera lateral e oculte a barra do macOS sem cobrir os controles. Aplique o blur de dados sensíveis já na composição base em FFmpeg (`montagem.mp4`), nunca adiando proteção de privacidade para a etapa de efeitos. Nos momentos em que a lateral contém informação importante, use a interface em tela cheia. O comando de montagem de fonte única precisa de composição adicional quando houver câmera separada ou máscaras de blur.
4. Após a aprovação da montagem, adicione animações em HyperFrames nos slides e no compartilhamento de tela a cada **1 a 2 minutos** (ajustando a quantidade à duração do vídeo e aos marcos da fala) para manter a atenção do público: aponte comandos/códigos mencionados, liste progressivamente os itens discutidos e dê movimento aos pontos-chave dos slides. Ao reeditar um vídeo que já contém animações ou máscaras de blur, reaproveite a imagem aprovada ou preserve todas as máscaras ao recompor. Preserve o áudio da captura e as legendas em português, inclusive idioma, opção padrão e arquivos SRT/VTT quando presentes.
5. Confira a abertura sobre a imagem real, as emendas, as entradas e saídas dos efeitos, todos os intervalos com blur e o encerramento. Verifique a duração de cada trilha, sincronia, texto e tempos das legendas. Em revisão só visual, compare o áudio exportado com o da versão aprovada.

## Dados sensíveis e blur

Inspecione proativamente quadros de login, configurações, terminais, `.env`, painéis de conta, navegador e trocas de janela para detectar:

- **Dados pessoais e de conta:** e-mails pessoais (como o e-mail do apresentador), telefone, endereço, documentos, IDs de faturamento/cartão e notificações ou abas pessoais.
- **Segredos técnicos:** chaves de API, tokens, senhas, cabeçalhos de autorização, cookies, URLs privadas e IPs internos.

Regras de tratamento:

- **Registro no plano sem vazar o segredo:** liste cada ocorrência no plano com intervalo, área da tela e tipo (`e-mail pessoal`, `chave de API`, `notificação`), sem copiar chaves ou dados completos em texto puro nos arquivos Markdown/JSON. Se houver dúvida se um e-mail ou handle é público do canal, destaque no plano e confirme com o usuário antes de deixá-lo visível.
- **Blur já na `montagem.mp4`:** proteja a imagem desde a primeira exportação usando FFmpeg na região exata com margem de 8 a 16 px além do texto, intensidade suficiente para impedir leitura quadro a quadro (ajustada à resolução 1080p ou 4K) e folga de pelo menos 2 quadros antes da entrada e depois da saída, preservando cursores, botões e rótulos vizinhos necessários à demonstração:

```ffmpeg
[base]split=2[limpo][area];
[area]crop=W:H:X:Y,gblur=sigma=18:steps=3[borrado];
[limpo][borrado]overlay=X:Y:enable='between(t,INICIO,FIM)'[v]
```

- **Rolagem, movimento e zoom:** quando a tela rolar, mudar de aba ou receber zoom/destaque no HyperFrames, divida ou reposicione a máscara por trecho para que nenhum quadro intermediário exponha o conteúdo.
- **Áudio e legendas:** se um dado sensível for lido ou ditado em voz alta, proponha cortar ou silenciar o trecho e remova-o de `transcricao.json`, `legendas.srt` e `legendas.vtt`.
- **Verificação:** confira o quadro anterior à aparição, o primeiro quadro com blur, quadros com movimento/rolagem e o quadro seguinte à saída, registrando os intervalos protegidos em `qualidade.md`.

## Enquadramento da câmera e animações de retenção

- **Centralização do rosto:** meça o centro real do rosto (`cx, cy`) nos arquivos 4K em cada segmento de câmera, em vez de usar um `crop_x` fixo para o vídeo inteiro. Na câmera em tela cheia (abertura e despedida), recorte suavemente a partir do 4K (ex.: `3456 × 1944` redimensionado para `1920 × 1080`) para posicionar o rosto no eixo central (`50%`) com respiro superior equilibrado, mantendo a orientação original. Na câmera lateral espelhada, calcule `X = clamp(face_cx - largura_corte/2, 0, largura_fonte - largura_corte)` antes do `hflip` para que o rosto permaneça centralizado dentro do cartão em retrato mesmo quando o apresentador inclinar o corpo em direção ao monitor.
- **Cadência de animações (1 a 2 minutos):** distribua intervenções visuais em HyperFrames a cada **1 a 2 minutos**, conforme a duração do vídeo e as transições de raciocínio, evitando trechos estáticos longos nos slides ou no terminal.
- **Tipos de animação nos slides e na tela compartilhada:**
  1. **Apontadores de código e comandos:** use molduras luminosas, setas indicadoras, sublinhados animados ou zoom suave (`scale` + `x/y`) sobre a flag, linha ou saída exata mencionada na narração, sem cobrir o texto nem áreas com blur.
  2. **Listas dos itens discutidos:** exiba cards, chips ou checklists que entram item a item em sincronia com a voz quando o apresentador enumera opções, modelos, planos, flags ou etapas.
  3. **Slides vivos:** anime números de impacto, destaque progressivamente os blocos de comando do slide conforme são explicados e preserve a paleta visual da apresentação, sem sobrepor o cartão da câmera lateral nem a faixa inferior das legendas.

## Ritmo da fala e encerramento

Na revisão, procure “né” como palavra isolada e compare cada ocorrência com a voz da captura. A transcrição pode omitir vícios de fala audíveis. Remova os repetitivos que puderem sair com uma emenda natural entre as palavras vizinhas. Preserve as perguntas em que o pedido de confirmação tem sentido e os nomes próprios, como Neon. Confira a emenda com som e imagem, ajuste a legenda à fala resultante e registre os tempos removidos na versão de referência. Use o mesmo critério para respirações longas entre frases, preservando o tempo de leitura ou de uma ação na tela.

Na despedida, volte à câmera original em tela cheia, com a mesma orientação da abertura. Use o ponto indicado pelo apresentador no relógio da versão de entrega ou, na ausência de uma marca, a passagem da demonstração à despedida. Mantenha a narração sincronizada da captura de tela até a última frase. Confira o quadro anterior à troca, o primeiro quadro da câmera e o último quadro do vídeo.

## Assinatura

Use a [animação oficial do canal](../../../assets/assinatura-fellyph-rozendo-cintra-blog.mov) em `assets/` na raiz do projeto (ProRes 4444 `1920 × 1080`, oito segundos a 30 quadros/s com canal alfa). Sobreponha a animação desde o primeiro quadro da câmera, mantendo o início da fala. O [filtro FFmpeg](assets/assinatura.ffscript) recebe a imagem da abertura na entrada 0 e a assinatura na entrada 1. Produz a saída de vídeo `[v]`. O desenho já ocupa a parte inferior esquerda de seu quadro. O filtro ajusta o tamanho e reserva espaço abaixo para as legendas.

Aplique a assinatura uma única vez. Ao revisar uma versão já assinada, consulte seu registro antes de compor a abertura. Verifique em um quadro de entrada, outro com a tarja completa e outro depois da saída. Preserve o alfa original. Para uma futura arte com preto opaco, confirme primeiro se o preto pertence ao fundo ou ao desenho. Use uma máscara localizada somente se necessária.

## Títulos e descrições para o YouTube

Quando o usuário pedir texto para o YouTube, use a revisão do vídeo que ele indicar. Consulte as legendas revisadas e confira no vídeo ou no registro os nomes das ferramentas, as ações demonstradas e o resultado. Se o material disponível for um roteiro anterior à montagem, identifique o texto como rascunho.

- **Títulos.** Por padrão, sugira três opções curtas em português do Brasil. Varie o foco entre a tarefa que o público quer realizar, o resultado visível e o recurso demonstrado. Indique qual representa melhor o vídeo. Se o usuário pedir um só, entregue a melhor opção.
- **Descrição.** Escreva um texto pronto para colar, no tom do apresentador. Abra com o que a pessoa vai aprender ou conseguir fazer. Em seguida, mencione os passos ou exemplos centrais que aparecem no vídeo. Use links fornecidos pelo canal. Quando houver pedido de capítulos, confira cada marca de tempo na versão de entrega.

Entregue o texto solicitado no chat. Se o usuário pedir um arquivo, salve ou atualize `youtube.md` na pasta da revisão correspondente. Ajustes de título ou descrição reutilizam a mesma montagem.

## Versões e espaço

- Mantenha uma janela de três revisões por gravação. Exporte uma versão reproduzível por mudança aprovada. Conversas, inspeções e tentativas técnicas reutilizam a versão existente. Não crie três cópias da mesma edição.
- Para uma revisão visual da entrega, grave o novo `final.mp4` numa pasta irmã na pasta `montagens/` do projeto (`projetos/<gravação>/edicao/montagens/` ou `projetos/<gravação>/montagens/`), com seu registro, relatório e legendas. Uma montagem e a sua entrega na mesma pasta de revisão contam como uma versão. Registre a origem das composições reutilizadas para não duplicar vídeos de trabalho.
- Use um diretório temporário para tentativas e segmentos. Numa mudança restrita à abertura ou a um trecho localizado (como adicionar um blur em versão já entregue), recodifique apenas o segmento necessário entre quadros-chave compatíveis e copie o restante do vídeo e as trilhas aprovadas. Publique o pacote após validar o resultado.
- Ao planejar e ao concluir uma exportação, rode `python3 .agents/skills/editar-video-canal/scripts/versoes.py <pasta-de-montagens>` a partir da raiz (usando `projetos/<gravação>/edicao/montagens` ou `projetos/<gravação>/montagens`, conforme a estrutura da gravação). A partir da terceira versão, informe a candidata mais antiga, seu tamanho e o que poderia ser liberado. Se houver mais de três, indique as anteriores às três mais recentes. Exclusão exige autorização explícita dos arquivos específicos. Proteja fontes, assinatura, planos, transcrições e composições usadas por versões mantidas.

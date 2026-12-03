# Video Editing Style Guide

## Objetivo

Produzir vídeos claros, profissionais, dinâmicos e naturais, priorizando a compreensão do conteúdo e preservando a personalidade do apresentador.

Estas regras devem ser aplicadas a todos os projetos, salvo quando houver instruções específicas.

## 1. Transcrição

- Transcrever localmente utilizando whisper.cpp.
- Converter uma cópia do áudio para WAV, 16 kHz, mono, exclusivamente para transcrição.
- Gerar timestamps por palavra quando disponíveis.
- Validar o alinhamento temporal.
- Preservar a faixa de áudio original para a edição.
- Armazenar transcrições em `_tecnico/`.

## 2. Remoção de pausas

Utilizar FFmpeg para identificar períodos de silêncio.

Disponibilizar três perfis:

| Perfil | Pausa mínima candidata a corte | Respiro na emenda |
|---|---|---|
| Educational | 0,60 s | 0,20 s |
| Dynamic | 0,40 s | 0,15 s |
| Reels | 0,25 s | 0,12 s |

Nunca cortar no meio de uma palavra.

Preservar pausas que:

- Ajudem na compreensão de um conceito.
- Criem ênfase intencional.
- Acompanhem uma demonstração visual.
- Permitam acompanhar uma interação.
- Façam parte do ritmo natural da fala.

Utilizar os limites como critérios para detectar candidatos a corte, não como autorização para eliminar todos os silêncios.

## 3. Erros e repetições

Quando o apresentador errar e repetir uma frase:

- Identificar todas as tentativas.
- Priorizar a última tomada completa, desde que correta.
- Remover as tentativas anteriores.
- Preservar o contexto da explicação.
- Verificar se alguma informação importante foi perdida.

Remover frases redundantes quando não acrescentarem valor educacional.

Nunca alterar o significado original da mensagem.

## 4. Hesitações e ruídos

Identificar e remover, quando possível:

- "Ééé..."
- "Né..."
- "Hmm..."
- Hesitações sem valor semântico.
- Falsos inícios de frases.
- Estalos de boca.
- Ruídos isolados.
- Respirações excessivamente altas.
- Reduza a quantidade de "então".

Preservar respirações naturais.

Conferir também os “né” audíveis que a transcrição omitiu. Para cada vício de fala removido, cortar a fala e a imagem em sincronia, ouvir as palavras vizinhas e ajustar a legenda. Preservar o “né” que dá sentido a uma pergunta de confirmação.

Não remover palavras de ligação necessárias para a compreensão.

Utilizar tratamento de áudio localizado quando for possível eliminar um ruído sem cortar a imagem.

## 5. Talking Head

Sobrepor a [assinatura animada do canal](assets/assinatura-fellyph-rozendo-cintra-blog.mov) no canto inferior esquerdo, nos primeiros oito segundos da abertura em câmera cheia. Usar a transparência da animação e reservar espaço abaixo para as legendas. A fala começa junto com o vídeo.

Alternar entre diferentes enquadramentos conforme o conteúdo.

Utilizar:

- Apresentador em tela cheia para introduções e conceitos.
- Picture-in-Picture para demonstrações.
- Tela dividida para comparações.
- Gravação de tela em destaque para detalhes técnicos.
- Zooms suaves para enfatizar pontos importantes.

Nos slides e nas demonstrações com o apresentador à direita, espelhar horizontalmente a câmera para orientar o olhar em direção ao conteúdo. Preservar a orientação da interface, dos textos e da câmera em tela cheia na introdução. Centralizar o rosto do apresentador tanto na câmera em tela cheia quanto na janela lateral em retrato, medindo a posição do rosto em cada segmento da fonte 4K para compensar variações de postura.

Na despedida, voltar à câmera em tela cheia com a orientação da abertura, rosto centralizado e áudio da captura de tela. Quando houver um minuto indicado para a troca, conferir essa marca na exportação depois dos cortes de ritmo.

Distribuir animações e destaques visuais com referência de **um a cada 1 a 2 minutos**, ajustando a frequência à duração do vídeo, à ação e à fala. Combinar três recursos principais nos slides e no compartilhamento de tela para prender a atenção do espectador: (1) apontadores e molduras destacando comandos, flags e trechos de código mencionados; (2) listas ou cards progressivos enumerando os itens discutidos em sincronia com a narração; e (3) animações dinâmicas nos slides e zooms suaves nas áreas relevantes da tela, voltando ao enquadramento habitual assim que a leitura estiver clara. Manter visíveis o cursor, o controle, o rosto lateral e as legendas.

Utilizar mudanças de enquadramento para disfarçar jump cuts quando apropriado.

Preservar a aparência e a voz original do apresentador.

Não utilizar manipulação facial ou clonagem de voz sem autorização.

## 6. Demonstrações de interfaces

Analisar a gravação da tela antes de definir os cortes.

Ao demonstrar o Antigravity no Mac, capturar a janela do aplicativo ou ocultar a barra de menus do macOS durante a gravação. Se a barra já estiver gravada, ocultar somente a faixa com os menus, os ícones de estado e o relógio. Medir essa faixa em cada enquadramento para manter visíveis os controles superiores do aplicativo.

Inspecionar a gravação em busca de informações sensíveis — como e-mail pessoal, chaves de API, tokens, senhas, arquivos `.env`, dados de faturamento/conta privada, telefone, URLs internas e notificações pessoais. Aplicar blur localizado via FFmpeg já na montagem inicial (`montagem.mp4`), com margem suficiente e acompanhando rolagens ou movimentos de tela, sem ocultar controles, cursores ou resultados necessários para compreender o procedimento. Se um dado sensível também for falado, cortar ou silenciar o trecho e removê-lo das legendas. Em caso de dúvida sobre se um e-mail ou identificador é público do canal, sinalizar no plano para confirmação.

Preservar:

- Cliques importantes.
- Digitação relevante.
- Resultados das ações.
- Mudanças de estado.
- Mensagens de confirmação.
- Informações necessárias para reproduzir o procedimento.

Acelerar carregamentos ou esperas longas quando isso não prejudicar a compreensão.

Não cortar uma ação necessária apenas porque não existe narração durante sua execução.

Nunca utilizar IA generativa para alterar botões, textos ou funcionalidades reais de uma interface.

## 7. Ritmo narrativo

O vídeo deve apresentar uma progressão clara:

1. Introdução ou hook.
2. Contextualização.
3. Explicação ou demonstração.
4. Resultado.
5. Conclusão.

Eliminar introduções desnecessariamente longas.

Priorizar a apresentação de resultados concretos.

Evitar excesso de transições, efeitos sonoros e animações.

Não introduzir afirmações que não existam na gravação original sem aprovação.

## 8. Tratamento de áudio

Em vídeos com gravações separadas de tela e câmera, usar a faixa com a narração da captura de tela para a transcrição e para o áudio de toda a montagem, inclusive na introdução com a câmera cheia. Usar o áudio da câmera apenas como referência de sincronização.

Utilizar FFmpeg para:

- Normalizar o volume.
- Reduzir ruídos quando necessário.
- Controlar diferenças excessivas de volume.
- Evitar clipping.
- Aplicar pequenas transições de áudio nas emendas quando necessário.

Utilizar como configuração inicial:

- Loudness integrado: -14 LUFS.
- True peak máximo: -1 dBTP.

Preferir normalização em duas passagens.

Medir o resultado final e ajustar quando necessário.

A voz deve permanecer clara e natural.

## 9. Plano de edição

Antes de realizar os cortes, apresentar:

- Timestamp inicial.
- Timestamp final.
- Motivo do corte.
- Duração removida.
- Nível de confiança.
- Possíveis impactos na continuidade.
- Ocorrências de informações sensíveis detectadas (intervalo, tipo de dado e aplicação de blur/corte, sem expor o segredo em texto puro).

Informar a duração original, duração estimada após os cortes e percentual de redução.

Aguardar minha aprovação antes de executar a primeira montagem.

## 10. Animações e efeitos

Somente após a aprovação da montagem inicial, adicionar animações.

Utilizar HyperFrames para:

- Títulos.
- Lower thirds.
- Legendas.
- Zooms.
- Destaques.
- Setas.
- Diagramas.
- Cards explicativos.
- Transições.
- Motion graphics.

Sincronizar os efeitos com a narração.

Utilizar Higgsfield MCP somente quando uma animação generativa acrescentar valor real ao conteúdo.

Solicitar aprovação antes de consumir créditos.

## 11. Legendas

Gerar legendas a partir da transcrição revisada.

Recalcular os timestamps após os cortes.

Preservar termos técnicos e nomes próprios.

Evitar sobreposição com elementos importantes da interface.

Utilizar contraste adequado e fontes legíveis.

Exportar também as legendas em SRT ou VTT.

## 12. Controle de qualidade

Antes de entregar qualquer versão:

- Medir separadamente a duração do áudio e do vídeo.
- Verificar a sincronização das fontes, considerando tolerâncias técnicas de codificação.
- Confirmar que não existem palavras cortadas.
- Verificar a continuidade das demonstrações.
- Identificar pausas acima do limite configurado e justificar as preservadas.
- Medir LUFS e true peak.
- Verificar a precisão das legendas.
- Detectar frames pretos inesperados.
- Verificar sobreposição de elementos.
- Confirmar que informações sensíveis estão desfocadas durante toda a aparição (incluindo entrada, rolagem e saída) e ausentes do áudio e das legendas.
- Confirmar a resolução e a proporção do vídeo.

Apresentar um relatório das verificações e eventuais problemas.

Nunca modificar ou sobrescrever os arquivos originais.

# AI Career Intelligence — Evidências para decisões de aprendizagem e trabalho

**Trabalho Final individual · PUC Minas · Orquestração de Workflows**

Ricardo Mezonato de Almeida · atividade 1498133. Desenvolvimento com apoio de IA em programação, revisão e documentação. O autor responde pela apresentação e pelas decisões de entrega.

**Pergunta central: diante das oportunidades observadas, do que consigo demonstrar hoje e das condições que tenho para aprender, qual próximo passo faz mais sentido?**

O AI Career Intelligence é um projeto de apoio à tomada de decisão sobre aprendizagem e oportunidades de trabalho. Seu propósito é ajudar pessoas, em diferentes áreas e momentos de vida, a relacionar sinais do mercado, experiências e evidências de habilidades para fazer escolhas mais informadas sobre o que desenvolver, demonstrar e buscar.

## O problema e a motivação

Informações sobre vagas e formação estão dispersas, uma dificuldade também discutida pela [OCDE ao relacionar aprendizagem e trabalho](https://www.oecd.org/en/publications/a-skills-first-labour-market_2e1b85f0-en/full-report/connecting-learning-to-jobs-through-guidance-signalling-and-collaboration_3fb19bb6.html). Comparar requisitos exige tempo e atenção, e uma interpretação incompleta pode levar a expectativas equivocadas ou a esforços pouco alinhados ao momento da pessoa. Uma competência pode precisar ser desenvolvida; outra já existe, mas precisa de evidência; uma experiência pode ser transferível, sem comprovar automaticamente a prática exigida em outro contexto.

A motivação do projeto nasceu da minha busca por reorganizar minha trajetória e escolher próximos passos com mais critério. Isso inclui aprender com tentativas anteriores, reconhecer o que já construí e rever suposições à luz de evidências, considerando também interesses, tempo e recursos disponíveis.

### Por que acompanhar as mudanças no trabalho

Em [ensaio de 26/08/2026, Bill Gates](https://www.gatesnotes.com/a-turbulent-ai-era-and-critical-choices-to-make) alertou para uma transformação rápida em vários setores, dificuldades de transição e menos oportunidades de entrada. É uma avaliação prospectiva.

Pesquisas ajudam a acompanhar esse risco. O [estudo de Stanford, revisão de agosto de 2026](https://digitaleconomy.stanford.edu/app/uploads/2026/08/Canaries_August2026.pdf), descreve menor contratação de jovens em ocupações mais expostas à IA nos EUA, sem estabelecer causalidade. O [relatório da Anthropic de 15/12/2026](https://www.anthropic.com/research/economic-index-december-2026-report) não identifica alteração visível do desemprego e da remuneração por exposição, embora reconheça sinais específicos de fragilidade na entrada.

O possível descompasso entre a mudança no trabalho e o tempo de preparação reforça o propósito do AICI. A proposta é ajudar a examinar próximos passos com evidências, contexto e recursos disponíveis. Esses estudos não medem a eficácia do projeto, não representam automaticamente o Brasil e não comprovam proteção contra desemprego. Requalificação individual também depende de oportunidades, condições de acesso e decisões de empresas e instituições.

## O recorte demonstrado nesta entrega

O trabalho implementa uma base dessa proposta: um pipeline que compara requisitos de oportunidades e fatos de perfis, registra motivos e perguntas e mantém avaliações versionadas e rastreáveis. A demonstração usa dados históricos e simulados, perfis fictícios e regras explícitas.

A finalidade acadêmica é demonstrar execução reproduzível, agendamento, resiliência, idempotência, modularidade, persistência e observabilidade. As saídas apoiam revisão humana dentro do recorte implementado. Priorização personalizada de estudos, recomendação de cursos e avaliação ampla de habilidades transferíveis são evoluções que ainda precisam ser desenvolvidas e validadas.

## A pergunta de engenharia que sustenta essa proposta

Quando um requisito, uma evidência do perfil ou uma regra muda, quais avaliações precisam ser revistas — e quais resultados continuam válidos? O catálogo compartilhado organiza as oportunidades observadas. As avaliações relacionam cada oportunidade a um perfil e a versões determinadas. O pipeline preserva o histórico, evita duplicidades e permite investigar como cada resultado foi produzido.

[Como ler o código](docs/guia.md) · [Demonstração e acesso](#vídeo-e-acesso) · [Monitor da agenda](docs/monitor-043.json)

## Revisão usada na demonstração

A gravação de 17/12/2026 usou o [commit público 5627b103](https://github.com/The-Black-Needles/puc-minas-ai-career-intelligence/tree/5627b10352bb5f2c971174cf87c9a837f2281c89). Para reproduzir o código apresentado, clone o repositório em uma pasta nova, entre nela e confira a revisão. Se a branch avançou e você deseja exatamente o código gravado, selecione esse commit somente na cópia nova.

```sh
git clone https://github.com/The-Black-Needles/puc-minas-ai-career-intelligence.git demonstracao
cd demonstracao
git switch --detach 5627b10352bb5f2c971174cf87c9a837f2281c89
git rev-parse HEAD 'HEAD^{tree}'
git status --porcelain
```

A árvore esperada é `931171b042c324f923c37de43ba89a1031a8f7c8`. A gravação usou main já nessa revisão, sem precisar trocar de branch. O exemplo acima fixa o estado futuro de reprodução. Use a lista de comandos deste guia mesmo que a cópia selecionada tenha o README mais antigo.

## Execução local do zero

Use uma cópia nova do projeto e o Terminal na raiz, sem credenciais externas. A plataforma de referência é Linux arm64 no Docker Desktop 4.99.0 com Engine 29.9.3 e Compose v5.7.0. Use Python 3.12 no host para o preparo. A primeira construção precisa de espaço e rede para obter as imagens e dependências fixadas. Não é necessário acessar uma plataforma de vagas.

### 1. Preparar e subir

Verifique se o nome de demonstração e o volume correspondente estão livres. Se já existirem, escolha outro sufixo em COMPOSE_PROJECT_NAME. Execute os blocos na mesma sessão. O preparo cria um .env local com permissões restritas e informa a porta. Não o sobrescreva nem o envie para o Git.

```sh
docker compose ls -a
docker volume ls
export COMPOSE_PROJECT_NAME=aici046repro
python3.12 -B validar.py preparar
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
docker compose exec -T worker python -m aici.demo estado
```

Aguarde db e prefect-server saudáveis, register encerrado com código 0 e worker ativo. Confira paused=true, uma agenda, pool aici-local, fila default e diretório /opt/aici. Abra http://127.0.0.1:4200 ou a porta indicada no preparo. Em Deployments, abra catalogo/demo. A pausa impede a agenda e permite disparos manuais.

### 2. Ingerir e repetir

```sh
docker compose exec -T worker python -m aici.demo executar HIST 1
docker compose exec -T worker python -m aici.demo executar HIST 1
docker compose exec -T -e AICI_SCOPE=OP worker python -m aici.demo relatorio HIST OP
```

Guarde o UUID impresso e procure a execução no Prefect. O primeiro processamento gera 11 oportunidades, 11 revisões, 22 avaliações e nenhuma pendência. O segundo tem UUID diferente e zero avaliações novas. O relatório OP conserva a identidade do produtor do corte. Para saber o que o replay fez, consulte o recibo da execução.

### 2.1. Observar o retry automático

```sh
docker compose exec -T worker python -m aici.demo executar RETRY 1
docker compose exec -T worker python -m aici.demo executar RETRY 2 transient
```

Em uma série nova, a primeira execução cria duas avaliações. Na segunda, abra a tarefa Bronze da partição B na interface do Prefect. O primeiro acesso gera TimeoutError e o segundo conclui após cinco segundos. C entrega o arquivo de primeira. São três leituras entre dois arquivos. O resultado é quatro avaliações novas e seis acumuladas.

Em aici/flow.py, a política filtra erros temporários e permite duas retentativas, com esperas de cinco e quinze segundos. O cenário usa apenas a primeira. O fluxo tem retries=0. O controle de duplicidade usa transações e chaves de negócio do PostgreSQL. A política de tarefas usa NO_CACHE.

### 3. Mostrar mudança, reuso e explicações (opcional)

```sh
docker compose exec -T worker python -m aici.demo executar SIM 1
docker compose exec -T worker python -m aici.demo executar SIM 2
docker compose exec -T -e AICI_SCOPE=T:2 worker python -m aici.demo relatorio SIM T:2 2
docker compose exec -T -e AICI_SCOPE=F:2 worker python -m aici.demo relatorio SIM F:2 2
docker compose exec -T worker python -m aici.demo executar SIM 3
```

| Série e posição | Oportunidades | Revisões | Avaliações acumuladas | Novas |
|---|---:|---:|---:|---:|
| SIM 1 | 1 | 1 | 2 | 2 |
| SIM 2 | 2 | 3 | 6 | 4 |
| SIM 3 | 2 | 4 | 8 | 2 |

Os cenários têm posições próprias. Em SIM 3 a vaga retorna ao conteúdo inicial em uma captura posterior. Uma nova revisão registra o retorno. Para comparar versões, use a série CFG nas posições 1 a 4. A alteração de T reaproveita F. Uma mudança global de regra alcança os dois perfis. O total passa de 6 para 8 e 12 avaliações, com três revisões.

### 4. Interrupção controlada em simulação

```sh
docker compose exec -T worker python -m aici.demo executar CUT 1
docker compose exec -T worker python -m aici.demo executar CUT 2 after_c1
```

No segundo comando o erro é esperado. Confira a falha na UI, quatro avaliações pendentes e o último relatório completo ainda em 1. Faça a consulta abaixo antes da retomada, em sessão que não encerre com o erro esperado.

```sh
docker compose exec -T -e AICI_SCOPE=OP worker python -m aici.demo relatorio CUT OP
```

Confirme step=1. Agora solicite a retomada explícita. A segunda consulta deve mostrar step=2.

```sh
docker compose exec -T worker python -m aici.demo executar CUT 2 all
docker compose exec -T -e AICI_SCOPE=OP worker python -m aici.demo relatorio CUT OP
```

A origem simulada está indisponível. Como C1 já confirmou os dados, a retomada usa o banco, com zero novas leituras. Resultado esperado de duas oportunidades, três revisões, seis avaliações, zero pendências.

### 4.1. Conferir a persistência

Na mesma pasta e sessão, anote o campo hash, o produtor e o nome do volume. Não remova o volume.

```sh
docker compose exec -T -e AICI_SCOPE=OP worker python -m aici.demo relatorio HIST OP
docker inspect --format '{{range .Mounts}}{{.Name}}{{end}}' "${COMPOSE_PROJECT_NAME}-db-1"
docker compose stop
docker compose up -d
docker compose ps -a
```

Depois que os serviços recuperarem os estados da seção 1, repita as duas consultas e confira o deployment.

```sh
docker compose exec -T worker python -m aici.demo estado
docker compose exec -T -e AICI_SCOPE=OP worker python -m aici.demo relatorio HIST OP
docker inspect --format '{{range .Mounts}}{{.Name}}{{end}}' "${COMPOSE_PROJECT_NAME}-db-1"
```

O produtor e o hash de HIST devem ser idênticos aos anteriores. As séries são independentes. Persistência após reinício não testa restauração de backup.

### 5. Agenda e encerramento

Em uma sessão de demonstração autorizada, com deployment pausado, worker livre e HIST já completo, use o comando abaixo uma vez. Reserve uma janela de cinco minutos mais a tolerância da fila. Se já houver uma execução automática pendente, inspecione seu UUID antes de prosseguir.

```sh
docker compose exec -T worker python -m aici.demo agenda
```

O monitor 043 identifica a primeira ocorrência automática nova elegível pelo horário UTC, inclusive se já estiver em execução ou concluída. Procura por até 395 segundos e dá até 270 segundos a partir do horário previsto para a conclusão. O recibo monitor_complete une UUID, deployment, origem e tempos após a pausa. Em caso de falha, confira os logs e o estado na UI. Se o processo for interrompido abruptamente, confirme a pausa explicitamente. Verifique as listas future e active vazias antes de parar os serviços. A consulta do cliente cobre as 100 execuções recentes do deployment de demonstração. Não usar como auditoria de uma fila de grande volume.

```sh
docker compose exec -T worker python -m aici.demo pausar
docker compose logs --tail 80 register worker
docker compose stop
docker compose ps -a
```

O volume preserva as duas bases. Mantenha o .env correspondente. Não apague o volume. Não reutilize uma base anterior como se fosse uma execução do zero.

## O que foi verificado

- Em 17/12/2026, a demonstração 046 partiu do clone público em 5627b103. HIST manteve 22 avaliações no replay. O retry recuperou B em uma segunda tentativa. CUT preservou o relatório anterior e retomou sem reler a fonte. O SHA-256 do relatório permaneceu igual após a parada e a subida. A ocorrência prevista para as 18h05 em São Paulo concluiu como AUTO e REPLAY. O monitor confirmou a pausa e a fila vazia. SIM e a suíte completa ficaram fora deste ensaio.
- Na árvore 042, a reprodução com outro namespace e volume novo confirmou registro idempotente, ingestão e replay. A agenda das 09h25 de 14/12/2026 foi comprovada pelo servidor. O observador antigo selecionou a execução das 09h35 e expirou antes da hora.
- A revisão 043 concentra a mudança em monitoramento e confirmação do término. O código do fluxo, o registro do deployment e o identificador interno dos recibos de negócio continuam em 042. A identidade do monitor é 043. O [extrato da homologação](docs/monitor-043.json) acompanha esta edição.
- A sequência manual acima é um roteiro para o avaliador. A reprodução limpa histórica usou o conferente pelo deployment. A suíte integral de uma só vez não foi reexecutada na 043. Os resultados da revisão anterior não são uma nova medição desta árvore.

Para executar apenas os testes locais do monitor sem Docker, na raiz do projeto, use `python3.12 -B -m unittest discover -s tests -p test_monitor.py -v`. A suíte de integração completa em validar.py cria dois ambientes independentes e ativa uma agenda temporária. Não é uma etapa adicional deste roteiro. Os recibos ficam em evidence/ e não devem ser distribuídos sem sanitização. Consulte agenda.log, stop.log e finished.json. A ausência de finished.json impede concluir sucesso do comando integral.

## Arquitetura e escolhas

```mermaid
flowchart TD
    A["Servidor Prefect e agenda local"] --> B["Worker process · checar plano e posse"]
    B --> C["Bronze · arquivos por partição"]
    B -->|Retomada| E
    C --> D{"Barreira válida?"}
    D -->|Sim| S["Silver · C1 · revisão e pendência"]
    D -->|Não| H["Incidente e último corte íntegro"]
    S --> E["Gold · C2 · decisão por chave e baixa"]
    E --> F["C3 · conferir e promover corte"]
    F --> G["Relatório por perfil e consolidado operacional"]
```

- Prefect 3.7.6 em Python 3.12.13 permite provar a origem da execução e os retries. Um pool process, fila default e deployment único com concorrência 1 e ENQUEUE. O registro inicial reconcilia o deployment. A agenda de demonstração usa `*/5 * * * *` em America/Sao_Paulo. Transientes aceitam até dois retries após 5 e 15 s. Erros de integridade encerram o lote.
- PostgreSQL 16.16 com bases e papéis separados. A migração gera chaves únicas, histórico imutável e transações com trava por série. A posse tem prazo e geração. C1 persiste revisões e obrigações, C2 grava e baixa cada chave, C3 publica localmente os relatórios em conjunto. Um recibo por UUID referencia o corte sem duplicá-lo. Ausência não encerra uma vaga. A série e o ID externo determinam a identidade. Cada série fixa sua origem. O retorno ao mesmo texto em nova posição cria revisão.
- N1 inclui título, publicação absoluta, localização, nível e evidência normalizados. O link é tratado como dado. O fingerprint exclui UUID e captura. Uma avaliação depende de revisão, perfil versionado, regra, avaliador, extração e suplemento. O escopo OP devolve apenas o resumo. AICI_SCOPE é uma fronteira didática controlada pelo operador, sem autenticação comercial.
- HIST é uma projeção acadêmica da [Jobicy](https://jobicy.com/) de 13/12/2026 às 17:54:03 UTC. Onze excertos intencionais da página de 50. O CSV não traz descrições completas ou vigência atual. Crédito e URL original por linha. [Condições do feed](https://jobicy.com/jobs-rss-feed) e [termos](https://jobicy.com/terms-and-conditions) conferidos em 14/12/2026. A FAQ da API admite redistribuição com atribuição. Todos os itens são históricos, indisponíveis para candidatura neste exercício. Os links preservam a fonte. Não há catálogo ativo. O bloco EX1 mapeia 32 segmentos com hash e posição. Em SUP 2 o complemento de tarifa de 161528 é input separado. SIM e variantes são dados sintéticos reproduzíveis gerados por tools_data.py, sem consulta à rede. Perfis T/F v2 não são pessoas reais. A/B v1 ficam restritos à regressão V. Regras e vocabulários limitados permitem auditar cada decisão sem LLM, sem treinamento e sem MLflow.
- A implantação usa a experiência técnica anterior de [Calango Agro](https://github.com/The-Black-Needles/puc-minas-prefect-calango-agro/tree/6facf2684180160c03f7bf31d2d01d21484159e2) para versões e diretório de trabalho. Não requer aquele repositório.


### Decisões e limites

Prefect permite chamar funções Python com tarefas observáveis, dependências e retries em um único worker. Compose fixa o ambiente. PostgreSQL impõe unicidade e transações mesmo que dois clientes concorram. O catálogo e o resultado por perfil têm ciclos de vida diferentes. Um arquivo histórico torna o exercício reprodutível sem coletar vagas ao vivo. Uma única CPU ou uma única máquina não demonstra escalabilidade comercial.

Dados ausentes podem exigir revisão. Os 24 pares de referência aguardam revisão humana e ficam fora da imagem. Não há medição de probabilidade de contratação, avaliação cega ou envio de alertas.

## Evolução pretendida: das evidências aos próximos passos

A visão de produto é ampliar o apoio a pessoas de diferentes áreas e momentos de vida. Um próximo ciclo poderá investigar formas de:

- interpretar sinais recorrentes em fontes de oportunidades identificadas e datadas;
- acompanhar mudanças em tarefas e requisitos ao longo do tempo, distinguindo observações do recorte e previsões gerais sobre IA;
- reconhecer experiências e evidências relevantes, inclusive possíveis habilidades transferíveis;
- distinguir necessidades de aprendizagem de necessidades de documentação, prática ou esclarecimento;
- comparar próximos passos considerando objetivos, pré-requisitos, tempo, custo e recursos disponíveis.

Essas capacidades são propostas de evolução. O pipeline atual não calcula retorno de cursos, não recomenda uma trilha individual, não mede redução de desgaste ou probabilidade de contratação e não demonstra cobertura universal de profissões.

Anúncios analisados são sinais de um recorte, com [limites de cobertura e interpretação](https://www.oecd.org/en/publications/better-skills-data-for-smarter-financing-of-education-and-training_f77b4282-en/full-report/component-9.html). A decisão deve considerar também interesses, condições de acesso e contexto da pessoa. A aplicação não substitui a avaliação humana. Uma lacuna de evidência não é uma conclusão sobre o potencial de alguém.

## Versão e reprodução

A origem técnica é a revisão local assinada `5e3d38d2fbe03e9365818f5f23f75d2d726c16b7`, árvore `5369d54b0d4188a6c058f75dea68a54b4ac5a1f4`. Este repositório inicia um histórico acadêmico independente. Na edição 044 o arquivo de procedência EX1 passou a apontar para a fonte de dados em vez do documento interno. Foi atualizado o hash de integridade em `aici/evaluate.py`. Como a identidade do avaliador e da extração depende dos bytes, use um volume próprio. Os 11 registros, 32 segmentos, fatos, regras e cenários continuam iguais. Os recibos anteriores se referem à revisão de origem.

O projeto é acadêmico. O apoio de IA incluiu programação, revisão e preparação da apresentação. O autor responde pelas decisões e pela revisão de entrega. O pipeline avalia critérios por regras. Os documentos históricos não atestam a situação atual de anúncios ou a probabilidade de contratação.

## Vídeo e acesso

A apresentação de 9min46,667s usa narração sintética de Wesi em português brasileiro e apoio de IA na edição. A abertura da versão 050 contextualiza o possível descompasso entre mudanças no trabalho e o tempo de preparação. A partir de 00:59,500, a apresentação preserva a sequência da 049, inclusive a identificação original no encerramento. A demonstração da 046, preservada na 047, mostra o pipeline em execução na revisão `5627b103`. A montagem combina o registro do Terminal com capturas pontuais do Docker Desktop e do Prefect. As esperas encurtadas estão indicadas.

No primeiro lote histórico, 11 oportunidades e dois perfis fictícios geraram 22 pares. O consolidado classificou todos como REVISAR. As provas de orquestração mostram o que foi processado, repetido ou recuperado. A qualidade das decisões de candidatura continua sem medição validada.

| Ponto da apresentação | Tempo |
|---|---|
| Contexto e recorte | 00:00.000–00:59.500 |
| Repositório e Docker | 00:59.500–02:21.167 |
| Histórico e idempotência | 02:21.167–03:51.125 |
| Retry e retomada | 03:51.125–05:45.000 |
| Persistência e agenda | 05:45.000–07:39.458 |
| Rastreabilidade e decisões | 07:39.458–09:26.917 |
| Conclusão | 09:26.917–09:46.667 |

[Assistir à apresentação 050 — 9min46,667s](https://drive.google.com/file/d/1bVCAQ-Vh-qJHaozmQehm3SyRETNiv3CN/view).

Abra o vídeo em tela cheia e com som. A apresentação inclui legendas visíveis.



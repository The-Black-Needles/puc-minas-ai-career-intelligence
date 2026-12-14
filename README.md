# AICI · O que mudou no catálogo de oportunidades?

**Trabalho Final individual · PUC Minas · Orquestração de Workflows · edição pública 044**

Ricardo Mezonato de Almeida · atividade 1498133. Desenvolvimento com apoio de IA em programação, revisão e documentação. O autor responde pela apresentação e pelas decisões de entrega.

Um requisito mudou e uma nova vaga entrou. Quem precisa receber uma avaliação nova? O catálogo é compartilhado, mas os relatórios são separados por perfil e versão. Repetir uma entrada gera outro recibo sem produzir a mesma avaliação duas vezes. Uma lacuna de informação aparece como pergunta para revisão.

[Como ler o código](docs/guia.md) · [Demonstração e acesso](#vídeo-e-acesso) · [Monitor da agenda](docs/monitor-043.json)

## Execução local do zero

Use uma cópia nova do projeto e o Terminal na raiz, sem credenciais externas. A plataforma de referência é Linux arm64 no Docker Desktop 4.99.0 com Engine 29.9.3 e Compose v5.7.0. Use Python 3.12 no host para o preparo. A primeira construção precisa de espaço e rede para obter as imagens e dependências fixadas. Não é necessário acessar uma plataforma de vagas.

### 1. Preparar e subir

Verifique se o nome de demonstração e o volume correspondente estão livres. Se já existirem, escolha outro sufixo em COMPOSE_PROJECT_NAME. Execute os blocos na mesma sessão. O preparo cria um .env local com permissões restritas e informa a porta. Não o sobrescreva nem o envie para o Git.

```sh
docker compose ls -a
docker volume ls
export COMPOSE_PROJECT_NAME=aici044demo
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

### 3. Mostrar mudança, reuso e explicações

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

No segundo comando o erro é esperado. Confira a falha na UI, quatro avaliações pendentes e o último relatório completo ainda em 1. Sem usar um shell que encerre a sessão no primeiro erro, prossiga com a retomada.

```sh
docker compose exec -T worker python -m aici.demo executar CUT 2 all
docker compose exec -T -e AICI_SCOPE=OP worker python -m aici.demo relatorio CUT OP
```

A origem simulada está indisponível. Como C1 já confirmou os dados, a retomada usa o banco, com zero novas leituras. Resultado esperado de duas oportunidades, três revisões, seis avaliações, zero pendências.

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

## Versão e reprodução

A origem técnica é a revisão local assinada `5e3d38d2fbe03e9365818f5f23f75d2d726c16b7`, árvore `5369d54b0d4188a6c058f75dea68a54b4ac5a1f4`. Este repositório inicia um histórico acadêmico independente. Na edição 044 o arquivo de procedência EX1 passou a apontar para a fonte de dados em vez do documento interno. Foi atualizado o hash de integridade em `aici/evaluate.py`. Como a identidade do avaliador e da extração depende dos bytes, use um volume próprio. Os 11 registros, 32 segmentos, fatos, regras e cenários continuam iguais. Os recibos anteriores se referem à revisão de origem.

O projeto é acadêmico. O apoio de IA incluiu programação, revisão e preparação da apresentação. O autor responde pelas decisões e pela revisão de entrega. O pipeline avalia critérios por regras. Os documentos históricos não atestam a situação atual de anúncios ou a probabilidade de contratação.

## Vídeo e acesso

A apresentação com narração do autor está em produção. O vídeo ainda não foi disponibilizado. Para examinar o fluxo agora, use as seções 1 a 4 e acompanhe os identificadores na interface local do Prefect. A seção 5 descreve uma demonstração automática opcional. O recibo histórico está disponível sem ativar a agenda.

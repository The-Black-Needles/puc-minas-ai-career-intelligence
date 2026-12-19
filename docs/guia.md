# De uma alteração à avaliação por perfil

Este guia apresenta a base técnica do AICI para comparar requisitos de oportunidades e evidências de perfis. O objetivo é produzir avaliações explicáveis e rastreáveis para revisão humana. Decisões sobre aprendizagem e trabalho também dependem da trajetória, dos recursos e das prioridades da pessoa; a demonstração abaixo usa perfis fictícios e dados históricos ou simulados.

Comece pelos dois registros de integração em [B](../data/sim/B.csv) e [C](../data/sim/C.csv). O mesmo título pertence a IDs distintos. Compare B com [A](../data/sim/A.csv) para encontrar a exigência que mudou. Esse é o ponto de partida da série SIM.

| Pergunta | Arquivo e decisão |
|---|---|
| Como o trabalho chega ao worker? | [register.py](../aici/register.py) registra o deployment. [demo.py](../aici/demo.py) solicita a execução e acompanha o UUID no Prefect. |
| O que realmente entrou? | [source.py](../aici/source.py) confere plano, SHA-256, contagem, formato e identidade. [flow.py](../aici/flow.py) registra a leitura na Bronze e aplica novas tentativas a erros transitórios. |
| O que deve mudar? | [store.py](../aici/store.py) e o [esquema](../db/001.sql) registram revisão e obrigações na transação C1. Um retorno ao mesmo texto em outra captura mantém a história da mudança. |
| Que evidências sustentam cada requisito? | [evaluate.py](../aici/evaluate.py) compara critérios e fatos conforme [concepts.py](../aici/concepts.py). Falta de evidência e contradição explícita têm sentidos diferentes. |
| E se uma etapa parar? | Em C2, gravar a avaliação e baixar a pendência é uma operação indivisível. C3 confere o conjunto antes de avançar o relatório. O cenário CUT mostra a retomada entre C1 e C2. |
| Como conferir? | Compare as execuções da seção 2 do README. O UUID muda, o total permanece em 22 e a repetição cria zero avaliações. Em SIM, observe os totais 2, 6 e 8. Em CUT, procure quatro pendências após a interrupção e zero após a retomada. |

## O que os registros permitem afirmar

A prova histórica do [monitor](monitor-043.json) contém uma execução automática. O horário local previsto foi 12h10 de 14/12/2026. O evento final e o recibo da aplicação usam o mesmo UUID. O resultado REPLAY é esperado para um lote conhecido. Uma execução manual com os mesmos dados não comprova o agendamento.

O relatório por perfil tem escopo deliberadamente limitado. A autenticação de usuários e a operação de um serviço comercial estão fora da demonstração.


"""Vocabulários fechados. As chaves são enunciados literais, sem identidade de pessoa ou vaga."""

# Um registro por oração declarada. Ausência de uma chave não representa uma negativa.
CLAIMS = {
    "Reside no Brasil, exige trabalho remoto, lê inglês B2 e declara não atingir C1":
        dict(residencia="Brasil", remoto=True, ingles_leitura=2, ingles_c1=False),
    "Reside no Brasil, exige trabalho remoto, lê inglês C1":
        dict(residencia="Brasil", remoto=True, ingles_leitura=3),
    "Reside no Brasil e aceita trabalho remoto ou híbrido na cidade fictícia do cenário":
        dict(residencia="Brasil", remoto=True),
    "Reside no Brasil, só aceita remoto integral a partir do Brasil":
        dict(residencia="Brasil", remoto=True),
    "Reside no Brasil e só aceita remoto integral a partir do Brasil":
        dict(residencia="Brasil", remoto=True),
    "Criou em laboratório uma API de reservas de biblioteca em Python, com SQL, testes e chamadas REST":
        dict(python=True, sql=True, rest=True),
    "No mesmo laboratório, construiu um agente que escolhe uma ferramenta e consulta disponibilidade":
        dict(agente_ferramenta=True),
    # Esta relação exige uma oração explícita, mesmo dentro do mesmo projeto.
    "Em Python, criei um agente que seleciona e chama uma ferramenta REST":
        dict(agente_ferramenta=True, rest=True, python=True, agente_rest_python=True),
    "Nunca integrei um agente a uma ferramenta REST em Python":
        dict(agente_rest_python=False),
    "Nunca operou agentes em produção": dict(agente_producao=0),
    "Não usou plataforma RPA": dict(rpa=False),
    "Mapeou aprovações e recebimentos em um ERP fictício de cooperativa, organizou cadastros e executou testes de aceite de compras":
        dict(erp_aceite=True, erp_mapeamento=True),
    "Em oficina simulada, usou um assistente de IA para propor categorias de material e conferiu cada resultado":
        dict(categorias_assistidas=True, revisao_manual=True),
    "Nunca construiu agentes": dict(agente_ferramenta=False),
    "Três anos profissionais de SQL e Python":
        dict(sql=True, python=True, python_meses=36, python_profissional=True),
    "Opera Prefect em trabalho remunerado há dois anos": dict(prefect_profissional=True),
    "Sem experiência profissional com Airflow e sem alemão":
        dict(airflow_profissional=False, alemao_c1=False),
    "Idioma e disponibilidade horária não informados": dict(idioma_ausente=True, horario_ausente=True),
    "Alemão e disponibilidade horária não informados": dict(alemao_ausente=True, horario_ausente=True),
    "Inglês B2": dict(ingles=2),
    "Disponível das 12h às 20h UTC": dict(janela_utc=(12, 20)),
    "Salário omitido é aceitável para triagem, devendo ser informado como lacuna":
        dict(exige_faixa=False),
    "Experiência profissional em operações": dict(operacoes=True),
    "SQL e Python em cursos, Airflow no laboratório acadêmico, zero ano profissional de orquestração e de engenharia de dados":
        dict(sql=True, python=True, airflow=True, orquestracao_profissional=False),
    "Exige conhecer a faixa antes de priorizar": dict(exige_faixa=True),
}

# Compilação em conceitos reutilizáveis. Um termo inédito nunca é ignorado.
PHRASES = {
    "Remote, US residents only": ("remoto", "residencia_eua"),
    "SQL required": ("sql",),
    "Campo Anywhere, texto Open to candidates based in North America":
        ("territorio_norte_america_nao_exclusivo",),
    "Demais condições ausentes": ("incompleto", "sem_salario"),
    "Conhecimento de SQL, inclusive acadêmico": ("sql",),
    "Sem salário publicado": ("sem_salario",),
    "Ao menos dois anos profissionais com Python": ("python_dois_anos",),
    "Rust desejável": ("rust",),
    "Experiência profissional em orquestração, por exemplo Airflow ou equivalente":
        ("orquestracao_equivalente",),
    "Prática de Airflow obrigatória, laboratório aceito": ("airflow",),
    "Quatro horas de sobreposição com 14h–19h UTC, inglês B2": ("janela_utc", "ingles"),
    "Alemão C1 obrigatório": ("alemao_c1",),
    "Análise de dados é diferencial": ("analise_dados",),
    "Mapear compras e conduzir aceite em ERP": ("erp_mapeamento", "erp_aceite"),
    "Desenvolvimento de IA é desejável": ("desenvolvimento_ia",),
    "É obrigatório construir agentes capazes de selecionar ferramentas": ("agente_ferramenta",),
    "Operar agentes em produção por 12 meses é obrigatório": ("agente_producao",),
    "Criar agente com ferramenta REST em Python": ("agente_ferramenta", "rest", "python", "agente_rest_python"),
    "Aceitam-se projetos didáticos": ("didatico",),
    "Homologar integração de pedidos no SAP MM": ("integracao_sap_mm",),
    "Prática em SAP MM obrigatória": ("sap_mm",),
    "Remote": ("remoto",),
    "Residents of Canada only": ("residencia_canada",),
    "REST APIs": ("rest",),
    "Conduzir reuniões de compras em inglês C1, obrigatório": ("ingles_reuniao_c1",),
    "Classificar materiais com assistente de IA e aprovar manualmente":
        ("categorias_assistidas", "revisao_manual"),
    "Aceita-se prática em oficina, sem código": ("oficina",),
    "Criar agente com ferramenta": ("agente_ferramenta",),
    "Aceita-se laboratório": ("laboratorio",),
    "Remoto no Brasil": ("remoto", "residencia_brasil"),
    "Operar agente em produção por 12 meses é obrigatório": ("agente_producao",),
    "Testar compras em ERP": ("erp_aceite",),
    "Aceita-se oficina": ("oficina",),
}

# A unidade de comparação é o mês na prática indicada, sem somar períodos.
MONTHS = {
    "contabilidade_5_anos": ("contabilidade", 60),
    "jd_edwards_pratica_5_anos": ("jd_edwards", 60),
    "juridico_interno_4_anos": ("juridico_interno", 48),
    "infra_aws_3_anos": ("infra_aws", 36),
    "desenvolvimento_profissional_1_2_anos": ("desenvolvimento_profissional", 12),
    "python_dois_anos": ("python_meses", 24),
    "agente_producao": ("agente_producao", 12),
}
TERRITORIES = {
    "residencia_brasil": ("Brasil",),
    "residencia_latam": ("Brasil", "LATAM"),
    "americas": ("Brasil", "LATAM", "Canadá", "EUA"),
    "residencia_eua": ("EUA",),
    "residencia_canada": ("Canadá",),
}
ALTERNATIVES = {
    "experiencia_marketing_ou_operacoes_marketing": ("marketing", "operacoes_marketing"),
    "engenharia_python_ou_typescript": ("engenharia_python", "engenharia_typescript"),
}
OPTIONAL = {"rust", "analise_dados", "desenvolvimento_ia"}
ACCEPTANCE = {"didatico", "laboratorio", "oficina"}
QUESTIONS = {
    "agente_rest_python": "Em qual projeto o agente usou uma ferramenta REST em Python? Como foi feita a chamada?",
    "horario_comercial_eua": "Quais são o fuso e a jornada integral exigidos nos EUA? Há disponibilidade para ambos?",
    "viagem_global_2_4_semanas": "As viagens internacionais de duas a quatro semanas anuais são obrigatórias e viáveis?",
    "fluxos_ia_usados_por_equipes": "Que agentes ou fluxos de IA foram entregues para uso efetivo de uma equipe?",
    "sql_forte_modelagem_warehouse": "Há prática avançada em SQL e modelagem no BigQuery ou em ambiente equivalente?",
    "portugues_cultura_brasil": "Há domínio cultural brasileiro em português no nível exigido?",
    "ingles_reuniao_c1": "Há inglês oral C1 para conduzir reuniões de compras?",
    "entrega_producao": "Que código foi entregue em produção?",
    "python_profissional": "Há experiência profissional em desenvolvimento Python?",
    "airflow": "Há prática com Airflow, mesmo em laboratório?",
    "sap_mm": "Há prática específica em SAP MM?",
    "integracao_sap_mm": "Há experiência homologando integração de pedidos no SAP MM?",
    "agente_ferramenta": "Há experiência construindo agentes que selecionam ferramentas?",
    "alemao_c1": "Há domínio de alemão C1?",
}

# Fatos próximos explicam a lacuna, mas não participam da prova do requisito.
LIMITS = {
    "airflow": ("airflow_profissional", "A negativa profissional não esclarece prática em laboratório."),
    "sap_mm": ("erp_aceite", "Testes em ERP genérico não comprovam prática em SAP MM."),
    "integracao_sap_mm": ("erp_aceite", "O aceite em ERP genérico não comprova integração em SAP MM."),
    "jd_edwards_pratica_5_anos": ("erp_aceite", "A experiência em ERP genérico não identifica JD Edwards."),
    "python_dois_anos": ("python", "O registro de Python não estabelece duração profissional."),
    "python_profissional": ("python", "O laboratório em Python não demonstra experiência profissional."),
    "desenvolvimento_profissional_1_2_anos": ("python", "A API de laboratório não demonstra tempo profissional."),
    "sql_avancado": ("sql", "O registro de SQL não especifica nível avançado."),
    "sql_forte_modelagem_warehouse": ("sql", "SQL em laboratório não demonstra domínio de modelagem em warehouse."),
    "engenharia_python_ou_typescript": ("python", "O projeto em Python não comprova engenharia avançada em nenhuma das alternativas."),
    "entrega_producao": ("rest", "A prática de laboratório não demonstra entrega em produção."),
    "agente_producao": ("agente_ferramenta", "Construir um agente e operá-lo em produção são atividades distintas."),
    "ingles_reuniao_c1": ("idioma_ausente", "O perfil não informa o idioma."),
    "janela_utc": ("horario_ausente", "O perfil não declara disponibilidade em UTC."),
    "alemao_c1": ("alemao_ausente", "O perfil não informa o domínio de alemão."),
}

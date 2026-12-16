# ============================================================================
# ARQUIVO: config.py (Versão 4.0 PNCF — Regularize Assessoria Rural)
# O QUE ESTE ARQUIVO FAZ:
#   Centraliza TODAS as configurações do Sistema Ágil de Cadastro, Análise e
#   Montagem de Projeto Técnico do Programa Nacional de Crédito Fundiário
#   (PNCF / Terra Brasil — MDA 2026), baseado na arquitetura Regularize v47.
# ============================================================================

EMPRESA = {
    'nome_fantasia': 'Regularize Assessoria Rural',
    'razao_social': 'Regularize Assessoria Rural Ltda.',
    'cnpj': '32.916.668/0001-70',
    'endereco_completo': 'Rua Marinho Carlos de Souza, 199, loja 1, Centro, Divino/MG',
    'telefones': '(35) 99911-4482 / (32) 99911-6790',
    'email': 'regularizesulmg@gmail.com',
    'email_matriz': 'regularizeassessoriarural@gmail.com',
    'sede_padrao': 'POÇOS DE CALDAS (MG)',
    'cidade_padrao': 'Poços de Caldas',
    'uf_padrao': 'MG',
    'registro_cet': '',
    'responsavel_tecnico_padrao': '',
    'crea_cfta_padrao': '',
}

ADMIN_MASTER_EMAILS = [
    'regularizesulmg@gmail.com',
]

ADMIN_EMAILS_PADRAO = list(ADMIN_MASTER_EMAILS)

SEDES_REGULARIZE = {
    'MATRIZ — DIVINO (MG)': {
        'rotulo': 'Matriz — Divino (MG)',
        'cidade_padrao': 'Divino',
        'uf': 'MG',
        'raio_km': 150,
    },
    'POÇOS DE CALDAS (MG)': {
        'rotulo': 'Poços de Caldas (MG)',
        'sede_padrao': 'POÇOS DE CALDAS (MG)',
    'cidade_padrao': 'Poços de Caldas',
        'uf': 'MG',
        'raio_km': 100,
    },
    'VARGINHA (MG)': {
        'rotulo': 'Varginha (MG)',
        'cidade_padrao': 'Varginha',
        'uf': 'MG',
        'raio_km': 100,
    },
}

# ============================================================================
# 1. REGRAS OFICIAIS DO PNCF (TERRA BRASIL — MDA / CONDIÇÕES VIGENTES 2026)
# ============================================================================
PARAMETROS_PNCF_2026 = {
    'teto_financiamento': 306044.77,
    'prazo_max_anos': 25,
    'carencia_max_meses': 36,
    'sib_min_pct': 10.0,
    'sib_max_pct': 50.0,
    'ater_teto_total': 20500.00,
    'ater_teto_projeto': 7000.00,
    'ater_teto_pat_5anos': 12500.00,
    'fmp_minima_padrao_ha': 2.0,
    'experiencia_min_anos': 5.0,
    'experiencia_janela_anos': 15,
    'experiencia_jovem_16_19_anos': 2.0,
    'cadunico_validade_dias': 730,
    'reserva_legal_min_pct_mg': 20.0,
}

LINHAS_PNCF_2026 = {
    'PNCF Social': {
        'nome_completo': 'PNCF Social (Combate à Pobreza Rural)',
        'renda_max': 30359.63,
        'patrimonio_max': 70000.00,
        'juros_aa': 0.5,
        'bonus_adimplencia_pct': 40.0,
        'abrangencia': 'Região Norte e municípios da área da SUDENE',
        'exige_norte_ou_sudene': True,
        'cadunico_obrigatorio': True,
        'idade_min': 16,
        'idade_max': 70,
        'observacao': 'Famílias inscritas no CadÚnico (validade 2 anos) na Região Norte e área da SUDENE.',
    },
    'PNCF Jovem': {
        'nome_completo': 'PNCF Jovem (Terra da Juventude)',
        'renda_max': 60719.26,
        'patrimonio_max': 140000.00,
        'juros_aa': 0.5,
        'bonus_adimplencia_pct': 40.0,
        'abrangencia': 'Todo o território nacional',
        'exige_norte_ou_sudene': False,
        'cadunico_obrigatorio': False,
        'idade_min': 16,
        'idade_max': 29,
        'observacao': 'Jovens de 16 a 29 anos e 11 meses (16-17 exige emancipação; 16-19 exige 2 anos na agricultura familiar ou escola técnica/CEFFA).',
    },
    'PNCF Mais': {
        'nome_completo': 'PNCF Mais (Agricultura Familiar Nacional)',
        'renda_max': 60719.26,
        'patrimonio_max': 140000.00,
        'juros_aa': 2.5,
        'bonus_adimplencia_pct': 20.0,
        'abrangencia': 'Todo o território nacional',
        'exige_norte_ou_sudene': False,
        'cadunico_obrigatorio': False,
        'idade_min': 16,
        'idade_max': 70,
        'observacao': 'Abrangência nacional para trabalhadores rurais e agricultores familiares sem terra ou com área insuficiente.',
    },
    'PNCF Empreendedor': {
        'nome_completo': 'PNCF Empreendedor',
        'renda_max': 327785.79,
        'patrimonio_max': 500000.00,
        'juros_aa': 4.0,
        'bonus_adimplencia_pct': 0.0,
        'abrangencia': 'Todo o território nacional',
        'exige_norte_ou_sudene': False,
        'cadunico_obrigatorio': False,
        'idade_min': 16,
        'idade_max': 70,
        'observacao': 'Abrangência nacional com maior limite de renda/patrimônio; sem bônus de adimplência.',
    },
}

ETAPAS_TRAMITACAO_PNCF = [
    '01. Pré-Enquadramento & Triagem Inicial',
    '02. Escolha & Avaliação Preliminar do Imóvel',
    '03. Organização & Validação Documental',
    '04. Elaboração do Projeto Técnico (SAT + SIB + PAT)',
    '05. Protocolo Digital — Gov.br (Obter Crédito Fundiário)',
    '06. Análise Estadual (UTE) & Vistoria',
    '07. Análise Federal (MDA / DGFUND)',
    '08. Análise Financeira & Contratação no Agente Financeiro',
    '09. Registro em Cartório, Garantia & Implantação ATER (5 anos)',
]

STATUS_DOSSIE_OPCOES = [
    'EM TRIAGEM',
    'PENDENTE DOCUMENTAÇÃO',
    'APTO PARA PROTOCOLO',
    'PROTOCOLADO (UTE/MDA)',
    'EM DILIGÊNCIA / EXIGÊNCIA',
    'APROVADO / EM CONTRATAÇÃO',
    'CONTRATADO / FINALIZADO',
    'INAPTO / ARQUIVADO',
]

AGENTES_FINANCEIROS_PNCF = [
    'BANCO DO BRASIL',
    'BANCO DO NORDESTE (BNB)',
    'BANCO DA AMAZÔNIA (BASA)',
    'CAIXA ECONÔMICA FEDERAL',
    'CRESOL',
    'SICOOB',
    'SICREDI',
    'OUTRO AGENTE CREDENCIADO',
]

ESTADOS_CIVIS = [
    'Solteiro(a)',
    'Casado(a)',
    'União Estável',
    'Divorciado(a)',
    'Viúvo(a)',
    'Separado(a) Judicialmente',
]

ESTADOS_NORTE = {'AC', 'AP', 'AM', 'PA', 'RO', 'RR', 'TO'}

MUNICIPIOS_SUDENE_MG = {
    'AGUA BOA', 'AGUAS VERMELHAS', 'ALMENARA', 'ANGELANDIA', 'ARACUAI', 'ARICANDUVA',
    'ATALEIA', 'AUGUSTO DE LIMA', 'BANDEIRA', 'BERILO', 'BERIZAL', 'BOCAIUVA',
    'BONITO DE MINAS', 'BOTUMIRIM', 'BRASILIA DE MINAS', 'BUENOPOLIS', 'BURITIZEIRO',
    'CACHOEIRA DE PAJE', 'CAMPO AZUL', 'CAPELINHA', 'CAPITAO ENEAS', 'CARAI', 'CARBONITA',
    'CARLOS CHAGAS', 'CATUJI', 'CATUTI', 'CHAPADA DO NORTE', 'CHAPADA GAUCHA',
    'CLARO DOS POCOES', 'COMERCINHO', 'CONEGO MARINHO', 'CORACAO DE JESUS', 'CORONEL MURTA',
    'COUTO DE MAGALHAES DE MINAS', 'CRISOLITA', 'CRISTALIA', 'CURRAL DE DENTRO', 'DATAS',
    'DIAMANTINA', 'DIVISA ALEGRE', 'DIVISOPOLIS', 'ENGENHEIRO NAVARRO', 'ESPINOSA',
    'FELICIO DOS SANTOS', 'FELISBURGO', 'FELIXLANDIA', 'FRANCISCO BADARO', 'FRANCISCO DUMONT',
    'FRANCISCO SA', 'FRANCISCOPOLIS', 'FRUTA DE LEITE', 'GAMELEIRAS', 'GLAUCILANDIA',
    'GOUVEIA', 'GRAO MOGOL', 'GUARACIAMA', 'IBIAI', 'IBIRACATU', 'ICARAI DE MINAS',
    'INDAIABIRA', 'ITACAMBIRA', 'ITACARAMBI', 'ITAIPE', 'ITAMARANDIBA', 'ITAOBIM',
    'ITINGA', 'JACINTO', 'JAIBA', 'JAMPRUCA', 'JANAUBA', 'JANUARIA', 'JAPONVAR',
    'JEQUITAI', 'JEQUITINHONHA', 'JOAIMA', 'JOAQUIM FELICIO', 'JORDANIA', 'JOSE GONCALVES DE MINAS',
    'JOSE RAYDAN', 'JOSENOPOLIS', 'JURAMENTO', 'JUVENILIA', 'LADAINHA', 'LAGOA DOS PATOS',
    'LASSANCE', 'LEME DO PRADO', 'LONTRA', 'LUISLANDIA', 'MACHACALIS', 'MALACACHETA',
    'MANGA', 'MATIAS CARDOSO', 'MATO VERDE', 'MEDINA', 'MINAS NOVAS', 'MIRABELA',
    'MIRAVANIA', 'MONJOLOS', 'MONTALVANIA', 'MONTE AZUL', 'MONTE FORMOSO', 'MONTES CLAROS',
    'NANUQUE', 'NINHEIRA', 'NOVA PORTEIRINHA', 'NOVO CRUZEIRO', 'NOVO ORIENTE DE MINAS',
    'NOVORIZONTE', 'OLHOS D AGUA', 'OURO VERDE DE MINAS', 'PADRE CARVALHO', 'PADRE PARAISO',
    'PAI PEDRO', 'PALMOPOLIS', 'PATIS', 'PAVAO', 'PEDRA AZUL', 'PEDRAS DE MARIA DA CRUZ',
    'PINTOPOLIS', 'PIRAPORA', 'PONTO CHIQUE', 'PONTO DOS VOLANTES', 'PORTEIRINHA',
    'POTE', 'PRESIDENTE JUSCELINO', 'PRESIDENTE KUBITSCHEK', 'RIACHO DOS MACHADOS',
    'RIO DO PRADO', 'RIO PARDO DE MINAS', 'RUBELITA', 'RUBIM', 'SALINAS', 'SALTO DA DIVISA',
    'SANTA CRUZ DE SALINAS', 'SANTA FE DE MINAS', 'SANTA HELENA DE MINAS', 'SANTA MARIA DO SUACUI',
    'SANTO ANTONIO DO JACINTO', 'SANTO ANTONIO DO RETIRO', 'SAO FRANCISCO', 'SAO GONCALO DO RIO PRETO',
    'SAO JOAO DA LAGOA', 'SAO JOAO DA PONTE', 'SAO JOAO DAS MISSOES', 'SAO JOAO DO PACUI',
    'SAO JOAO DO PARAISO', 'SAO JOSE DA SAFIRA', 'SAO JOSE DO DIVINO', 'SAO ROMAO',
    'SAO SEBASTIAO DO MARANHAO', 'SENADOR MODESTINO GONCALVES', 'SERRA DOS AIMORES',
    'SERRANOPOLIS DE MINAS', 'SERRO', 'SETUBINHA', 'TAIOBEIRAS', 'TEOFILO OTONI',
    'TURMALINA', 'UBAI', 'UMBURATIBA', 'URUCUIA', 'VARGEM GRANDE DO RIO PARDO',
    'VARZELANDIA', 'VERDELANDIA', 'VEREDINHA', 'VIRGEM DA LAPA',
}

# ============================================================================
# 2. CATÁLOGO OFICIAL DE DOCUMENTOS PNCF (4 GRUPOS — 33 DOCUMENTOS)
# ============================================================================
GRUPOS_DOCS_PNCF = {
    'BENEFICIARIO': '1. Beneficiário (Titular e Cônjuge)',
    'VENDEDOR': '2. Vendedor (PF ou PJ)',
    'IMOVEL': '3. Imóvel Rural (Registro, Fiscal e Ambiental)',
    'PROJETO_ATER_UTE': '4. Projeto Técnico, ATER, CMDRS & UTE',
}

CATALOGO_DOCS_PNCF = {
    # GRUPO 1: BENEFICIÁRIO
    'RG e CPF do Beneficiário (e Cônjuge)': {
        'grupo': 'BENEFICIARIO', 'ordem': 1, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Conferir legibilidade, data de nascimento (18-70 geral; 16-29 Jovem; 16-17 exige emancipação) e CPF regular.',
    },
    'Comprovante de Estado Civil (Nascimento/Casamento/União Estável/Divórcio)': {
        'grupo': 'BENEFICIARIO', 'ordem': 2, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Se casado ou união estável, exige documentação completa do cônjuge/companheiro(a).',
    },
    'Comprovante de Residência Atualizado': {
        'grupo': 'BENEFICIARIO', 'ordem': 3, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 90,
        'dica': 'Conta recente (até 90 dias) ou declaração de residência rural.',
    },
    'Extrato CNIS — Vínculos e Remunerações (Gov.br — Titular e Cônjuge)': {
        'grupo': 'BENEFICIARIO', 'ordem': 4, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 90,
        'dica': 'Manual 2026 (item 7.11.2): se constar auxílio-doença no período de apuração da renda, exige documento do INSS atestando a doença.',
    },
    'Carteira de Trabalho — CTPS Digital ou Física (Titular e Cônjuge)': {
        'grupo': 'BENEFICIARIO', 'ordem': 5, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Verificação de renda, vínculos empregatícios e experiência rural.',
    },
    'Certidão de Quitação Eleitoral — TRE (Titular e Cônjuge)': {
        'grupo': 'BENEFICIARIO', 'ordem': 6, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Emitida pelo TSE/TRE (titular e cônjuge).',
    },
    'Comprovante do CadÚnico (Obrigatório PNCF Social)': {
        'grupo': 'BENEFICIARIO', 'ordem': 7, 'obrigatorio': False, 'condicao': 'social_only', 'validade_dias': 730,
        'dica': 'Obrigatório para PNCF Social (cadunico.dataprev.gov.br). Validade de 2 anos (Manual 2026 item 7.9).',
    },
    'Comprovação de Experiência Rural (STTR + Ficha de Filiação / EMATER / Notas / Contratos)': {
        'grupo': 'BENEFICIARIO', 'ordem': 8, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Mín. 5 anos nos últimos 15 anos (ou 2 anos para jovens 16-19). Declaração STTR exige ficha de filiação anexa.',
    },
    'Declaração e Comprovantes de Renda e Patrimônio (IRPF / Recibos / Declaração)': {
        'grupo': 'BENEFICIARIO', 'ordem': 9, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 365,
        'dica': 'Aferição da renda bruta familiar anual e patrimônio (casa de moradia e cota de herança excluídas).',
    },
    'Autodeclaração PNCF e Formulários Oficiais MDA': {
        'grupo': 'BENEFICIARIO', 'ordem': 10, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Não ter sido beneficiário de reforma agrária/PNCF, não possuir área >= FMP e sem cargo público incompatível.',
    },
    'Declaração de Consulta ao SICOR / BACEN (Modelo MDA)': {
        'grupo': 'BENEFICIARIO', 'ordem': 11, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 90,
        'dica': 'Exigência explícita do Manual do Analista do PNCF 2026 no modelo oficial do MDA.',
    },
    'CAF / DAP Ativa (Opcional — Complementar)': {
        'grupo': 'BENEFICIARIO', 'ordem': 12, 'obrigatorio': False, 'condicao': 'opcional', 'validade_dias': 730,
        'dica': 'Opcional no PNCF, mas fortalece comprovação de agricultura familiar e experiência rural.',
    },
    'Comprovante de Conta / Atualização Cadastral no Agente Financeiro': {
        'grupo': 'BENEFICIARIO', 'ordem': 13, 'obrigatorio': False, 'condicao': 'contratacao', 'validade_dias': 180,
        'dica': 'Conta e cadastro atualizado no Banco do Brasil, BNB, BASA ou cooperativa habilitada.',
    },
    # GRUPO 2: VENDEDOR
    'Declaração de Intenção de Venda Assinada pelo Vendedor (e Cônjuge)': {
        'grupo': 'VENDEDOR', 'ordem': 1, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Identificação completa do imóvel, matrícula, área, valor negociado, validade e assinaturas.',
    },
    'RG e CPF do Vendedor e Cônjuge (ou Sócios/Representantes se PJ)': {
        'grupo': 'VENDEDOR', 'ordem': 2, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Titularidade deve coincidir exatamente com a matrícula do imóvel.',
    },
    'Comprovante de Estado Civil do Vendedor (PF) ou Contrato Social + CNPJ (PJ)': {
        'grupo': 'VENDEDOR', 'ordem': 3, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'PF: certidão atualizada (inventário se espólio). PJ: contrato social consolidado + cartão CNPJ.',
    },
    'Comprovante de Residência / Endereço do Vendedor': {
        'grupo': 'VENDEDOR', 'ordem': 4, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 90,
        'dica': 'Define a comarca de emissão das certidões cíveis do vendedor.',
    },
    'CND Federal e Dívida Ativa da União do Vendedor (RFB/PGFN)': {
        'grupo': 'VENDEDOR', 'ordem': 5, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Negativa ou Positiva com Efeitos de Negativa vigente.',
    },
    'Certidão de Regularidade do FGTS — CRF Caixa (Vendedor)': {
        'grupo': 'VENDEDOR', 'ordem': 6, 'obrigatorio': False, 'condicao': 'pj_ou_empregador', 'validade_dias': 30,
        'dica': 'Obrigatória para vendedor PJ ou PF empregador rural (validade 30 dias).',
    },
    'CND Estadual e Municipal do Vendedor': {
        'grupo': 'VENDEDOR', 'ordem': 7, 'obrigatorio': False, 'condicao': 'pj_obrigatorio', 'validade_dias': 90,
        'dica': 'Obrigatória para vendedor PJ e recomendada para PF.',
    },
    'Certidões Negativas de Ações Cíveis, Pessoais e Reipersecutórias (Vendedor e Cônjuge)': {
        'grupo': 'VENDEDOR', 'ordem': 8, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 90,
        'dica': 'Fórum do domicílio do vendedor E da comarca do imóvel (se diferentes).',
    },
    # GRUPO 3: IMÓVEL RURAL
    'Matrícula Atualizada / Certidão de Inteiro Teor do Imóvel': {
        'grupo': 'IMOVEL', 'ordem': 1, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 30,
        'dica': 'Titularidade do vendedor, área >= FMP (mín. 2 ha) e verificar se não há cláusula impeditiva.',
    },
    'Certidão de Ônus Reais, Gravames e Ações Reais e Reipersecutórias': {
        'grupo': 'IMOVEL', 'ordem': 2, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 30,
        'dica': 'Imóvel livre de hipotecas, penhoras ou indisponibilidades impeditivas.',
    },
    'Certidão Vintenária (Cadeia Dominial de 20 Anos)': {
        'grupo': 'IMOVEL', 'ordem': 3, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 90,
        'dica': 'Cadeia dominial ininterrupta de 20 anos emitida pelo CRI.',
    },
    'CCIR Atualizado e Quitado (INCRA)': {
        'grupo': 'IMOVEL', 'ordem': 4, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 365,
        'dica': 'Manual 2026: verificar quitação da taxa cadastral, área e nome do vendedor.',
    },
    'Certidão de Regularidade Fiscal do Imóvel Rural (CND ITR / CIB)': {
        'grupo': 'IMOVEL', 'ordem': 5, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Emitida pela RFB para o NIRF/CIB do imóvel dentro da validade.',
    },
    'CAR — Recibo de Inscrição E Demonstrativo de Situação': {
        'grupo': 'IMOVEL', 'ordem': 6, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Manual 2026 exige TANTO o Recibo quanto o Demonstrativo do CAR; checar status Ativo e Reserva Legal.',
    },
    'Relatório Agro Brasil + Sustentável (RASOE / Conformidade Ambiental)': {
        'grupo': 'IMOVEL', 'ordem': 7, 'obrigatorio': False, 'condicao': 'recomendado', 'validade_dias': 90,
        'dica': 'Checa alertas de desmatamento (Manual 2026 exige ASV se houver alerta) e embargos IBAMA/ICMBio.',
    },
    'Peças Técnicas Georreferenciadas (Planta + Memorial UTM SIRGAS 2000 + ART + SIGEF)': {
        'grupo': 'IMOVEL', 'ordem': 8, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Planta e memorial em coordenadas UTM / SIRGAS 2000 + ART do técnico (+ SIGEF quando exigido).',
    },
    'Laudo de Avaliação do Imóvel Rural + ART do Laudo': {
        'grupo': 'IMOVEL', 'ordem': 9, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Comprova valor compatível com mercado / referencial regional de terras (PPR).',
    },
    # GRUPO 4: PROJETO TÉCNICO, ATER & UTE
    'Projeto Técnico de Financiamento PNCF (SAT + SIB + Fluxo de Caixa) + ART/TRT': {
        'grupo': 'PROJETO_ATER_UTE', 'ordem': 1, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Demonstra uso do solo, culturas, viabilidade econômica, capacidade de pagamento e SIB entre 10% e 50%.',
    },
    'Certificado CET + Plano de Assistência Técnica (PAT 5 anos) + Contrato ATER': {
        'grupo': 'PROJETO_ATER_UTE', 'ordem': 2, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': None,
        'dica': 'Entidade/técnico ativo no CET; ATER até R$ 20.500 (R$ 7.000 projeto + R$ 12.500 PAT — Res. nº 1/2025).',
    },
    'Parecer ou Ata do CMDRS (Conselho Municipal de Desenvolvimento Rural Sustentável)': {
        'grupo': 'PROJETO_ATER_UTE', 'ordem': 3, 'obrigatorio': True, 'condicao': 'sempre', 'validade_dias': 180,
        'dica': 'Aprovação/ciência do CMDRS do município do imóvel.',
    },
    'Comprovante de Protocolo Gov.br (Obter Crédito Fundiário) / PRONAF A': {
        'grupo': 'PROJETO_ATER_UTE', 'ordem': 4, 'obrigatorio': False, 'condicao': 'protocolo', 'validade_dias': None,
        'dica': 'Protocolo digital na plataforma Gov.br após conferência completa do dossiê.',
    },
}

# ============================================================================
# 3. PERFIS DE ACESSO E CONFIGURAÇÕES DO SISTEMA
# ============================================================================
CONFIG_SISTEMA_PADRAO = {
    'auto_save_padrao': True,
    'modo_manutencao': False,
    'mensagem_manutencao': 'Sistema PNCF em manutenção programada pela administração.',
    'aviso_equipe': '',
    'restringir_dados_por_unidade': True,
    'teto_financiamento': 306044.77,
    'ater_teto_total': 20500.00,
    'sib_min_pct': 10.0,
    'sib_max_pct': 50.0,
}

PERMISSOES_DESCRICAO = {
    'criar_editar_dossie': 'Criar e editar dossiês PNCF, beneficiários, imóveis e projeto técnico',
    'analisar_documentos': 'Subir documentos, executar análise IA e alterar status de conferência',
    'gerar_pdf_zip': 'Gerar PDFs P&B oficiais, Excel do Projeto Técnico e ZIP Obter Crédito',
    'ver_historico_todos': 'Visualizar dossiês de toda a equipe da unidade no Histórico',
    'excluir_dossie': 'Excluir dossiês cadastrados no banco de dados',
    'exportar_excel': 'Exportar carteira de dossiês PNCF para Excel (.xlsx)',
    'gerenciar_usuarios': 'Gerenciar usuários operacionais na Aba 6 (Admin)',
}

PERFIS_AUTORIZACAO = {
    'ADMIN': {
        'rotulo': 'Administrador Operacional (Todas as unidades e gestão de equipe)',
        'permissoes': {k: True for k in PERMISSOES_DESCRICAO},
    },
    'SUPERVISOR': {
        'rotulo': 'Supervisor / Coordenador Técnico ATER (Tudo na sua unidade)',
        'permissoes': {
            'criar_editar_dossie': True,
            'analisar_documentos': True,
            'gerar_pdf_zip': True,
            'ver_historico_todos': True,
            'excluir_dossie': False,
            'exportar_excel': True,
            'gerenciar_usuarios': False,
        },
    },
    'ATENDENTE': {
        'rotulo': 'Analista / Técnico PNCF (Cria dossiês, monta projetos, analisa docs e gera PDFs)',
        'permissoes': {
            'criar_editar_dossie': True,
            'analisar_documentos': True,
            'gerar_pdf_zip': True,
            'ver_historico_todos': False,
            'excluir_dossie': False,
            'exportar_excel': False,
            'gerenciar_usuarios': False,
        },
    },
    'CONSULTA': {
        'rotulo': 'Somente Consulta / Impressão',
        'permissoes': {
            'criar_editar_dossie': False,
            'analisar_documentos': False,
            'gerar_pdf_zip': True,
            'ver_historico_todos': True,
            'excluir_dossie': False,
            'exportar_excel': False,
            'gerenciar_usuarios': False,
        },
    },
}

CULTURAS_MG = [
    'ABACATE',
    'ALHO',
    'APICULTURA',
    'AVICULTURA',
    'BANANA',
    'BATATA',
    'CAFÉ ARÁBICA',
    'CAFÉ CONILON',
    'CANA-DE-AÇÚCAR',
    'CEBOLA',
    'CENOURA',
    'EUCALIPTO / SILVICULTURA',
    'FEIJÃO',
    'HORTIFRUTIGRANJEIRO (OLERICULTURA)',
    'LARANJA / CITROS',
    'MANDIOCA',
    'MANGA',
    'MARACUJÁ',
    'MILHO (GRÃO / SILAGEM)',
    'MORANGO',
    'OVINOCAPRINOCULTURA',
    'PASTAGEM / FORRAGEIRAS',
    'PECUÁRIA DE CORTE',
    'PECUÁRIA LEITEIRA',
    'PISCICULTURA',
    'SOJA',
    'SORGO',
    'SUINOCULTURA',
    'TOMATE',
    'TRIGO',
    'UVA',
    'OUTRA CULTURA / ATIVIDADE',
]

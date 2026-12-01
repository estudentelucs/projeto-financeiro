from decimal import Decimal
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from core.models import (
    Fornecedor, Cliente, Faturado,
    TipoDespesa, TipoReceita,
    ContasPagar, ContasReceber, Parcela
)


class Command(BaseCommand):
    help = 'Popula o banco de dados com 100 registros completos e distintos de cada entidade via bulk_create de alta performance.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE('Iniciando povoamento de 100 dados completos por entidade...'))

        with transaction.atomic():
            # Limpar dados operacionais prévios para recriação limpa
            Parcela.objects.all().delete()
            ContasPagar.objects.all().delete()
            ContasReceber.objects.all().delete()
            Fornecedor.objects.all().delete()
            Cliente.objects.all().delete()
            Faturado.objects.all().delete()

            # 1. Tipos de Receita
            receitas_base = [
                ('Venda de Soja em Grão', 'Receita proveniente da comercialização de soja a granel para tradings e cooperativas'),
                ('Venda de Milho Safrinha', 'Comercialização de milho em grão colhido na segunda safra'),
                ('Venda de Algodão em Pluma', 'Receita da venda de fardos de algodão beneficiado'),
                ('Venda de Sorgo Granífero', 'Venda de sorgo para fábricas de ração e nutrição animal'),
                ('Venda de Feijão Irrigado', 'Venda de feijão carioca e preto produzido sob pivô central'),
                ('Venda de Trigo em Grão', 'Comercialização de safra de inverno de trigo para moinhos'),
                ('Venda de Cana-de-Açúcar', 'Fornecimento de biomassa de cana para usinas sucroalcooleiras'),
                ('Venda de Café Arábica', 'Comercialização de café especial e bica corrida beneficiado'),
                ('Venda de Silagem de Milho', 'Venda de silagem pronta para confinamentos de gado de corte e leite'),
                ('Venda de Bovinos de Corte (Gado Gordo)', 'Receita do abate de novilhos precoces e bois gordos'),
                ('Venda de Bezerros Desmamados', 'Receita do ciclo de cria e recria da pecuária bovina'),
                ('Venda de Leite Cru Resfriado', 'Fornecimento diário de leite resfriado para laticínios'),
                ('Venda de Matrizes e Touros PO', 'Comercialização de reprodutores e fêmeas registradas PO'),
                ('Prestação de Serviços de Colheita', 'Serviço terceirizado de colheita com colheitadeiras modernas'),
                ('Prestação de Serviços de Pulverização', 'Serviço de aplicação aérea ou terrestre de defensivos'),
                ('Prestação de Serviços de Plantio Direto', 'Serviço de semeadura de precisão com tratores e plantadeiras'),
                ('Arrendamento Rural Recebido', 'Receita de aluguel de áreas de pastagem e terras agricultáveis'),
                ('Aluguel de Maquinário Agrícola', 'Locação de tratores, pás carregadeiras e implementos rurais'),
                ('Restituição e Crédito de ICMS/PIS/COFINS', 'Ressarcimento tributário estadual e federal de insumos'),
                ('Rendimentos de Aplicações Financeiras', 'Ganhos financeiros sobre aplicações e títulos do agronegócio (CRA/LCA)')
            ]

            tipos_receita_objs = []
            for nome_rec, desc_rec in receitas_base:
                obj, _ = TipoReceita.objects.get_or_create(
                    nome=nome_rec,
                    defaults={'descricao': desc_rec, 'ativo': True}
                )
                tipos_receita_objs.append(obj)

            tipos_despesa_objs = list(TipoDespesa.objects.filter(ativo=True))
            if not tipos_despesa_objs:
                self.stdout.write(self.style.WARNING('Nenhum TipoDespesa encontrado. Execute: python manage.py seed_despesas'))
                return

            cidades = [
                ('Rio Verde', 'GO', '75900-000'),
                ('Jataí', 'GO', '75800-000'),
                ('Montividiu', 'GO', '75915-000'),
                ('Santa Helena de Goiás', 'GO', '75920-000'),
                ('Goiânia', 'GO', '74000-000'),
                ('Acreúna', 'GO', '75960-000'),
                ('Quirinópolis', 'GO', '75860-000'),
                ('Mineiros', 'GO', '75830-000'),
                ('Itumbiara', 'GO', '75500-000'),
                ('Cristalina', 'GO', '73850-000'),
                ('Chapadão do Céu', 'GO', '75828-000'),
                ('Uberlândia', 'MG', '38400-000')
            ]

            # 2. 100 FORNECEDORES
            segmentos_fornec = [
                'Agropecuária', 'Fertilizantes', 'Sementes', 'Tratores & Máquinas',
                'Combustíveis & Lubrificantes', 'Peças Agrícolas', 'BioDefensivos',
                'Implementos', 'Nutrição Animal', 'Materiais de Construção',
                'Engenharia Rural', 'Transportes & Logística', 'Pneus & Borracharia',
                'Consultoria Agronômica', 'Sistemas de Irrigação', 'Eletro Peças',
                'Corretora de Grãos', 'Aviação Agrícola', 'Cercas & Mourões', 'Seguros Rurais'
            ]
            sufixos_empresa = ['Ltda', 'S/A', 'Comércio e Indústria', 'Eireli', 'Distribuidora', 'Agroindustrial']
            nomes_proprios = [
                'Santa Helena', 'Boa Vista', 'Cerrado Vivo', 'São Cristóvão', 'Progresso',
                'Terra Fértil', 'Bandeirantes', 'Pioneira', 'Alvorada', 'Esperança',
                'Vale Verde', 'Agroeste', 'Triângulo', 'Planalto Central', 'Horizonte',
                'União Agro', 'AgroSul', 'Rio Bonito', 'Campos Dourados', 'Nova Era'
            ]

            fornecedores_lista = []
            for i in range(1, 101):
                seg = segmentos_fornec[i % len(segmentos_fornec)]
                nom = nomes_proprios[(i * 3) % len(nomes_proprios)]
                suf = sufixos_empresa[i % len(sufixos_empresa)]
                cid, uf, cep = cidades[i % len(cidades)]

                razao = f"{nom} {seg} {suf} - Unidade {i:02d}"
                fantasia = f"{nom} {seg}"
                cnpj = f"{(12 + i):02d}.{((345 + i * 7) % 900 + 100):03d}.{((678 + i * 13) % 900 + 100):03d}/0001-{(i % 89 + 10):02d}"
                email = f"contato{i}@{fantasia.lower().replace(' ', '').replace('&', '').replace('/', '')}.com.br"
                telefone = f"(64) 36{(10 + i % 89):02d}-{(4000 + i * 17):04d}"
                endereco = f"Av. Presidente Vargas, nº {100 + i * 15}, Setor Agroindustrial, {cid} - {uf}, CEP {cep}"

                fornecedores_lista.append(Fornecedor(
                    razao_social=razao,
                    nome_fantasia=fantasia,
                    cnpj=cnpj,
                    email=email,
                    telefone=telefone,
                    endereco=endereco,
                    ativo=True
                ))

            fornecedores_objs = Fornecedor.objects.bulk_create(fornecedores_lista)
            self.stdout.write(f"- Fornecedores criados: {len(fornecedores_objs)}")

            # 3. 100 CLIENTES
            prefixos_clientes = [
                'Fazenda', 'Sítio', 'Agropecuária', 'Cooperativa', 'Grupo',
                'Estância', 'Recanto', 'Cerealista', 'Exportadora', 'Tradings'
            ]
            nomes_fazendas = [
                'Primavera', 'Morro Alto', 'Boa Esperança', 'Bela Vista', 'Capão Redondo',
                'Buriti Alegre', 'Santa Luzia', 'Gameleira', 'Serra Dourada', 'Paraíso',
                'Água Limpa', 'Três Barras', 'Figueira', 'Canavial', 'Palmeiras',
                'Ouro Verde', 'São Jorge', 'Paineiras', 'Ponte Alta', 'Estrela do Sul'
            ]

            clientes_lista = []
            for i in range(1, 101):
                pref = prefixos_clientes[i % len(prefixos_clientes)]
                nom = nomes_fazendas[(i * 2) % len(nomes_fazendas)]
                cid, uf, cep = cidades[(i * 3) % len(cidades)]

                nome_cliente = f"{pref} {nom} - Lote {i:03d}"
                cnpj_cli = f"{(40 + i):02d}.{((111 + i * 11) % 900 + 100):03d}.{((222 + i * 17) % 900 + 100):03d}/0001-{(i % 88 + 11):02d}"
                email = f"financeiro@{pref.lower()}{nom.lower().replace(' ', '')}{i}.com.br"
                telefone = f"(64) 36{(20 + i % 70):02d}-{(5000 + i * 13):04d}"
                endereco = f"Rodovia GO-174, Km {i * 2 + 5}, Zona Rural, {cid} - {uf}"

                clientes_lista.append(Cliente(
                    nome_completo=nome_cliente,
                    cnpj=cnpj_cli,
                    email=email,
                    telefone=telefone,
                    endereco=endereco,
                    ativo=True
                ))

            clientes_objs = Cliente.objects.bulk_create(clientes_lista)
            self.stdout.write(f"- Clientes criados: {len(clientes_objs)}")

            # 4. 100 FATURADOS
            primeiros_nomes = [
                'Lucas', 'José', 'Antônio', 'Carlos', 'Mariana', 'Fernando', 'João', 'Paulo',
                'Marcos', 'Rafael', 'Ana Paula', 'Juliana', 'Rodrigo', 'Marcelo', 'Eduardo',
                'Beatriz', 'Camila', 'Gabriel', 'Gustavo', 'Ricardo', 'Vinícius', 'Thiago'
            ]
            sobrenomes = [
                'Nunes da Silva', 'Ferreira Mendes', 'Oliveira Santos', 'Pereira Lima',
                'Almeida Rodrigues', 'Souza Guimarães', 'Carvalho de Paula', 'Barbosa Costa',
                'Ribeiro de Castro', 'Vieira Albuquerque', 'Cardoso Moreira', 'Martins Peixoto',
                'Gomes Nogueira', 'Teixeira de Andrade', 'Araújo Fontes', 'Dias Cavalcanti'
            ]

            faturados_lista = []
            for i in range(1, 101):
                p_nome = primeiros_nomes[i % len(primeiros_nomes)]
                s_nome = sobrenomes[(i * 3) % len(sobrenomes)]
                nome_fat = f"{p_nome} {s_nome} #{i:02d}"
                cid, uf, cep = cidades[(i * 2) % len(cidades)]

                cpf = f"{(100 + i):03d}.{((200 + i * 7) % 900 + 100):03d}.{((300 + i * 13) % 900 + 100):03d}-{(i % 89 + 10):02d}"
                email = f"{p_nome.lower().replace(' ', '')}.{i}@produtorrural.agr.br"
                telefone = f"(64) 999{(10 + i % 89):02d}-{(1000 + i * 29):04d}"
                endereco = f"Rua das Acácias, nº {50 + i * 10}, Bairro Solar do Agreste, {cid} - {uf}"

                faturados_lista.append(Faturado(
                    nome_completo=nome_fat,
                    cpf=cpf,
                    email=email,
                    telefone=telefone,
                    endereco=endereco,
                    ativo=True
                ))

            faturados_objs = Faturado.objects.bulk_create(faturados_lista)
            self.stdout.write(f"- Faturados criados: {len(faturados_objs)}")

            # 5. 100 CONTAS A PAGAR
            produtos_catalogo = [
                ("Compra de 50 toneladas de Fertilizante Fosfatado NPK 04-30-10 para plantio de soja de verão.", 185000.00, "Insumos Agrícolas"),
                ("300 sacos de Sementes de Soja certificada tratada com fungicida e inoculante.", 94500.00, "Insumos Agrícolas"),
                ("Aquisição de 400 litros de Defensivo Agrícola Herbicida Glifosato concentrado.", 32800.00, "Insumos Agrícolas"),
                ("200 sacas de Semente de Milho Híbrido com tecnologia biotecnológica resistente a lagartas.", 142000.00, "Insumos Agrícolas"),
                ("60 toneladas de Calcário Dolomítico para correção de acidez de solo com frete incluso.", 18600.00, "Insumos Agrícolas"),
                ("150 litros de Fungicida Sistêmico para controle de ferrugem asiática em lavoura de soja.", 48900.00, "Insumos Agrícolas"),
                ("Aquisição de 10.000 litros de Óleo Diesel S-10 a granel para frotas de tratores e colheitadeiras.", 59800.00, "Manutenção e Operação"),
                ("Peças de reposição: 6 filtros de óleo, 4 correias dentadas e 12 bicos injetores para Trator John Deere.", 14250.00, "Manutenção e Operação"),
                ("Kit de 4 Pneus Agrícolas de alta tração medida 710/70R38 para pulverizador autopropelido.", 42000.00, "Manutenção e Operação"),
                ("Serviço especializado de manutenção preventiva e retífica de motor diesel de colheitadeira de grãos.", 26500.00, "Manutenção e Operação"),
                ("Lote com 20 tambores de 20 litros de Óleo Lubrificante SAE 15W40 para máquinas agrícolas.", 11800.00, "Manutenção e Operação"),
                ("Jogo de ferramentas manuais profissionais, torquímetro de precisão e engraxadeira pneumática.", 6450.00, "Manutenção e Operação"),
                ("Contratação de frete rodoviário para transporte de 600 toneladas de grãos até o Porto Seco.", 38400.00, "Serviços Operacionais"),
                ("Serviço terceirizado de colheita mecanizada de 300 hectares de milho safrinha com 2 colheitadeiras.", 63000.00, "Serviços Operacionais"),
                ("Serviço de secagem, padronização e armazenagem de 10.000 sacas de grãos em armazém geral.", 29500.00, "Serviços Operacionais"),
                ("Serviço de aplicação aérea de fungicida via aviação agrícola cobrindo área de 450 hectares.", 22500.00, "Serviços Operacionais"),
                ("Fatura de energia elétrica de alta tensão para acionamento de sistema de 4 pivôs centrais de irrigação.", 45800.00, "Infraestrutura e Utilidades"),
                ("Aquisição de materiais para reforma de curral e barracão: 80 mourões de eucalipto e 15 rolos de arame.", 16400.00, "Infraestrutura e Utilidades"),
                ("Contrato de locação e arrendamento de 150 hectares de terra para plantio safra 2026/2027.", 112500.00, "Infraestrutura e Utilidades"),
                ("Materiais hidráulicos: tubos de PVC 150mm, conexões e registros de alta pressão para adutora de irrigação.", 19700.00, "Infraestrutura e Utilidades"),
                ("Contratação de mão de obra temporária especializada para manejo e condução de safra de grãos.", 28000.00, "Recursos Humanos"),
                ("Pagamento de folha de salários e encargos trabalhistas de operadores de máquinas agrícolas e capatazes.", 54000.00, "Recursos Humanos"),
                ("Honorários contábeis e assessoria tributária rural especializada em livro caixa e declaração ITR.", 8500.00, "Administrativas"),
                ("Tarifas e despesas bancárias de emissão de Cédulas de Produto Rural (CPR) e custódia financeira.", 4350.00, "Administrativas"),
                ("Contratação de seguro agrícola multirrisco para cobertura de granizo, geada e seca em 800 hectares.", 78000.00, "Seguros e Proteção"),
                ("Apólice de seguro contra sinistros e acidentes para frota de 5 caminhões basculantes e 4 tratores.", 31200.00, "Seguros e Proteção"),
                ("Pagamento do Imposto Territorial Rural (ITR) e taxas de certidão cadastral INCRA-CCIR exercício 2026.", 12400.00, "Impostos e Taxas"),
                ("Aquisição de Grade Aradora Pesada 28 discos com controle remoto para preparo profundo de solo.", 125000.00, "Investimentos"),
                ("Aquisição de Caminhonete 4x4 Diesel cabine dupla para fiscalização e deslocamento técnico nas lavouras.", 248000.00, "Investimentos"),
                ("Instalação de Usina Fotovoltaica Solar de 75 kWp para autogeração de energia limpa na sede da fazenda.", 195000.00, "Investimentos")
            ]

            data_base = date(2026, 6, 1)
            contas_pagar_lista = []
            relacoes_despesa = []

            for i in range(1, 101):
                prod_desc, val_base, cat_nome = produtos_catalogo[(i - 1) % len(produtos_catalogo)]
                variacao = Decimal(str(round(1 + ((i * 17) % 35) / 100.0, 2)))
                valor_total = (Decimal(str(val_base)) * variacao).quantize(Decimal('0.01'))

                fornecedor = fornecedores_objs[i - 1]
                faturado = faturados_objs[i - 1]
                data_emissao = data_base + timedelta(days=(i * 2) % 170)
                num_nf = f"NF-{(2026000 + i)}"

                conta_p = ContasPagar(
                    fornecedor=fornecedor,
                    faturado=faturado,
                    numero_nota_fiscal=num_nf,
                    data_emissao=data_emissao,
                    descricao_produtos=f"{prod_desc} (Lote / Registro de Operação #{i:03d})",
                    valor_total=valor_total,
                    observacoes=f"Registro automático faturado para {faturado.nome_completo}.",
                    ativo=True
                )
                contas_pagar_lista.append((conta_p, cat_nome))

            contas_p_criadas = ContasPagar.objects.bulk_create([cp[0] for cp in contas_pagar_lista])
            self.stdout.write(f"- Contas a Pagar criadas: {len(contas_p_criadas)}")

            # Associar tipos de despesa via ManyToMany Through
            CpTipoDespesaThrough = ContasPagar.tipos_despesa.through
            through_cp_list = []
            parcelas_cp_lista = []

            for idx, conta_p in enumerate(contas_p_criadas):
                cat_nome = contas_pagar_lista[idx][1]
                desp_match = [d for d in tipos_despesa_objs if cat_nome.lower() in d.categoria.lower()]
                if not desp_match:
                    desp_match = [tipos_despesa_objs[idx % len(tipos_despesa_objs)]]

                for d in desp_match[:2]:
                    through_cp_list.append(CpTipoDespesaThrough(contaspagar_id=conta_p.id, tipodespesa_id=d.id))

                # Parcelas
                qtd_parcelas = 1 if (idx + 1) % 3 == 0 else (2 if (idx + 1) % 3 == 1 else 3)
                valor_parcela = (conta_p.valor_total / Decimal(str(qtd_parcelas))).quantize(Decimal('0.01'))
                diferenca = conta_p.valor_total - (valor_parcela * qtd_parcelas)

                for p_num in range(1, qtd_parcelas + 1):
                    val_p = valor_parcela + (diferenca if p_num == qtd_parcelas else Decimal('0.00'))
                    venc = conta_p.data_emissao + timedelta(days=p_num * 30)
                    pago = (venc < date(2026, 11, 25))
                    data_pgto = venc if pago else None

                    parcelas_cp_lista.append(Parcela(
                        conta_pagar=conta_p,
                        numero_parcela=p_num,
                        valor=val_p,
                        data_vencimento=venc,
                        data_pagamento=data_pgto,
                        pago=pago,
                        ativo=True
                    ))

            CpTipoDespesaThrough.objects.bulk_create(through_cp_list)
            Parcela.objects.bulk_create(parcelas_cp_lista)
            self.stdout.write(f"- Parcelas de Contas a Pagar criadas: {len(parcelas_cp_lista)}")

            # 6. 100 CONTAS A RECEBER
            descricoes_receitas = [
                ("Comercialização de 2.000 sacas de 60kg de Soja Grão padrão exportação tipo 1.", 260000.00),
                ("Faturamento de contrato futuro de 3.500 sacas de Milho Safrinha entregues na moagem.", 192500.00),
                ("Venda de 120 fardos de Algodão em Pluma de alta resistência colhido sob safra principal.", 315000.00),
                ("Recebimento referente à comercialização de lote com 80 cabeças de gado nelore gordo terminado.", 384000.00),
                ("Comercialização de 500 sacas de Feijão Carioca especial recém beneficiado com nota de produtor.", 145000.00),
                ("Fornecimento mensal de 45.000 litros de Leite Cru Resfriado classe A entregue ao laticínio.", 112500.00),
                ("Prestação de serviço de colheita mecanizada de 200 hectares em propriedade vizinha.", 42000.00),
                ("Serviço de dessecação e pulverização agrícola de defensivos em área total de 350 hectares.", 28000.00),
                ("Recebimento semestral de arrendamento agrícola de área rural plana de 200 hectares.", 180000.00),
                ("Venda de 1.200 toneladas de biomassa de Cana-de-Açúcar destinada à destilaria de etanol.", 156000.00),
                ("Locação de frota de 2 tratores de 180cv e 1 pá carregadeira para movimentação de silagem.", 35000.00),
                ("Comercialização de lote de 15 touros reprodutores Nelore PO com registro genealógico definitivo.", 225000.00),
                ("Ressarcimento e restituição de crédito acumulado de ICMS junto à Secretaria da Fazenda de Goiás.", 74000.00),
                ("Rendimento financeiro e distribuição de sobras cooperativas do exercício da safra 2026.", 52000.00),
                ("Venda de 800 toneladas de silagem de milho planta inteira para confinamento regional.", 96000.00)
            ]

            contas_receber_lista = []
            for i in range(1, 101):
                desc_rec, val_base = descricoes_receitas[(i - 1) % len(descricoes_receitas)]
                variacao = Decimal(str(round(1 + ((i * 13) % 40) / 100.0, 2)))
                valor_total = (Decimal(str(val_base)) * variacao).quantize(Decimal('0.01'))

                cliente = clientes_objs[i - 1]
                data_emissao = data_base + timedelta(days=(i * 2 + 10) % 170)
                num_doc = f"REC-{(2026000 + i)}"

                conta_r = ContasReceber(
                    cliente=cliente,
                    numero_documento=num_doc,
                    data_emissao=data_emissao,
                    descricao=f"{desc_rec} (Contrato #{i:03d} / {cliente.nome_completo})",
                    valor_total=valor_total,
                    observacoes=f"Recebimento faturado e emitido para o cliente {cliente.nome_completo}.",
                    ativo=True
                )
                contas_receber_lista.append(conta_r)

            contas_r_criadas = ContasReceber.objects.bulk_create(contas_receber_lista)
            self.stdout.write(f"- Contas a Receber criadas: {len(contas_r_criadas)}")

            CrTipoReceitaThrough = ContasReceber.tipos_receita.through
            through_cr_list = []
            parcelas_cr_lista = []

            for idx, conta_r in enumerate(contas_r_criadas):
                rec_obj = tipos_receita_objs[idx % len(tipos_receita_objs)]
                through_cr_list.append(CrTipoReceitaThrough(contasreceber_id=conta_r.id, tiporeceita_id=rec_obj.id))

                qtd_parcelas = 1 if (idx + 1) % 2 == 0 else 2
                valor_parcela = (conta_r.valor_total / Decimal(str(qtd_parcelas))).quantize(Decimal('0.01'))
                diferenca = conta_r.valor_total - (valor_parcela * qtd_parcelas)

                for p_num in range(1, qtd_parcelas + 1):
                    val_p = valor_parcela + (diferenca if p_num == qtd_parcelas else Decimal('0.00'))
                    venc = conta_r.data_emissao + timedelta(days=p_num * 30)
                    pago = (venc < date(2026, 11, 20))
                    data_pgto = venc if pago else None

                    parcelas_cr_lista.append(Parcela(
                        conta_receber=conta_r,
                        numero_parcela=p_num,
                        valor=val_p,
                        data_vencimento=venc,
                        data_pagamento=data_pgto,
                        pago=pago,
                        ativo=True
                    ))

            CrTipoReceitaThrough.objects.bulk_create(through_cr_list)
            Parcela.objects.bulk_create(parcelas_cr_lista)
            self.stdout.write(f"- Parcelas de Contas a Receber criadas: {len(parcelas_cr_lista)}")

        self.stdout.write(self.style.SUCCESS(
            f"\nSUCESSO TOTAL NO POVOAMENTO!\n"
            f"- Fornecedores: {Fornecedor.objects.count()}\n"
            f"- Clientes: {Cliente.objects.count()}\n"
            f"- Faturados: {Faturado.objects.count()}\n"
            f"- Tipos de Despesa: {TipoDespesa.objects.count()}\n"
            f"- Tipos de Receita: {TipoReceita.objects.count()}\n"
            f"- Contas a Pagar (Notas Fiscais): {ContasPagar.objects.count()}\n"
            f"- Contas a Receber: {ContasReceber.objects.count()}\n"
            f"- Total de Parcelas: {Parcela.objects.count()}"
        ))

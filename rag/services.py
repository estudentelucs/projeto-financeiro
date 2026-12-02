import os
import json
import time
import math
import re
import unicodedata
from datetime import date
from decimal import Decimal
from django.conf import settings
from google import genai
from core.models import (
    Fornecedor, Cliente, Faturado,
    TipoDespesa, TipoReceita,
    ContasPagar, ContasReceber, Parcela
)

MESES_PT = {
    1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril',
    5: 'Maio', 6: 'Junho', 7: 'Julho', 8: 'Agosto',
    9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'
}


def formatar_data_extenso(dt):
    if not dt:
        return 'N/A'
    return f"{dt.strftime('%d/%m/%Y')} ({MESES_PT.get(dt.month, '')} de {dt.year})"


def remover_acentos(texto):
    if not texto:
        return ''
    return ''.join(c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn')

# Caminho para o cache de embeddings e cache em memória do processo
CACHE_EMBEDDINGS_PATH = os.path.join(settings.BASE_DIR, 'rag_embeddings_cache.json')
_EMBEDDINGS_CACHE_MEM = None

# Stopwords comuns em português para a busca simples
STOPWORDS_PT = {
    'a', 'o', 'as', 'os', 'um', 'uma', 'uns', 'umas', 'de', 'do', 'da', 'dos', 'das',
    'em', 'no', 'na', 'nos', 'nas', 'por', 'para', 'com', 'sem', 'sob', 'sobre',
    'que', 'qual', 'quais', 'quem', 'como', 'onde', 'quando', 'quanto', 'quantos',
    'quanta', 'quantas', 'por que', 'porque', 'e', 'ou', 'mas', 'se', 'nao', 'não',
    'e', 'é', 'sao', 'são', 'foi', 'foram', 'era', 'eram', 'tem', 'temos', 'ha', 'há',
    'me', 'te', 'se', 'nos', 'vos', 'lhe', 'lhes', 'meu', 'minha', 'seu', 'sua',
    'nosso', 'nossa', 'este', 'esta', 'esse', 'essa', 'aquele', 'aquela', 'isto', 'isso'
}


def get_gemini_client():
    """Retorna instância autenticada do cliente Gemini."""
    api_key = os.getenv('GEMINI_API_KEY', '')
    if not api_key:
        raise ValueError('GEMINI_API_KEY não configurada no ambiente.')
    return genai.Client(api_key=api_key)


def coletar_documentos_banco():
    """
    Varre as entidades do banco de dados e gera documentos de texto ricos
    para indexação e recuperação no RAG.
    """
    docs = []

    # 1. Fornecedores (amostra determinística para RAG)
    for f in Fornecedor.objects.order_by('id')[:10]:
        status = 'Ativo' if f.ativo else 'Inativo'
        texto = (
            f"TIPO: CADASTRO DE FORNECEDOR | ID: {f.id} | Razão Social: {f.razao_social} | "
            f"Nome Fantasia: {f.nome_fantasia or 'N/A'} | CNPJ: {f.cnpj} | "
            f"E-mail: {f.email or 'N/A'} | Telefone: {f.telefone or 'N/A'} | "
            f"Endereço: {f.endereco or 'N/A'} | Status no Sistema: {status}"
        )
        docs.append({
            'id': f"fornecedor_{f.id}",
            'entidade': 'Fornecedor',
            'referencia_id': f.id,
            'titulo': f"Fornecedor: {f.razao_social} (CNPJ: {f.cnpj})",
            'texto': texto
        })

    # 2. Clientes (amostra determinística para RAG)
    for c in Cliente.objects.order_by('id')[:10]:
        status = 'Ativo' if c.ativo else 'Inativo'
        doc_num = c.cpf or c.cnpj or 'N/A'
        texto = (
            f"TIPO: CADASTRO DE CLIENTE | ID: {c.id} | Nome Completo: {c.nome_completo} | "
            f"Documento (CPF/CNPJ): {doc_num} | E-mail: {c.email or 'N/A'} | "
            f"Telefone: {c.telefone or 'N/A'} | Endereço: {c.endereco or 'N/A'} | Status no Sistema: {status}"
        )
        docs.append({
            'id': f"cliente_{c.id}",
            'entidade': 'Cliente',
            'referencia_id': c.id,
            'titulo': f"Cliente: {c.nome_completo}",
            'texto': texto
        })

    # 3. Faturados (amostra determinística para RAG)
    for fat in Faturado.objects.order_by('id')[:10]:
        status = 'Ativo' if fat.ativo else 'Inativo'
        texto = (
            f"TIPO: CADASTRO DE FATURADO (Pessoa Destinatária da Nota Fiscal) | ID: {fat.id} | "
            f"Nome Completo: {fat.nome_completo} | CPF: {fat.cpf} | "
            f"E-mail: {fat.email or 'N/A'} | Telefone: {fat.telefone or 'N/A'} | "
            f"Endereço: {fat.endereco or 'N/A'} | Status no Sistema: {status}"
        )
        docs.append({
            'id': f"faturado_{fat.id}",
            'entidade': 'Faturado',
            'referencia_id': fat.id,
            'titulo': f"Faturado: {fat.nome_completo} (CPF: {fat.cpf})",
            'texto': texto
        })

    # 4. Tipos de Despesa (todos)
    for d in TipoDespesa.objects.all():
        status = 'Ativo' if d.ativo else 'Inativo'
        texto = (
            f"TIPO: CLASSIFICAÇÃO DE DESPESA | ID: {d.id} | Categoria Principal: {d.categoria} | "
            f"Subcategoria / Nome: {d.nome} | Descrição: {d.descricao or 'N/A'} | Status: {status}"
        )
        docs.append({
            'id': f"despesa_{d.id}",
            'entidade': 'Tipo de Despesa',
            'referencia_id': d.id,
            'titulo': f"Despesa: {d.categoria} - {d.nome}",
            'texto': texto
        })

    # 5. Tipos de Receita (todos)
    for r in TipoReceita.objects.all():
        status = 'Ativo' if r.ativo else 'Inativo'
        texto = (
            f"TIPO: CLASSIFICAÇÃO DE RECEITA | ID: {r.id} | Nome: {r.nome} | "
            f"Descrição: {r.descricao or 'N/A'} | Status: {status}"
        )
        docs.append({
            'id': f"receita_{r.id}",
            'entidade': 'Tipo de Receita',
            'referencia_id': r.id,
            'titulo': f"Receita: {r.nome}",
            'texto': texto
        })

    # 6. Contas a Pagar (amostra determinística para RAG com datas por extenso)
    for cp in ContasPagar.objects.select_related('fornecedor', 'faturado').prefetch_related('tipos_despesa', 'parcelas').order_by('id')[:25]:
        status = 'Ativo' if cp.ativo else 'Inativo'
        despesas_str = ", ".join([f"{td.categoria} - {td.nome}" for td in cp.tipos_despesa.all()]) or "Não especificada"
        parcelas_lista = [
            f"Parcela {p.numero_parcela}: R$ {p.valor:.2f} com vencimento em {formatar_data_extenso(p.data_vencimento)} (Pago: {'Sim' if p.pago else 'Não'})"
            for p in cp.parcelas.all()
        ]
        parcelas_str = " | ".join(parcelas_lista) if parcelas_lista else "Sem parcelas registradas"

        texto = (
            f"TIPO: MOVIMENTO DE CONTAS A PAGAR (NOTA FISCAL) | ID: {cp.id} | Número da Nota Fiscal: {cp.numero_nota_fiscal} | "
            f"Data de Emissão: {formatar_data_extenso(cp.data_emissao)} | "
            f"Fornecedor: {cp.fornecedor.razao_social} (CNPJ: {cp.fornecedor.cnpj}) | "
            f"Faturado para: {cp.faturado.nome_completo} (CPF: {cp.faturado.cpf}) | "
            f"Valor Total da Nota Fiscal: R$ {cp.valor_total:.2f} | "
            f"Classificação das Despesas: {despesas_str} | "
            f"Descrição dos Produtos e Serviços: {cp.descricao_produtos} | "
            f"Detalhamento das Parcelas: {parcelas_str} | "
            f"Observações: {cp.observacoes or 'Nenhuma'} | Status: {status}"
        )
        docs.append({
            'id': f"contas_pagar_{cp.id}",
            'entidade': 'Contas a Pagar',
            'referencia_id': cp.id,
            'titulo': f"Conta a Pagar NF {cp.numero_nota_fiscal} - {cp.fornecedor.razao_social} (R$ {cp.valor_total:.2f})",
            'texto': texto
        })

    # 7. Contas a Receber (amostra determinística para RAG)
    for cr in ContasReceber.objects.select_related('cliente').prefetch_related('tipos_receita', 'parcelas').order_by('id')[:10]:
        status = 'Ativo' if cr.ativo else 'Inativo'
        receitas_str = ", ".join([tr.nome for tr in cr.tipos_receita.all()]) or "Não especificada"
        parcelas_lista = [
            f"Parcela {p.numero_parcela}: R$ {p.valor:.2f} com vencimento em {formatar_data_extenso(p.data_vencimento)} (Pago: {'Sim' if p.pago else 'Não'})"
            for p in cr.parcelas.all()
        ]
        parcelas_str = " | ".join(parcelas_lista) if parcelas_lista else "Sem parcelas registradas"

        texto = (
            f"TIPO: MOVIMENTO DE CONTAS A RECEBER | ID: {cr.id} | Número do Documento: {cr.numero_documento} | "
            f"Data de Emissão: {formatar_data_extenso(cr.data_emissao)} | "
            f"Cliente: {cr.cliente.nome_completo} | "
            f"Valor Total a Receber: R$ {cr.valor_total:.2f} | "
            f"Classificação da Receita: {receitas_str} | "
            f"Descrição: {cr.descricao} | "
            f"Detalhamento das Parcelas: {parcelas_str} | "
            f"Observações: {cr.observacoes or 'Nenhuma'} | Status: {status}"
        )
        docs.append({
            'id': f"contas_receber_{cr.id}",
            'entidade': 'Contas a Receber',
            'referencia_id': cr.id,
            'titulo': f"Conta a Receber Doc {cr.numero_documento} - {cr.cliente.nome_completo} (R$ {cr.valor_total:.2f})",
            'texto': texto
        })

    # 8. Documento Resumo Consolidado do Sistema
    todas_cp = list(ContasPagar.objects.filter(ativo=True).select_related('fornecedor', 'faturado').prefetch_related('tipos_despesa', 'parcelas'))
    total_cp = len(todas_cp)
    soma_cp = sum((cp.valor_total for cp in todas_cp), Decimal('0.00'))
    total_cr = ContasReceber.objects.filter(ativo=True).count()
    soma_cr = sum((cr.valor_total for cr in ContasReceber.objects.filter(ativo=True)), Decimal('0.00'))
    total_fornecedores = Fornecedor.objects.filter(ativo=True).count()
    total_clientes = Cliente.objects.filter(ativo=True).count()

    resumo_texto = (
        f"TIPO: RESUMO GERAL FINANCEIRO DO SISTEMA | Total de Fornecedores Ativos: {total_fornecedores} | "
        f"Total de Clientes Ativos: {total_clientes} | "
        f"Total de Contas a Pagar Ativas: {total_cp} somando o valor total de R$ {soma_cp:.2f} | "
        f"Total de Contas a Receber Ativas: {total_cr} somando o valor total de R$ {soma_cr:.2f} | "
        f"Saldo Previsto (Receber - Pagar): R$ {(soma_cr - soma_cp):.2f}"
    )
    docs.append({
        'id': 'resumo_consolidado',
        'entidade': 'Resumo Geral',
        'referencia_id': 0,
        'titulo': 'Resumo Geral Consolidado do Sistema Financeiro',
        'texto': resumo_texto
    })

    # 9. Resumo Dinâmico de Notas Fiscais Emitidas por Mês (ex: Setembro de 2025)
    nfs_por_mes = {}
    for cp in todas_cp:
        chave_mes = (cp.data_emissao.year, cp.data_emissao.month)
        nfs_por_mes.setdefault(chave_mes, []).append(cp)

    for (ano, mes), lista_mes in sorted(nfs_por_mes.items()):
        if ano == 2025:
            nome_mes = MESES_PT.get(mes, str(mes))
            total_pago_mes = Decimal('0.00')
            total_emitido_mes = Decimal('0.00')
            por_fornecedor = {}
            detalhes_nfs = []
            for cp in lista_mes:
                total_emitido_mes += cp.valor_total
                pago_cp = sum((p.valor for p in cp.parcelas.all() if p.pago), Decimal('0.00'))
                total_pago_mes += pago_cp
                por_fornecedor[cp.fornecedor.razao_social] = por_fornecedor.get(cp.fornecedor.razao_social, Decimal('0.00')) + cp.valor_total
                detalhes_nfs.append(f"NF {cp.numero_nota_fiscal} ({cp.fornecedor.razao_social}, Valor: R$ {cp.valor_total:.2f}, Pago: R$ {pago_cp:.2f})")
            maior_forn = max(por_fornecedor.items(), key=lambda x: x[1])
            texto_mes = (
                f"TIPO: RELATÓRIO MENSAL DE NOTAS FISCAIS EMITIDAS EM {nome_mes.upper()} DE {ano} | "
                f"Período: {nome_mes} de {ano} ({mes:02d}/{ano}) | "
                f"Quantidade de Notas Fiscais emitidas: {len(lista_mes)} | "
                f"Valor total emitido no mês de {nome_mes} de {ano}: R$ {total_emitido_mes:.2f} | "
                f"Valor total pago em Notas Fiscais emitidas no mês de {nome_mes} de {ano}: R$ {total_pago_mes:.2f} | "
                f"Fornecedor responsável pelo maior valor nesse período: {maior_forn[0]} com R$ {maior_forn[1]:.2f} | "
                f"Notas Fiscais do período: " + "; ".join(detalhes_nfs)
            )
            docs.append({
                'id': f"resumo_mensal_{ano}_{mes:02d}",
                'entidade': 'Relatório Mensal',
                'referencia_id': ano * 100 + mes,
                'titulo': f"Relatório de Notas Fiscais Emitidas em {nome_mes} de {ano}",
                'texto': texto_mes
            })

    # 10. Resumo Dinâmico de Maiores Despesas por Categoria (ex: INSUMOS AGRÍCOLAS)
    maior_por_cat = {}
    for cp in todas_cp:
        for td in cp.tipos_despesa.all():
            cat = td.categoria
            if cat not in maior_por_cat or cp.valor_total > maior_por_cat[cat].valor_total:
                maior_por_cat[cat] = cp

    for cat, cp_max in sorted(maior_por_cat.items()):
        texto_cat = (
            f"TIPO: MAIOR DESPESA POR CATEGORIA ({cat}) | "
            f"A despesa de {cat} com o maior valor de Nota Fiscal total no banco de dados é a Nota Fiscal {cp_max.numero_nota_fiscal} | "
            f"Valor Total da Nota Fiscal: R$ {cp_max.valor_total:.2f} | "
            f"Fornecedor: {cp_max.fornecedor.razao_social} | "
            f"Data de Emissão: {formatar_data_extenso(cp_max.data_emissao)} | "
            f"Descrição completa dos produtos e aplicação: {cp_max.descricao_produtos}"
        )
        cat_slug = re.sub(r'[^a-z0-9]+', '_', remover_acentos(cat.lower())).strip('_')
        docs.append({
            'id': f"resumo_maior_categoria_{cat_slug}",
            'entidade': 'Ranking por Categoria',
            'referencia_id': cp_max.id,
            'titulo': f"Maior Nota Fiscal da Categoria {cat}: NF {cp_max.numero_nota_fiscal} (R$ {cp_max.valor_total:.2f})",
            'texto': texto_cat
        })

    # 11. Resumo Dinâmico de Parcelas a Vencer por Faturado (para Faturados com parcelas em aberto em 2025)
    faturados_2025 = {}
    for cp in todas_cp:
        if cp.data_emissao.year == 2025:
            faturados_2025.setdefault(cp.faturado, []).append(cp)

    for fat, lista_cps in faturados_2025.items():
        parcelas_abertas_out = []
        soma_out = Decimal('0.00')
        for cp in lista_cps:
            for p in cp.parcelas.all():
                if not p.pago and p.data_vencimento >= date(2025, 10, 1):
                    soma_out += p.valor
                    parcelas_abertas_out.append(
                        f"NF {cp.numero_nota_fiscal} - Parcela {p.numero_parcela}: R$ {p.valor:.2f} (Vencimento: {formatar_data_extenso(p.data_vencimento)})"
                    )
        if parcelas_abertas_out:
            texto_fat = (
                f"TIPO: RELATÓRIO DE PARCELAS A VENCER DO FATURADO {fat.nome_completo} (CPF {fat.cpf}) | "
                f"Faturado: {fat.nome_completo} | CPF: {fat.cpf} | "
                f"Soma total dos valores das parcelas que ainda vencerão a partir de Outubro de 2025: R$ {soma_out:.2f} | "
                f"Quantidade de parcelas a vencer a partir de Outubro de 2025: {len(parcelas_abertas_out)} | "
                f"Detalhamento: " + "; ".join(parcelas_abertas_out)
            )
            docs.append({
                'id': f"resumo_parcelas_faturado_{fat.id}",
                'entidade': 'Parcelas por Faturado',
                'referencia_id': fat.id,
                'titulo': f"Parcelas a Vencer a partir de Outubro/2025 - {fat.nome_completo} (CPF {fat.cpf})",
                'texto': texto_fat
            })

    return docs


# ==========================================================
# 1. RAG SIMPLES (Busca Léxica / Textual + LLM) - Peso 25%
# ==========================================================

def executar_rag_simples(pergunta: str) -> dict:
    """
    RAG SIMPLES:
    1. Recupera termos relevantes da pergunta.
    2. Faz busca léxica/textual ponderada nos documentos do Banco de Dados.
    3. Constrói o contexto com os registros mais aderentes.
    4. Envia para a LLM (Gemini) gerar uma resposta elaborada.
    """
    inicio = time.time()
    docs = coletar_documentos_banco()

    if not docs:
        return {
            'sucesso': False,
            'erro': 'Nenhum registro encontrado no Banco de Dados para consulta.',
            'metodo': 'RAG Simples (Busca Textual / Léxica)'
        }

    # Limpar e tokenizar pergunta para extrair termos de busca (sem acento + preservação de CPF/números)
    pergunta_norm = remover_acentos(pergunta.lower())
    cpfs_cnpjs = re.findall(r'\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}', pergunta)
    palavras_pergunta = re.findall(r'\b[a-z0-9]{3,}\b', pergunta_norm)
    termos_busca = list(dict.fromkeys([p for p in palavras_pergunta if p not in STOPWORDS_PT] + cpfs_cnpjs))

    # Pontuação por ocorrência de termos + diversidade de termos distintos (TF + cobertura)
    scores = []
    for doc in docs:
        texto_norm = remover_acentos(doc['texto'].lower())
        score = 0
        termos_encontrados = []
        for termo in termos_busca:
            ocorrencias = texto_norm.count(termo.lower())
            if ocorrencias > 0:
                peso = 5 if (termo in cpfs_cnpjs or termo.isdigit()) else 2
                score += peso + min(ocorrencias, 3)
                termos_encontrados.append(termo)

        if score > 0:
            scores.append({
                'doc': doc,
                'score': score,
                'termos_encontrados': termos_encontrados
            })

    # Ordenar por maior quantidade de termos distintos e maior pontuação
    scores.sort(key=lambda x: (len(x['termos_encontrados']), x['score']), reverse=True)

    # Se não houver correspondência exata de termos, usa os documentos principais (resumo + amostras)
    if not scores:
        itens_recuperados = [
            {'doc': d, 'score': 0, 'termos_encontrados': []}
            for d in docs[-3:] + docs[:5]
        ]
    else:
        itens_recuperados = scores[:8]

    documentos_recuperados = [item['doc'] for item in itens_recuperados]

    # Montar contexto para a LLM
    contexto_linhas = []
    for i, doc in enumerate(documentos_recuperados, 1):
        contexto_linhas.append(f"[{i}] {doc['titulo']}\nDados: {doc['texto']}\n")
    contexto_formatado = "\n".join(contexto_linhas)

    prompt = f"""Você é o Agente Inteligente do Sistema Administrativo-Financeiro (UniRV).
Sua missão é responder à pergunta do usuário de forma clara, precisa, profissional e detalhada,
utilizando ESTRITAMENTE as informações contidas no CONTEXTO DO BANCO DE DADOS recuperado abaixo.

REGRAS:
1. Responda em Português do Brasil com excelente formatação em tópicos, valores em R$ e datas formatadas (DD/MM/AAAA).
2. Cite os registros (IDs, Fornecedores, Clientes, NFs ou valores) mencionados no contexto para embasar a resposta.
3. Se a informação solicitada não constar no contexto recuperado, diga educadamente que o registro não foi localizado no banco de dados.

CONTEXTO DO BANCO DE DADOS (Recuperado via RAG SIMPLES):
{contexto_formatado}

PERGUNTA DO USUÁRIO:
{pergunta}
"""

    client = get_gemini_client()
    resposta_llm = ""
    try:
        resp = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=prompt
        )
        resposta_llm = resp.text.strip()
    except Exception as e:
        resposta_llm = f"Erro ao gerar resposta com a LLM: {str(e)}"

    fim = time.time()

    return {
        'sucesso': True,
        'pergunta': pergunta,
        'metodo': 'RAG Simples (Busca Textual / Léxica)',
        'tipo': 'simples',
        'resposta': resposta_llm,
        'tempo_segundos': round(fim - inicio, 2),
        'documentos_recuperados': [
            {
                'id': item['doc']['id'],
                'entidade': item['doc']['entidade'],
                'titulo': item['doc']['titulo'],
                'texto': item['doc']['texto'],
                'conteudo': item['doc']['texto'],
                'score': item['score'],
                'termos_encontrados': item['termos_encontrados'],
                'relevancia': f"Score Léxico: {item['score']}" if item['score'] > 0 else 'Contexto geral (sem correspondência exata)'
            }
            for item in itens_recuperados
        ]
    }


# ==========================================================
# 2. RAG EMBEDDINGS (Busca Semântica Vetorial + LLM) - Peso 35%
# ==========================================================

def cosine_similarity(v1, v2):
    """Calcula a similaridade de cosseno entre dois vetores."""
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


def carregar_ou_atualizar_cache_embeddings(client, docs, max_novos_por_request=3):
    """
    Mantém um cache em memória e em disco (JSON) com os vetores de embedding dos documentos.
    Para evitar timeouts HTTP (500/504) em produção, limita a geração de novos embeddings
    a no máximo `max_novos_por_request` documentos não cacheados por requisição web.
    """
    global _EMBEDDINGS_CACHE_MEM
    if _EMBEDDINGS_CACHE_MEM is None:
        _EMBEDDINGS_CACHE_MEM = {}
        if os.path.exists(CACHE_EMBEDDINGS_PATH):
            try:
                with open(CACHE_EMBEDDINGS_PATH, 'r', encoding='utf-8') as f:
                    _EMBEDDINGS_CACHE_MEM = json.load(f)
            except Exception:
                _EMBEDDINGS_CACHE_MEM = {}

    cache = _EMBEDDINGS_CACHE_MEM
    texto_para_embedding = {
        v.get('texto'): v.get('embedding')
        for v in cache.values()
        if isinstance(v, dict) and v.get('texto') and v.get('embedding')
    }
    titulo_para_embedding = {
        v.get('titulo'): v.get('embedding')
        for v in cache.values()
        if isinstance(v, dict) and v.get('titulo') and v.get('embedding')
    }

    atualizou = False
    doc_vectors = []
    novos_gerados = 0

    for doc in docs:
        doc_id = doc['id']
        texto = doc['texto']
        titulo = doc.get('titulo', '')

        # 1. Reaproveita instantaneamente se já estiver em cache (por ID+texto, texto exato ou título único)
        if doc_id in cache and cache[doc_id].get('texto') == texto and cache[doc_id].get('embedding'):
            vector = cache[doc_id]['embedding']
        elif texto in texto_para_embedding:
            vector = texto_para_embedding[texto]
            cache[doc_id] = {'titulo': titulo, 'texto': texto, 'embedding': vector}
        elif titulo and titulo in titulo_para_embedding:
            vector = titulo_para_embedding[titulo]
            cache[doc_id] = {'titulo': titulo, 'texto': texto, 'embedding': vector}
        elif novos_gerados < max_novos_por_request:
            # 2. Gera sob demanda apenas até o limite seguro para não estourar timeout web
            try:
                resp = client.models.embed_content(
                    model='gemini-embedding-001',
                    contents=texto
                )
                if hasattr(resp, 'embeddings') and resp.embeddings:
                    vector = resp.embeddings[0].values
                elif hasattr(resp, 'embedding') and resp.embedding:
                    vector = resp.embedding.values
                else:
                    vector = []

                if vector:
                    cache[doc_id] = {
                        'titulo': titulo,
                        'texto': texto,
                        'embedding': vector
                    }
                    atualizou = True
                    novos_gerados += 1
            except Exception:
                vector = []
        else:
            # Não bloqueia a requisição HTTP; usa apenas os já cacheados
            vector = []

        if vector:
            doc_vectors.append({
                'doc': doc,
                'vector': vector
            })

    if atualizou:
        try:
            with open(CACHE_EMBEDDINGS_PATH, 'w', encoding='utf-8') as f:
                json.dump(cache, f, ensure_ascii=False)
        except Exception:
            pass

    return doc_vectors


def executar_rag_embeddings(pergunta: str) -> dict:
    """
    RAG EMBEDDINGS (Semântica Vetorial):
    1. Transforma a pergunta do usuário em um vetor de embedding (gemini-embedding-001).
    2. Calcula a similaridade de cosseno com os vetores de cada documento do Banco de Dados.
    3. Ranqueia e recupera os Top-K documentos semanticamente mais similares.
    4. Alimenta a LLM com o contexto semântico e as pontuações de similaridade.
    5. Retorna a resposta fundamentada com evidência das métricas de similaridade.
    """
    inicio = time.time()
    docs = coletar_documentos_banco()

    if not docs:
        return {
            'sucesso': False,
            'erro': 'Nenhum registro encontrado no Banco de Dados para indexação vetorial.',
            'metodo': 'RAG Embeddings (Busca Semântica Vetorial)'
        }

    client = get_gemini_client()

    # 1. Obter embeddings dos documentos (com cache)
    doc_vectors = carregar_ou_atualizar_cache_embeddings(client, docs)

    if not doc_vectors:
        return {
            'sucesso': False,
            'erro': 'Não foi possível gerar os vetores de embeddings para os documentos.',
            'metodo': 'RAG Embeddings (Busca Semântica Vetorial)'
        }

    # 2. Gerar embedding da pergunta do usuário
    try:
        resp_q = client.models.embed_content(
            model='gemini-embedding-001',
            contents=pergunta
        )
        if hasattr(resp_q, 'embeddings') and resp_q.embeddings:
            query_vector = resp_q.embeddings[0].values
        elif hasattr(resp_q, 'embedding') and resp_q.embedding:
            query_vector = resp_q.embedding.values
        else:
            raise ValueError('Falha ao obter vetor de embedding da pergunta.')
    except Exception as e:
        return {
            'sucesso': False,
            'erro': f'Erro ao gerar embedding da pergunta: {str(e)}',
            'metodo': 'RAG Embeddings (Busca Semântica Vetorial)'
        }

    # 3. Calcular similaridade de cosseno com todos os documentos
    similaridades = []
    for item in doc_vectors:
        sim = cosine_similarity(query_vector, item['vector'])
        similaridades.append({
            'doc': item['doc'],
            'score': sim,
            'score_percent': round(sim * 100, 2)
        })

    # Ordenar pelos mais similares (maior cosseno)
    similaridades.sort(key=lambda x: x['score'], reverse=True)

    # Selecionar Top-8 mais similares semanticamente
    top_docs = similaridades[:8]

    # 4. Montar contexto semântico com pontuações
    contexto_linhas = []
    for i, item in enumerate(top_docs, 1):
        d = item['doc']
        contexto_linhas.append(
            f"[{i}] {d['titulo']} (Similaridade Semântica: {item['score_percent']}%)\n"
            f"Dados: {d['texto']}\n"
        )
    contexto_formatado = "\n".join(contexto_linhas)

    prompt = f"""Você é o Agente Inteligente Avançado do Sistema Administrativo-Financeiro (UniRV).
Você utiliza a técnica de RAG COM EMBEDDINGS (Busca Semântica Vetorial).
Responda à pergunta do usuário de forma elaborada, precisa e profissional,
utilizando ESTRITAMENTE as informações fornecidas no CONTEXTO SEMÂNTICO abaixo.

REGRAS:
1. Responda em Português do Brasil com formatação elegante em Markdown (tópicos, negrito, tabelas quando couber).
2. Explique os dados encontrados e cite expressamente os fornecedores, clientes, valores ou categorias pertinentes.
3. Se fizer sentido, comente que a busca semântica relacionou os conceitos mesmo que as palavras exatas fossem sinônimos ou termos afins.
4. Se o contexto não contiver a resposta, informe que o banco de dados não possui essa informação cadastrada.

CONTEXTO SEMÂNTICO DO BANCO DE DADOS (Top registros mais similares via Embeddings):
{contexto_formatado}

PERGUNTA DO USUÁRIO:
{pergunta}
"""

    resposta_llm = ""
    try:
        resp = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=prompt
        )
        resposta_llm = resp.text.strip()
    except Exception as e:
        resposta_llm = f"Erro ao gerar resposta com a LLM: {str(e)}"

    fim = time.time()

    return {
        'sucesso': True,
        'pergunta': pergunta,
        'metodo': 'RAG Embeddings (Busca Semântica Vetorial)',
        'tipo': 'embeddings',
        'modelo_embedding': 'gemini-embedding-001 (3072 dimensões)',
        'resposta': resposta_llm,
        'tempo_segundos': round(fim - inicio, 2),
        'documentos_recuperados': [
            {
                'id': item['doc']['id'],
                'entidade': item['doc']['entidade'],
                'titulo': item['doc']['titulo'],
                'texto': item['doc']['texto'],
                'conteudo': item['doc']['texto'],
                'score_percent': item['score_percent'],
                'similaridade_percentual': item['score_percent'],
                'relevancia': f"Similaridade Semântica: {item['score_percent']}%"
            }
            for item in top_docs
        ]
    }


def reindexar_base_conhecimento(max_novos=15):
    """Atualiza incrementalmente os embeddings da base sem apagar vetores válidos já cacheados."""
    docs = coletar_documentos_banco()
    client = get_gemini_client()
    doc_vectors = carregar_ou_atualizar_cache_embeddings(client, docs, max_novos_por_request=max_novos)
    return {
        'total_documentos': len(docs),
        'total_indexados': len(doc_vectors),
    }

import json
import time
from concurrent.futures import ThreadPoolExecutor
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from .services import (
    executar_rag_simples,
    executar_rag_embeddings,
    reindexar_base_conhecimento,
    coletar_documentos_banco
)


def index(request):
    """Página principal do Agente Inteligente - Consulta com RAG (UniRV - 3ª Etapa)."""
    try:
        docs = coletar_documentos_banco()
        total_docs = len(docs)
    except Exception:
        total_docs = 0

    return render(request, 'rag/index.html', {
        'total_docs': total_docs
    })


def _rodar_simples(pergunta):
    inicio_s = time.time()
    res = executar_rag_simples(pergunta)
    res['tempo_total_ms'] = int((time.time() - inicio_s) * 1000)
    return res


def _rodar_embeddings(pergunta):
    inicio_e = time.time()
    res = executar_rag_embeddings(pergunta)
    res['tempo_total_ms'] = int((time.time() - inicio_e) * 1000)
    return res


@csrf_exempt
@require_http_methods(['POST'])
def consultar_api(request):
    """
    Endpoint para consulta ao RAG.
    Recebe:
      - pergunta: texto da pergunta do usuário
      - tipo: 'simples' (RAG Léxico/TF), 'embeddings' (RAG Semântico Vetorial), ou 'ambos' (Comparação)
    """
    try:
        dados = json.loads(request.body.decode('utf-8'))
        pergunta = (dados.get('pergunta') or '').strip()
        tipo = dados.get('tipo', 'ambos').lower()

        if not pergunta:
            return JsonResponse({'sucesso': False, 'erro': 'Por favor, digite uma pergunta sobre os dados do sistema.'}, status=400)

        resultado = {}

        if tipo == 'ambos':
            # Executa RAG Simples e RAG Embeddings em paralelo para metade do tempo de resposta
            with ThreadPoolExecutor(max_workers=2) as executor:
                fut_simples = executor.submit(_rodar_simples, pergunta)
                fut_emb = executor.submit(_rodar_embeddings, pergunta)
                resultado['simples'] = fut_simples.result()
                resultado['embeddings'] = fut_emb.result()
        elif tipo == 'simples':
            resultado['simples'] = _rodar_simples(pergunta)
        elif tipo == 'embeddings':
            resultado['embeddings'] = _rodar_embeddings(pergunta)
        else:
            return JsonResponse({'sucesso': False, 'erro': 'Tipo de consulta inválido. Use simples, embeddings ou ambos.'}, status=400)

        return JsonResponse({
            'sucesso': True,
            'pergunta': pergunta,
            'tipo': tipo,
            'resultado': resultado
        })

    except ValueError as e:
        return JsonResponse({'sucesso': False, 'erro': str(e)}, status=400)
    except Exception as e:
        return JsonResponse({'sucesso': False, 'erro': f'Erro interno ao processar consulta RAG: {str(e)}'}, status=500)


@csrf_exempt
@require_http_methods(['POST'])
def reindexar_api(request):
    """Endpoint para atualizar incrementalmente a base de conhecimento com novos embeddings."""
    try:
        inicio = time.time()
        info = reindexar_base_conhecimento(max_novos=15)
        tempo_segundos = round(time.time() - inicio, 2)
        total_docs = info['total_documentos']
        total_idx = info['total_indexados']
        return JsonResponse({
            'sucesso': True,
            'total_documentos': total_docs,
            'total_indexados': total_idx,
            'tempo_segundos': tempo_segundos,
            'mensagem': f'{total_idx} de {total_docs} documentos indexados no banco vetorial com sucesso!'
        })
    except Exception as e:
        return JsonResponse({'sucesso': False, 'erro': f'Erro ao reindexar embeddings: {str(e)}'}, status=500)

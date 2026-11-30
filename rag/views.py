import json
import time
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
    # Conta documentos na base para exibir no cabeçalho
    try:
        docs = coletar_documentos_banco()
        total_docs = len(docs)
    except Exception:
        total_docs = 0

    return render(request, 'rag/index.html', {
        'total_docs': total_docs
    })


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

        if tipo in ['simples', 'ambos']:
            inicio_s = time.time()
            res_simples = executar_rag_simples(pergunta)
            res_simples['tempo_total_ms'] = int((time.time() - inicio_s) * 1000)
            resultado['simples'] = res_simples

        if tipo in ['embeddings', 'ambos']:
            inicio_e = time.time()
            res_emb = executar_rag_embeddings(pergunta)
            res_emb['tempo_total_ms'] = int((time.time() - inicio_e) * 1000)
            resultado['embeddings'] = res_emb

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
    """Endpoint para forçar a reindexação da base de conhecimento com novos embeddings."""
    try:
        inicio = time.time()
        docs = reindexar_base_conhecimento()
        tempo_segundos = round(time.time() - inicio, 2)
        return JsonResponse({
            'sucesso': True,
            'total_documentos': len(docs),
            'tempo_segundos': tempo_segundos,
            'mensagem': f'{len(docs)} documentos reindexados com sucesso no banco vetorial!'
        })
    except Exception as e:
        return JsonResponse({'sucesso': False, 'erro': f'Erro ao reindexar embeddings: {str(e)}'}, status=500)

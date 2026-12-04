"""Enable BGE-M3 + PostgreSQL FTS/HNSW and rebuild the immutable search index."""
import argparse
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / '.env')

from app import local_models, search_index, settings, store as s
from rebuild_search_index import run as rebuild


def describe():
    config = settings.get()
    return {
        'embedding': config.embedding.provider,
        'embedding_model': config.embedding.model,
        'reranker': config.reranking.provider,
        **search_index.status(),
    }


async def activate(apply=False):
    if not os.getenv('RAG_DATABASE_URL'):
        raise RuntimeError('检索索引加速需要 PostgreSQL；请先配置 RAG_DATABASE_URL')
    local_models.identity('BAAI/bge-m3')
    print('当前状态：', describe())
    if not apply:
        print('预检通过；添加 --apply 后启用本地 BGE-M3 并重建索引。')
        return
    state = settings.read()
    value = settings.RuntimeSettings.model_validate(state['settings'])
    value.embedding = settings.EmbeddingSettings(
        provider='local', model='BAAI/bge-m3', device='auto', batch_size=8, max_length=512)
    # CPU 环境保留轻量词项重排，避免跨编码器抵消索引带来的响应收益。
    value.reranking = settings.RerankingSettings(provider='lexical')
    value.retrieval = value.retrieval.model_copy(update={'mode': 'hybrid', 'rerank': True})
    admin = s.one('''SELECT u.* FROM users u JOIN roles r ON r.id=u.role_id
        WHERE r.system_admin=1 ORDER BY u.id LIMIT 1''')
    if not admin:
        raise RuntimeError('未找到系统管理员，无法记录配置审计')
    user = s.public_user(admin)
    # Load the model and check the expected vector dimension before touching
    # persisted settings. This catches a missing torch/transformers install.
    vectors = await local_models.embed(value.embedding, ['检索加速环境预检'])
    if len(vectors[0]) != 1024:
        raise RuntimeError('BGE-M3 预检向量维度不是 1024，未修改系统配置')
    saved = settings.save(value, state['revision'], user)
    try:
        await rebuild()
    except Exception:
        # Restore the previous provider if an index rebuild fails; cached
        # vectors are harmless and can be reused by the next attempt.
        settings.save(settings.RuntimeSettings.model_validate(state['settings']), saved['revision'], user)
        raise
    result = describe()
    if not result['vector_ready']:
        raise RuntimeError(f'索引重建后仍有 {result["missing_vectors"]} 个片段缺少向量')
    print('加速已启用：', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true', help='写入配置并重建索引')
    arguments = parser.parse_args()
    asyncio.run(activate(arguments.apply))

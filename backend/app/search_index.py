"""Indexed candidate retrieval for the optional PostgreSQL + pgvector deployment."""
import asyncio
import json
import os
import re

from . import settings, store as s


def enabled():
    return bool(os.getenv('RAG_DATABASE_URL'))


def index_document(conn, document_id):
    if not enabled():
        return
    from . import rag, local_models
    doc=conn.execute('SELECT knowledge_base_id,name FROM documents WHERE id=?',(document_id,)).fetchone()
    conn.execute('DELETE FROM chunk_search WHERE document_id=?',(document_id,))
    namespace=local_models.namespace(settings.get().embedding) if settings.get().embedding.provider=='local' else None
    for chunk in conn.execute('SELECT id,text,sha256 FROM chunks WHERE document_id=?',(document_id,)):
        vector=None
        if namespace:
            cached=conn.execute('SELECT vector FROM embedding_cache WHERE namespace=? AND sha256=?',
                                (namespace,chunk['sha256'])).fetchone()
            if cached:
                values=json.loads(cached['vector'])
                if len(values)==1024:
                    vector=json.dumps(values)
        search_terms=' '.join(rag.terms(doc['name']+' '+chunk['text']))
        plain=re.sub(r'https?://\S+','',chunk['text'])
        zh=len(re.findall(r'[\u4e00-\u9fff]',plain))
        en=len(re.findall(r'[a-zA-Z]',plain))
        conn.execute('''INSERT INTO chunk_search(chunk_id,document_id,knowledge_base_id,search_terms,has_zh,has_en,embedding)
            VALUES(?,?,?,?,?,?,CAST(? AS vector(1024)))''',
            (chunk['id'],document_id,doc['knowledge_base_id'],search_terms,int(zh>=12),int(en>=40 and zh<en*.12),vector))


def complete():
    if not enabled():
        return False
    return s.one('SELECT COUNT(*) n FROM chunk_search')['n']==s.one('SELECT COUNT(*) n FROM chunks')['n']


def status():
    """Expose whether requests can use PostgreSQL FTS/HNSW instead of a full scan."""
    if not enabled():
        return {'enabled': False, 'complete': False, 'keyword_ready': False, 'vector_ready': False,
                'chunks': 0, 'indexed_chunks': 0, 'missing_vectors': 0, 'path': 'application-scan'}
    chunks = s.one('SELECT COUNT(*) n FROM chunks')['n']
    indexed = s.one('SELECT COUNT(*) n FROM chunk_search')['n']
    missing = s.one('SELECT COUNT(*) n FROM chunk_search WHERE embedding IS NULL')['n']
    complete_index = chunks == indexed
    local = settings.get().embedding.provider == 'local'
    return {'enabled': True, 'complete': complete_index, 'keyword_ready': complete_index,
            'vector_ready': complete_index and local and missing == 0, 'chunks': chunks,
            'indexed_chunks': indexed, 'missing_vectors': missing,
            'path': 'postgresql-fts-pgvector' if complete_index and local and missing == 0 else
                    'postgresql-fts' if complete_index else 'application-scan'}


def ready(mode):
    if not enabled() or not complete():
        return False
    config=settings.get().embedding
    if mode!='keyword' and config.provider!='local':
        return False
    if mode!='keyword' and s.one('SELECT COUNT(*) n FROM chunk_search WHERE embedding IS NULL')['n']:
        return False
    return True


def language_samples(kb_ids):
    if not kb_ids:
        return []
    from .retrieval_planner import SLIDE_ENGLISH_PATTERN, URL_PATTERN
    marks=','.join('?' for _ in kb_ids)
    scope=f'''FROM chunk_search x JOIN chunks c ON c.id=x.chunk_id
        JOIN documents d ON d.id=x.document_id
        WHERE x.knowledge_base_id IN ({marks}) AND d.deleted=0 AND d.status='ready'
        AND d.id=(SELECT MAX(d2.id) FROM documents d2 WHERE d2.name=d.name
            AND d2.knowledge_base_id=d.knowledge_base_id AND d2.deleted=0 AND d2.status='ready')'''
    samples=[]
    for flag in ('has_zh','has_en'):
        row=s.one(f'SELECT c.text,d.file_type {scope} AND x.{flag}=1 LIMIT 1',kb_ids)
        if not row and flag=='has_en':
            # Older indexes set has_en only for longer passages.
            row=s.one(f'''SELECT c.text,d.file_type {scope} AND d.file_type IN ('ppt','pptx')
                AND regexp_replace(c.text,?, '', 'g') ~ ? LIMIT 1''',
                [*kb_ids,URL_PATTERN,SLIDE_ENGLISH_PATTERN])
        if row:samples.append(row)
    return samples


def candidate_limit(top_k):
    """Keep the ANN/FTS pool proportional to the requested evidence count."""
    try:
        minimum=max(40,int(os.getenv('RAG_SEARCH_CANDIDATE_MIN','80')))
        multiplier=max(8,int(os.getenv('RAG_SEARCH_CANDIDATE_MULTIPLIER','20')))
    except ValueError:
        minimum,multiplier=80,20
    return min(400,max(minimum,top_k*multiplier))


def hnsw_ef_search():
    try:
        return min(400,max(40,int(os.getenv('RAG_HNSW_EF_SEARCH','96'))))
    except ValueError:
        return 96


async def candidates(queries,kb_ids,mode,top_k):
    """Return indexed candidates already filtered by knowledge base and version."""
    if not ready(mode):
        return None
    from . import rag
    config=settings.get().embedding
    marks=','.join('?' for _ in kb_ids)
    scope=f'''FROM chunk_search x JOIN documents d ON d.id=x.document_id
        WHERE d.deleted=0 AND d.status='ready' AND x.knowledge_base_id IN ({marks})
        AND d.id=(SELECT MAX(d2.id) FROM documents d2 WHERE d2.name=d.name
          AND d2.knowledge_base_id=d.knowledge_base_id AND d2.deleted=0 AND d2.status='ready')'''
    limit=candidate_limit(top_k)
    query_vectors = await rag.local_query_embeddings(config, [variant['query'] for variant in queries]) if mode != 'keyword' else {}

    def lexical_candidates():
        found_ids=set()
        if mode=='vector':
            return found_ids
        for variant in queries:
            words=list(dict.fromkeys(rag.terms(variant['query'])))[:64]
            if words:
                expression=' | '.join(words)
                found=s.rows(f'''SELECT x.chunk_id {scope} AND x.search_vector @@ to_tsquery('simple',?)
                    ORDER BY ts_rank(x.search_vector,to_tsquery('simple',?)) DESC LIMIT ?''',
                    [*kb_ids,expression,expression,limit])
                found_ids.update(row['chunk_id'] for row in found)
            for anchor in rag.query_anchors(variant['query']):
                found=s.rows(f'''SELECT x.chunk_id {scope} AND x.search_vector @@ to_tsquery('simple',?)
                    ORDER BY x.chunk_id DESC LIMIT 40''', [*kb_ids,anchor])
                found_ids.update(row['chunk_id'] for row in found)
        return found_ids

    def vector_candidates():
        found_ids=set()
        if mode=='keyword':
            return found_ids
        from .local_models import InferenceUnavailable
        for variant in queries:
            vector=query_vectors[variant['query']]
            if len(vector)!=1024:
                raise InferenceUnavailable('pgvector 索引要求 BGE-M3 的 1024 维向量')
            with s.connect() as connection:
                # Filtered HNSW queries may need to scan beyond the first ANN batch.
                connection.execute('SET LOCAL hnsw.iterative_scan = strict_order')
                connection.execute(f'SET LOCAL hnsw.ef_search = {hnsw_ef_search()}')
                found=connection.execute(f'''SELECT x.chunk_id {scope} AND x.embedding IS NOT NULL
                    ORDER BY x.embedding <=> CAST(? AS vector(1024)) LIMIT ?''',
                    [*kb_ids,json.dumps(vector),limit]).fetchall()
            found_ids.update(row['chunk_id'] for row in found)
        return found_ids

    # Keyword and vector index queries are independent. Running them together
    # shortens hybrid retrieval without changing ranking or authorization.
    lexical_ids,vector_ids=await asyncio.gather(
        asyncio.to_thread(lexical_candidates),asyncio.to_thread(vector_candidates))
    result=lexical_ids|vector_ids
    # Preserve adjacent original context used by citation inspection.
    selected=list(result)
    for start in range(0,len(selected),300):
        batch=selected[start:start+300]
        marks=','.join('?' for _ in batch)
        neighbors=s.rows(f'''SELECT DISTINCT n.id FROM chunks n JOIN chunks c
            ON n.document_id=c.document_id AND n.ordinal BETWEEN c.ordinal-1 AND c.ordinal+1
            WHERE c.id IN ({marks})''',batch)
        result.update(row['id'] for row in neighbors)
    return result,query_vectors

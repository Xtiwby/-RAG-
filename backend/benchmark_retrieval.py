"""Measure cold/warm indexed retrieval without calling the chat model."""
import argparse
import asyncio
import json
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / '.env')

from app import rag, store as s


async def benchmark(question, repeats):
    kb_ids = [row['id'] for row in s.rows("SELECT id FROM knowledge_bases WHERE status='active'")]
    if not kb_ids:
        raise RuntimeError('没有可用于测试的启用知识库')
    results = []
    for run in range(1, repeats + 1):
        started = time.perf_counter()
        evidence, meta = await rag.retrieve(
            question, kb_ids, 'hybrid', 6, True, expand_queries=False)
        results.append({
            'run': run,
            'elapsed_ms': round((time.perf_counter() - started) * 1000),
            'result_count': len(evidence),
            'search_index': meta.get('search_index'),
            'embedding': meta.get('embedding'),
        })
    print(json.dumps({'question': question, 'results': results}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--question', default='发动机机油检查需要等待多久')
    parser.add_argument('--repeats', type=int, default=2)
    arguments = parser.parse_args()
    asyncio.run(benchmark(arguments.question, max(1, arguments.repeats)))

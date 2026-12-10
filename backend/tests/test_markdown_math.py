from pathlib import Path

import pytest

from test_api import admin, application_lifespan, client, kb, upload


SAMPLE = Path(__file__).resolve().parents[2] / 'docs' / '09_示例资料' / '数学公式检索样例.md'


@pytest.mark.parametrize(('query', 'section', 'formula'), [
    ('一元二次方程的两个根怎样计算？', '二次方程求根公式',
     r'x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}'),
    (r'\frac{\sum_{i=1}^{n}(x_i-\bar{x})^2}{n-1}', '样本方差',
     r's^2=\frac{\sum_{i=1}^{n}(x_i-\bar{x})^2}{n-1}'),
    ('直流电路的电功率怎么计算？', '电功率', r'\(P=UI\)'),
    ('$ax^2+bx+c=0$', '二次方程求根公式', '$ax^2+bx+c=0$'),
])
def test_markdown_search_returns_the_formula_chunk(admin, query, section, formula):
    kid = kb(admin)
    doc = upload(admin, kid, name=SAMPLE.name, text=SAMPLE.read_text(encoding='utf-8'))
    distractor = upload(admin, kid, name='其他计算公式.md',
                        text=r'# 统计与电路' '\n\n' r'样本均值为 $\bar{x}=\frac{\sum x_i}{n}$。'
                             '\n\n' r'电阻的计算公式为 $R=\frac{U}{I}$。')
    assert doc['status'] == distractor['status'] == 'ready'

    response = client.post('/api/search', headers=admin, json={
        'query': query, 'knowledge_base_ids': [kid], 'mode': 'keyword',
        'top_k': 1, 'rerank': False,
    })
    assert response.status_code == 200, response.text
    results = response.json()['results']
    assert len(results) == 1, response.json()
    hit = results[0]
    assert hit['document_id'] == doc['id']
    assert hit['section'] == section
    assert hit['page'] is None
    assert formula in hit['text']

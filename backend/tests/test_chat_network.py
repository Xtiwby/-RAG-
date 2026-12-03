import asyncio

import pytest

from app import grounding,rag


def test_kimi_client_defaults_to_direct_network(monkeypatch):
    captured={}
    sentinel=object()

    def client(**kwargs):
        captured.update(kwargs)
        return sentinel

    monkeypatch.delenv('RAG_CHAT_NETWORK_MODE',raising=False)
    monkeypatch.setenv('HTTP_PROXY','http://127.0.0.1:1')
    monkeypatch.setenv('HTTPS_PROXY','http://127.0.0.1:1')
    monkeypatch.setattr(rag.httpx,'AsyncClient',client)

    assert rag.new_chat_client() is sentinel
    assert captured['trust_env'] is False
    assert 'proxy' not in captured


def test_kimi_client_supports_an_explicit_proxy(monkeypatch):
    monkeypatch.setenv('RAG_CHAT_NETWORK_MODE','proxy')
    monkeypatch.setenv('RAG_CHAT_PROXY_URL','http://127.0.0.1:21081')
    assert rag.chat_network_options()=={
        'trust_env':False,'proxy':'http://127.0.0.1:21081'
    }


def test_citation_first_preserves_model_connection_error(monkeypatch):
    calls=[]
    async def failed_model(*args,**kwargs):
        calls.append(1)
        if False:
            yield ''
        raise RuntimeError('无法连接模型服务，请检查网络与服务地址')

    monkeypatch.setenv('RAG_QA_VERIFICATION_MODE','citation-first')
    monkeypatch.setenv('RAG_QA_HEDGE_DELAY_SECONDS','0')
    monkeypatch.setattr(rag,'llm_stream',failed_model)

    async def collect():
        return [event async for event in grounding.verified_stream(
            '如何检查发动机机油？',[{
                'text':'关闭发动机后等待数分钟，再检查机油尺。',
                'name':'车辆维修手册','section':'发动机机油','page':12,'version':'v1'
            }]
        )]

    with pytest.raises(RuntimeError,match='无法连接模型服务'):
        asyncio.run(collect())
    assert len(calls)==1

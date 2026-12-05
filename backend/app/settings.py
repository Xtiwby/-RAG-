"""Validated, revisioned runtime settings. Credentials remain in the environment."""
import json
import os
from contextvars import ContextVar
from typing import Literal
from urllib.parse import urlsplit
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator
from . import store as s

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)

class ChatSettings(Strict):
    base_url: str = 'https://api.moonshot.cn/v1'
    model: str = Field(default='kimi-k3.1-pro-highspeed',min_length=1,max_length=100)
    reasoning_effort: Literal['low','high','max'] = 'low'
    timeout_seconds: int = Field(default=120,ge=10,le=600)
    max_tokens: int = Field(default=4096,ge=256,le=32768)
    evidence_limit: int = Field(default=3,ge=1,le=10)

    @field_validator('base_url')
    @classmethod
    def url(cls,value):
        parts=urlsplit(value)
        if parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError('地址必须是无凭据、无查询参数的 HTTP(S) 服务地址')
        return value.rstrip('/')

class EmbeddingSettings(Strict):
    provider: Literal['tfidf','api','local'] = 'tfidf'
    base_url: str = ''
    model: str = Field(default='',max_length=100)
    timeout_seconds: int = Field(default=90,ge=10,le=600)
    device: Literal['auto','cpu','cuda'] = 'auto'
    batch_size: int = Field(default=8,ge=1,le=32)
    max_length: int = Field(default=2048,ge=128,le=8192)

    @model_validator(mode='after')
    def validate_api(self):
        if self.provider=='api':
            if not self.model.strip():
                raise ValueError('API 向量模式必须填写模型名')
            self.base_url=ChatSettings.url(self.base_url)
        elif self.provider=='local':
            if self.model!='BAAI/bge-m3':
                raise ValueError('本地语义模型目前支持 BAAI/bge-m3；请先运行模型准备脚本')
        elif self.base_url:
            self.base_url=ChatSettings.url(self.base_url)
        return self

class RerankingSettings(Strict):
    # Preserve existing configuration/job snapshots until explicitly upgraded.
    provider: Literal['lexical','local'] = 'lexical'
    model: Literal['BAAI/bge-reranker-v2-m3'] = 'BAAI/bge-reranker-v2-m3'
    device: Literal['auto','cpu','cuda'] = 'auto'
    candidate_k: int = Field(default=20,ge=8,le=100)
    batch_size: int = Field(default=4,ge=1,le=16)
    max_length: int = Field(default=1024,ge=128,le=8192)
    timeout_seconds: int = Field(default=120,ge=10,le=600)

class ChunkSettings(Strict):
    size: int = Field(default=800,ge=100,le=8000)
    overlap: int = Field(default=150,ge=0,le=2000)

    @model_validator(mode='after')
    def overlap_check(self):
        if self.overlap>=self.size:
            raise ValueError('重叠长度必须小于片段长度')
        return self

class RetrievalSettings(Strict):
    mode: Literal['vector','keyword','hybrid'] = 'hybrid'
    top_k: int = Field(default=6,ge=1,le=20)
    min_similarity: float = Field(default=.30,ge=0,le=1)
    min_coverage: float = Field(default=.12,ge=0,le=1)
    rerank: bool = True
    cross_language: bool = False
    query_rewrite_timeout_seconds: int = Field(default=20,ge=2,le=60)

class QueueSettings(Strict):
    concurrency: int = Field(default=2,ge=1,le=4)
    max_attempts: int = Field(default=3,ge=1,le=5)

class AnswerQualitySettings(Strict):
    # Old saved requests/jobs retain their old policy until explicitly enabled.
    enabled: bool = False
    repair: bool = True
    max_supplements: int = Field(default=4,ge=1,le=6)
    timeout_seconds: int = Field(default=45,ge=10,le=120)
    context_neighbors: int = Field(default=0,ge=0,le=6)

class AsrSettings(Strict):
    # Cloud credentials stay in RAG_ASR_API_KEY; local inference is keyless.
    provider: Literal['local','api','disabled'] = 'local'
    base_url: str = ''
    model: str = 'small'
    language: str = Field(default='zh',max_length=20)
    timeout_seconds: int = Field(default=300,ge=30,le=1800)
    device: Literal['auto','cpu','cuda'] = 'auto'
    compute_type: Literal['auto','int8','float16','float32'] = 'auto'
    beam_size: int = Field(default=5,ge=1,le=10)

    @field_validator('base_url')
    @classmethod
    def asr_url(cls,value):
        return ChatSettings.url(value) if value else value

    @model_validator(mode='after')
    def validate_api(self):
        if self.provider=='local' and self.model not in {'tiny','base','small','medium','large-v3','turbo','Systran/faster-whisper-tiny'}:
            raise ValueError('本地语音转写模型可选 tiny、base、small、medium、large-v3 或 turbo')
        if self.provider=='api' and (not self.base_url or not self.model.strip()):
            raise ValueError('云端语音转写必须同时配置服务地址和模型名')
        return self

class OcrSettings(Strict):
    provider: Literal['vision','local'] = 'vision'
    auto_image_ocr: bool = False
    pdf_auto_local: bool = True
    pdf_max_pages: int = Field(default=100,ge=1,le=500)

class MediaSettings(Strict):
    auto_transcribe: bool = True
    frame_ocr: bool = False
    frame_interval_seconds: int = Field(default=60,ge=10,le=600)
    max_frames: int = Field(default=8,ge=1,le=32)
    max_duration_seconds: int = Field(default=7200,ge=60,le=36000)

class RuntimeSettings(Strict):
    chat: ChatSettings = Field(default_factory=ChatSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    reranking: RerankingSettings = Field(default_factory=RerankingSettings)
    chunk: ChunkSettings = Field(default_factory=ChunkSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    queue: QueueSettings = Field(default_factory=QueueSettings)
    answer_quality: AnswerQualitySettings = Field(default_factory=AnswerQualitySettings)
    asr: AsrSettings = Field(default_factory=AsrSettings)
    ocr: OcrSettings = Field(default_factory=OcrSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)

active: ContextVar[RuntimeSettings|None]=ContextVar('rag_configuration',default=None)

def defaults():
    asr_provider=os.getenv('RAG_ASR_PROVIDER','').strip().lower()
    if asr_provider not in {'local','api','disabled'}:
        asr_provider='api' if os.getenv('RAG_ASR_BASE_URL') and os.getenv('RAG_ASR_MODEL') else 'local'
    asr_model=os.getenv('RAG_ASR_MODEL','').strip() or ('small' if asr_provider=='local' else '')
    return RuntimeSettings(chat=ChatSettings(base_url=os.getenv('KIMI_BASE_URL','https://api.moonshot.cn/v1'),
        model=os.getenv('KIMI_MODEL','kimi-k3.1-pro-highspeed'),
        reasoning_effort=os.getenv('KIMI_REASONING_EFFORT','low')),
        embedding=EmbeddingSettings(provider='api' if os.getenv('EMBEDDING_BASE_URL') and os.getenv('EMBEDDING_MODEL') else 'tfidf',
          base_url=os.getenv('EMBEDDING_BASE_URL',''),model=os.getenv('EMBEDDING_MODEL','')),
        asr=AsrSettings(provider=asr_provider,base_url=os.getenv('RAG_ASR_BASE_URL',''),model=asr_model,
          device=os.getenv('RAG_ASR_DEVICE','auto'),compute_type=os.getenv('RAG_ASR_COMPUTE_TYPE','auto'),
          beam_size=int(os.getenv('RAG_ASR_BEAM_SIZE','5'))),
        ocr=OcrSettings(provider='local' if os.getenv('RAG_OCR_PROVIDER','').lower()=='local' else 'vision'),
        media=MediaSettings(auto_transcribe=os.getenv('RAG_MEDIA_AUTO_TRANSCRIBE','1')!='0',
          frame_ocr=os.getenv('RAG_VIDEO_FRAME_OCR','').lower() in {'1','true','yes'}),
        retrieval=RetrievalSettings(min_similarity=float(os.getenv('RAG_MIN_SIMILARITY','.3'))))

def get():
    if active.get() is not None:
        return active.get()
    row=s.one('SELECT value FROM system_settings WHERE id=1')
    return RuntimeSettings.model_validate_json(row['value']) if row else defaults()

def read():
    row=s.one('SELECT * FROM system_settings WHERE id=1')
    value=RuntimeSettings.model_validate_json(row['value']) if row else defaults()
    return {'settings':value.model_dump(),'revision':row['revision'] if row else 0,
            'updated_at':row['updated_at'] if row else None,
            'credentials':{'chat':bool(os.getenv('KIMI_API_KEY','').strip() and not os.getenv('KIMI_API_KEY','').startswith('replace-')),'embedding':bool(os.getenv('EMBEDDING_API_KEY','').strip()),'asr':bool(os.getenv('RAG_ASR_API_KEY','').strip())}}

def save(value,expected_revision,user):
    with s.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT revision FROM system_settings WHERE id=1').fetchone()
        revision=row['revision'] if row else 0
        if revision!=expected_revision:
            from fastapi import HTTPException
            raise HTTPException(409,'配置已被其他管理员修改，请刷新后重试')
        c.execute('INSERT OR REPLACE INTO system_settings VALUES(1,?,?,?,?)',(value.model_dump_json(),revision+1,s.now(),user['id']))
    s.audit(user,'修改配置','系统配置',f'配置版本 {revision+1}；未记录密钥',object_id=revision+1)
    return read()

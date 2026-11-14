"""RAG domain models.

Pydantic v2 models for documents, chunks, retrieval results,
ingestion reports, and vector-index status.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Document(BaseModel):
    """A source document before chunking.

    Attributes:
        id: Unique document identifier.
        content: Full document text.
        metadata: Arbitrary key-value metadata.
        source: Origin path or URL.
        title: Human-readable document title.
    """

    id: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    source: str
    title: Optional[str] = None


class Chunk(BaseModel):
    """A text chunk produced by splitting a document.

    Attributes:
        id: Unique chunk identifier.
        content: Chunk text content.
        document_id: Parent document ID.
        metadata: Inherited + chunk-specific metadata.
        start_index: Character offset of the chunk start in the
            parent document.
        end_index: Character offset of the chunk end.
        chunk_index: Zero-based ordinal position within the document.
    """

    id: str
    content: str
    document_id: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    start_index: int = 0
    end_index: int = 0
    chunk_index: int = 0


class RetrievalResult(BaseModel):
    """A single retrieval hit from the vector store.

    Attributes:
        chunk: The matched chunk.
        relevance_score: Cosine-similarity or distance score in ``[0, 1]``.
        source: Source label for provenance tracking.
        chunk_id: Identifier of the matched chunk.
        content: Text content of the chunk.
        score: Relevance score alias.
        metadata: Chunk metadata.
        document_id: Parent document ID.
    """

    chunk: Optional[Chunk] = None
    relevance_score: float = 0.0
    source: str = ""
    chunk_id: str = ""
    content: str = ""
    score: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)
    document_id: str = ""

    def model_post_init(self, __context: Any) -> None:
        if self.chunk is not None:
            if not self.content:
                self.content = self.chunk.content
            if not self.chunk_id:
                self.chunk_id = self.chunk.id
            if not self.metadata:
                self.metadata = self.chunk.metadata
            if not self.document_id:
                self.document_id = self.chunk.document_id
        elif self.chunk_id or self.content:
            self.chunk = Chunk(
                id=self.chunk_id,
                content=self.content,
                document_id=self.document_id,
                metadata=self.metadata,
            )
        if not self.score and self.relevance_score:
            self.score = self.relevance_score
        elif not self.relevance_score and self.score:
            self.relevance_score = self.score
        if not self.source and self.metadata:
            self.source = str(self.metadata.get("source", self.document_id or "knowledge_base"))


class IngestionReport(BaseModel):
    """Summary of a batch document-ingestion run.

    Attributes:
        total_documents: Number of documents submitted.
        total_chunks: Total chunks generated.
        successful: Chunks successfully stored.
        failed: Chunks that failed to store.
        errors: Error descriptions for failed chunks.
        ingested_at: Timestamp of the ingestion run.
    """

    total_documents: int
    total_chunks: int
    successful: int
    failed: int
    errors: List[str] = Field(default_factory=list)
    ingested_at: datetime = Field(default_factory=datetime.now)


class IndexStatus(BaseModel):
    """Health / size snapshot of a ChromaDB collection.

    Attributes:
        collection_name: Name of the vector-store collection.
        total_documents: Unique source documents indexed.
        total_chunks: Total chunk embeddings stored.
        last_updated: Timestamp of the last ingestion.
    """

    collection_name: str
    total_documents: int
    total_chunks: int
    last_updated: Optional[datetime] = None

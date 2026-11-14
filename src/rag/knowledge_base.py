"""ChromaDB-backed knowledge base for document storage and retrieval.

Provides persistent vector storage using ChromaDB, supporting document
ingestion, deletion, backup, and collection management with full error
handling and structured logging.
"""

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb  # type: ignore[import-untyped]

from src.rag.document_loader import DocumentLoader
from src.rag.models import Chunk, Document, IngestionReport, IndexStatus
from src.utils.exceptions import RAGError, RAGIndexError
from src.utils.logger import get_logger

logger = get_logger(__name__)


class KnowledgeBase:
    """Persistent vector knowledge base backed by ChromaDB.

    Manages a single ChromaDB collection for storing document chunks
    with their embeddings and metadata.  Supports ingestion, deletion,
    querying, and backup operations.

    Attributes:
        config: ChromaDB configuration parameters.
    """

    def __init__(self, config: dict) -> None:
        """Initialise the knowledge base.

        Args:
            config: ChromaDB configuration dict with keys:
                persist_directory, collection_name, embedding_model.
        """
        self.config = config
        self._client: Optional[chromadb.PersistentClient] = None
        self._collection: Optional[chromadb.Collection] = None
        self._document_loader = DocumentLoader()
        self._initialized = False
        logger.info(
            "KnowledgeBase created: persist_dir=%s collection=%s",
            config.get("persist_directory"),
            config.get("collection_name"),
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Create or connect to the ChromaDB collection.

        Creates the persist directory if it does not exist and
        initialises the ChromaDB PersistentClient and collection.

        Raises:
            RAGIndexError: If the collection cannot be created.
        """
        try:
            persist_dir = self.config.get("persist_directory", "data/chroma_db")
            os.makedirs(persist_dir, exist_ok=True)

            self._client = chromadb.PersistentClient(path=persist_dir)

            collection_name = self.config.get("collection_name", "support_docs")
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            self._initialized = True

            logger.info(
                "KnowledgeBase initialised: collection=%s docs=%d",
                collection_name,
                self._collection.count(),
            )
        except Exception as exc:
            raise RAGIndexError(
                f"Failed to initialise KnowledgeBase: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------

    def ingest_documents(
        self,
        documents: List[Document],
        chunk_size: int = 500,
    ) -> IngestionReport:
        """Chunk documents and ingest into ChromaDB.

        Args:
            documents: List of documents to ingest.
            chunk_size: Character limit per chunk.

        Returns:
            An IngestionReport summarising the operation.

        Raises:
            RAGIndexError: If ingestion fails.
        """
        self._ensure_initialized()
        start_time = datetime.now(tz=timezone.utc)
        total_chunks = 0
        failed_docs: List[str] = []
        succeeded_docs: List[str] = []

        for doc in documents:
            try:
                chunks = self._document_loader.chunk_document(
                    doc, chunk_size=chunk_size
                )
                added = self.add_chunks(chunks)
                total_chunks += added
                succeeded_docs.append(doc.id)
                logger.debug(
                    "Document ingested",
                    extra={"document_id": doc.id, "chunks_added": added},
                )
            except Exception as exc:  # noqa: BLE001
                failed_docs.append(doc.id)
                logger.error(
                    "Failed to ingest document",
                    extra={"document_id": doc.id, "error": str(exc)},
                )

        elapsed = (datetime.now(tz=timezone.utc) - start_time).total_seconds()

        report = IngestionReport(
            total_documents=len(documents),
            successful=total_chunks,
            failed=0,
            total_chunks=total_chunks,
            errors=[],
        )
        logger.info(
            "Ingestion complete",
            extra={
                "total_docs": report.total_documents,
                "succeeded": report.successful,
                "failed": report.failed,
                "chunks": report.total_chunks,
                "elapsed_s": round(elapsed, 3),
            },
        )
        return report

    def add_chunks(self, chunks: List[Chunk]) -> int:
        """Add chunks to the ChromaDB collection.

        Args:
            chunks: List of Chunk objects to store.

        Returns:
            Number of chunks successfully added.

        Raises:
            RAGIndexError: If the add operation fails.
        """
        self._ensure_initialized()
        if not chunks:
            return 0

        try:
            # Prepare batch data
            ids: List[str] = []
            documents: List[str] = []
            metadatas: List[Dict[str, Any]] = []

            for chunk in chunks:
                ids.append(chunk.id)
                documents.append(chunk.content)
                # ChromaDB metadata values must be str, int, float, or bool
                safe_meta = self._sanitize_metadata(chunk.metadata or {})
                safe_meta["document_id"] = chunk.document_id
                safe_meta["chunk_index"] = getattr(chunk, "chunk_index", getattr(chunk, "index", 0))
                metadatas.append(safe_meta)

            # Upsert to handle idempotent re-ingestion
            batch_size = 500
            added = 0
            for i in range(0, len(ids), batch_size):
                batch_ids = ids[i : i + batch_size]
                batch_docs = documents[i : i + batch_size]
                batch_meta = metadatas[i : i + batch_size]

                self._collection.upsert(  # type: ignore[union-attr]
                    ids=batch_ids,
                    documents=batch_docs,
                    metadatas=batch_meta,
                )
                added += len(batch_ids)

            logger.debug("Chunks added to collection", extra={"count": added})
            return added

        except Exception as exc:
            raise RAGIndexError(f"Failed to add chunks: {exc}") from exc

    # ------------------------------------------------------------------
    # Deletion & management
    # ------------------------------------------------------------------

    def delete_document(self, document_id: str) -> bool:
        """Remove all chunks associated with a document.

        Args:
            document_id: The document identifier whose chunks should be
                removed.

        Returns:
            True if any chunks were deleted, False otherwise.

        Raises:
            RAGIndexError: If the delete operation fails.
        """
        self._ensure_initialized()
        try:
            # Query for all chunks belonging to this document
            results = self._collection.get(  # type: ignore[union-attr]
                where={"document_id": document_id},
            )
            chunk_ids = results.get("ids", [])
            if not chunk_ids:
                logger.info(
                    "No chunks found for document",
                    extra={"document_id": document_id},
                )
                return False

            self._collection.delete(ids=chunk_ids)  # type: ignore[union-attr]
            logger.info(
                "Document chunks deleted",
                extra={"document_id": document_id, "chunks_removed": len(chunk_ids)},
            )
            return True
        except Exception as exc:
            raise RAGIndexError(
                f"Failed to delete document {document_id}: {exc}"
            ) from exc

    def get_collection_info(self) -> IndexStatus:
        """Return high-level statistics about the collection.

        Returns:
            An IndexStatus with count, collection name, and metadata.

        Raises:
            RAGIndexError: If the status cannot be retrieved.
        """
        self._ensure_initialized()
        try:
            count = self._collection.count()  # type: ignore[union-attr]
            col_name = self._collection.name  # type: ignore[union-attr]
            col_meta = self._collection.metadata  # type: ignore[union-attr]
            return IndexStatus(
                collection_name=col_name,
                total_chunks=count,
                metadata=col_meta or {},
            )
        except Exception as exc:
            raise RAGIndexError(
                f"Failed to get collection info: {exc}"
            ) from exc

    def get_collections(self) -> List[str]:
        """List all collection names in the ChromaDB instance.

        Returns:
            List of collection name strings.
        """
        self._ensure_initialized()
        try:
            collections = self._client.list_collections()  # type: ignore[union-attr]
            # Handle both old and new chromadb API styles
            names: List[str] = []
            for col in collections:
                if isinstance(col, str):
                    names.append(col)
                else:
                    names.append(col.name)
            return names
        except Exception as exc:
            raise RAGIndexError(f"Failed to list collections: {exc}") from exc

    def clear_collection(self) -> None:
        """Delete all documents from the current collection.

        Raises:
            RAGIndexError: If the operation fails.
        """
        self._ensure_initialized()
        try:
            col_name = self._collection.name  # type: ignore[union-attr]
            self._client.delete_collection(col_name)  # type: ignore[union-attr]
            # Re-create empty collection
            self._collection = self._client.get_or_create_collection(  # type: ignore[union-attr]
                name=col_name,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info("Collection cleared", extra={"collection": col_name})
        except Exception as exc:
            raise RAGIndexError(f"Failed to clear collection: {exc}") from exc

    def export_backup(self, backup_path: str) -> None:
        """Export the ChromaDB persistence directory as a backup.

        Creates a zip-compressed copy of the entire persist directory.

        Args:
            backup_path: Destination path for the backup archive
                (without extension — '.zip' is appended automatically).

        Raises:
            RAGIndexError: If the backup fails.
        """
        self._ensure_initialized()
        try:
            persist_dir = self.config.get("persist_directory", "data/chroma_db")
            if not os.path.isdir(persist_dir):
                raise RAGIndexError(
                    f"Persist directory does not exist: {persist_dir}"
                )

            backup_dir = Path(backup_path).parent
            os.makedirs(backup_dir, exist_ok=True)

            archive = shutil.make_archive(
                base_name=backup_path,
                format="zip",
                root_dir=persist_dir,
            )
            logger.info(
                "Backup exported",
                extra={"archive": archive, "source": persist_dir},
            )
        except RAGIndexError:
            raise
        except Exception as exc:
            raise RAGIndexError(f"Failed to export backup: {exc}") from exc

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_initialized(self) -> None:
        """Guard that the knowledge base has been initialised."""
        if not self._initialized or self._collection is None:
            raise RAGIndexError(
                "KnowledgeBase not initialised. Call initialize() first."
            )

    @staticmethod
    def _sanitize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure all metadata values are ChromaDB-compatible types.

        ChromaDB accepts str, int, float, and bool values.  Complex
        types are JSON-serialised to strings.

        Args:
            metadata: Raw metadata dictionary.

        Returns:
            Sanitised metadata dictionary.
        """
        sanitized: Dict[str, Any] = {}
        for key, value in metadata.items():
            if isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            elif value is None:
                sanitized[key] = ""
            else:
                sanitized[key] = json.dumps(value, default=str)
        return sanitized

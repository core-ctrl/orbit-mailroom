"""Document loader for ingesting knowledge base files into the RAG pipeline.

Supports loading markdown, plain text, and PDF files from directories,
with configurable chunking strategies that maintain sentence boundaries
and configurable overlap between chunks.
"""

import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.rag.models import Chunk, Document
from src.utils.config_loader import ConfigLoader
from src.utils.exceptions import RAGError
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Supported file extensions for ingestion
SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf"}


class DocumentLoader:
    """Loads and chunks documents for RAG ingestion.

    Handles loading files from disk, extracting text content based on
    file type, and splitting documents into overlapping chunks suitable
    for embedding and retrieval.

    Attributes:
        config: Configuration dictionary for loader behaviour.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise the document loader.

        Args:
            config: Optional configuration overrides. Supports keys:
                - chunk_size (int): Default chunk size in characters.
                - chunk_overlap (int): Default overlap between chunks.
                - supported_extensions (list[str]): File extensions to load.
        """
        self.config = config or {}
        self._chunk_size: int = self.config.get("chunk_size", 500)
        self._chunk_overlap: int = self.config.get("chunk_overlap", 50)
        self._supported_extensions: set[str] = set(
            self.config.get("supported_extensions", SUPPORTED_EXTENSIONS)
        )
        logger.info(
            "DocumentLoader initialised",
            extra={
                "chunk_size": self._chunk_size,
                "chunk_overlap": self._chunk_overlap,
                "extensions": list(self._supported_extensions),
            },
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_directory(self, directory: str) -> List[Document]:
        """Load all supported files from a directory recursively.

        Args:
            directory: Path to the directory to scan.

        Returns:
            List of Document objects, one per file.

        Raises:
            RAGError: If the directory does not exist or is inaccessible.
        """
        dir_path = Path(directory)
        if not dir_path.exists():
            raise RAGError(f"Directory does not exist: {directory}")
        if not dir_path.is_dir():
            raise RAGError(f"Path is not a directory: {directory}")

        documents: List[Document] = []
        file_count = 0

        for root, _dirs, files in os.walk(dir_path):
            for filename in sorted(files):
                file_path = Path(root) / filename
                if file_path.suffix.lower() in self._supported_extensions:
                    try:
                        doc = self.load_file(str(file_path))
                        documents.append(doc)
                        file_count += 1
                    except RAGError as exc:
                        logger.warning(
                            "Skipping file due to load error",
                            extra={"file": str(file_path), "error": str(exc)},
                        )
                    except Exception as exc:  # noqa: BLE001
                        logger.error(
                            "Unexpected error loading file",
                            extra={"file": str(file_path), "error": str(exc)},
                        )

        logger.info(
            "Directory loaded",
            extra={"directory": directory, "files_loaded": file_count},
        )
        return documents

    def load_file(self, file_path: str) -> Document:
        """Load a single file and return a Document.

        Detects file type by extension and delegates to the appropriate
        loader method.

        Args:
            file_path: Absolute or relative path to the file.

        Returns:
            A populated Document instance.

        Raises:
            RAGError: If the file cannot be read or the extension is
                unsupported.
        """
        path = Path(file_path)
        if not path.exists():
            raise RAGError(f"File does not exist: {file_path}")
        if not path.is_file():
            raise RAGError(f"Path is not a file: {file_path}")

        ext = path.suffix.lower()
        if ext not in self._supported_extensions:
            raise RAGError(f"Unsupported file extension '{ext}': {file_path}")

        logger.debug("Loading file", extra={"file": file_path, "type": ext})

        if ext == ".md":
            return self.load_markdown(file_path)
        elif ext == ".pdf":
            return self._load_pdf(file_path)
        else:
            return self.load_text(file_path)

    def load_markdown(self, file_path: str) -> Document:
        """Parse a Markdown file and extract content.

        Strips common markdown formatting artefacts to produce cleaner
        text for embedding while preserving structural information.

        Args:
            file_path: Path to the markdown file.

        Returns:
            A Document with extracted text content.

        Raises:
            RAGError: If the file cannot be read.
        """
        try:
            path = Path(file_path)
            raw_text = path.read_text(encoding="utf-8")

            # Extract title from first heading if present
            title_match = re.match(r"^#\s+(.+)$", raw_text, re.MULTILINE)
            title = title_match.group(1).strip() if title_match else path.stem

            # Light cleanup – keep structure but normalise whitespace
            content = self._clean_markdown(raw_text)

            return self._build_document(
                file_path=file_path,
                content=content,
                title=title,
                doc_type="markdown",
            )
        except UnicodeDecodeError as exc:
            raise RAGError(f"Cannot decode markdown file {file_path}: {exc}") from exc
        except OSError as exc:
            raise RAGError(f"Cannot read file {file_path}: {exc}") from exc

    def load_text(self, file_path: str) -> Document:
        """Parse a plain-text file.

        Args:
            file_path: Path to the text file.

        Returns:
            A Document with the raw text content.

        Raises:
            RAGError: If the file cannot be read.
        """
        try:
            path = Path(file_path)
            content = path.read_text(encoding="utf-8")
            return self._build_document(
                file_path=file_path,
                content=content,
                title=path.stem,
                doc_type="text",
            )
        except UnicodeDecodeError as exc:
            raise RAGError(f"Cannot decode text file {file_path}: {exc}") from exc
        except OSError as exc:
            raise RAGError(f"Cannot read file {file_path}: {exc}") from exc

    def chunk_document(
        self,
        document: Document,
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> List[Chunk]:
        """Split a single document into overlapping chunks.

        Args:
            document: The document to chunk.
            chunk_size: Maximum number of characters per chunk.
            overlap: Number of overlapping characters between chunks.

        Returns:
            Ordered list of Chunk objects.
        """
        text_segments = self._split_text(document.content, chunk_size, overlap)
        chunks: List[Chunk] = []

        for idx, segment in enumerate(text_segments):
            chunk_id = self._generate_chunk_id(document.id, idx)
            chunk = Chunk(
                id=chunk_id,
                document_id=document.id,
                content=segment,
                index=idx,
                metadata={
                    "source": document.source,
                    "title": document.title,
                    "doc_type": document.metadata.get("doc_type", "unknown"),
                    "chunk_index": idx,
                    "total_chunks": len(text_segments),
                },
            )
            chunks.append(chunk)

        logger.debug(
            "Document chunked",
            extra={"document_id": document.id, "chunks": len(chunks)},
        )
        return chunks

    def chunk_documents(
        self,
        documents: List[Document],
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> List[Chunk]:
        """Chunk multiple documents at once.

        Args:
            documents: List of documents to chunk.
            chunk_size: Maximum number of characters per chunk.
            overlap: Number of overlapping characters between chunks.

        Returns:
            Flat list of all resulting chunks.
        """
        all_chunks: List[Chunk] = []
        for doc in documents:
            chunks = self.chunk_document(doc, chunk_size, overlap)
            all_chunks.extend(chunks)
        logger.info(
            "Documents chunked",
            extra={"documents": len(documents), "total_chunks": len(all_chunks)},
        )
        return all_chunks

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_pdf(self, file_path: str) -> Document:
        """Attempt to extract text from a PDF file.

        Uses *PyPDF2* if available; otherwise falls back to a placeholder
        warning so the system degrades gracefully.

        Args:
            file_path: Path to the PDF file.

        Returns:
            A Document containing extracted text.

        Raises:
            RAGError: If the PDF cannot be processed.
        """
        try:
            from PyPDF2 import PdfReader  # type: ignore[import-untyped]

            reader = PdfReader(file_path)
            pages: List[str] = []
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    pages.append(text)
            content = "\n\n".join(pages)
            if not content.strip():
                logger.warning("PDF contained no extractable text", extra={"file": file_path})
                content = ""
            return self._build_document(
                file_path=file_path,
                content=content,
                title=Path(file_path).stem,
                doc_type="pdf",
            )
        except ImportError:
            logger.warning(
                "PyPDF2 not installed – PDF support unavailable. "
                "Install with: pip install PyPDF2"
            )
            raise RAGError(
                f"Cannot load PDF '{file_path}': PyPDF2 is not installed."
            )
        except Exception as exc:  # noqa: BLE001
            raise RAGError(f"Failed to process PDF {file_path}: {exc}") from exc

    @staticmethod
    def _generate_chunk_id(doc_id: str, index: int) -> str:
        """Generate a deterministic chunk ID.

        Args:
            doc_id: Parent document identifier.
            index: Zero-based chunk index within the document.

        Returns:
            A hex-digest string uniquely identifying the chunk.
        """
        raw = f"{doc_id}::chunk::{index}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _split_text(
        self, text: str, chunk_size: int, overlap: int
    ) -> List[str]:
        """Split text into overlapping segments at sentence boundaries.

        The algorithm first splits text into sentences, then greedily
        groups sentences into chunks that respect *chunk_size*. Overlap
        is achieved by rewinding *overlap* characters worth of sentences
        from the end of the previous chunk.

        Args:
            text: The source text.
            chunk_size: Target maximum characters per chunk.
            overlap: Target overlap in characters.

        Returns:
            Ordered list of text segments.
        """
        if not text or not text.strip():
            return []

        # Split into sentences (handles ., !, ? followed by whitespace)
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        # Remove empty strings
        sentences = [s for s in sentences if s.strip()]

        if not sentences:
            return []

        chunks: List[str] = []
        current_chunk: List[str] = []
        current_length = 0

        for sentence in sentences:
            sentence_len = len(sentence)

            # If a single sentence exceeds chunk_size, force-split it
            if sentence_len > chunk_size:
                # Flush current chunk first
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                    current_chunk = []
                    current_length = 0
                # Hard-split the long sentence
                for i in range(0, sentence_len, chunk_size - overlap):
                    part = sentence[i : i + chunk_size]
                    chunks.append(part)
                continue

            # Would adding this sentence exceed the limit?
            projected = current_length + sentence_len + (1 if current_chunk else 0)
            if projected > chunk_size and current_chunk:
                chunks.append(" ".join(current_chunk))

                # Build overlap from trailing sentences of previous chunk
                overlap_chunk: List[str] = []
                overlap_len = 0
                for prev in reversed(current_chunk):
                    if overlap_len + len(prev) > overlap:
                        break
                    overlap_chunk.insert(0, prev)
                    overlap_len += len(prev) + 1

                current_chunk = overlap_chunk
                current_length = sum(len(s) for s in current_chunk) + max(
                    0, len(current_chunk) - 1
                )

            current_chunk.append(sentence)
            current_length += sentence_len + (1 if len(current_chunk) > 1 else 0)

        # Flush remaining
        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks

    @staticmethod
    def _clean_markdown(text: str) -> str:
        """Lightly clean markdown text for embedding.

        Preserves paragraph structure but strips image links, HTML tags,
        and excessive whitespace.

        Args:
            text: Raw markdown content.

        Returns:
            Cleaned text string.
        """
        # Remove images ![alt](url)
        text = re.sub(r"!\[.*?\]\(.*?\)", "", text)
        # Remove HTML tags
        text = re.sub(r"<[^>]+>", "", text)
        # Collapse multiple blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _build_document(
        file_path: str,
        content: str,
        title: str,
        doc_type: str,
    ) -> Document:
        """Construct a Document model from extracted content.

        Args:
            file_path: Original file path (used as source).
            content: Extracted text content.
            title: Document title.
            doc_type: Type descriptor (markdown, text, pdf).

        Returns:
            A fully populated Document instance.
        """
        path = Path(file_path)
        stat = path.stat()
        doc_id = hashlib.sha256(str(path.resolve()).encode()).hexdigest()[:16]

        return Document(
            id=doc_id,
            title=title,
            content=content,
            source=str(path.resolve()),
            metadata={
                "file_size": stat.st_size,
                "modified_at": datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat(),
                "extension": path.suffix.lower(),
                "doc_type": doc_type,
            },
        )

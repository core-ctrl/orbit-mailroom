"""Retriever for querying the knowledge base and returning ranked results.

Supports single-query retrieval, product-filtered retrieval, multi-query
expansion with deduplication, and result re-ranking.  Provides a
formatted context string for downstream LLM consumption.
"""

from typing import Any, Dict, List, Optional

from src.rag.knowledge_base import KnowledgeBase
from src.rag.models import Chunk, RetrievalResult
from src.utils.exceptions import RAGRetrievalError
from src.utils.logger import get_logger

logger = get_logger(__name__)


class Retriever:
    """Query interface to the vector knowledge base.

    Wraps the KnowledgeBase to provide retrieval with query expansion,
    deduplication, re-ranking, and context formatting.

    Attributes:
        config: ChromaDB connection configuration.
        knowledge_base: The underlying KnowledgeBase instance.
    """

    def __init__(
        self,
        knowledge_base: KnowledgeBase,
        config: dict,
    ) -> None:
        """Initialise the retriever.

        Args:
            knowledge_base: An initialised KnowledgeBase instance.
            config: ChromaDB configuration dict.
        """
        self.config = config
        self.knowledge_base = knowledge_base
        self._initialized = True
        logger.info("Retriever created")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def search(self, query: str, top_k: int = 5) -> list:
        """Search the knowledge base and return a list of text chunks.

        This is the primary method used by main.py.

        Args:
            query: Natural-language search query.
            top_k: Maximum number of text chunks to return.

        Returns:
            List of content strings (plain text), ordered by relevance.
        """
        results = self.retrieve(query, top_k=top_k)
        return [r.content for r in results]

    def initialize(self) -> None:
        """Set up the knowledge base if not already initialised.

        Raises:
            RAGRetrievalError: If initialisation fails.
        """
        try:
            if not getattr(self.knowledge_base, "_initialized", False):
                self.knowledge_base.initialize()
            self._initialized = True
            logger.info("Retriever initialised")
        except Exception as exc:
            raise RAGRetrievalError(
                f"Failed to initialise retriever: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Core retrieval
    # ------------------------------------------------------------------

    def retrieve(
        self, query: str, top_k: int = 5
    ) -> List[RetrievalResult]:
        """Retrieve the most relevant chunks for a query.

        Args:
            query: Natural-language search query.
            top_k: Maximum number of results to return.

        Returns:
            List of RetrievalResult objects sorted by relevance.

        Raises:
            RAGRetrievalError: If the query fails.
        """
        self._ensure_initialized()
        try:
            if not query or not query.strip():
                logger.warning("Empty query provided to retrieve()")
                return []

            collection = self.knowledge_base._collection  # type: ignore[union-attr]
            results = collection.query(
                query_texts=[query],
                n_results=min(top_k, max(collection.count(), 1)),
            )
            return self._parse_chromadb_results(results)
        except RAGRetrievalError:
            raise
        except Exception as exc:
            raise RAGRetrievalError(
                f"Retrieval failed for query '{query[:80]}': {exc}"
            ) from exc

    def retrieve_by_product(
        self,
        product: str,
        query: str,
        top_k: int = 5,
    ) -> List[RetrievalResult]:
        """Retrieve chunks filtered by product metadata.

        Args:
            product: Product name to filter on.
            query: Natural-language search query.
            top_k: Maximum number of results to return.

        Returns:
            Filtered and ranked list of RetrievalResult objects.

        Raises:
            RAGRetrievalError: If the query fails.
        """
        self._ensure_initialized()
        try:
            if not query or not query.strip():
                return []

            collection = self.knowledge_base._collection  # type: ignore[union-attr]
            count = collection.count()
            if count == 0:
                return []

            results = collection.query(
                query_texts=[query],
                n_results=min(top_k, count),
                where={"product": product},
            )
            return self._parse_chromadb_results(results)
        except RAGRetrievalError:
            raise
        except Exception as exc:
            # Fallback: if metadata filter fails (e.g. field missing),
            # try unfiltered retrieval
            logger.warning(
                "Product-filtered retrieval failed, falling back to unfiltered",
                extra={"product": product, "error": str(exc)},
            )
            return self.retrieve(query, top_k)

    # ------------------------------------------------------------------
    # Query expansion & multi-query
    # ------------------------------------------------------------------

    def expand_query(self, query: str) -> List[str]:
        """Generate alternative search queries via simple keyword expansion.

        Produces 2–3 reformulations of the original query by
        extracting keywords and creating variations.

        Args:
            query: The original query string.

        Returns:
            List of query strings including the original.
        """
        queries = [query]
        words = query.strip().split()

        if len(words) >= 3:
            # Variation 1: use only the most significant words
            # (skip common short words)
            stopwords = {
                "a", "an", "the", "is", "are", "was", "were", "in",
                "on", "at", "to", "for", "of", "with", "and", "or",
                "but", "not", "this", "that", "it", "i", "my", "me",
                "how", "what", "do", "does", "can", "could", "would",
                "should", "will", "have", "has", "had",
            }
            keywords = [w for w in words if w.lower() not in stopwords]
            if keywords:
                queries.append(" ".join(keywords))

        if len(words) >= 2:
            # Variation 2: reorder — put last noun-phrase first
            mid = len(words) // 2
            reordered = words[mid:] + words[:mid]
            queries.append(" ".join(reordered))

        # Deduplicate while preserving order
        seen: set[str] = set()
        unique: List[str] = []
        for q in queries:
            normalised = q.strip().lower()
            if normalised not in seen:
                seen.add(normalised)
                unique.append(q)

        logger.debug(
            "Query expanded",
            extra={"original": query, "variants": len(unique)},
        )
        return unique

    def multi_query_retrieve(
        self, query: str, top_k: int = 5
    ) -> List[RetrievalResult]:
        """Retrieve using multiple query expansions, then deduplicate.

        Args:
            query: Original query string.
            top_k: Maximum number of final results.

        Returns:
            Deduplicated and re-ranked list of RetrievalResult objects.

        Raises:
            RAGRetrievalError: If retrieval fails.
        """
        self._ensure_initialized()
        queries = self.expand_query(query)
        all_results: List[RetrievalResult] = []

        for q in queries:
            try:
                results = self.retrieve(q, top_k=top_k)
                all_results.extend(results)
            except RAGRetrievalError:
                logger.warning(
                    "Sub-query retrieval failed",
                    extra={"query": q[:80]},
                )

        deduped = self._deduplicate(all_results)
        ranked = self.rerank_results(deduped)
        return ranked[:top_k]

    # ------------------------------------------------------------------
    # Post-processing
    # ------------------------------------------------------------------

    def rerank_results(
        self, results: List[RetrievalResult]
    ) -> List[RetrievalResult]:
        """Sort results by relevance score (descending) and remove duplicates.

        Args:
            results: Unordered list of retrieval results.

        Returns:
            Sorted and deduplicated list.
        """
        deduped = self._deduplicate(results)
        # Sort by score descending (higher = more relevant)
        sorted_results = sorted(
            deduped, key=lambda r: r.score, reverse=True
        )
        return sorted_results

    def format_context(
        self,
        results: List[RetrievalResult],
        max_length: int = 2000,
    ) -> str:
        """Format retrieval results as a plain-text context for an LLM.

        Concatenates result content with source attribution, truncating
        to *max_length* characters.

        Args:
            results: Ordered list of retrieval results.
            max_length: Maximum character length of the output string.

        Returns:
            Formatted context string.
        """
        if not results:
            return ""

        parts: List[str] = []
        current_length = 0

        for idx, result in enumerate(results, 1):
            source = result.metadata.get("source", "unknown") if result.metadata else "unknown"
            title = result.metadata.get("title", "") if result.metadata else ""
            header = f"[Source {idx}: {title or source}]"
            entry = f"{header}\n{result.content}\n"

            if current_length + len(entry) > max_length:
                # Truncate last entry to fit
                remaining = max_length - current_length
                if remaining > len(header) + 10:
                    entry = f"{header}\n{result.content[: remaining - len(header) - 5]}...\n"
                    parts.append(entry)
                break

            parts.append(entry)
            current_length += len(entry)

        context = "\n".join(parts).strip()
        logger.debug(
            "Context formatted",
            extra={"results_used": len(parts), "length": len(context)},
        )
        return context

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _deduplicate(
        self, results: List[RetrievalResult]
    ) -> List[RetrievalResult]:
        """Remove duplicate results by chunk ID.

        When duplicates are found, the instance with the higher score is
        kept.

        Args:
            results: List potentially containing duplicates.

        Returns:
            Deduplicated list preserving the best-scoring instance.
        """
        seen: Dict[str, RetrievalResult] = {}
        for result in results:
            existing = seen.get(result.chunk_id)
            if existing is None or result.score > existing.score:
                seen[result.chunk_id] = result
        return list(seen.values())

    def _parse_chromadb_results(
        self, raw: Dict[str, Any]
    ) -> List[RetrievalResult]:
        """Convert raw ChromaDB query output to RetrievalResult models.

        Args:
            raw: Dictionary returned by ``collection.query()``.

        Returns:
            List of RetrievalResult objects.
        """
        results: List[RetrievalResult] = []
        ids = raw.get("ids", [[]])[0]
        documents = raw.get("documents", [[]])[0]
        distances = raw.get("distances", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]

        for i, chunk_id in enumerate(ids):
            # ChromaDB returns distances; convert to similarity score
            # For cosine distance: similarity = 1 - distance
            distance = distances[i] if i < len(distances) else 0.0
            score = max(0.0, 1.0 - distance)

            content = documents[i] if i < len(documents) else ""
            metadata = metadatas[i] if i < len(metadatas) else {}

            chunk = Chunk(
                id=chunk_id,
                content=content,
                document_id=metadata.get("document_id", "") if metadata else "",
                metadata=metadata or {},
                chunk_index=int(metadata.get("chunk_index", 0)) if metadata else 0,
            )
            result = RetrievalResult(
                chunk=chunk,
                chunk_id=chunk_id,
                content=content,
                score=round(score, 4),
                relevance_score=round(score, 4),
                source=metadata.get("source", metadata.get("document_id", "knowledge_base")) if metadata else "knowledge_base",
                metadata=metadata or {},
                document_id=metadata.get("document_id", "") if metadata else "",
            )
            results.append(result)

        return results

    def _ensure_initialized(self) -> None:
        """Guard that the retriever has been initialised."""
        if not self._initialized or self.knowledge_base is None:
            raise RAGRetrievalError(
                "Retriever not initialised. Call initialize() first."
            )

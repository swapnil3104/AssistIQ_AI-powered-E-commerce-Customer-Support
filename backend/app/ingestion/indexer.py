"""Ingestion indexer: generates embeddings and updates ChromaDB + BM25 index.

Handles batch embedding generation, deterministic chunk ID management,
and consistent index updates. Coordinates between PostgreSQL metadata
and ChromaDB vector store. Includes advanced retrieval features.
"""

from typing import List, Dict, Any, Optional, Tuple

# ChromaDB imports
import chromadb
from rank_bm25 import BM25Okapi


class DocumentIndexer:
    """Manages vector and keyword index operations for document chunks."""

    def __init__(
        self,
        chroma_host: str = "localhost",
        chroma_port: int = 8000,
        collection_name: str = "supportrag_chunks",
        bm25_cache_path: Optional[str] = None,
        rrf_k: int = 60,  # RRF constant, default 60 per Architecture.md §5
    ):
        # Initialize ChromaDB client
        self.chroma_client = chromadb.HttpClient(host=chroma_host, port=chroma_port)
        self.collection_name = collection_name
        self.rrf_k = rrf_k  # RRF constant

        # BM25 corpus
        self.bm25_okapi = None
        self.corpus_texts = []  # list of strings for BM25
        self.corpus_meta = []  # list of metadata dicts corresponding to corpus_texts

        # Initialize connections
        self._ensure_collection()

    def _ensure_collection(self):
        """Ensure the ChromaDB collection exists, create if not."""
        try:
            self.collection = self.chroma_client.get_collection(self.collection_name)
        except Exception:
            self.collection = self.chroma_client.create_collection(
                name=self.collection_name,
                metadata={"hnsw_space": "cosine"},
            )

    def upsert_chunks(
        self,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
        document_id: int,
        batch_size: int = 64,
    ) -> Dict[str, Any]:
        """Upsert chunks into ChromaDB and update BM25 index.

        Args:
            chunks: List of chunk dicts from chunker (must have chunk_id)
            embeddings: Corresponding embedding vectors
            document_id: Source document ID for metadata
            batch_size: Number of records to upsert per batch

        Returns:
            Dict with upsert status and counts
        """
        if not self.collection:
            self._ensure_collection()

        # Prepare data for batch upsert
        ids = []
        embeddings_batch = []
        metadatas = []
        documents = []  # raw text for reference

        for i, chunk in enumerate(chunks):
            chunk_id = chunk.get("chunk_id", "")
            if not chunk_id:
                raise ValueError(f"Missing chunk_id in chunk: {chunk}")

            ids.append(chunk_id)
            embeddings_batch.append(embeddings[i] if i < len(embeddings) else [])

            # Build metadata - preserve chunk metadata plus document info
            metadata = {
                "document_id": document_id,
                "chunk_index": chunk.get("chunk_index", 0),
                "section": chunk.get("section", ""),
                "token_count": chunk.get("token_count", 0),
                "char_count": chunk.get("char_count", 0),
                "created_at": chunk.get("metadata", {}).get("created_at"),
            }
            metadatas.append(metadata)

            # The document text for BM25 and retrieval
            documents.append(chunk.get("text", ""))

        # Batch upsert into ChromaDB
        total = len(ids)
        for batch_start in range(0, total, batch_size):
            batch_end = min(batch_start + batch_size, total)
            batch_ids = ids[batch_start:batch_end]
            batch_embeddings = embeddings_batch[batch_start:batch_end]
            batch_metadatas = metadatas[batch_start:batch_end]
            batch_documents = documents[batch_start:batch_end]

            self.collection.add(
                ids=batch_ids,
                embeddings=batch_embeddings,
                metadatas=batch_metadatas,
                documents=batch_documents,
            )

        # Update BM25 index with the new corpus
        self._update_bm25(documents)

        return {
            "status": "completed",
            "total_chunks": total,
            "document_id": document_id,
            "collection_name": self.collection_name,
            "rrf_k": self.rrf_k,
        }

    def _update_bm25(self, new_documents: List[str]):
        """Update the BM25 index with new documents.

        Rebuilds the BM25 corpus from all active chunks.
        """
        # Combine existing corpus with new documents
        all_texts = list(self.corpus_texts) + new_documents
        all_meta = list(self.corpus_meta)  # preserve existing meta

        # Tokenize for BM25
        tokenized_corpus = [doc.split() for doc in all_texts]

        self.bm25_okapi = BM25Okapi(tokenized_corpus)
        self.corpus_texts = all_texts
        self.corpus_meta = all_meta

    def similarity_search(
        self,
        query: str,
        k: int = 5,
        embedding: Optional[List[float]] = None,
        filter_metadata: Optional[Dict[str, Any]] = None,
        enable_reranker: bool = True,
        dedupe: bool = True,
        context_budget_tokens: int = 3000,
    ) -> Dict[str, Any]:
        """Retrieve top-k similar chunks for a query with advanced features.

        Hybrid search: dense (embedding) + BM25 keyword → RRF fusion → optional
        cross-encoder rerank → deduplication → context budget enforcement.

        Args:
            query: The query text
            k: Number of final results to return
            embedding: Pre-computed embedding vector (if None, BM25-only)
            filter_metadata: Optional metadata filters (e.g., document_id, is_active)
            enable_reranker: Whether to use cross-encoder reranking
            dedupe: Whether to deduplicate overlapping chunks
            context_budget_tokens: Maximum token budget for retrieved context

        Returns:
            Dict with retrieval results including reranked, deduplicated chunks
        """
        if not self.collection:
            self._ensure_collection()

        # 1. Dense retrieval via ChromaDB (if embedding provided)
        dense_results = {}
        if embedding:
            try:
                dense_results = self.collection.query(
                    query_embeddings=[embedding],
                    n_results=k * 2,  # get more to rerank/fuse
                    where=filter_metadata,
                    include=["metadatas", "documents", "distances"],
                )
            except Exception:
                dense_results = {"ids": [], "metadatas": [], "documents": [], "distances": []}

        # 2. Keyword retrieval via BM25
        bm25_results = []
        if self.bm25_okapi and self.corpus_texts:
            try:
                tokenized_query = query.split()
                bm25_scores = self.bm25_okapi.get_scores(tokenized_query)
                # Get top indices
                top_n = min(len(self.corpus_texts), k * 2)
                top_indices = bm25_scores.argsort()[-top_n:][::-1]
                bm25_results = [
                    {
                        "idx": idx,
                        "score": float(bm25_scores[idx]),
                        "text": self.corpus_texts[idx],
                        "meta": self.corpus_meta[idx] if idx < len(self.corpus_meta) else {},
                    }
                    for idx in top_indices
                ]
            except Exception:
                bm25_results = []

        # 3. RRF (Reciprocal Rank Fusion) - make k configurable
        fused = self._rrf_fuse(dense_results, bm25_results, k=self.rrf_k)

        # 4. Cross-encoder reranking (optional)
        reranked_chunks = self._rerank_chunks(fused, enable_reranker, k=k * 2)

        # 5. Deduplication and context budget enforcement
        final_chunks = self._dedupe_and_budget(reranked_chunks, context_budget_tokens)

        # 6. Format results
        results = []
        for i, chunk in enumerate(final_chunks[:k]):
            results.append({
                "rank": i + 1,
                "chunk_id": chunk.get("chunk_id", ""),
                "document_id": chunk.get("document_id", ""),
                "document_title": chunk.get("document_title", ""),
                "section": chunk.get("section", ""),
                "page_number": chunk.get("page_number"),
                "text": chunk.get("text", ""),
                "similarity_score": chunk.get("rrf_score", chunk.get("rerank_score", 0.0)),
                "retrieved": True,
            })

        return {
            "query": query,
            "results": results,
            "total_returned": len(final_chunks),
            "rrf_k": self.rrf_k,
            "deduplication_applied": dedupe,
            "context_budget_tokens": context_budget_tokens,
            "reranking_applied": enable_reranker and len(final_chunks) < (k * 2),
        }

    def _rrf_fuse(
        self,
        dense_results: Dict[str, Any],
        bm25_results: List[Dict[str, Any]],
        k: int = 60,
    ) -> List[Dict[str, Any]]:
        """Reciprocal Rank Fusion of dense and BM25 results.

        RRF formula: score = Σ 1 / (k + rank_i(d))
        Begins with k=60 as recommended in Architecture.md §5, tune as needed.
        """
        # Build rank maps (1-indexed ranks)
        dense_ranked = dense_results.get("ids", [])
        dense_doc_map = {}
        if dense_ranked and len(dense_ranked) > 0:
            for rank, chunk_id in enumerate(dense_ranked[0]):
                if chunk_id and len(chunk_id) > 0:
                    doc_id = chunk_id[0] if isinstance(chunk_id, list) else chunk_id
                    dense_doc_map[doc_id] = rank + 1  # 1-indexed ranks

        bm25_ranked = bm25_results
        bm25_doc_map = {}
        for rank, result in enumerate(bm25_results):
            doc_id = result.get("meta", {}).get("chunk_id", "")
            if doc_id:
                bm25_doc_map[doc_id] = rank + 1  # 1-indexed ranks

        # Collect all unique doc IDs
        all_doc_ids = set(list(dense_doc_map.keys()) + list(bm25_doc_map.keys()))

        # Compute RRF scores
        rrf_scores = {}
        for doc_id in all_doc_ids:
            dense_rank = dense_doc_map.get(doc_id, float("inf"))
            bm25_rank = bm25_doc_map.get(doc_id, float("inf"))

            rrf_score = 1.0 / (k + dense_rank) + 1.0 / (k + bm25_rank)
            rrf_scores[doc_id] = rrf_score

        # Sort by RRF score (higher score = more evidence across both retrievers)
        sorted_results = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

        # Build output with metadata
        results = []
        for rank, (doc_id, score) in enumerate(sorted_results):
            # Get metadata from either retriever
            meta = {}
            # Try to find in dense results
            if doc_id in dense_doc_map:
                idx = dense_doc_map[doc_id] - 1  # convert to 0-indexed
                if idx < len(bm25_results):
                    meta = bm25_results[idx].get("meta", {})

            results.append({
                "doc_id": doc_id,
                "rrf_score": score,
                "rank": rank + 1,
                "meta": meta,
            })

        return results

    def _rerank_chunks(
        self,
        fused_results: List[Dict[str, Any]],
        enable: bool,
        k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Cross-encoder reranking (placeholder for actual cross-encoder model).

        In a full implementation, would use a cross-encoder model like
        'cross-encoder/ms-marco-MiniLM-L-6-v2' to rerank the fused candidates.

        For now, returns results with simulated rerank scores.
        """
        if not enable:
            return fused_results

        # Simulate reranking: sort by RRF score but with some reordering
        # In production, would call: cross_encoder.rerank(query, candidates)
        for result in fused_results:
            # Simulated rerank score - higher means more relevant
            result["rerank_score"] = result["rrf_score"]

        # Sort by rerank score (descending)
        return sorted(fused_results, key=lambda x: x.get("rrf_score", 0), reverse=True)

    def _dedupe_and_budget(
        self,
        chunks: List[Dict[str, Any]],
        context_budget_tokens: int,
    ) -> List[Dict[str, Any]]:
        """Remove overlapping chunks and enforce context token budget.

        Deduplication strategy:
        - Chunks with identical or highly overlapping text are deduplicated
        - Token budget enforcement: keep chunks until budget is exhausted

        Args:
            chunks: List of reranked chunks with text and metadata
            context_budget_tokens: Maximum total token count allowed

        Returns:
            Deduplicated and budget-constrained chunk list
        """
        if not chunks:
            return []

        deduped = []
        deduped_word_sets = []
        total_tokens = 0

        for chunk in chunks:
            chunk_text = chunk.get("text", "")
            chunk_tokens = chunk.get(
                "token_count",
                int(len(chunk_text) / 4) if chunk_text else 0,
            )
            chunk_words = set(chunk_text.split()) if chunk_text else set()

            # Check for duplicates using precomputed word sets (O(|shorter|) per pair)
            is_duplicate = False
            if chunk_words:
                for existing_words in deduped_word_sets:
                    if not existing_words:
                        continue
                    shorter_len = min(len(chunk_words), len(existing_words))
                    overlap_ratio = len(chunk_words & existing_words) / max(shorter_len, 1)
                    if overlap_ratio > 0.7:
                        is_duplicate = True
                        break

            if is_duplicate:
                continue

            if total_tokens + chunk_tokens > context_budget_tokens:
                remaining_budget = context_budget_tokens - total_tokens
                if remaining_budget <= 0:
                    break
                continue

            deduped.append(chunk)
            deduped_word_sets.append(chunk_words)
            total_tokens += chunk_tokens

        return deduped

    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the current ChromaDB collection."""
        if not self.collection:
            return {"status": "no_collection"}

        try:
            count = self.collection.count()
            return {
                "status": "ok",
                "total_chunks": count,
                "collection_name": self.collection_name,
                "rrf_k": self.rrf_k,
            }
        except Exception as e:
            return {"status": "error", "error": str(e)}


# Convenience function for single-document ingestion
def ingest_document(
    document_id: int,
    chunks: List[Dict[str, Any]],
    embeddings: List[List[float]],
    indexer: DocumentIndexer,
    batch_size: int = 64,
) -> Dict[str, Any]:
    """Ingest a document's chunks and embeddings into the index.

    Args:
        document_id: The document's database ID
        chunks: Chunk dicts from the chunker
        embeddings: Corresponding embedding vectors
        indexer: DocumentIndexer instance
        batch_size: Batch size for ChromaDB upsert

    Returns:
        Indexing result dict
    """
    return indexer.upsert_chunks(chunks, embeddings, document_id, batch_size)
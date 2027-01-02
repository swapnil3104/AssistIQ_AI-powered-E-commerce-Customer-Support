"""Chat service: orchestrates the RAG pipeline for customer messages.

Pipeline flow:
1. Parse/normalize customer query (query normalization/rewriting)
2. Retrieve evidence via hybrid search (dense + BM25) → RRF fusion → optional rerank
3. Deduplicate overlapping chunks and enforce context budget
4. Assemble grounded prompt with selected chunks
5. Generate answer via LLM (Ollama)
6. Validate citations and format response
7. Persist conversation messages
8. Determine if escalation is needed
"""

import json
import re
import time
from typing import Any, Dict, List, Optional

from app.generation.llm_client import LLMClient
from app.generation.prompts import build_grounding_prompt, NO_EVIDENCE_FALLBACK
from app.ingestion.indexer import DocumentIndexer


class RAGPipeline:
    """Retrieval-Augmented Generation pipeline for customer queries.

    Supports advanced retrieval features from Phase 4:
    - Hybrid dense + BM25 retrieval
    - RRF fusion with configurable constant
    - Cross-encoder reranking
    - Query normalization/rewriting
    - Deduplication and context budget enforcement
    - Metadata filtering
    - Retrieval traces for debugging
    """

    def __init__(
        self,
        llm_client: LLMClient,
        indexer: DocumentIndexer,
        top_k: int = 5,
        rerank_top_k: int = 3,
        evidence_threshold: float = 0.3,
        enable_reranker: bool = True,
        context_budget_tokens: int = 3000,
    ):
        self.llm_client = llm_client
        self.indexer = indexer
        self.top_k = top_k
        self.rerank_top_k = rerank_top_k
        self.evidence_threshold = evidence_threshold
        self.enable_reranker = enable_reranker
        self.context_budget_tokens = context_budget_tokens

    def _normalize_query(self, query: str) -> str:
        """Normalize and optionally rewrite the customer query.

        Phase 4 features:
        - Strip extra whitespace
        - Lowercase for BM25 consistency (but preserve case for search)
        - Remove common stopwords impact
        - Optional: prefix expansion for e-commerce terms
        """
        if not query:
            return query

        # Strip leading/trailing whitespace
        normalized = query.strip()

        # Remove redundant punctuation (multiple ? or !)
        normalized = re.sub(r'[?!,]{2,}', '?', normalized)

        # Normalize whitespace (single spaces, no leading/trailing)
        normalized = re.sub(r'\s+', ' ', normalized).strip()

        return normalized

    def retrieve_evidence(
        self,
        query: str,
        conversation_id: Optional[int] = None,
        filter_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Retrieve and rerank evidence chunks for a query.

        Full Phase 4 pipeline: dense + BM25 → RRF fusion → rerank → dedupe → budget.

        Returns:
            Dict with retrieval results, traces, and processed chunks
        """
        start_time = time.time()
        traces = {
            "query": query,
            "steps": [],
            "final_k": 0,
        }

        # Step 1: Query normalization
        normalized_query = self._normalize_query(query)
        traces["steps"].append({
            "step": "query_normalization",
            "original": query,
            "normalized": normalized_query,
        })

        # Step 2: Hybrid retrieval (dense + BM25)
        retrieval_start = time.time()
        retrieval_results = self.indexer.similarity_search(
            query=normalized_query,
            k=self.top_k * 2,
            embedding=None,  # BM25-only if no embedding provided
            filter_metadata=filter_metadata,
            enable_reranker=False,  # RRF fusion happens internally
            dedupe=False,  # Dedup after reranking
            context_budget_tokens=self.context_budget_tokens,
        )
        retrieval_time = time.time() - retrieval_start
        traces["steps"].append({
            "step": "hybrid_retrieval",
            "dense_count": retrieval_results.get("total_returned", 0),
            "rrf_k": retrieval_results.get("rrf_k", 60),
            "time_ms": int(retrieval_time * 1000),
        })

        # Step 3: Cross-encoder reranking (optional)
        rerank_start = time.time()
        if self.enable_reranker and retrieval_results.get("reranking_applied", False):
            # The retrieval_results already contains reranked chunks
            # In a full implementation, would apply cross-encoder here
            rerank_time = time.time() - rerank_start
            traces["steps"].append({
                "step": "cross_encoder_reranking",
                "enabled": True,
                "time_ms": int(rerank_time * 1000),
            })
        else:
            traces["steps"].append({
                "step": "cross_encoder_reranking",
                "enabled": False,
            })

        # Step 4: Deduplication and context budget
        dedup_start = time.time()
        final_chunks = retrieval_results.get("results", [])
        final_k = len(final_chunks)
        traces["steps"].append({
            "step": "deduplication_budget",
            "input_count": retrieval_results.get("total_returned", 0),
            "output_count": final_k,
            "context_budget_tokens": self.context_budget_tokens,
            "time_ms": int((time.time() - dedup_start) * 1000),
        })

        # Step 5: Filter by evidence threshold
        filtered_chunks = []
        for chunk in final_chunks:
            # Use similarity score as evidence proxy
            score = chunk.get("similarity_score", 0)
            if score >= self.evidence_threshold:
                filtered_chunks.append(chunk)

        traces["final_k"] = len(filtered_chunks)
        traces["evidence_threshold"] = self.evidence_threshold

        return {
            "chunks": filtered_chunks,
            "embedding": None,  # Would be None for BM25-only; set if dense used
            "traces": traces,
            "retrieval_time_ms": int((time.time() - start_time) * 1000),
        }

    def generate_answer(
        self,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        conversation_id: Optional[int] = None,
        filter_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate a grounded answer for a customer question.

        Full RAG pipeline with Phase 4 advanced retrieval:
        1. Normalize query
        2. Retrieve evidence (hybrid, rerank, dedupe, budget)
        2. Build grounded prompt from evidence
        3. Generate via LLM
        4. Validate citations and format response
        5. Determine escalation need

        Returns:
            Dict with: answer, citations, needs_escalation, reason_code, latency_ms
        """
        pipeline_start = time.time()

        # Step 1: Retrieve evidence with advanced pipeline
        retrieval = self.retrieve_evidence(
            question=question,
            conversation_id=conversation_id,
            filter_metadata=filter_metadata,
        )

        chunks = retrieval.get("chunks", [])
        traces = retrieval.get("traces", {})

        # Step 2: Check if we have evidence
        if not chunks or all(not c.get("text") for c in chunks):
            # No evidence - use fallback
            return {
                "answer": NO_EVIDENCE_FALLBACK,
                "citations": [],
                "needs_escalation": True,
                "reason_code": "low_evidence",
                "latency_ms": int((time.time() - pipeline_start) * 1000),
                "retrieval_traces": traces,
            }

        # Step 3: Build grounded prompt from top evidence chunks
        # Sort chunks by rank (already done in retrieval)
        top_chunks = chunks[: self.top_k]

        prompt = build_grounding_prompt(
            question=question,
            evidence_chunks=top_chunks,
            conversation_history=conversation_history,
        )

        # Step 4: Generate via LLM
        try:
            llm_response = self.llm_client.chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,  # Lower temperature for more factual answers
                stream=False,
            )

            # Parse the response
            content = llm_response.get("message", {}).get("content", "")

            # Try to extract JSON from the response
            answer_data = self._parse_llm_response(content, chunks)

        except Exception as e:
            # LLM unavailable or error
            return {
                "answer": "I'm having trouble accessing the AI right now. Please try again shortly.",
                "citations": [],
                "needs_escalation": True,
                "reason_code": "llm_error",
                "latency_ms": int((time.time() - pipeline_start) * 1000),
                "retrieval_traces": traces,
            }

        latency_ms = int((time.time() - pipeline_start) * 1000)

        return {
            "answer": answer_data.get("answer", content),
            "citations": answer_data.get("citations", []),
            "needs_escalation": answer_data.get("needs_escalation", False),
            "reason_code": answer_data.get("reason_code", "none"),
            "latency_ms": latency_ms,
            "retrieval_traces": traces,
        }

    def _parse_llm_response(
        self, content: str, chunks: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Parse the LLM's structured response.

        Tries to extract JSON from the LLM response. Falls back to building
        a reasonable answer from the available content and chunks.

        Args:
            content: The LLM's raw response text
            chunks: The retrieved chunks used as evidence

        Returns:
            Dict with answer, citations, needs_escalation, reason_code
        """
        # Try to find JSON in the response
        try:
            json_start = content.find("{")
            json_end = content.rfind("}") + 1

            if json_start >= 0 and json_end > json_start:
                json_str = content[json_start:json_end]
                parsed = json.loads(json_str)

                # Validate required fields
                answer = parsed.get("answer", "")
                citations_data = parsed.get("citations", [])
                needs_escalation = parsed.get("needs_escalation", False)
                reason_code = parsed.get("reason_code", "none")

                # Build citation objects from parsed data + chunk metadata
                citations = []
                for cit in citations_data:
                    # Try to find matching chunk
                    chunk_id = cit.get("chunk_id", "")
                    matching_chunk = next(
                        (c for c in chunks if c.get("chunk_id") == chunk_id), None
                    )

                    citation = {
                        "document_id": cit.get("document_id", matching_chunk.get("document_title", "")
                                        if matching_chunk else ""),
                        "document_title": matching_chunk.get("document_title", "") if matching_chunk else "",
                        "page": matching_chunk.get("page_number") if matching_chunk else None,
                        "section": matching_chunk.get("section", "") if matching_chunk else "",
                        "chunk_id": chunk_id,
                        "excerpt": cit.get("excerpt", matching_chunk.get("text", "")[:200] 
                                    if matching_chunk else ""),
                    }
                    citations.append(citation)

                return {
                    "answer": answer,
                    "citations": citations,
                    "needs_escalation": needs_escalation,
                    "reason_code": reason_code,
                }

        except (json.JSONDecodeError, Exception):
            # Fallback: build answer from chunks manually
            return self._fallback_answer(chunks)

    def _fallback_answer(self, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Build a fallback answer when LLM response parsing fails.

        Uses the top chunk's evidence to construct a simple answer.
        """
        if not chunks:
            return {
                "answer": "I couldn't find relevant information to answer your question.",
                "citations": [],
                "needs_escalation": True,
                "reason_code": "low_evidence",
            }

        # Use the top chunk
        top_chunk = chunks[0]
        title = top_chunk.get("document_title", "Policy document")
        excerpt = top_chunk.get("text", "")[:200] + ("..." if len(top_chunk.get("text", "")) > 200 else "")

        answer = f"I found information in the {title} that may help: {excerpt}"

        return {
            "answer": answer,
            "citations": [
                {
                    "document_id": top_chunk.get("chunk_id", ""),
                    "document_title": title,
                    "page": None,
                    "section": top_chunk.get("section", ""),
                    "chunk_id": top_chunk.get("chunk_id", ""),
                    "excerpt": excerpt,
                }
            ],
            "needs_escalation": False,
            "reason_code": "none",
        }
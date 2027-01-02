from functools import lru_cache
import socket
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.routes_commerce import get_customer_profile_for_user, serialize_order
from app.core.commerce_db import get_commerce_db
from app.core.config import settings
from app.core.db import get_db
from app.core.rate_limit import make_rate_limit_dependency
from app.core.security import get_current_user
from app.generation.llm_client import LLMClient
from app.models import Conversation, Message, User
from app.models.commerce import Order
from app.services.chat_service import DocumentIndexer, RAGPipeline
from app.services.conversation_memory import ConversationMemory, get_conversation_memory
from app.services.intent_orchestrator import HybridIntentOrchestrator, build_welcome_message

router = APIRouter(prefix="/chat", tags=["chat"])
_chat_rate_limit = make_rate_limit_dependency(
    max_requests=settings.rate_limit_chat_per_minute,
    window_seconds=60,
    scope="chat_message",
)


@lru_cache(maxsize=1)
def _get_shared_indexer() -> DocumentIndexer:
    return DocumentIndexer(
        chroma_host=settings.chroma_host,
        chroma_port=settings.chroma_port,
    )


@lru_cache(maxsize=1)
def _get_shared_llm_client() -> LLMClient:
    return LLMClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
    )


def _is_chroma_reachable(host: str, port: int, timeout: float = 0.25) -> bool:
    """Fast TCP probe so offline ChromaDB falls back immediately without hanging."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _run_rag_pipeline(
    question: str,
    conversation_history: List[Dict[str, str]],
    conversation_id: int,
) -> Dict[str, Any]:
    """Invoke the existing RAGPipeline safely (caller handles exceptions/fallback)."""
    if not _is_chroma_reachable(settings.chroma_host, settings.chroma_port):
        raise ConnectionError(
            f"ChromaDB unavailable at {settings.chroma_host}:{settings.chroma_port}"
        )
    rag_pipeline = RAGPipeline(
        llm_client=_get_shared_llm_client(),
        indexer=_get_shared_indexer(),
        top_k=5,
        rerank_top_k=3,
    )
    return rag_pipeline.generate_answer(
        question=question,
        conversation_history=conversation_history,
        conversation_id=conversation_id,
        filter_metadata={"document_id": None},
    )


class ChatRequest(BaseModel):
    """Message request from customer (backward compatible with {message} only)."""

    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[int] = Field(default=None, ge=1)
    order_code: Optional[str] = Field(default=None, max_length=40)
    action_id: Optional[str] = Field(default=None, max_length=64)
    selected_items: Optional[List[str]] = Field(default=None)
    confirmed: Optional[bool] = Field(default=None)
    issue_description: Optional[str] = Field(default=None, max_length=2000)


class NewConversationRequest(BaseModel):
    """Optional payload when starting a new order-aware conversation."""

    order_code: Optional[str] = Field(default=None, max_length=40)


class AttachOrderRequest(BaseModel):
    """Attach or clear an order_code on an existing conversation."""

    order_code: Optional[str] = Field(default=None, max_length=40)


class ChatResponse(BaseModel):
    """Response from chat endpoint."""

    conversation_id: Optional[int] = None
    answer: str
    citations: list = []
    ticket_number: Optional[str] = None
    needs_escalation: bool = False
    reason_code: str = "none"
    intent: str = "general"
    order_code: Optional[str] = None
    order_summary: Optional[Dict[str, Any]] = None
    quick_replies: List[Dict[str, Any]] = []
    selectable_items: List[Dict[str, Any]] = []
    selectable_orders: List[Dict[str, Any]] = []
    refund_details: List[Dict[str, Any]] = []
    requires_confirmation: bool = False
    pending_action: Optional[Dict[str, Any]] = None
    is_demo_data: bool = True


def _resolve_owned_order_for_user(
    commerce_db: Session,
    username: str,
    order_code: str,
) -> Dict[str, Any]:
    """Fetch and serialize an order after verifying it belongs to the user."""
    profile = get_customer_profile_for_user(commerce_db, username)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No commerce customer profile is linked to this account.",
        )
    order = (
        commerce_db.query(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.delivery),
            joinedload(Order.payments),
            joinedload(Order.refunds),
        )
        .filter(Order.order_code == order_code.strip().upper())
        .first()
    )
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_code}' not found.",
        )
    if order.customer_id != profile.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to attach this order.",
        )
    return serialize_order(order)


@router.post("/message", response_model=ChatResponse, dependencies=[Depends(_chat_rate_limit)])
def send_message(
    request: ChatRequest,
    db: Session = Depends(get_db),
    commerce_db: Session = Depends(get_commerce_db),
    current_user: User = Depends(get_current_user),
    memory: ConversationMemory = Depends(get_conversation_memory),
):
    """Send a message and receive an order-aware, hybrid-orchestrated response.

    Routes transactional queries (orders, items, delivery, cancellation, refunds)
    to structured commerce_demo.db, escalations/complaints to TicketService, and
    policy questions to Advanced RAG (with local Docs/policies BM25 fallback).
    """
    # Step 1: Resolve or create the target conversation (strictly scoped to current_user)
    conversation: Optional[Conversation] = None
    if request.conversation_id is not None:
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == request.conversation_id,
                Conversation.user_id == current_user.id,
            )
            .first()
        )
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found or access denied",
            )
    else:
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.user_id == current_user.id,
                Conversation.status == "active",
            )
            .order_by(Conversation.created_at.desc())
            .first()
        )

    # Step 2: Bounded recent-turn context retrieval (before adding the new message)
    recent_context = memory.get_recent_messages(
        conversation_id=conversation.id if conversation else 0,
        user_id=current_user.id,
        limit=15,
        include_summary=True,
    )

    if not conversation:
        conversation = Conversation(user_id=current_user.id, status="active")
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    # Step 3: Persist customer message
    customer_message = Message(
        conversation_id=conversation.id,
        sender_role="customer",
        content=request.message,
    )
    db.add(customer_message)
    db.commit()
    db.refresh(customer_message)

    # Step 4: Run hybrid intent orchestration
    orchestrator = HybridIntentOrchestrator(
        db=db,
        commerce_db=commerce_db,
        rag_runner=_run_rag_pipeline,
    )
    result = orchestrator.handle_message(
        user=current_user,
        conversation=conversation,
        message=request.message,
        history=recent_context.get("messages", []),
        explicit_order_code=request.order_code,
        action_id=request.action_id,
        selected_items=request.selected_items,
        confirmed=request.confirmed,
        issue_description=request.issue_description,
    )

    # Step 5: Persist assistant message
    assistant_message = Message(
        conversation_id=conversation.id,
        sender_role="assistant",
        content=result.answer,
        retrieval_trace_id=f"trace_{conversation.id}_{result.intent}_{int(time.time())}",
    )
    db.add(assistant_message)
    db.commit()

    # Step 6: Return rich, backward-compatible structured response
    return ChatResponse(
        conversation_id=conversation.id,
        **result.to_dict(),
    )


@router.get("/history/{conversation_id}")
def get_history(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    memory: ConversationMemory = Depends(get_conversation_memory),
):
    """Get conversation message history with ownership check, summary, and order_code."""
    recent_context = memory.get_recent_messages(
        conversation_id=conversation_id,
        user_id=current_user.id,
        limit=50,
        include_summary=True,
    )

    if not recent_context.get("owned", False):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied",
        )

    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )

    return {
        "conversation_id": conversation_id,
        "order_code": conv.order_code if conv else None,
        "messages": recent_context.get("messages", []),
        "summary": recent_context.get("summary"),
        "conversation_status": recent_context.get("conversation_status"),
        "owned": recent_context.get("owned", False),
    }


@router.post("/new-conversation", response_model=ChatResponse)
def new_conversation(
    payload: Optional[NewConversationRequest] = None,
    db: Session = Depends(get_db),
    commerce_db: Session = Depends(get_commerce_db),
    current_user: User = Depends(get_current_user),
):
    """Start a new conversation, optionally pre-attaching a verified customer order."""
    order_data: Optional[Dict[str, Any]] = None
    attached_order_code: Optional[str] = None
    if payload and payload.order_code:
        order_data = _resolve_owned_order_for_user(
            commerce_db=commerce_db,
            username=current_user.username,
            order_code=payload.order_code,
        )
        attached_order_code = order_data["order_code"]

    # Archive existing active conversation(s)
    existing = (
        db.query(Conversation)
        .filter(
            Conversation.user_id == current_user.id,
            Conversation.status == "active",
        )
        .all()
    )
    for conv in existing:
        conv.status = "archived"
    if existing:
        db.commit()

    # Create fresh conversation
    conv = Conversation(
        user_id=current_user.id,
        order_code=attached_order_code,
        status="active",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    profile = get_customer_profile_for_user(commerce_db, current_user.username)
    first_name = (
        profile.full_name.split()[0]
        if profile and profile.full_name
        else current_user.username
    )
    has_orders = False
    if profile:
        has_orders = (
            commerce_db.query(Order).filter(Order.customer_id == profile.id).count() > 0
        )

    welcome = build_welcome_message(
        first_name=first_name,
        order_data=order_data,
        has_orders=has_orders,
    )

    # Persist welcome message so history stays consistent
    db.add(
        Message(
            conversation_id=conv.id,
            sender_role="assistant",
            content=welcome["answer"],
        )
    )
    db.commit()

    return ChatResponse(
        conversation_id=conv.id,
        answer=welcome["answer"],
        intent=welcome["intent"],
        order_code=welcome["order_code"],
        order_summary=welcome["order_summary"],
        quick_replies=welcome["quick_replies"],
        selectable_items=welcome["selectable_items"],
        is_demo_data=True,
    )


@router.patch("/{conversation_id}/order")
def attach_order_to_conversation(
    conversation_id: int,
    payload: AttachOrderRequest,
    db: Session = Depends(get_db),
    commerce_db: Session = Depends(get_commerce_db),
    current_user: User = Depends(get_current_user),
):
    """Attach or clear the active order_code on an owned conversation."""
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied",
        )

    order_data: Optional[Dict[str, Any]] = None
    if payload.order_code:
        order_data = _resolve_owned_order_for_user(
            commerce_db=commerce_db,
            username=current_user.username,
            order_code=payload.order_code,
        )
        conv.order_code = order_data["order_code"]
    else:
        conv.order_code = None

    db.commit()
    db.refresh(conv)

    return {
        "conversation_id": conv.id,
        "order_code": conv.order_code,
        "order": order_data,
        "is_demo_data": True,
    }


@router.get("/conversations")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all conversations for the authenticated user including order_code."""
    conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .all()
    )

    if not conversations:
        return {"conversations": []}

    conv_ids = [conv.id for conv in conversations]
    latest_msg_subq = (
        db.query(
            Message.conversation_id,
            func.max(Message.id).label("max_msg_id"),
        )
        .filter(Message.conversation_id.in_(conv_ids))
        .group_by(Message.conversation_id)
        .subquery()
    )
    latest_messages = {
        msg.conversation_id: msg
        for msg in db.query(Message)
        .join(latest_msg_subq, Message.id == latest_msg_subq.c.max_msg_id)
        .all()
    }

    result = []
    for conv in conversations:
        last_msg = latest_messages.get(conv.id)
        result.append(
            {
                "id": conv.id,
                "order_code": conv.order_code,
                "status": conv.status,
                "created_at": conv.created_at.isoformat() if conv.created_at else None,
                "last_message_at": (
                    last_msg.created_at.isoformat()
                    if last_msg and last_msg.created_at
                    else None
                ),
                "last_message_content": (
                    last_msg.content[:100]
                    if last_msg and last_msg.content
                    else ""
                ),
            }
        )

    return {"conversations": result}


@router.post("/{conversation_id}/summarize")
def summarize_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    memory: ConversationMemory = Depends(get_conversation_memory),
):
    """Generate a conversation summary, updating the conversation record."""
    result = memory.summarize_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    if result.get("error"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=result["error"],
        )

    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )

    if conversation:
        conversation.summary = result.get("summary", "")
        if hasattr(conversation, "summary_version"):
            conversation.summary_version = result.get("summary_version", "1.0")
        db.commit()

    return result


@router.post("/{conversation_id}/check-isolation")
def check_isolation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    memory: ConversationMemory = Depends(get_conversation_memory),
):
    """Verify conversation ownership/isolation for the authenticated user."""
    result = memory.check_cross_conversation_isolation(
        user_id=current_user.id,
        other_conversation_id=conversation_id,
    )

    if result.get("access_granted"):
        return {
            "isolated": False,
            "access_granted": True,
            "conversation_id": conversation_id,
        }
    return {
        "isolated": True,
        "access_granted": False,
        "reason": result.get("reason", "Unknown"),
    }

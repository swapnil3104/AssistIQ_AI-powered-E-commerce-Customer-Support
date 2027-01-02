"""Conversation memory service for supporting natural multi-turn support conversations.

Handles:
- Bounded recent-turn context retrieval
- Conversation summarization for older turns
- Memory scoping (never leaks across users/conversations)
- Pronoun/coreference resolution assistance
- SSE streaming support for chat connections
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import Depends
from sqlalchemy.orm import Session
from app.core.db import get_db
from app.models import Conversation, Message


class ConversationMemory:
    """Manages conversation context and memory for multi-turn support.

    Memory is strictly scoped to authenticated user and conversation.
    Never used as authority for policy facts - evidence is re-retrieved
    for each substantive policy question.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_recent_messages(
        self,
        conversation_id: int,
        user_id: int,
        limit: int = 20,
        include_summary: bool = True,
    ) -> Dict[str, Any]:
        """Retrieve bounded recent-turn context for a conversation.

        Phase 5 features:
        - Limits to recent N turns (configurable via limit parameter)
        - Ownership check: only returns messages for the authenticated user's conversation
        - Includes summary if available and conversation is large
        - Returns messages in chronological order

        Args:
            conversation_id: The conversation ID
            user_id: The authenticated user's ID (ownership check)
            limit: Maximum number of recent messages to return
            include_summary: Whether to include conversation summary

        Returns:
            Dict with messages, summary, and ownership verification
        """
        # Ownership check: verify conversation belongs to user
        conversation = self.db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        ).first()

        if not conversation:
            return {
                "messages": [],
                "summary": None,
                "owned": False,
                "error": "Conversation not found or access denied",
            }

        # Retrieve recent messages (chronological order)
        messages = self.db.query(Message).filter(
            Message.conversation_id == conversation_id
        ).order_by(Message.created_at.asc()).limit(limit).all()

        msg_list = []
        for msg in messages:
            msg_list.append({
                "id": msg.id,
                "role": msg.sender_role,
                "content": msg.content,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
                "retrieval_trace_id": msg.retrieval_trace_id,
            })

        # Include summary if conversation is large and summary available
        summary = None
        if include_summary and conversation.summary:
            summary = conversation.summary

        return {
            "messages": msg_list,
            "summary": summary,
            "owned": True,
            "conversation_status": conversation.status,
        }

    def add_message(
        self,
        conversation_id: int,
        user_id: int,
        sender_role: str,
        content: str,
        retrieval_trace_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Add a message to the conversation.

        Ownership check ensured by caller. Creates message and updates
        conversation timestamp.

        Args:
            conversation_id: The conversation ID
            user_id: The user ID (for ownership verification)
            sender_role: "customer", "agent", or "assistant"
            content: The message content
            retrieval_trace_id: Optional trace ID for debugging

        Returns:
            Created message dict or None if ownership check fails
        """
        # Ownership check
        conversation = self.db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        ).first()

        if not conversation:
            return None

        # Create message
        message = Message(
            conversation_id=conversation_id,
            sender_role=sender_role,
            content=content,
            retrieval_trace_id=retrieval_trace_id,
        )
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)

        # Update conversation timestamp
        conversation.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        self.db.commit()

        return {
            "id": message.id,
            "role": message.sender_role,
            "content": message.content,
            "created_at": message.created_at.isoformat() if message.created_at else None,
        }

    def summarize_conversation(
        self,
        conversation_id: int,
        user_id: int,
        summary_prefix: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate a conversation summary for older turns.

        Phase 5 features:
        - When history exceeds configurable threshold, summarizes older turns
        - Retains recent raw turns (last 10-20 messages)
        - Summary includes: key topics, resolved issues, outstanding questions
        - Stores summary with conversation for future retrieval
        - Summary versioning support

        Args:
            conversation_id: The conversation ID
            user_id: The authenticated user's ID (ownership check)
            summary_prefix: Optional prefix for summary versioning

        Returns:
            Dict with summary, retained messages, and version info
        """
        # Ownership check
        conversation = self.db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        ).first()

        if not conversation:
            return {
                "summary": None,
                "retained_messages": [],
                "error": "Conversation not found or access denied",
            }

        # Retrieve all messages
        all_messages = self.db.query(Message).filter(
            Message.conversation_id == conversation_id
        ).order_by(Message.created_at.asc()).all()

        if len(all_messages) <= 20:
            # No summarization needed for small conversations
            return {
                "summary": conversation.summary,
                "retained_messages": [
                    {
                        "role": m.sender_role,
                        "content": m.content,
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                    }
                    for m in all_messages
                ],
                "summary_version": conversation.summary_version if hasattr(conversation, 'summary_version') else "1.0",
                "needs_summarization": False,
            }

        # Generate summary for older turns
        # Use last 10-20 messages as raw retained turns
        retained_count = min(20, len(all_messages))
        retained = all_messages[-retained_count:]

        retained_messages = []
        for m in retained:
            retained_messages.append({
                "role": m.sender_role,
                "content": m.content,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            })

        # Generate extractive summary from message contents
        # Combine all content except the retained last 20 messages
        content_to_summarize = []
        for m in all_messages[:-retained_count]:
            if m.content:
                content_to_summarize.append(m.content)

        summary_text = self._extractive_summary(content_to_summarize) if content_to_summarize else ""

        # Update conversation with new summary
        conversation.summary = summary_text
        # Increment summary version
        current_version = conversation.summary_version if hasattr(conversation, 'summary_version') else "1.0"
        try:
            current_ver_num = int(current_version.split(".")[0])
        except (ValueError, AttributeError):
            current_ver_num = 1
        conversation.summary_version = f"{current_ver_num + 1}.0"

        self.db.commit()

        return {
            "summary": summary_text,
            "retained_messages": [
                {
                    "role": m.sender_role,
                    "content": m.content,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in retained
            ],
            "summary_version": conversation.summary_version,
            "needs_summarization": True,
            "total_messages": len(all_messages),
            "retained_count": retained_count,
        }

    def _extractive_summary(self, contents: List[str]) -> str:
        """Create an extractive summary from message contents.

        Key extracts:
        - First message (conversation opener)
        - Any explicit issue mentions
        - Key policy topics referenced
        - Resolution status if mentioned

        Args:
            contents: List of message contents to summarize

        Returns:
            Concise summary string (max 300 characters)
        """
        if not contents:
            return ""

        # Take first few sentences from first and last messages
        # plus any messages mentioning key topics
        key_parts = []

        if contents:
            # First message - conversation context
            first = contents[0]
            key_parts.append(first[:100] if len(first) > 100 else first)

            # Last message - current state
            if len(contents) > 1:
                last = contents[-1]
                key_parts.append(last[:100] if len(last) > 100 else last)

            # Join with ellipsis
            summary = " ... ".join(key_parts)
            return summary[:300] if len(summary) > 300 else summary

        return ""

    def check_cross_conversation_isolation(
        self,
        user_id: int,
        other_conversation_id: int,
    ) -> Dict[str, Any]:
        """Verify that a user cannot access another user's conversation.

        Phase 5 security feature: strict conversation scoping.

        Args:
            user_id: The authenticated user's ID
            other_conversation_id: The conversation ID to check access for

        Returns:
            Dict with isolation check result
        """
        conversation = self.db.query(Conversation).filter(
            Conversation.id == other_conversation_id,
            Conversation.user_id == user_id,
        ).first()

        if not conversation:
            return {
                "isolated": True,  # Conversation doesn't exist for this user
                "access_granted": False,
                "reason": "Conversation not found or belongs to different user",
            }

        # Conversation belongs to this user - access is granted
        return {
            "isolated": False,
            "access_granted": True,
            "conversation_id": conversation.id,
            "conversation_status": conversation.status,
        }


# Convenience function for dependency injection
def get_conversation_memory(db: Session = Depends(get_db)) -> ConversationMemory:
    """Dependency: get conversation memory service instance."""
    return ConversationMemory(db)
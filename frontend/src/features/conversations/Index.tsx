import React, { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import CustomerLayout from "../../components/CustomerLayout"
import { ConversationSummary, fetchConversations, formatDateTime } from "../../lib/commerce"

export default function Conversations() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    fetchConversations()
      .then((res) => {
        if (active) setConversations(res.conversations)
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load conversations")
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <CustomerLayout>
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-text">Conversation History</h1>
            <p className="text-sm text-muted mt-1">Resume any past customer support conversation.</p>
          </div>
          <Link to="/chat" className="btn btn-primary rounded-pill px-5 py-2 text-xs sm:text-sm">
            + New Support Chat
          </Link>
        </div>

        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="card p-10 text-center text-sm text-muted">Loading conversations...</div>
        ) : conversations.length === 0 ? (
          <div className="card p-10 text-center space-y-3">
            <p className="text-sm font-semibold text-text">No conversations yet</p>
            <p className="text-xs text-muted">Start a chat with AssistIQ to get help with orders or policies.</p>
            <Link to="/chat" className="btn btn-primary rounded-pill px-5 py-2 text-xs">
              Start Chatting
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {conversations.map((conv) => (
              <Link
                key={conv.id}
                to={`/chat?conversation=${conv.id}`}
                className="block card p-4 hover:border-primary/40 transition-colors"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-text">
                      {conv.order_code ? `Order ${conv.order_code}` : `Conversation #${conv.id}`}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold ${
                        conv.status === "active"
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          : "bg-gray-100 text-gray-600"
                      }`}
                    >
                      {conv.status}
                    </span>
                  </div>
                  <span className="text-xs text-muted">
                    {formatDateTime(conv.last_message_at || conv.created_at)}
                  </span>
                </div>
                <p className="text-xs text-muted mt-1.5 line-clamp-2">
                  {conv.last_message_content || "No messages recorded yet."}
                </p>
              </Link>
            ))}
          </div>
        )}
      </div>
    </CustomerLayout>
  )
}

import React, { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import CustomerLayout from "../../components/CustomerLayout"
import {
  TicketDetail,
  TicketRecord,
  addTicketComment,
  fetchMyTickets,
  fetchTicketDetail,
  formatDateTime,
  formatLabel,
  getPriorityClasses,
  getTicketStatusClasses,
} from "../../lib/commerce"

export default function TicketList() {
  const [tickets, setTickets] = useState<TicketRecord[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [detail, setDetail] = useState<TicketDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [detailLoading, setDetailLoading] = useState(false)
  const [replyText, setReplyText] = useState("")
  const [sendingReply, setSendingReply] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadTickets = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchMyTickets()
      setTickets(res.tickets)
      if (res.tickets.length > 0 && selectedId === null) {
        setSelectedId(res.tickets[0].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load support tickets")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadTickets()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (selectedId === null) {
      setDetail(null)
      return
    }
    let active = true
    setDetailLoading(true)
    fetchTicketDetail(selectedId)
      .then((d) => {
        if (active) setDetail(d)
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load ticket details")
      })
      .finally(() => {
        if (active) setDetailLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedId])

  const handleSendReply = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!detail || !replyText.trim() || sendingReply) return
    setSendingReply(true)
    setError(null)
    try {
      await addTicketComment(detail.id, replyText.trim())
      setReplyText("")
      const updated = await fetchTicketDetail(detail.id)
      setDetail(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to post reply")
    } finally {
      setSendingReply(false)
    }
  }

  return (
    <CustomerLayout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-text">My Support Tickets</h1>
            <p className="text-sm text-muted mt-1">
              Track escalations, missing/wrong item complaints, and replies from support agents.
            </p>
          </div>
          <Link to="/chat" className="btn btn-primary rounded-pill px-4 py-2 text-xs sm:text-sm">
            + Get Support
          </Link>
        </div>

        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="card p-10 text-center text-sm text-muted">Loading your tickets...</div>
        ) : tickets.length === 0 ? (
          <div className="card p-10 text-center space-y-3">
            <p className="text-sm font-semibold text-text">No support tickets yet</p>
            <p className="text-xs text-muted max-w-md mx-auto">
              Whenever you report a missing item, damaged product, or request a human agent in chat, your tracked ticket will appear here.
            </p>
            <Link to="/chat" className="btn btn-primary rounded-pill px-5 py-2 text-xs">
              Open Customer Support
            </Link>
          </div>
        ) : (
          <div className="grid lg:grid-cols-3 gap-6">
            {/* Ticket list */}
            <div className="space-y-2.5">
              {tickets.map((t) => {
                const active = t.id === selectedId
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedId(t.id)}
                    className={`w-full text-left card p-4 transition-colors ${
                      active ? "border-primary bg-primary-light/40" : "hover:border-primary/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-text">{t.ticket_number}</span>
                      <span
                        className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold border ${getTicketStatusClasses(
                          t.status
                        )}`}
                      >
                        {formatLabel(t.status)}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-text mt-1.5 line-clamp-2">{t.subject}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted">
                      <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${getPriorityClasses(t.priority)}`}>
                        {formatLabel(t.priority)}
                      </span>
                      {t.order_code && (
                        <span className="font-semibold text-primary">{t.order_code}</span>
                      )}
                      <span>{formatDateTime(t.created_at)}</span>
                    </div>
                  </button>
                )
              })}
            </div>

            {/* Ticket detail */}
            <div className="lg:col-span-2 card p-5 sm:p-6 space-y-5">
              {detailLoading ? (
                <div className="py-12 text-center text-sm text-muted">Loading ticket conversation...</div>
              ) : !detail ? (
                <div className="py-12 text-center text-sm text-muted">Select a ticket to view updates.</div>
              ) : (
                <>
                  <div className="border-b border-border pb-4 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold text-primary">{detail.ticket_number}</span>
                      <span
                        className={`px-2.5 py-0.5 rounded-pill text-[11px] font-semibold border ${getTicketStatusClasses(
                          detail.status
                        )}`}
                      >
                        {formatLabel(detail.status)}
                      </span>
                      <span className={`px-2 py-0.5 rounded-pill text-[11px] font-semibold ${getPriorityClasses(detail.priority)}`}>
                        {formatLabel(detail.priority)} Priority
                      </span>
                    </div>
                    <h2 className="text-lg font-bold text-text">{detail.subject}</h2>
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
                      <span>Category: <strong className="text-text">{formatLabel(detail.category)}</strong></span>
                      {detail.order_code && (
                        <span>
                          Order:{" "}
                          <Link
                            to={`/chat?order=${encodeURIComponent(detail.order_code)}`}
                            className="font-semibold text-primary hover:underline"
                          >
                            {detail.order_code}
                          </Link>
                        </span>
                      )}
                      <span>Created: {formatDateTime(detail.created_at)}</span>
                    </div>
                  </div>

                  {/* Updates / Comments */}
                  <div className="space-y-3">
                    <h3 className="text-xs font-bold uppercase tracking-wide text-muted">Updates & Replies</h3>
                    {detail.comments.length === 0 ? (
                      <p className="text-xs text-muted bg-bg rounded-control p-4">
                        No updates yet. A support agent will respond shortly.
                      </p>
                    ) : (
                      <div className="space-y-2.5">
                        {detail.comments.map((c) => (
                          <div
                            key={c.id}
                            className={`rounded-control border p-3 text-sm ${
                              c.author_role === "customer"
                                ? "bg-primary-light/50 border-primary/20"
                                : "bg-surface border-border"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2 text-[11px] text-muted mb-1">
                              <span className="font-semibold text-text capitalize">
                                {c.author_role === "customer" ? "You" : c.author_role}
                              </span>
                              <span>{formatDateTime(c.created_at)}</span>
                            </div>
                            <p className="whitespace-pre-wrap text-text">{c.body}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Add reply */}
                  {detail.status !== "closed" && (
                    <form onSubmit={(e) => void handleSendReply(e)} className="pt-3 border-t border-border space-y-2">
                      <label htmlFor="ticket-reply" className="block text-xs font-semibold text-text">
                        Add a reply
                      </label>
                      <textarea
                        id="ticket-reply"
                        rows={3}
                        value={replyText}
                        onChange={(e) => setReplyText(e.target.value)}
                        placeholder="Share any additional details for our support team..."
                        className="w-full rounded-control border border-border bg-bg p-3 text-sm text-text focus:outline-none focus:ring-2 focus:ring-primary focus:bg-surface"
                      />
                      <div className="flex justify-end">
                        <button
                          type="submit"
                          disabled={!replyText.trim() || sendingReply}
                          className="btn btn-primary rounded-pill px-5 py-2 text-xs"
                        >
                          {sendingReply ? "Sending..." : "Send Reply"}
                        </button>
                      </div>
                    </form>
                  )}
                </>
              )}
            </div>
          </div>
        )}
      </div>
    </CustomerLayout>
  )
}

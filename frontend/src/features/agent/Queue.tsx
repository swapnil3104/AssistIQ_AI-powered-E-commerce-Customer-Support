import React, { useCallback, useEffect, useMemo, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { User } from "../../lib/api"
import { getCurrentUser, logout } from "../../lib/auth"
import {
  AgentOrderContext,
  SupportAgent,
  fetchAgentDirectory,
  fetchAgentOrderContext,
  fetchAgentQueue,
  fetchAgentTicketDetail,
  postAgentTicketComment,
  updateAgentTicket,
} from "../../lib/admin"
import {
  TicketDetail,
  TicketRecord,
  formatDateTime,
  formatINR,
  formatLabel,
  getOrderStatusClasses,
  getPriorityClasses,
  getRefundStatusClasses,
  getTicketStatusClasses,
} from "../../lib/commerce"

const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "all", label: "All statuses" },
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In Progress" },
  { value: "waiting_for_customer", label: "Waiting for Customer" },
  { value: "resolved", label: "Resolved" },
  { value: "closed", label: "Closed" },
]

const PRIORITY_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "all", label: "All priorities" },
  { value: "urgent", label: "Urgent" },
  { value: "high", label: "High" },
  { value: "normal", label: "Normal" },
  { value: "low", label: "Low" },
]

const TICKET_STATUS_VALUES: TicketRecord["status"][] = [
  "open",
  "in_progress",
  "waiting_for_customer",
  "resolved",
  "closed",
]

export default function AgentQueue() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const initialTicketParam = Number(searchParams.get("ticket") || 0) || null

  const [currentUser, setCurrentUser] = useState<User | null>(null)
  const [agents, setAgents] = useState<SupportAgent[]>([])
  const [tickets, setTickets] = useState<TicketRecord[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(initialTicketParam)
  const [detail, setDetail] = useState<TicketDetail | null>(null)
  const [orderContext, setOrderContext] = useState<AgentOrderContext | null>(null)

  const [statusFilter, setStatusFilter] = useState("all")
  const [priorityFilter, setPriorityFilter] = useState("all")
  const [assigneeFilter, setAssigneeFilter] = useState<"all" | "mine" | "unassigned">("all")
  const [search, setSearch] = useState("")

  const [loading, setLoading] = useState(true)
  const [detailLoading, setDetailLoading] = useState(false)
  const [orderLoading, setOrderLoading] = useState(false)
  const [savingMeta, setSavingMeta] = useState(false)
  const [sendingComment, setSendingComment] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [commentBody, setCommentBody] = useState("")
  const [commentVisibility, setCommentVisibility] = useState<"customer" | "agent">("customer")
  const [statusNote, setStatusNote] = useState("")
  const [selectedStatus, setSelectedStatus] = useState<TicketRecord["status"]>("open")

  useEffect(() => {
    let active = true
    Promise.all([getCurrentUser(), fetchAgentDirectory().catch(() => ({ agents: [] }))]).then(
      ([u, dir]) => {
        if (!active) return
        setCurrentUser(u)
        setAgents(dir.agents)
      }
    )
    return () => {
      active = false
    }
  }, [])

  const currentUserId = currentUser ? Number(currentUser.id) : null

  const loadQueue = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchAgentQueue({
        status: statusFilter,
        priority: priorityFilter,
        assignee_id:
          assigneeFilter === "mine" && currentUserId !== null && !Number.isNaN(currentUserId)
            ? currentUserId
            : undefined,
      })
      setTickets(res.tickets)
      setSelectedId((prev) => {
        if (prev && res.tickets.some((t) => t.id === prev)) return prev
        return res.tickets[0]?.id ?? null
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load agent queue")
    } finally {
      setLoading(false)
    }
  }, [statusFilter, priorityFilter, assigneeFilter, currentUserId])

  useEffect(() => {
    void loadQueue()
  }, [loadQueue])

  useEffect(() => {
    if (!selectedId) {
      setDetail(null)
      setOrderContext(null)
      return
    }
    let active = true
    setDetailLoading(true)
    setOrderContext(null)
    fetchAgentTicketDetail(selectedId)
      .then((d) => {
        if (!active) return
        setDetail(d)
        setSelectedStatus(d.status)
        if (d.order_code) {
          setOrderLoading(true)
          fetchAgentOrderContext(d.order_code)
            .then((ord) => {
              if (active) setOrderContext(ord)
            })
            .catch(() => {
              if (active) setOrderContext(null)
            })
            .finally(() => {
              if (active) setOrderLoading(false)
            })
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load ticket detail")
      })
      .finally(() => {
        if (active) setDetailLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedId])

  const agentNameById = useMemo(() => {
    const map = new Map<number, string>()
    for (const a of agents) map.set(a.id, `${a.username} (${a.role})`)
    return map
  }, [agents])

  const filteredTickets = useMemo(() => {
    const q = search.trim().toLowerCase()
    return tickets.filter((t) => {
      if (assigneeFilter === "unassigned" && t.assigned_agent_id !== null) return false
      if (!q) return true
      return (
        t.ticket_number.toLowerCase().includes(q) ||
        t.subject.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        (t.order_code || "").toLowerCase().includes(q)
      )
    })
  }, [tickets, assigneeFilter, search])

  const stats = useMemo(() => {
    let open = 0
    let inProgress = 0
    let highPriority = 0
    let unassigned = 0
    for (const t of tickets) {
      if (t.status === "open") open += 1
      if (t.status === "in_progress") inProgress += 1
      if (t.priority === "urgent" || t.priority === "high") highPriority += 1
      if (t.assigned_agent_id === null) unassigned += 1
    }
    return { total: tickets.length, open, inProgress, highPriority, unassigned }
  }, [tickets])

  const flashNotice = (msg: string) => {
    setNotice(msg)
    window.setTimeout(() => setNotice(null), 3500)
  }

  const handleAssign = async (agentId: number) => {
    if (!detail || savingMeta) return
    setSavingMeta(true)
    setError(null)
    try {
      await updateAgentTicket(detail.id, { assigned_agent_id: agentId })
      const updated = await fetchAgentTicketDetail(detail.id)
      setDetail(updated)
      setSelectedStatus(updated.status)
      await loadQueue()
      flashNotice(`Assigned ${detail.ticket_number} successfully.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assign ticket")
    } finally {
      setSavingMeta(false)
    }
  }

  const handleStatusUpdate = async () => {
    if (!detail || savingMeta) return
    setSavingMeta(true)
    setError(null)
    try {
      await updateAgentTicket(detail.id, {
        status: selectedStatus,
        note: statusNote.trim() || undefined,
      })
      setStatusNote("")
      const updated = await fetchAgentTicketDetail(detail.id)
      setDetail(updated)
      setSelectedStatus(updated.status)
      await loadQueue()
      flashNotice(`Updated ${detail.ticket_number} to ${formatLabel(selectedStatus)}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update ticket status")
    } finally {
      setSavingMeta(false)
    }
  }

  const handlePostComment = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!detail || !commentBody.trim() || sendingComment) return
    setSendingComment(true)
    setError(null)
    try {
      await postAgentTicketComment(detail.id, commentBody.trim(), commentVisibility)
      setCommentBody("")
      const updated = await fetchAgentTicketDetail(detail.id)
      setDetail(updated)
      flashNotice(
        commentVisibility === "agent"
          ? "Internal note added (hidden from customer)."
          : "Reply sent to customer."
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add comment")
    } finally {
      setSendingComment(false)
    }
  }

  const handleLogout = async () => {
    await logout()
    navigate("/login")
  }

  return (
    <div className="min-h-screen bg-bg text-text flex flex-col">
      {/* Header */}
      <header className="bg-surface border-b border-border sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <span className="h-9 w-9 rounded-control bg-primary flex items-center justify-center shadow-sm shrink-0">
              <svg className="w-5 h-5 text-accent" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </span>
            <div className="leading-tight min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-extrabold text-base tracking-tight text-text">AssistIQ</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-pill bg-accent text-text">
                  Agent Queue
                </span>
              </div>
              <p className="text-[11px] text-muted truncate">
                Escalated tickets, internal notes & order context
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {currentUser?.role === "admin" && (
              <>
                <Link to="/admin" className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-1.5">
                  Admin Overview
                </Link>
                <Link to="/admin/evaluation" className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-1.5 hidden sm:inline-flex">
                  RAG Evaluation
                </Link>
              </>
            )}
            <Link to="/chat" className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-1.5">
              Chat
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="btn border border-border bg-surface text-text hover:bg-red-50 hover:text-red-700 hover:border-red-200 text-xs px-3 py-1.5"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 space-y-5 flex-1">
        {/* KPI strip */}
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <StatCard label="In Queue" value={stats.total} />
          <StatCard label="Open" value={stats.open} accent="text-purple-700" />
          <StatCard label="In Progress" value={stats.inProgress} accent="text-blue-700" />
          <StatCard label="Urgent / High" value={stats.highPriority} accent="text-orange-700" />
          <StatCard label="Unassigned" value={stats.unassigned} accent="text-amber-700" />
        </div>

        {/* Alerts */}
        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-control border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {notice}
          </div>
        )}

        {/* Filters */}
        <div className="card p-4 flex flex-wrap items-center gap-3">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ticket #, subject, category, or order ID..."
            className="flex-1 min-w-[220px] rounded-control border border-border bg-bg px-3 py-2 text-sm text-text focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm text-text"
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm text-text"
          >
            {PRIORITY_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by assignee"
            value={assigneeFilter}
            onChange={(e) => setAssigneeFilter(e.target.value as "all" | "mine" | "unassigned")}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm text-text"
          >
            <option value="all">All assignees</option>
            <option value="mine">Assigned to me</option>
            <option value="unassigned">Unassigned</option>
          </select>
          <button
            type="button"
            onClick={() => void loadQueue()}
            className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-2"
          >
            Refresh
          </button>
        </div>

        {/* Main Split Workbench */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Queue list */}
          <div className="lg:col-span-4 space-y-2.5 max-h-[75vh] overflow-y-auto pr-1">
            {loading ? (
              <div className="card p-8 text-center text-sm text-muted">Loading ticket queue...</div>
            ) : filteredTickets.length === 0 ? (
              <div className="card p-8 text-center space-y-2">
                <p className="text-sm font-semibold text-text">No tickets match your filters</p>
                <p className="text-xs text-muted">Try clearing filters or refreshing the queue.</p>
              </div>
            ) : (
              filteredTickets.map((t) => {
                const isSelected = t.id === selectedId
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedId(t.id)}
                    className={`w-full text-left card p-4 transition-colors ${
                      isSelected ? "border-primary ring-2 ring-primary/15" : "hover:border-primary/40"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-primary">
                        {t.ticket_number}
                      </span>
                      <span className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold border ${getTicketStatusClasses(t.status)}`}>
                        {formatLabel(t.status)}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-text mt-1.5 line-clamp-2">
                      {t.subject}
                    </p>
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                      <span className={`px-2 py-0.5 rounded-pill font-semibold ${getPriorityClasses(t.priority)}`}>
                        {formatLabel(t.priority)}
                      </span>
                      <span className="px-2 py-0.5 rounded-pill bg-bg border border-border text-muted">
                        {formatLabel(t.category)}
                      </span>
                      {t.order_code && (
                        <span className="px-2 py-0.5 rounded-pill bg-emerald-50 text-emerald-800 font-mono">
                          {t.order_code}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[11px] text-muted">
                      <span>
                        {t.assigned_agent_id
                          ? agentNameById.get(t.assigned_agent_id) || `Agent #${t.assigned_agent_id}`
                          : "Unassigned"}
                      </span>
                      <span>{formatDateTime(t.created_at)}</span>
                    </div>
                  </button>
                )
              })
            )}
          </div>

          {/* Detail pane */}
          <div className="lg:col-span-8 space-y-4">
            {detailLoading ? (
              <div className="card p-10 text-center text-sm text-muted">Loading ticket details...</div>
            ) : !detail ? (
              <div className="card p-10 text-center text-sm text-muted">
                Select a ticket from the queue to inspect details, order context, and reply.
              </div>
            ) : (
              <>
                {/* Ticket Header & Controls */}
                <div className="card p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-primary bg-primary/10 px-2.5 py-0.5 rounded-pill">
                          {detail.ticket_number}
                        </span>
                        <span className={`px-2.5 py-0.5 rounded-pill text-[11px] font-semibold border ${getTicketStatusClasses(detail.status)}`}>
                          {formatLabel(detail.status)}
                        </span>
                        <span className={`px-2.5 py-0.5 rounded-pill text-[11px] font-semibold ${getPriorityClasses(detail.priority)}`}>
                          {formatLabel(detail.priority)}
                        </span>
                      </div>
                      <h2 className="text-lg font-bold text-text mt-2">{detail.subject}</h2>
                      <p className="text-xs text-muted mt-1">
                        Category: <strong className="text-text">{formatLabel(detail.category)}</strong>
                        {" · "}Customer ID: <strong className="text-text">#{detail.customer_id}</strong>
                        {detail.conversation_id && (
                          <>
                            {" · "}Conversation: <strong className="text-text">#{detail.conversation_id}</strong>
                          </>
                        )}
                        {" · "}Created {formatDateTime(detail.created_at)}
                      </p>
                    </div>
                  </div>

                  {detail.summary && (
                    <div className="rounded-control bg-bg border border-border p-3 text-sm text-text leading-relaxed">
                      {detail.summary}
                    </div>
                  )}

                  {/* Assignment + Status controls */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-border">
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-muted block">Assigned Agent</label>
                      <div className="flex gap-2">
                        <select
                          aria-label="Assign agent"
                          disabled={savingMeta}
                          value={detail.assigned_agent_id ?? ""}
                          onChange={(e) => {
                            const val = Number(e.target.value)
                            if (val) void handleAssign(val)
                          }}
                          className="flex-1 rounded-control border border-border bg-surface px-3 py-1.5 text-sm"
                        >
                          <option value="">Unassigned</option>
                          {agents.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.username} ({a.role})
                            </option>
                          ))}
                        </select>
                        {currentUserId !== null && !Number.isNaN(currentUserId) && detail.assigned_agent_id !== currentUserId && (
                          <button
                            type="button"
                            disabled={savingMeta}
                            onClick={() => void handleAssign(currentUserId)}
                            className="btn border border-primary text-primary hover:bg-primary/5 text-xs px-3 py-1.5 shrink-0"
                          >
                            Assign to me
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-muted block">Update Status</label>
                      <div className="flex gap-2">
                        <select
                          aria-label="Ticket status"
                          disabled={savingMeta}
                          value={selectedStatus}
                          onChange={(e) => setSelectedStatus(e.target.value as TicketRecord["status"])}
                          className="flex-1 rounded-control border border-border bg-surface px-3 py-1.5 text-sm"
                        >
                          {TICKET_STATUS_VALUES.map((st) => (
                            <option key={st} value={st}>
                              {formatLabel(st)}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={savingMeta}
                          onClick={() => void handleStatusUpdate()}
                          className="btn btn-primary text-xs px-4 py-1.5 shrink-0"
                        >
                          {savingMeta ? "Saving..." : "Update"}
                        </button>
                      </div>
                      <input
                        type="text"
                        value={statusNote}
                        onChange={(e) => setStatusNote(e.target.value)}
                        placeholder="Optional internal transition note..."
                        className="w-full rounded-control border border-border bg-bg px-2.5 py-1 text-xs"
                      />
                    </div>
                  </div>
                </div>

                {/* Linked Order Context */}
                {detail.order_code && (
                  <div className="card p-5 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-bold text-text">
                          Linked Order: <span className="font-mono text-primary">{detail.order_code}</span>
                        </h3>
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-pill bg-amber-50 text-amber-800 border border-amber-200">
                          Demo Commerce Data
                        </span>
                      </div>
                      {orderContext && (
                        <span className={`px-2.5 py-0.5 rounded-pill text-[11px] font-semibold border ${getOrderStatusClasses(orderContext.status)}`}>
                          {orderContext.status}
                        </span>
                      )}
                    </div>

                    {orderLoading ? (
                      <p className="text-xs text-muted">Loading order details...</p>
                    ) : !orderContext ? (
                      <p className="text-xs text-muted">Order details unavailable in demo commerce database.</p>
                    ) : (
                      <div className="space-y-3 text-xs">
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-bg rounded-control p-3 border border-border">
                          <div>
                            <span className="text-muted block">Customer</span>
                            <span className="font-semibold text-text">
                              {orderContext.customer?.full_name || "—"}
                            </span>
                            {orderContext.customer?.customer_code && (
                              <span className="block text-[10px] text-muted font-mono">
                                {orderContext.customer.customer_code}
                              </span>
                            )}
                          </div>
                          <div>
                            <span className="text-muted block">Total</span>
                            <span className="font-semibold text-text">{formatINR(orderContext.total_amount)}</span>
                            <span className="block text-[10px] text-muted">{orderContext.payment_method} · {orderContext.payment_status}</span>
                          </div>
                          <div>
                            <span className="text-muted block">Items</span>
                            <span className="font-semibold text-text">{orderContext.item_count} item(s)</span>
                          </div>
                          <div>
                            <span className="text-muted block">Delivery</span>
                            <span className="font-semibold text-text">
                              {orderContext.delivery?.partner_name || "Not assigned"}
                            </span>
                            {orderContext.is_delayed && (
                              <span className="block text-[10px] font-semibold text-red-600">
                                Delayed: {orderContext.delivery?.delay_reason || "Traffic/weather"}
                              </span>
                            )}
                          </div>
                        </div>

                        {orderContext.items.length > 0 && (
                          <div className="flex flex-wrap gap-2">
                            {orderContext.items.map((item) => (
                              <span
                                key={item.id}
                                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-pill border border-border bg-surface text-text"
                              >
                                <span className="font-medium">{item.product_name}</span>
                                <span className="text-muted">×{item.quantity}</span>
                              </span>
                            ))}
                          </div>
                        )}

                        {orderContext.refunds.length > 0 && (
                          <div className="space-y-1.5">
                            <p className="font-semibold text-muted">Refunds on this order:</p>
                            {orderContext.refunds.map((r) => (
                              <div
                                key={r.id}
                                className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-border bg-bg px-3 py-2"
                              >
                                <div>
                                  <span className="font-mono font-semibold text-text">{r.refund_code}</span>
                                  <span className="text-muted"> · {formatINR(r.amount)} · {r.reason}</span>
                                </div>
                                <span className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold border ${getRefundStatusClasses(r.status)}`}>
                                  {r.status}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {/* Comments & Internal Notes */}
                <div className="card p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-text">
                      Activity & Replies ({detail.comments.length})
                    </h3>
                    <span className="text-[11px] text-muted">
                      Internal notes are never visible to customers
                    </span>
                  </div>

                  <div className="space-y-3 max-h-[340px] overflow-y-auto pr-1">
                    {detail.comments.length === 0 ? (
                      <p className="text-xs text-muted py-4 text-center">No comments yet on this ticket.</p>
                    ) : (
                      detail.comments.map((c) => {
                        const isInternal = c.visibility === "agent"
                        return (
                          <div
                            key={c.id}
                            className={`rounded-control border p-3 text-sm ${
                              isInternal
                                ? "bg-amber-50/70 border-amber-200"
                                : c.author_role === "customer"
                                  ? "bg-bg border-border"
                                  : "bg-emerald-50/60 border-emerald-200"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2 mb-1">
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-bold text-text capitalize">
                                  {c.author_role}
                                </span>
                                {isInternal ? (
                                  <span className="text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded-pill bg-amber-200/80 text-amber-900">
                                    Internal Note
                                  </span>
                                ) : (
                                  <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-pill bg-white border border-border text-muted">
                                    Customer Visible
                                  </span>
                                )}
                              </div>
                              <span className="text-[11px] text-muted">{formatDateTime(c.created_at)}</span>
                            </div>
                            <p className="text-sm text-text whitespace-pre-wrap">{c.body}</p>
                          </div>
                        )
                      })
                    )}
                  </div>

                  {/* Composer */}
                  <form onSubmit={handlePostComment} className="space-y-2.5 pt-3 border-t border-border">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setCommentVisibility("customer")}
                        className={`px-3 py-1 rounded-pill text-xs font-semibold border transition-colors ${
                          commentVisibility === "customer"
                            ? "bg-primary text-white border-primary"
                            : "bg-surface text-muted border-border hover:bg-bg"
                        }`}
                      >
                        Reply to Customer
                      </button>
                      <button
                        type="button"
                        onClick={() => setCommentVisibility("agent")}
                        className={`px-3 py-1 rounded-pill text-xs font-semibold border transition-colors ${
                          commentVisibility === "agent"
                            ? "bg-amber-500 text-white border-amber-500"
                            : "bg-surface text-muted border-border hover:bg-bg"
                        }`}
                      >
                        Internal Note
                      </button>
                    </div>
                    <textarea
                      rows={3}
                      value={commentBody}
                      onChange={(e) => setCommentBody(e.target.value)}
                      placeholder={
                        commentVisibility === "agent"
                          ? "Add an internal investigation note (hidden from customer)..."
                          : "Write a customer-visible reply..."
                      }
                      className="w-full rounded-control border border-border bg-bg p-3 text-sm text-text focus:outline-none focus:ring-2 focus:ring-primary"
                    />
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={!commentBody.trim() || sendingComment}
                        className={`btn text-xs px-4 py-2 ${
                          commentVisibility === "agent"
                            ? "bg-amber-500 text-white hover:bg-amber-600"
                            : "btn-primary"
                        }`}
                      >
                        {sendingComment
                          ? "Posting..."
                          : commentVisibility === "agent"
                            ? "Save Internal Note"
                            : "Send Reply"}
                      </button>
                    </div>
                  </form>
                </div>
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  )
}

function StatCard({ label, value, accent = "text-text" }: { label: string; value: number; accent?: string }) {
  return (
    <div className="card p-3.5">
      <p className="text-[11px] font-medium text-muted uppercase tracking-wide">{label}</p>
      <p className={`text-2xl font-extrabold mt-1 ${accent}`}>{value}</p>
    </div>
  )
}

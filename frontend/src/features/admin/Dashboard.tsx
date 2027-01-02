import React, { useCallback, useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { logout } from "../../lib/auth"
import {
  AdminAuditMetrics,
  AdminCommerceOverview,
  AdminConversation,
  AdminCustomer,
  AdminMetrics,
  AdminRefund,
  EvalRunSummaryLight,
  fetchAdminAuditMetrics,
  fetchAdminCommerceOverview,
  fetchAdminConversations,
  fetchAdminCustomers,
  fetchAdminMetrics,
  fetchAdminRefunds,
  fetchAgentQueue,
  fetchLatestEvaluationRuns,
} from "../../lib/admin"
import {
  TicketRecord,
  formatDateTime,
  formatINR,
  formatLabel,
  getPriorityClasses,
  getRefundStatusClasses,
  getTicketStatusClasses,
} from "../../lib/commerce"

type TabKey = "overview" | "customers" | "conversations" | "tickets" | "refunds"

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: "overview", label: "Overview" },
  { key: "customers", label: "Customers" },
  { key: "conversations", label: "Conversations" },
  { key: "tickets", label: "Tickets & Escalations" },
  { key: "refunds", label: "Refunds" },
]

export default function AdminDashboard() {
  const navigate = useNavigate()
  const [activeTab, setActiveTab] = useState<TabKey>("overview")
  const [dateStart, setDateStart] = useState("")
  const [dateEnd, setDateEnd] = useState("")

  const [metrics, setMetrics] = useState<AdminMetrics | null>(null)
  const [audit, setAudit] = useState<AdminAuditMetrics | null>(null)
  const [commerce, setCommerce] = useState<AdminCommerceOverview | null>(null)
  const [conversations, setConversations] = useState<AdminConversation[]>([])
  const [customers, setCustomers] = useState<AdminCustomer[]>([])
  const [tickets, setTickets] = useState<TicketRecord[]>([])
  const [refunds, setRefunds] = useState<AdminRefund[]>([])
  const [evalRuns, setEvalRuns] = useState<EvalRunSummaryLight[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const dateParams = {
        date_start: dateStart || undefined,
        date_end: dateEnd || undefined,
      }
      const [m, a, com, conv, cust, tix, ref, evals] = await Promise.all([
        fetchAdminMetrics(dateParams),
        fetchAdminAuditMetrics(dateParams),
        fetchAdminCommerceOverview(),
        fetchAdminConversations(),
        fetchAdminCustomers(),
        fetchAgentQueue(),
        fetchAdminRefunds(),
        fetchLatestEvaluationRuns().catch(() => ({ runs: [] })),
      ])
      setMetrics(m)
      setAudit(a)
      setCommerce(com)
      setConversations(conv.conversations)
      setCustomers(cust.customers)
      setTickets(tix.tickets)
      setRefunds(ref.refunds)
      setEvalRuns(evals.runs || [])
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin dashboard data")
    } finally {
      setLoading(false)
    }
  }, [dateStart, dateEnd])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const handleLogout = async () => {
    await logout()
    navigate("/login")
  }

  const latestEval = evalRuns[0] ?? null
  const openTickets =
    (metrics?.tickets.by_status.open ?? 0) + (metrics?.tickets.by_status.in_progress ?? 0)
  const helpfulTotal = (metrics?.feedback.helpful ?? 0) + (metrics?.feedback.not_helpful ?? 0)
  const helpfulPct =
    helpfulTotal > 0 ? (((metrics?.feedback.helpful ?? 0) / helpfulTotal) * 100).toFixed(1) : null

  return (
    <div className="min-h-screen bg-bg text-text flex flex-col">
      {/* Header */}
      <header className="bg-surface border-b border-border sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <span className="h-9 w-9 rounded-control bg-primary flex items-center justify-center shadow-sm shrink-0">
              <svg className="w-5 h-5 text-accent" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
            </span>
            <div className="leading-tight min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-extrabold text-base tracking-tight text-text">AssistIQ</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-pill bg-primary text-white">
                  Admin Console
                </span>
              </div>
              <p className="text-[11px] text-muted truncate">
                Operations, escalations, demo commerce & RAG metrics
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link to="/agent/queue" className="btn btn-primary text-xs px-3 py-1.5">
              Agent Queue
            </Link>
            <Link to="/admin/evaluation" className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-1.5">
              RAG Evaluation
            </Link>
            <Link to="/chat" className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-1.5 hidden sm:inline-flex">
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
        {/* Top Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-text">Admin Overview</h1>
            <p className="text-xs text-muted mt-0.5">
              Real-time support analytics from AssistIQ alongside clearly labeled demo commerce data.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              type="date"
              aria-label="Start date"
              value={dateStart}
              onChange={(e) => setDateStart(e.target.value)}
              className="rounded-control border border-border bg-surface px-2.5 py-1.5 text-xs"
            />
            <span className="text-xs text-muted">to</span>
            <input
              type="date"
              aria-label="End date"
              value={dateEnd}
              onChange={(e) => setDateEnd(e.target.value)}
              className="rounded-control border border-border bg-surface px-2.5 py-1.5 text-xs"
            />
            {(dateStart || dateEnd) && (
              <button
                type="button"
                onClick={() => {
                  setDateStart("")
                  setDateEnd("")
                }}
                className="btn border border-border bg-surface text-xs px-2.5 py-1.5"
              >
                Clear
              </button>
            )}
            <button
              type="button"
              onClick={() => void loadAll()}
              className="btn border border-border bg-surface text-text hover:bg-bg text-xs px-3 py-1.5"
            >
              Refresh
            </button>
          </div>
        </div>

        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* KPI Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
          <KpiCard
            label="Conversations"
            value={metrics?.conversations.total ?? 0}
            sub={`${metrics?.conversations.active ?? 0} active`}
          />
          <KpiCard
            label="Support Tickets"
            value={metrics?.tickets.total ?? 0}
            sub={`${openTickets} open / in progress`}
            accent="text-purple-700"
          />
          <KpiCard
            label="AI Helpfulness"
            value={helpfulPct !== null ? `${helpfulPct}%` : "—"}
            sub={`n=${helpfulTotal} ratings`}
            accent="text-emerald-700"
          />
          <KpiCard
            label="Demo Customers"
            value={commerce?.total_customers ?? 0}
            sub={`${commerce?.total_orders ?? 0} orders (${commerce?.delayed_orders ?? 0} delayed)`}
            badge="Demo"
          />
          <KpiCard
            label="Refund Requests"
            value={commerce?.total_refunds ?? 0}
            sub={formatINR(commerce?.total_refund_amount ?? 0)}
            accent="text-amber-700"
            badge="Demo"
          />
          <KpiCard
            label="Audit Actions"
            value={audit?.total_actions ?? 0}
            sub="Recorded events"
          />
        </div>

        {/* Tab Bar */}
        <div className="flex flex-wrap gap-1.5 border-b border-border pb-2">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setActiveTab(t.key)}
              className={`px-3.5 py-1.5 rounded-pill text-xs font-semibold transition-colors ${
                activeTab === t.key
                  ? "bg-primary text-white"
                  : "bg-surface text-muted border border-border hover:bg-bg hover:text-text"
              }`}
            >
              {t.label}
              {t.key === "tickets" && ` (${tickets.length})`}
              {t.key === "customers" && ` (${customers.length})`}
              {t.key === "conversations" && ` (${conversations.length})`}
              {t.key === "refunds" && ` (${refunds.length})`}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="card p-12 text-center text-sm text-muted">Loading dashboard metrics...</div>
        ) : activeTab === "overview" ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Tickets by Status */}
            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-text">Tickets by Status</h2>
                <span className="text-[11px] text-muted">n={metrics?.tickets.total ?? 0}</span>
              </div>
              <div className="space-y-2.5">
                {Object.entries(metrics?.tickets.by_status ?? {}).map(([st, cnt]) => {
                  const pct = metrics?.tickets.total ? (cnt / metrics.tickets.total) * 100 : 0
                  return (
                    <BarRow
                      key={st}
                      label={formatLabel(st)}
                      count={cnt}
                      pct={pct}
                      barClass={
                        st === "resolved" || st === "closed"
                          ? "bg-emerald-500"
                          : st === "in_progress"
                            ? "bg-blue-500"
                            : st === "waiting_for_customer"
                              ? "bg-amber-500"
                              : "bg-purple-500"
                      }
                    />
                  )
                })}
              </div>
            </div>

            {/* Orders by Status (Demo) */}
            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-bold text-text">Orders by Status</h2>
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-pill bg-amber-50 text-amber-800 border border-amber-200">
                    Demo Data
                  </span>
                </div>
                <span className="text-[11px] text-muted">
                  GMV {formatINR(commerce?.total_gmv ?? 0)}
                </span>
              </div>
              <div className="space-y-2.5">
                {Object.entries(commerce?.orders_by_status ?? {}).map(([st, cnt]) => {
                  const pct = commerce?.total_orders ? (cnt / commerce.total_orders) * 100 : 0
                  return (
                    <BarRow
                      key={st}
                      label={st}
                      count={cnt}
                      pct={pct}
                      barClass="bg-primary"
                    />
                  )
                })}
              </div>
            </div>

            {/* Tickets by Priority + Common Intents */}
            <div className="card p-5 space-y-4">
              <div>
                <h2 className="text-sm font-bold text-text mb-2.5">Tickets by Priority</h2>
                <div className="grid grid-cols-4 gap-2">
                  {["urgent", "high", "normal", "low"].map((p) => (
                    <div key={p} className="rounded-control border border-border bg-bg p-2.5 text-center">
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-pill ${getPriorityClasses(p)}`}>
                        {formatLabel(p)}
                      </span>
                      <p className="text-lg font-bold text-text mt-1.5">
                        {metrics?.tickets.by_priority?.[p] ?? 0}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="pt-3 border-t border-border">
                <h3 className="text-sm font-bold text-text mb-2">Common Unanswered Intents</h3>
                {(metrics?.unanswered_questions.common_intents ?? []).length === 0 ? (
                  <p className="text-xs text-muted">
                    No unanswered intent spikes recorded in the selected window.
                  </p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {metrics?.unanswered_questions.common_intents.map((item) => (
                      <span
                        key={item.intent}
                        className="px-2.5 py-1 rounded-pill bg-bg border border-border text-xs text-text"
                      >
                        {item.intent} <strong className="text-primary">({item.count})</strong>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Latest RAG Evaluation & Audit Activity */}
            <div className="card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-text">Latest RAG Evaluation</h2>
                <Link to="/admin/evaluation" className="text-xs font-semibold text-primary hover:underline">
                  Open Evaluation →
                </Link>
              </div>
              {latestEval ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-text">{latestEval.name}</span>
                    <span className="px-2 py-0.5 rounded-pill bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold uppercase text-[10px]">
                      {latestEval.retrieval_mode}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                    <MiniMetric label="Hit Rate@K" value={`${(latestEval.metrics.hit_rate_at_k * 100).toFixed(1)}%`} />
                    <MiniMetric label="MRR" value={latestEval.metrics.mrr.toFixed(3)} />
                    <MiniMetric label="Faithfulness" value={`${(latestEval.metrics.faithfulness * 100).toFixed(1)}%`} />
                    <MiniMetric label="Avg Latency" value={`${Math.round(latestEval.metrics.avg_latency_ms)} ms`} />
                  </div>
                  <p className="text-[11px] text-muted">
                    Dataset: {latestEval.dataset_name} v{latestEval.dataset_version} (n={latestEval.metrics.sample_count}) · {formatDateTime(latestEval.created_at)}
                  </p>
                </div>
              ) : (
                <p className="text-xs text-muted">
                  No evaluation runs saved yet. Run a benchmark from the RAG Evaluation screen to compare baseline vs advanced retrieval.
                </p>
              )}

              <div className="pt-3 border-t border-border">
                <h3 className="text-sm font-bold text-text mb-2">Audit Activity Breakdown</h3>
                {Object.keys(audit?.by_action ?? {}).length === 0 ? (
                  <p className="text-xs text-muted">No audit events in selected window.</p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(audit?.by_action ?? {}).map(([action, count]) => (
                      <span
                        key={action}
                        className="px-2.5 py-1 rounded-pill bg-bg border border-border text-xs text-text"
                      >
                        {formatLabel(action)}: <strong>{count}</strong>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : activeTab === "customers" ? (
          <div className="card overflow-hidden">
            <div className="px-5 py-3.5 border-b border-border flex items-center justify-between">
              <h2 className="text-sm font-bold text-text">Demo Blinkit Customers</h2>
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-pill bg-amber-50 text-amber-800 border border-amber-200">
                Simulated Demo Data
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-bg text-[11px] uppercase text-muted border-b border-border">
                  <tr>
                    <th className="px-4 py-2.5">Customer ID</th>
                    <th className="px-4 py-2.5">Name & Contact</th>
                    <th className="px-4 py-2.5">Location</th>
                    <th className="px-4 py-2.5">Tier</th>
                    <th className="px-4 py-2.5 text-right">Wallet</th>
                    <th className="px-4 py-2.5 text-right">Orders</th>
                    <th className="px-4 py-2.5 text-right">Refunds</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {customers.map((c) => (
                    <tr key={c.id} className="hover:bg-bg/60">
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-primary">{c.customer_code}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-text">{c.full_name}</p>
                        <p className="text-xs text-muted">{c.email} · {c.phone}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-text">{c.city}, {c.state}</td>
                      <td className="px-4 py-3">
                        <span className="px-2 py-0.5 rounded-pill text-[11px] font-semibold bg-accent/40 text-text">
                          {c.membership_tier}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold">{formatINR(c.wallet_balance)}</td>
                      <td className="px-4 py-3 text-right text-xs font-semibold">{c.orders_count}</td>
                      <td className="px-4 py-3 text-right text-xs font-semibold">{c.refunds_count}</td>
                    </tr>
                  ))}
                  {customers.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-sm text-muted">
                        No demo customers found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        ) : activeTab === "conversations" ? (
          <div className="card overflow-hidden">
            <div className="px-5 py-3.5 border-b border-border">
              <h2 className="text-sm font-bold text-text">Customer Conversations</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-bg text-[11px] uppercase text-muted border-b border-border">
                  <tr>
                    <th className="px-4 py-2.5">ID</th>
                    <th className="px-4 py-2.5">Customer</th>
                    <th className="px-4 py-2.5">Order</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Messages</th>
                    <th className="px-4 py-2.5">Last Activity</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {conversations.map((c) => (
                    <tr key={c.id} className="hover:bg-bg/60">
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-primary">#{c.id}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-text">{c.username}</p>
                        <p className="text-xs text-muted">{c.email || "—"}</p>
                      </td>
                      <td className="px-4 py-3">
                        {c.order_code ? (
                          <span className="font-mono text-xs px-2 py-0.5 rounded-pill bg-emerald-50 text-emerald-800">
                            {c.order_code}
                          </span>
                        ) : (
                          <span className="text-xs text-muted">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span className="px-2 py-0.5 rounded-pill text-[11px] font-semibold bg-bg border border-border">
                          {c.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold">{c.message_count}</td>
                      <td className="px-4 py-3 text-xs text-muted">{formatDateTime(c.last_message_at || c.created_at)}</td>
                    </tr>
                  ))}
                  {conversations.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center text-sm text-muted">
                        No conversations recorded yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        ) : activeTab === "tickets" ? (
          <div className="card overflow-hidden">
            <div className="px-5 py-3.5 border-b border-border flex items-center justify-between">
              <h2 className="text-sm font-bold text-text">Support Tickets & Escalations</h2>
              <Link to="/agent/queue" className="text-xs font-semibold text-primary hover:underline">
                Open Full Queue →
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-bg text-[11px] uppercase text-muted border-b border-border">
                  <tr>
                    <th className="px-4 py-2.5">Ticket</th>
                    <th className="px-4 py-2.5">Subject</th>
                    <th className="px-4 py-2.5">Order</th>
                    <th className="px-4 py-2.5">Priority</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Created</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {tickets.map((t) => (
                    <tr key={t.id} className="hover:bg-bg/60">
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-primary">{t.ticket_number}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-text line-clamp-1">{t.subject}</p>
                        <p className="text-xs text-muted">{formatLabel(t.category)}</p>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs">{t.order_code || "—"}</td>
                      <td className="px-4 py-3">
                        <span className={`px-2 py-0.5 rounded-pill text-[11px] font-semibold ${getPriorityClasses(t.priority)}`}>
                          {formatLabel(t.priority)}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`px-2 py-0.5 rounded-pill text-[11px] font-semibold border ${getTicketStatusClasses(t.status)}`}>
                          {formatLabel(t.status)}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs text-muted">{formatDateTime(t.created_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <Link
                          to={`/agent/queue?ticket=${t.id}`}
                          className="text-xs font-semibold text-primary hover:underline"
                        >
                          Manage
                        </Link>
                      </td>
                    </tr>
                  ))}
                  {tickets.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-sm text-muted">
                        No support tickets created yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="card overflow-hidden">
            <div className="px-5 py-3.5 border-b border-border flex items-center justify-between">
              <h2 className="text-sm font-bold text-text">Refund Requests & Complaints</h2>
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-pill bg-amber-50 text-amber-800 border border-amber-200">
                Simulated Demo Data
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-bg text-[11px] uppercase text-muted border-b border-border">
                  <tr>
                    <th className="px-4 py-2.5">Refund ID</th>
                    <th className="px-4 py-2.5">Order ID</th>
                    <th className="px-4 py-2.5">Customer</th>
                    <th className="px-4 py-2.5">Amount & Method</th>
                    <th className="px-4 py-2.5">Reason</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">ETA</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {refunds.map((r) => (
                    <tr key={r.id} className="hover:bg-bg/60">
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-primary">{r.refund_code}</td>
                      <td className="px-4 py-3 font-mono text-xs">{r.order_code || "—"}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-text">{r.customer_name || "—"}</p>
                        <p className="text-[11px] font-mono text-muted">{r.customer_code || ""}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-xs font-bold text-text">{formatINR(r.amount)}</p>
                        <p className="text-[11px] text-muted">{r.payment_method}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-text max-w-xs">{r.reason}</td>
                      <td className="px-4 py-3">
                        <span className={`px-2 py-0.5 rounded-pill text-[11px] font-semibold border ${getRefundStatusClasses(r.status)}`}>
                          {r.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs text-muted">{formatDateTime(r.estimated_completion_at)}</td>
                    </tr>
                  ))}
                  {refunds.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-sm text-muted">
                        No refund requests found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

function KpiCard({
  label,
  value,
  sub,
  accent = "text-text",
  badge,
}: {
  label: string
  value: string | number
  sub: string
  accent?: string
  badge?: string
}) {
  return (
    <div className="card p-4 space-y-1">
      <div className="flex items-center justify-between gap-1">
        <p className="text-[11px] font-medium text-muted uppercase tracking-wide truncate">{label}</p>
        {badge && (
          <span className="text-[9px] font-bold uppercase px-1.5 py-0.5 rounded-pill bg-amber-50 text-amber-800 border border-amber-200">
            {badge}
          </span>
        )}
      </div>
      <p className={`text-2xl font-extrabold ${accent}`}>{value}</p>
      <p className="text-[11px] text-muted truncate">{sub}</p>
    </div>
  )
}

function BarRow({
  label,
  count,
  pct,
  barClass,
}: {
  label: string
  count: number
  pct: number
  barClass: string
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-text font-medium">{label}</span>
        <span className="text-muted font-semibold">{count} ({pct.toFixed(0)}%)</span>
      </div>
      <div className="h-2 rounded-pill bg-bg overflow-hidden">
        <div className={`h-full rounded-pill ${barClass}`} style={{ width: `${Math.min(100, pct)}%` }} />
      </div>
    </div>
  )
}

function MiniMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-control border border-border bg-bg p-2.5 text-center">
      <span className="text-[10px] text-muted block">{label}</span>
      <span className="text-sm font-bold text-text">{value}</span>
    </div>
  )
}

import React, { useEffect, useMemo, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import CustomerLayout from "../../components/CustomerLayout"
import {
  CustomerProfile,
  Order,
  RefundRecord,
  TicketRecord,
  fetchMyOrders,
  fetchMyProfile,
  fetchMyRefunds,
  fetchMyTickets,
  formatINR,
  formatLabel,
  formatShortDate,
  getOrderStatusClasses,
  getRefundStatusClasses,
  getTicketStatusClasses,
} from "../../lib/commerce"

const ACTIVE_STATUSES = new Set(["Order Placed", "Preparing", "Out for Delivery"])

export default function CustomerDashboard() {
  const navigate = useNavigate()
  const [profile, setProfile] = useState<CustomerProfile | null>(null)
  const [orders, setOrders] = useState<Order[]>([])
  const [refunds, setRefunds] = useState<RefundRecord[]>([])
  const [tickets, setTickets] = useState<TicketRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const load = async () => {
      setLoading(true)
      setError(null)
      try {
        const [profileRes, ordersRes, refundsRes, ticketsRes] = await Promise.all([
          fetchMyProfile().catch(() => null),
          fetchMyOrders().catch(() => ({ orders: [], count: 0 })),
          fetchMyRefunds().catch(() => ({ refunds: [], count: 0 })),
          fetchMyTickets().catch(() => ({ tickets: [], count: 0 })),
        ])
        if (!active) return
        setProfile(profileRes)
        setOrders(ordersRes.orders)
        setRefunds(refundsRes.refunds)
        setTickets(ticketsRes.tickets)
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load your dashboard")
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    void load()
    return () => {
      active = false
    }
  }, [])

  const activeOrders = useMemo(
    () => orders.filter((o) => ACTIVE_STATUSES.has(o.status)),
    [orders]
  )
  const previousOrders = useMemo(
    () => orders.filter((o) => !ACTIVE_STATUSES.has(o.status)).slice(0, 3),
    [orders]
  )
  const openTickets = useMemo(
    () => tickets.filter((t) => t.status !== "resolved" && t.status !== "closed"),
    [tickets]
  )

  return (
    <CustomerLayout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* Welcome banner */}
        <section className="rounded-card bg-gradient-to-r from-primary to-emerald-700 text-white p-6 sm:p-8 shadow-sm relative overflow-hidden">
          <div className="absolute -right-12 -top-12 h-48 w-48 rounded-full bg-accent/20 blur-2xl pointer-events-none" />
          <div className="relative flex flex-col md:flex-row md:items-center md:justify-between gap-5">
            <div className="space-y-2 max-w-2xl">
              <div className="inline-flex items-center gap-2 rounded-pill bg-white/15 px-3 py-1 text-xs font-medium backdrop-blur-sm">
                <span className="h-2 w-2 rounded-full bg-accent" />
                {profile ? `${profile.city}, ${profile.state}` : "AssistIQ Customer Portal"}
              </div>
              <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">
                {profile ? `Hi ${profile.first_name}! Welcome back.` : "Welcome to AssistIQ Support"}
              </h1>
              <p className="text-emerald-50 text-sm sm:text-base">
                Track active orders, report missing or damaged items, check refunds, or get instant policy-backed help from our AI support assistant.
              </p>
              {profile && (
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-1 text-xs text-emerald-100">
                  <span>Customer ID: <strong className="text-white">{profile.customer_code}</strong></span>
                  <span>•</span>
                  <span>{profile.membership_tier}</span>
                  <span>•</span>
                  <span>Wallet: <strong className="text-accent">{formatINR(profile.wallet_balance)}</strong></span>
                </div>
              )}
            </div>
            <div className="flex flex-wrap gap-2.5 shrink-0">
              <Link to="/chat" className="btn btn-accent rounded-pill px-5 py-2.5 shadow-sm">
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h8m-8 4h5m-7 6l-2 1V6a2 2 0 012-2h12a2 2 0 012 2v10a2 2 0 01-2 2H9l-3 2z" />
                </svg>
                Need Help? Chat Now
              </Link>
              <Link
                to="/orders"
                className="btn rounded-pill bg-white/15 text-white border border-white/30 hover:bg-white/25 px-5 py-2.5"
              >
                View My Orders
              </Link>
            </div>
          </div>
        </section>

        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* Quick stats */}
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Link to="/orders" className="card p-4 hover:border-primary/40 transition-colors">
            <p className="text-xs font-medium text-muted uppercase tracking-wide">Active Orders</p>
            <p className="mt-2 text-2xl font-bold text-text">{loading ? "—" : activeOrders.length}</p>
            <p className="mt-1 text-xs text-primary font-medium">Track or cancel →</p>
          </Link>
          <Link to="/orders" className="card p-4 hover:border-primary/40 transition-colors">
            <p className="text-xs font-medium text-muted uppercase tracking-wide">Total Orders</p>
            <p className="mt-2 text-2xl font-bold text-text">{loading ? "—" : orders.length}</p>
            <p className="mt-1 text-xs text-muted">Recent & previous</p>
          </Link>
          <Link to="/account" className="card p-4 hover:border-primary/40 transition-colors">
            <p className="text-xs font-medium text-muted uppercase tracking-wide">Refund Requests</p>
            <p className="mt-2 text-2xl font-bold text-text">{loading ? "—" : refunds.length}</p>
            <p className="mt-1 text-xs text-muted">Check refund status</p>
          </Link>
          <Link to="/tickets" className="card p-4 hover:border-primary/40 transition-colors">
            <p className="text-xs font-medium text-muted uppercase tracking-wide">Open Tickets</p>
            <p className="mt-2 text-2xl font-bold text-text">{loading ? "—" : openTickets.length}</p>
            <p className="mt-1 text-xs text-primary font-medium">View updates →</p>
          </Link>
        </section>

        {/* Main 2-col content */}
        <div className="grid lg:grid-cols-3 gap-6">
          {/* Left: Orders */}
          <div className="lg:col-span-2 space-y-6">
            {/* Active orders */}
            <section className="card p-5">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-base font-bold text-text">Active Orders</h2>
                  <p className="text-xs text-muted">Orders currently being prepared or on the way</p>
                </div>
                <Link to="/orders" className="text-xs font-semibold text-primary hover:underline">
                  All Orders →
                </Link>
              </div>

              {loading ? (
                <div className="py-8 text-center text-sm text-muted">Loading your active orders...</div>
              ) : activeOrders.length === 0 ? (
                <div className="rounded-control bg-bg border border-dashed border-border p-6 text-center">
                  <p className="text-sm text-muted">No active orders right now.</p>
                  <Link to="/orders" className="mt-2 inline-block text-xs font-semibold text-primary hover:underline">
                    Browse past orders
                  </Link>
                </div>
              ) : (
                <div className="space-y-3">
                  {activeOrders.map((order) => (
                    <div
                      key={order.order_code}
                      className="rounded-control border border-border p-4 hover:border-primary/40 transition-colors"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-bold text-sm text-text">{order.order_code}</span>
                            <span
                              className={`inline-flex items-center px-2 py-0.5 rounded-pill text-[11px] font-semibold border ${getOrderStatusClasses(
                                order.status
                              )}`}
                            >
                              {order.status}
                            </span>
                            {order.is_delayed && (
                              <span className="inline-flex items-center px-2 py-0.5 rounded-pill text-[11px] font-semibold bg-amber-100 text-amber-800">
                                Delayed
                              </span>
                            )}
                          </div>
                          <p className="mt-1 text-xs text-muted">
                            {order.item_count} item{order.item_count !== 1 ? "s" : ""} • {formatINR(order.total_amount)} •{" "}
                            {order.payment_method}
                          </p>
                          {order.delivery?.current_status_note && (
                            <p className="mt-1.5 text-xs text-primary font-medium">
                              {order.delivery.current_status_note}
                              {order.delivery.eta_minutes ? ` (ETA ~${order.delivery.eta_minutes} mins)` : ""}
                            </p>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => navigate(`/chat?order=${encodeURIComponent(order.order_code)}`)}
                          className="btn btn-primary rounded-pill px-4 py-1.5 text-xs"
                        >
                          Need Help?
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Recent / previous orders */}
            <section className="card p-5">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-base font-bold text-text">Recent & Previous Orders</h2>
                  <p className="text-xs text-muted">Quickly report missing, wrong, or damaged items</p>
                </div>
                <Link to="/orders" className="text-xs font-semibold text-primary hover:underline">
                  View History →
                </Link>
              </div>
              {loading ? (
                <div className="py-6 text-center text-sm text-muted">Loading order history...</div>
              ) : previousOrders.length === 0 ? (
                <p className="text-sm text-muted py-4 text-center">No previous orders found.</p>
              ) : (
                <div className="divide-y divide-border">
                  {previousOrders.map((order) => (
                    <div key={order.order_code} className="py-3 flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm text-text">{order.order_code}</span>
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded-pill text-[11px] font-medium border ${getOrderStatusClasses(
                              order.status
                            )}`}
                          >
                            {order.status}
                          </span>
                        </div>
                        <p className="text-xs text-muted mt-0.5">
                          {formatShortDate(order.placed_at)} • {order.item_count} item{order.item_count !== 1 ? "s" : ""} •{" "}
                          {formatINR(order.total_amount)}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => navigate(`/chat?order=${encodeURIComponent(order.order_code)}`)}
                        className="btn border border-border bg-surface text-text hover:bg-bg rounded-pill px-3.5 py-1.5 text-xs"
                      >
                        Need Help?
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Right column: Refunds, Tickets, Profile */}
          <div className="space-y-6">
            {/* Support Tickets */}
            <section className="card p-5">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-base font-bold text-text">Support Tickets</h2>
                <Link to="/tickets" className="text-xs font-semibold text-primary hover:underline">
                  View all →
                </Link>
              </div>
              {loading ? (
                <p className="text-xs text-muted py-4">Loading tickets...</p>
              ) : tickets.length === 0 ? (
                <p className="text-xs text-muted py-3">
                  No support tickets yet. Escalate a chat anytime if you need a human agent.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {tickets.slice(0, 3).map((t) => (
                    <Link
                      key={t.id}
                      to="/tickets"
                      className="block rounded-control border border-border p-3 hover:border-primary/40 transition-colors"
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
                      <p className="text-xs text-muted mt-1 line-clamp-1">{t.subject}</p>
                      {t.order_code && (
                        <p className="text-[11px] text-primary font-medium mt-1">Order: {t.order_code}</p>
                      )}
                    </Link>
                  ))}
                </div>
              )}
            </section>

            {/* Refunds */}
            <section className="card p-5">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-base font-bold text-text">Recent Refunds</h2>
                <Link to="/account" className="text-xs font-semibold text-primary hover:underline">
                  Details →
                </Link>
              </div>
              {loading ? (
                <p className="text-xs text-muted py-4">Loading refunds...</p>
              ) : refunds.length === 0 ? (
                <p className="text-xs text-muted py-3">No refund requests on your account.</p>
              ) : (
                <div className="space-y-2.5">
                  {refunds.slice(0, 3).map((r) => (
                    <div key={r.refund_code} className="rounded-control border border-border p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-text">{r.refund_code}</span>
                        <span
                          className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold border ${getRefundStatusClasses(
                            r.status
                          )}`}
                        >
                          {r.status}
                        </span>
                      </div>
                      <p className="text-xs text-muted mt-1">
                        {formatINR(r.amount)} • {r.payment_method}
                      </p>
                      {r.order_code && (
                        <p className="text-[11px] text-muted mt-0.5">Order {r.order_code}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Profile Card */}
            {profile && (
              <section className="card p-5">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-base font-bold text-text">Account Summary</h2>
                  <Link to="/account" className="text-xs font-semibold text-primary hover:underline">
                    Manage →
                  </Link>
                </div>
                <dl className="space-y-1.5 text-xs">
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Name</dt>
                    <dd className="font-medium text-text">{profile.full_name}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Email</dt>
                    <dd className="font-medium text-text truncate">{profile.email}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Phone</dt>
                    <dd className="font-medium text-text">{profile.phone}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Location</dt>
                    <dd className="font-medium text-text">{profile.city}, {profile.state}</dd>
                  </div>
                </dl>
              </section>
            )}
          </div>
        </div>
      </div>
    </CustomerLayout>
  )
}

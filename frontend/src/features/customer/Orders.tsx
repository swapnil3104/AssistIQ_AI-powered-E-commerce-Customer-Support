import React, { useEffect, useMemo, useState } from "react"
import { useNavigate } from "react-router-dom"
import CustomerLayout from "../../components/CustomerLayout"
import {
  Order,
  fetchMyOrders,
  formatDateTime,
  formatINR,
  getOrderStatusClasses,
  getRefundStatusClasses,
} from "../../lib/commerce"

const STATUS_FILTERS = [
  "All",
  "Order Placed",
  "Preparing",
  "Out for Delivery",
  "Delivered",
  "Refund Processing",
  "Cancelled",
]

export default function MyOrders() {
  const navigate = useNavigate()
  const [orders, setOrders] = useState<Order[]>([])
  const [statusFilter, setStatusFilter] = useState("All")
  const [expandedOrder, setExpandedOrder] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const load = async () => {
      setLoading(true)
      setError(null)
      try {
        const res = await fetchMyOrders()
        if (active) {
          setOrders(res.orders)
          if (res.orders.length > 0 && !expandedOrder) {
            setExpandedOrder(res.orders[0].order_code)
          }
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load orders")
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    void load()
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const filteredOrders = useMemo(() => {
    if (statusFilter === "All") return orders
    return orders.filter((o) => o.status === statusFilter)
  }, [orders, statusFilter])

  const openSupportForOrder = (orderCode: string) => {
    navigate(`/chat?order=${encodeURIComponent(orderCode)}`)
  }

  return (
    <CustomerLayout>
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-text">My Orders</h1>
            <p className="text-sm text-muted mt-1">
              Select an order and click <strong className="text-text">Need Help?</strong> to start support with that order automatically attached.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-pill bg-accent-light border border-accent/60 px-3 py-1 text-xs font-medium text-text self-start sm:self-auto">
            Demo Commerce Data • {orders.length} Orders
          </span>
        </div>

        {/* Status filters */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          {STATUS_FILTERS.map((status) => {
            const active = statusFilter === status
            const count = status === "All" ? orders.length : orders.filter((o) => o.status === status).length
            return (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`shrink-0 inline-flex items-center gap-1.5 rounded-pill px-3.5 py-1.5 text-xs font-semibold border transition-colors ${
                  active
                    ? "bg-primary text-white border-primary"
                    : "bg-surface text-muted border-border hover:text-text hover:border-primary/40"
                }`}
              >
                <span>{status}</span>
                <span
                  className={`px-1.5 py-0.2 rounded-pill text-[10px] ${
                    active ? "bg-white/20 text-white" : "bg-bg text-muted"
                  }`}
                >
                  {count}
                </span>
              </button>
            )
          })}
        </div>

        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="card p-10 text-center text-sm text-muted">Loading your orders...</div>
        ) : filteredOrders.length === 0 ? (
          <div className="card p-10 text-center space-y-2">
            <p className="text-sm font-medium text-text">No orders match this status.</p>
            <p className="text-xs text-muted">Try selecting a different filter above.</p>
          </div>
        ) : (
          <div className="space-y-4">
            {filteredOrders.map((order) => {
              const isExpanded = expandedOrder === order.order_code
              return (
                <article key={order.order_code} className="card overflow-hidden">
                  {/* Header row */}
                  <div className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-surface">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-base font-bold text-text">{order.order_code}</h2>
                        <span
                          className={`inline-flex items-center px-2.5 py-0.5 rounded-pill text-xs font-semibold border ${getOrderStatusClasses(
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
                      <p className="text-xs text-muted">
                        Placed {formatDateTime(order.placed_at)} • {order.item_count} item
                        {order.item_count !== 1 ? "s" : ""} • {order.payment_method} ({order.payment_status})
                      </p>
                      {order.delivery?.current_status_note && (
                        <p className="text-xs text-primary font-medium">
                          {order.delivery.current_status_note}
                          {order.delivery.eta_minutes ? ` · ETA ~${order.delivery.eta_minutes} min` : ""}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      <div className="text-right">
                        <p className="text-xs text-muted">Total</p>
                        <p className="text-base font-bold text-text">{formatINR(order.total_amount)}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => openSupportForOrder(order.order_code)}
                        className="btn btn-primary rounded-pill px-4 py-2 text-xs sm:text-sm"
                      >
                        Need Help?
                      </button>
                      <button
                        type="button"
                        onClick={() => setExpandedOrder(isExpanded ? null : order.order_code)}
                        aria-expanded={isExpanded}
                        className="btn border border-border bg-bg text-text hover:bg-border/40 rounded-pill px-3 py-2 text-xs"
                      >
                        {isExpanded ? "Hide" : "Details"}
                      </button>
                    </div>
                  </div>

                  {/* Preview product thumbnails strip */}
                  <div className="px-4 sm:px-5 pb-4 flex items-center gap-2 overflow-x-auto border-b border-border/60">
                    {order.items.map((item) => (
                      <div
                        key={item.id}
                        className="flex items-center gap-2 rounded-control border border-border bg-bg/60 px-2.5 py-1.5 shrink-0"
                      >
                        {item.image_url ? (
                          <img
                            src={item.image_url}
                            alt={item.product_name}
                            className="h-8 w-8 rounded object-cover bg-white border border-border"
                            onError={(e) => {
                              ;(e.currentTarget as HTMLImageElement).style.display = "none"
                            }}
                          />
                        ) : (
                          <span className="h-8 w-8 rounded bg-primary-light text-primary flex items-center justify-center text-xs font-bold">
                            {item.product_name.slice(0, 2).toUpperCase()}
                          </span>
                        )}
                        <div className="text-xs leading-tight">
                          <p className="font-medium text-text max-w-[140px] truncate">{item.product_name}</p>
                          <p className="text-[11px] text-muted">
                            {item.quantity} × {formatINR(item.unit_price)}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Expanded details */}
                  {isExpanded && (
                    <div className="p-4 sm:p-5 bg-bg/40 grid md:grid-cols-3 gap-5">
                      {/* Items table */}
                      <div className="md:col-span-2 space-y-2">
                        <h3 className="text-xs font-bold uppercase tracking-wide text-muted">Items in this order</h3>
                        <div className="bg-surface border border-border rounded-control divide-y divide-border">
                          {order.items.map((item) => (
                            <div key={item.id} className="p-3 flex items-center justify-between gap-3 text-sm">
                              <div className="min-w-0">
                                <p className="font-medium text-text">{item.product_name}</p>
                                <p className="text-xs text-muted">
                                  {item.unit} · Qty {item.quantity} × {formatINR(item.unit_price)}
                                </p>
                              </div>
                              <p className="font-semibold text-text shrink-0">{formatINR(item.total_price)}</p>
                            </div>
                          ))}
                          <div className="p-3 space-y-1 text-xs bg-bg/40">
                            <div className="flex justify-between text-muted">
                              <span>Subtotal</span>
                              <span>{formatINR(order.subtotal)}</span>
                            </div>
                            <div className="flex justify-between text-muted">
                              <span>Delivery Fee</span>
                              <span>{order.delivery_fee === 0 ? "FREE" : formatINR(order.delivery_fee)}</span>
                            </div>
                            {order.discount_amount > 0 && (
                              <div className="flex justify-between text-primary font-medium">
                                <span>Discount</span>
                                <span>-{formatINR(order.discount_amount)}</span>
                              </div>
                            )}
                            <div className="flex justify-between font-bold text-text text-sm pt-1 border-t border-border">
                              <span>Total Paid</span>
                              <span>{formatINR(order.total_amount)}</span>
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Delivery & Refund info */}
                      <div className="space-y-4">
                        <div>
                          <h3 className="text-xs font-bold uppercase tracking-wide text-muted mb-2">Delivery Details</h3>
                          <div className="bg-surface border border-border rounded-control p-3 text-xs space-y-1.5">
                            <p className="text-text font-medium">{order.delivery_address}</p>
                            {order.delivery ? (
                              <>
                                <p className="text-muted">
                                  Store: <span className="text-text font-medium">{order.delivery.dark_store_name}</span>
                                </p>
                                <p className="text-muted">
                                  Partner: <span className="text-text font-medium">{order.delivery.partner_name}</span> (
                                  {order.delivery.vehicle_type})
                                </p>
                                {order.delivery.delay_reason && (
                                  <p className="text-amber-700 font-medium">Delay: {order.delivery.delay_reason}</p>
                                )}
                                {order.delivery.proof_of_delivery_note && (
                                  <p className="text-emerald-700">{order.delivery.proof_of_delivery_note}</p>
                                )}
                              </>
                            ) : (
                              <p className="text-muted">No delivery partner assigned yet.</p>
                            )}
                            {order.cancellation_reason && (
                              <p className="text-red-700">Cancelled: {order.cancellation_reason}</p>
                            )}
                          </div>
                        </div>

                        {order.refunds.length > 0 && (
                          <div>
                            <h3 className="text-xs font-bold uppercase tracking-wide text-muted mb-2">Refund Status</h3>
                            <div className="space-y-2">
                              {order.refunds.map((r) => (
                                <div key={r.refund_code} className="bg-surface border border-border rounded-control p-3 text-xs space-y-1">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-bold text-text">{r.refund_code}</span>
                                    <span
                                      className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold border ${getRefundStatusClasses(
                                        r.status
                                      )}`}
                                    >
                                      {r.status}
                                    </span>
                                  </div>
                                  <p className="text-text font-medium">{formatINR(r.amount)} via {r.payment_method}</p>
                                  <p className="text-muted">{r.reason}</p>
                                  {r.estimated_completion_at && (
                                    <p className="text-muted">Est. by {formatDateTime(r.estimated_completion_at)}</p>
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        <button
                          type="button"
                          onClick={() => openSupportForOrder(order.order_code)}
                          className="btn btn-accent w-full rounded-pill py-2 text-xs"
                        >
                          Get Help with {order.order_code}
                        </button>
                      </div>
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        )}
      </div>
    </CustomerLayout>
  )
}

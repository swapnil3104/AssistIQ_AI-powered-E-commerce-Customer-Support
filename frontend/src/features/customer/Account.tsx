import React, { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import CustomerLayout from "../../components/CustomerLayout"
import {
  CustomerProfile,
  RefundRecord,
  fetchMyProfile,
  fetchMyRefunds,
  formatDateTime,
  formatINR,
  getRefundStatusClasses,
} from "../../lib/commerce"

export default function MyAccount() {
  const [profile, setProfile] = useState<CustomerProfile | null>(null)
  const [refunds, setRefunds] = useState<RefundRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const load = async () => {
      setLoading(true)
      setError(null)
      try {
        const [p, r] = await Promise.all([
          fetchMyProfile(),
          fetchMyRefunds().catch(() => ({ refunds: [], count: 0 })),
        ])
        if (!active) return
        setProfile(p)
        setRefunds(r.refunds)
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load account profile")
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

  return (
    <CustomerLayout>
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-text">My Account</h1>
            <p className="text-sm text-muted mt-1">Manage your profile information and track refund requests.</p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-pill bg-accent-light border border-accent/60 px-3 py-1 text-xs font-medium text-text">
            Simulated Demo Profile
          </span>
        </div>

        {error && (
          <div role="alert" className="rounded-control border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="card p-10 text-center text-sm text-muted">Loading account details...</div>
        ) : profile ? (
          <>
            <section className="card p-6 grid md:grid-cols-3 gap-6">
              <div className="md:col-span-2 space-y-4">
                <div className="flex items-center gap-4">
                  <div className="h-14 w-14 rounded-full bg-primary text-accent flex items-center justify-center text-xl font-bold shadow-sm">
                    {profile.full_name
                      .split(" ")
                      .map((n) => n[0])
                      .join("")
                      .slice(0, 2)
                      .toUpperCase()}
                  </div>
                  <div>
                    <h2 className="text-lg font-bold text-text">{profile.full_name}</h2>
                    <p className="text-xs text-muted">
                      Customer ID: <strong className="text-text">{profile.customer_code}</strong> · {profile.membership_tier}
                    </p>
                  </div>
                </div>

                <dl className="grid sm:grid-cols-2 gap-4 pt-2 border-t border-border text-sm">
                  <div>
                    <dt className="text-xs text-muted">Email</dt>
                    <dd className="font-medium text-text mt-0.5">{profile.email}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Phone</dt>
                    <dd className="font-medium text-text mt-0.5">{profile.phone}</dd>
                  </div>
                  <div className="sm:col-span-2">
                    <dt className="text-xs text-muted">Delivery Address</dt>
                    <dd className="font-medium text-text mt-0.5">
                      {profile.address_line}, {profile.city}, {profile.state} – {profile.pincode}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="rounded-control bg-primary-light/60 border border-primary/20 p-5 flex flex-col justify-between space-y-4">
                <div>
                  <p className="text-xs font-semibold text-primary uppercase tracking-wide">AssistIQ Demo Wallet</p>
                  <p className="text-3xl font-bold text-text mt-1">{formatINR(profile.wallet_balance)}</p>
                  <p className="text-xs text-muted mt-1">
                    {profile.orders_count} orders · {profile.refunds_count} refunds
                  </p>
                </div>
                <Link to="/chat" className="btn btn-primary rounded-pill w-full text-xs">
                  Contact Customer Support
                </Link>
              </div>
            </section>

            {/* Refunds section */}
            <section className="card p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-text">Refund Requests</h2>
                  <p className="text-xs text-muted">All refunds shown here are simulated demo records.</p>
                </div>
                <Link to="/chat" className="text-xs font-semibold text-primary hover:underline">
                  Refund Help →
                </Link>
              </div>

              {refunds.length === 0 ? (
                <div className="rounded-control border border-dashed border-border bg-bg p-6 text-center text-sm text-muted">
                  You have no refund requests.
                </div>
              ) : (
                <div className="space-y-3">
                  {refunds.map((r) => (
                    <div
                      key={r.refund_code}
                      className="rounded-control border border-border p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-bold text-sm text-text">{r.refund_code}</span>
                          <span
                            className={`px-2.5 py-0.5 rounded-pill text-[11px] font-semibold border ${getRefundStatusClasses(
                              r.status
                            )}`}
                          >
                            {r.status}
                          </span>
                          {r.order_code && (
                            <span className="text-xs font-medium text-primary">Order {r.order_code}</span>
                          )}
                        </div>
                        <p className="text-xs text-muted">{r.reason}</p>
                        <p className="text-[11px] text-muted">
                          Payment Method: {r.payment_method} • Created {formatDateTime(r.created_at)}
                          {r.estimated_completion_at ? ` • Est. completion ${formatDateTime(r.estimated_completion_at)}` : ""}
                        </p>
                      </div>
                      <div className="text-right shrink-0">
                        <p className="text-base font-bold text-text">{formatINR(r.amount)}</p>
                        <Link
                          to={r.order_code ? `/chat?order=${encodeURIComponent(r.order_code)}` : "/chat"}
                          className="text-xs font-semibold text-primary hover:underline"
                        >
                          Ask support
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        ) : (
          <div className="card p-10 text-center space-y-2">
            <p className="text-sm font-medium text-text">No linked commerce profile found.</p>
            <p className="text-xs text-muted">Sign in with a demo customer account to view orders and refunds.</p>
          </div>
        )}
      </div>
    </CustomerLayout>
  )
}

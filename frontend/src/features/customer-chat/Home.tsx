import React, { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { isAuthenticated } from "../../lib/auth"

const features = [
  {
    title: "Order-Aware AI Support",
    description:
      "Select any order and get instant help for missing items, wrong deliveries, delays, cancellations, and refunds—without typing order IDs.",
  },
  {
    title: "Grounded Policy Answers",
    description:
      "Powered by AssistIQ's Advanced RAG pipeline with verifiable source citations from store refund, delivery, and cancellation policies.",
  },
  {
    title: "Tracked Tickets & Escalation",
    description:
      "Submit complaints or escalate directly to a human support agent with full conversation and order context attached.",
  },
]

function Home() {
  const navigate = useNavigate()
  const [signedIn, setSignedIn] = useState(false)

  useEffect(() => {
    setSignedIn(isAuthenticated())
  }, [])

  return (
    <div className="min-h-screen bg-bg text-text flex flex-col">
      {/* Top navigation */}
      <header className="border-b border-border bg-surface/90 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <Link to="/" className="inline-flex items-center gap-2.5 text-text">
            <span className="h-9 w-9 rounded-control bg-primary flex items-center justify-center shadow-sm">
              <svg
                className="w-5 h-5 text-accent"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2.2}
                aria-hidden="true"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M8 10h8m-8 4h5m-7 6l-2 1V6a2 2 0 012-2h12a2 2 0 012 2v10a2 2 0 01-2 2H9l-3 2z"
                />
              </svg>
            </span>
            <div className="flex flex-col leading-tight">
              <span className="font-bold tracking-tight text-base">AssistIQ</span>
              <span className="text-[10px] font-semibold text-primary uppercase tracking-wider">
                Quick-Commerce Support
              </span>
            </div>
          </Link>

          <nav className="flex items-center gap-3">
            {signedIn ? (
              <button
                type="button"
                onClick={() => navigate("/dashboard")}
                className="btn btn-primary rounded-pill px-5"
              >
                Go to Dashboard
              </button>
            ) : (
              <>
                <Link to="/login" className="btn text-text hover:bg-bg rounded-pill px-4">
                  Sign in
                </Link>
                <Link to="/register" className="btn btn-primary rounded-pill px-4">
                  Create account
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      {/* Hero section */}
      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-16 sm:py-20">
        <div className="max-w-2xl">
          <span className="inline-flex items-center gap-2 rounded-pill border border-accent bg-accent-light px-3 py-1 text-xs font-semibold text-text mb-6">
            <span className="h-2 w-2 rounded-pill bg-primary" />
            AssistIQ • Blinkit-Style Demo Support Experience
          </span>

          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-text leading-tight">
            Fast, friendly, order-aware customer support.
          </h1>
          <p className="mt-4 text-lg text-muted leading-relaxed">
            Resolve missing items, track refunds, cancel eligible orders, and get policy-backed answers with verifiable source citations—all in one conversational support experience.
          </p>

          <div className="mt-8 flex flex-wrap gap-3">
            <Link to={signedIn ? "/dashboard" : "/login"} className="btn btn-primary rounded-pill px-6 py-2.5">
              {signedIn ? "Open My Dashboard" : "Sign in to Support"}
            </Link>
            <Link
              to="/orders"
              className="btn btn-accent rounded-pill px-6 py-2.5"
            >
              My Orders →
            </Link>
            <Link
              to="/chat"
              className="btn rounded-pill border border-border bg-surface text-text hover:bg-bg px-5 py-2.5"
            >
              Start Support Chat
            </Link>
          </div>
        </div>

        {/* Feature grid */}
        <section className="mt-16 grid gap-6 md:grid-cols-3">
          {features.map((feature, idx) => (
            <div
              key={feature.title}
              className="card p-6 hover:border-primary/40 transition-colors"
            >
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-control bg-primary-light text-primary font-bold text-sm mb-3">
                {idx + 1}
              </span>
              <h2 className="text-base font-bold text-text mb-2">{feature.title}</h2>
              <p className="text-sm text-muted leading-relaxed">{feature.description}</p>
            </div>
          ))}
        </section>
      </main>

      <footer className="border-t border-border py-6 text-center text-xs text-muted">
        © {new Date().getFullYear()} AssistIQ — AI-powered E-commerce Customer Support Platform (Demo Commerce Data)
      </footer>
    </div>
  )
}

export default Home

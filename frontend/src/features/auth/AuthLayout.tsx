import React from "react"
import { Link } from "react-router-dom"

interface AuthLayoutProps {
  title: string
  subtitle: string
  children: React.ReactNode
  footer?: React.ReactNode
}

export default function AuthLayout({ title, subtitle, children, footer }: AuthLayoutProps) {
  return (
    <div className="min-h-screen bg-bg text-text flex">
      {/* Left brand panel (desktop) */}
      <aside className="hidden lg:flex lg:w-[44%] bg-text text-white p-12 flex-col justify-between relative overflow-hidden">
        <div
          className="absolute inset-0 opacity-20 pointer-events-none"
          style={{
            background:
              "radial-gradient(circle at 20% 20%, #315efb 0%, transparent 55%), radial-gradient(circle at 80% 80%, #16845b 0%, transparent 50%)",
          }}
        />
        <div className="relative z-10">
          <Link to="/" className="inline-flex items-center gap-3 text-white no-underline">
            <span className="h-10 w-10 rounded-control bg-primary flex items-center justify-center shadow-sm">
              <svg
                className="w-5 h-5 text-white"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
                aria-hidden="true"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M8 10h8m-8 4h5m-7 6l-2 1V6a2 2 0 012-2h12a2 2 0 012 2v10a2 2 0 01-2 2H9l-3 2z"
                />
              </svg>
            </span>
            <span className="text-lg font-semibold tracking-tight">SupportRAG AI</span>
          </Link>
        </div>

        <div className="relative z-10 max-w-md space-y-6">
          <h2 className="text-3xl font-bold leading-tight">
            Grounded AI support for every customer question.
          </h2>
          <p className="text-white/75 text-sm leading-relaxed">
            Answer policy, shipping, return, and order questions with verified citations—and escalate complex cases smoothly to your human support team.
          </p>
          <ul className="space-y-3 text-sm text-white/85">
            <li className="flex items-center gap-2.5">
              <span className="h-1.5 w-1.5 rounded-pill bg-success shrink-0" />
              Policy-grounded answers with source citations
            </li>
            <li className="flex items-center gap-2.5">
              <span className="h-1.5 w-1.5 rounded-pill bg-success shrink-0" />
              Multi-turn conversation memory &amp; history
            </li>
            <li className="flex items-center gap-2.5">
              <span className="h-1.5 w-1.5 rounded-pill bg-success shrink-0" />
              One-click escalation into support tickets
            </li>
          </ul>
        </div>

        <div className="relative z-10 text-xs text-white/50">
          © {new Date().getFullYear()} SupportRAG AI
        </div>
      </aside>

      {/* Right form panel */}
      <main className="flex-1 flex flex-col justify-center items-center p-6 sm:p-10">
        <div className="w-full max-w-md">
          {/* Mobile logo */}
          <div className="lg:hidden mb-8 flex justify-center">
            <Link to="/" className="inline-flex items-center gap-2.5 text-text">
              <span className="h-9 w-9 rounded-control bg-primary flex items-center justify-center">
                <svg
                  className="w-5 h-5 text-white"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  strokeWidth={2}
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M8 10h8m-8 4h5m-7 6l-2 1V6a2 2 0 012-2h12a2 2 0 012 2v10a2 2 0 01-2 2H9l-3 2z"
                  />
                </svg>
              </span>
              <span className="text-lg font-semibold tracking-tight">SupportRAG AI</span>
            </Link>
          </div>

          <div className="bg-surface border border-border rounded-card p-8 shadow-sm">
            <div className="mb-6">
              <h1 className="text-2xl font-bold tracking-tight text-text">{title}</h1>
              <p className="mt-1.5 text-sm text-muted">{subtitle}</p>
            </div>

            {children}

            {footer && (
              <div className="mt-6 pt-5 border-t border-border text-center text-sm text-muted">
                {footer}
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  )
}

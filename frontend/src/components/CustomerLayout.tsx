import React, { useEffect, useState } from "react"
import { Link, useLocation, useNavigate } from "react-router-dom"
import { getCurrentUser, logout } from "../lib/auth"
import { User } from "../lib/api"

interface NavItem {
  to: string
  label: string
  icon: React.ReactNode
}

const customerNavItems: NavItem[] = [
  {
    to: "/dashboard",
    label: "Home",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M3 10.5L12 3l9 7.5V20a1 1 0 01-1 1h-5.5v-6.5h-5V21H4a1 1 0 01-1-1v-9.5z" />
      </svg>
    ),
  },
  {
    to: "/orders",
    label: "My Orders",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4" />
      </svg>
    ),
  },
  {
    to: "/chat",
    label: "Customer Support",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h8m-8 4h5m-7 6l-2 1V6a2 2 0 012-2h12a2 2 0 012 2v10a2 2 0 01-2 2H9l-3 2z" />
      </svg>
    ),
  },
  {
    to: "/tickets",
    label: "My Tickets",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M15 5v2m0 4v2m0 4v2M5 5h14a2 2 0 012 2v3a2 2 0 000 4v3a2 2 0 01-2 2H5a2 2 0 01-2-2v-3a2 2 0 000-4V7a2 2 0 012-2z" />
      </svg>
    ),
  },
  {
    to: "/account",
    label: "My Account",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
      </svg>
    ),
  },
]

interface CustomerLayoutProps {
  children: React.ReactNode
  fullHeight?: boolean
}

export default function CustomerLayout({ children, fullHeight = false }: CustomerLayoutProps) {
  const location = useLocation()
  const navigate = useNavigate()
  const [user, setUser] = useState<User | null>(null)
  const [signingOut, setSigningOut] = useState(false)

  useEffect(() => {
    let active = true
    getCurrentUser().then((u) => {
      if (active) setUser(u)
    })
    return () => {
      active = false
    }
  }, [])

  const handleLogout = async () => {
    setSigningOut(true)
    try {
      await logout()
      navigate("/login")
    } finally {
      setSigningOut(false)
    }
  }

  const isActive = (path: string) => {
    if (path === "/dashboard") return location.pathname === "/dashboard"
    return location.pathname.startsWith(path)
  }

  return (
    <div className={`bg-bg text-text flex flex-col ${fullHeight ? "h-screen overflow-hidden" : "min-h-screen"}`}>
      {/* Top header */}
      <header className="bg-surface border-b border-border sticky top-0 z-30 shrink-0">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          {/* Brand */}
          <div className="flex items-center gap-3 min-w-0">
            <Link to="/dashboard" className="inline-flex items-center gap-2.5 shrink-0">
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
                <span className="font-bold tracking-tight text-base text-text">AssistIQ</span>
                <span className="text-[10px] font-semibold text-primary uppercase tracking-wider">
                  Quick-Commerce Support
                </span>
              </div>
            </Link>
            <span className="hidden lg:inline-flex items-center gap-1.5 rounded-pill bg-accent-light border border-accent/60 px-2.5 py-0.5 text-[11px] font-medium text-text">
              <span className="h-1.5 w-1.5 rounded-full bg-primary" />
              Simulated Demo Data
            </span>
          </div>

          {/* Desktop nav */}
          <nav className="hidden md:flex items-center gap-1" aria-label="Main navigation">
            {customerNavItems.map((item) => {
              const active = isActive(item.to)
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-control text-sm font-medium transition-colors ${
                    active
                      ? "bg-primary-light text-primary font-semibold"
                      : "text-muted hover:text-text hover:bg-bg"
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </Link>
              )
            })}
            {(user?.role === "agent" || user?.role === "admin") && (
              <Link
                to="/agent/queue"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-control text-sm font-medium text-muted hover:text-text hover:bg-bg"
              >
                Agent Queue
              </Link>
            )}
            {user?.role === "admin" && (
              <Link
                to="/admin/overview"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-control text-sm font-medium text-muted hover:text-text hover:bg-bg"
              >
                Admin
              </Link>
            )}
          </nav>

          {/* Right actions */}
          <div className="flex items-center gap-2 shrink-0">
            <Link
              to="/conversations"
              className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-pill border border-border bg-surface text-xs font-medium text-muted hover:text-text hover:bg-bg"
            >
              History
            </Link>
            <button
              type="button"
              onClick={() => void handleLogout()}
              disabled={signingOut}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-pill border border-border bg-surface text-xs font-medium text-text hover:bg-bg disabled:opacity-50"
            >
              {signingOut ? "Signing out..." : "Sign out"}
            </button>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className={`flex-1 w-full ${fullHeight ? "min-h-0 overflow-hidden" : "pb-20 md:pb-8"}`}>
        {children}
      </main>

      {/* Mobile bottom navigation */}
      <nav
        className="md:hidden fixed bottom-0 left-0 right-0 bg-surface border-t border-border z-30 flex items-center justify-around px-1 py-1.5 shadow-[0_-2px_10px_rgba(0,0,0,0.04)]"
        aria-label="Mobile navigation"
      >
        {customerNavItems.map((item) => {
          const active = isActive(item.to)
          const shortLabel =
            item.label === "Customer Support"
              ? "Support"
              : item.label === "My Orders"
                ? "Orders"
                : item.label === "My Tickets"
                  ? "Tickets"
                  : item.label === "My Account"
                    ? "Account"
                    : "Home"
          return (
            <Link
              key={item.to}
              to={item.to}
              className={`flex flex-col items-center gap-0.5 px-2 py-1 rounded-control text-[11px] font-medium transition-colors ${
                active ? "text-primary font-semibold" : "text-muted"
              }`}
            >
              <span className={active ? "p-1 rounded-pill bg-primary-light" : "p-1"}>{item.icon}</span>
              <span>{shortLabel}</span>
            </Link>
          )
        })}
      </nav>
    </div>
  )
}

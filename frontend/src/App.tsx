import React, { useEffect, useState } from "react"
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom"
import "./index.css"

import { initApi, User } from "./lib/api"
import { getCurrentUser, isAuthenticated } from "./lib/auth"

import Home from "./features/customer-chat/Home"
import Chat from "./features/customer-chat/Chat"
import CustomerDashboard from "./features/customer/Dashboard"
import MyOrders from "./features/customer/Orders"
import MyAccount from "./features/customer/Account"
import Login from "./features/auth/Login"
import Register from "./features/auth/Register"
import ForgotPassword from "./features/auth/ForgotPassword"
import AdminDashboard from "./features/admin/Dashboard"
import AdminEvaluation from "./features/admin/Evaluation"
import AgentQueue from "./features/agent/Queue"
import Conversations from "./features/conversations/Index"
import TicketList from "./features/tickets/Index"

type Role = User["role"]

interface ProtectedRouteProps {
  allowedRoles?: Role[]
  children: React.ReactElement
}

function ProtectedRoute({ allowedRoles, children }: ProtectedRouteProps) {
  const [checking, setChecking] = useState(true)
  const [user, setUser] = useState<User | null>(null)

  useEffect(() => {
    let active = true
    const verify = async () => {
      try {
        const current = await getCurrentUser()
        if (active) setUser(current)
      } finally {
        if (active) setChecking(false)
      }
    }
    verify()
    return () => {
      active = false
    }
  }, [])

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-bg text-muted">
        Checking session...
      </div>
    )
  }

  if (!isAuthenticated() || !user) {
    return <Navigate to="/login" replace />
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-bg p-6">
        <div className="bg-surface border border-border rounded-card p-6 max-w-md w-full">
          <h2 className="text-lg font-bold text-text mb-2">Access Denied</h2>
          <p className="text-sm text-muted">
            You do not have permission to view this page.
          </p>
        </div>
      </div>
    )
  }

  return children
}

const router = createBrowserRouter([
  {
    path: "/",
    element: <Home />,
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/login",
    element: <Login />,
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/register",
    element: <Register />,
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/forgot-password",
    element: <ForgotPassword />,
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/dashboard",
    element: (
      <ProtectedRoute>
        <CustomerDashboard />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/orders",
    element: (
      <ProtectedRoute>
        <MyOrders />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/account",
    element: (
      <ProtectedRoute>
        <MyAccount />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/chat",
    element: (
      <ProtectedRoute>
        <Chat />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/agent/queue",
    element: (
      <ProtectedRoute allowedRoles={["agent", "admin"]}>
        <AgentQueue />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/admin/overview",
    element: (
      <ProtectedRoute allowedRoles={["admin"]}>
        <AdminDashboard />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/admin/evaluation",
    element: (
      <ProtectedRoute allowedRoles={["admin"]}>
        <AdminEvaluation />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/conversations",
    element: (
      <ProtectedRoute allowedRoles={["customer", "agent", "admin"]}>
        <Conversations />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
  {
    path: "/tickets",
    element: (
      <ProtectedRoute allowedRoles={["customer", "agent", "admin"]}>
        <TicketList />
      </ProtectedRoute>
    ),
    errorElement: <p className="p-6 text-muted">Something went wrong.</p>,
  },
])

function Root() {
  useEffect(() => {
    const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
    initApi(apiBaseUrl)
  }, [])

  return <RouterProvider router={router} />
}

export default function App() {
  return <Root />
}

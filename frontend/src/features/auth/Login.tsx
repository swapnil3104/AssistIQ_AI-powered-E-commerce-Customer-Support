import React, { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { getCurrentUser, login } from "../../lib/auth"
import AuthLayout from "./AuthLayout"

interface LoginForm {
  username: string
  password: string
}

const REMEMBERED_USERNAME_KEY = "supportrag_remembered_username"

function Login() {
  const navigate = useNavigate()
  const savedUsername =
    typeof window !== "undefined" ? localStorage.getItem(REMEMBERED_USERNAME_KEY) || "" : ""

  const [form, setForm] = useState<LoginForm>({ username: savedUsername, password: "" })
  const [rememberUsername, setRememberUsername] = useState<boolean>(Boolean(savedUsername))
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      await login(form)
      if (rememberUsername) {
        localStorage.setItem(REMEMBERED_USERNAME_KEY, form.username.trim())
      } else {
        localStorage.removeItem(REMEMBERED_USERNAME_KEY)
      }
      const user = await getCurrentUser()
      if (user?.role === "admin") {
        navigate("/admin/overview", { replace: true })
      } else if (user?.role === "agent") {
        navigate("/agent/queue", { replace: true })
      } else {
        navigate("/dashboard", { replace: true })
      }
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Login failed. Please check your credentials and try again."
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in to access your support conversations and tickets."
      footer={
        <>
          Don&apos;t have an account?{" "}
          <Link to="/register" className="font-medium text-primary hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      {error && (
        <div
          role="alert"
          className="mb-4 p-3 rounded-control border border-danger/20 bg-danger/10 text-danger text-sm"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="login-username" className="block text-sm font-medium text-text mb-1.5">
            Username
          </label>
          <input
            id="login-username"
            value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })}
            type="text"
            name="username"
            autoComplete="username"
            required
            className="w-full border border-border rounded-control px-3 py-2 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            placeholder="Enter your username"
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label htmlFor="login-password" className="block text-sm font-medium text-text">
              Password
            </label>
            <Link
              to="/forgot-password"
              className="text-xs font-medium text-primary hover:underline"
            >
              Forgot password?
            </Link>
          </div>
          <div className="relative">
            <input
              id="login-password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              type={showPassword ? "text" : "password"}
              name="password"
              autoComplete="current-password"
              required
              className="w-full border border-border rounded-control px-3 py-2 pr-16 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              placeholder="Enter your password"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs font-medium text-muted hover:text-text"
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-sm text-muted cursor-pointer select-none">
          <input
            type="checkbox"
            checked={rememberUsername}
            onChange={(e) => setRememberUsername(e.target.checked)}
            className="rounded border-border text-primary focus:ring-primary"
          />
          Remember username
        </label>

        <button
          type="submit"
          className="btn btn-primary rounded-pill w-full py-2.5"
          disabled={loading}
        >
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </AuthLayout>
  )
}

export default Login

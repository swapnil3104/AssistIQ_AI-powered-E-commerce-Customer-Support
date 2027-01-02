import React, { useState } from "react"
import { Link } from "react-router-dom"
import { register } from "../../lib/auth"
import AuthLayout from "./AuthLayout"

interface RegisterForm {
  username: string
  email: string
  password: string
  confirmPassword: string
}

function Register() {
  const [form, setForm] = useState<RegisterForm>({
    username: "",
    email: "",
    password: "",
    confirmPassword: "",
  })
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSuccess(null)

    if (form.username.trim().length < 3) {
      setError("Username must be at least 3 characters long.")
      return
    }
    if (form.password.length < 8) {
      setError("Password must be at least 8 characters long.")
      return
    }
    if (form.password !== form.confirmPassword) {
      setError("Passwords do not match.")
      return
    }

    setLoading(true)
    try {
      const res = await register({
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
      })
      setSuccess(res.message || "Account created! You can now sign in.")
      setForm({ username: "", email: "", password: "", confirmPassword: "" })
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create account right now. Please try again."
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Get instant policy answers and track your support tickets."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Sign in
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

      {success && (
        <div
          role="status"
          className="mb-4 p-3 rounded-control border border-success/25 bg-success/10 text-success text-sm"
        >
          {success}{" "}
          <Link to="/login" className="font-semibold underline">
            Go to sign in
          </Link>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="register-username" className="block text-sm font-medium text-text mb-1.5">
            Username
          </label>
          <input
            id="register-username"
            value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })}
            type="text"
            name="username"
            autoComplete="username"
            required
            className="w-full border border-border rounded-control px-3 py-2 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            placeholder="Choose a username"
          />
        </div>

        <div>
          <label htmlFor="register-email" className="block text-sm font-medium text-text mb-1.5">
            Email address
          </label>
          <input
            id="register-email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            type="email"
            name="email"
            autoComplete="email"
            required
            className="w-full border border-border rounded-control px-3 py-2 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            placeholder="you@example.com"
          />
        </div>

        <div>
          <label htmlFor="register-password" className="block text-sm font-medium text-text mb-1.5">
            Password
          </label>
          <div className="relative">
            <input
              id="register-password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              type={showPassword ? "text" : "password"}
              name="password"
              autoComplete="new-password"
              required
              minLength={8}
              className="w-full border border-border rounded-control px-3 py-2 pr-16 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              placeholder="At least 8 characters"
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

        <div>
          <label htmlFor="register-confirm" className="block text-sm font-medium text-text mb-1.5">
            Confirm password
          </label>
          <input
            id="register-confirm"
            value={form.confirmPassword}
            onChange={(e) => setForm({ ...form, confirmPassword: e.target.value })}
            type={showPassword ? "text" : "password"}
            name="confirmPassword"
            autoComplete="new-password"
            required
            minLength={8}
            className="w-full border border-border rounded-control px-3 py-2 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            placeholder="Re-enter your password"
          />
        </div>

        <button
          type="submit"
          className="btn btn-primary rounded-pill w-full py-2.5"
          disabled={loading}
        >
          {loading ? "Creating account..." : "Create account"}
        </button>
      </form>
    </AuthLayout>
  )
}

export default Register

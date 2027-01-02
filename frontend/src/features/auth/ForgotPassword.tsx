import React, { useState } from "react"
import { Link } from "react-router-dom"
import { requestPasswordReset } from "../../lib/auth"
import AuthLayout from "./AuthLayout"

function ForgotPassword() {
  const [email, setEmail] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [submitted, setSubmitted] = useState(false)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      await requestPasswordReset(email.trim())
      setSubmitted(true)
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to send reset instructions right now. Please try again."
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter the email linked to your account and we'll send reset instructions."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Back to sign in
        </Link>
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

      {submitted ? (
        <div
          role="status"
          className="p-4 rounded-control border border-success/25 bg-success/10 text-text text-sm space-y-2"
        >
          <p className="font-medium text-success">Check your inbox</p>
          <p className="text-muted">
            If an account exists for <span className="font-medium text-text">{email}</span>, we&apos;ve sent password reset instructions.
          </p>
          <button
            type="button"
            onClick={() => {
              setSubmitted(false)
              setEmail("")
            }}
            className="text-xs font-medium text-primary hover:underline pt-1"
          >
            Try a different email
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="forgot-email" className="block text-sm font-medium text-text mb-1.5">
              Email address
            </label>
            <input
              id="forgot-email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              type="email"
              name="email"
              autoComplete="email"
              required
              className="w-full border border-border rounded-control px-3 py-2 text-sm bg-surface text-text placeholder:text-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              placeholder="you@example.com"
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary rounded-pill w-full py-2.5"
            disabled={loading}
          >
            {loading ? "Sending instructions..." : "Send reset link"}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}

export default ForgotPassword

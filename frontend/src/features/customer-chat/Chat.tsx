import React, { useCallback, useEffect, useRef, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import CustomerLayout from "../../components/CustomerLayout"
import {
  Citation,
  ConversationSummary,
  Order,
  OrderSummaryCompact,
  PendingAction,
  QuickReply,
  RefundRecord,
  SelectableItem,
  SelectableOrder,
  attachOrderToConversation,
  fetchConversationHistory,
  fetchConversations,
  fetchMyOrder,
  fetchMyOrders,
  formatDateTime,
  formatINR,
  getOrderStatusClasses,
  getRefundStatusClasses,
  sendChatMessage,
  startNewConversation,
} from "../../lib/commerce"

interface UIMessage {
  id: string
  role: "customer" | "assistant" | "agent" | "system"
  content: string
  citations?: (Citation | string)[]
  ticketNumber?: string | null
  needsEscalation?: boolean
  quickReplies?: QuickReply[]
  selectableItems?: SelectableItem[]
  selectableOrders?: SelectableOrder[]
  refundDetails?: RefundRecord[]
  requiresConfirmation?: boolean
  pendingAction?: PendingAction | null
  timestamp?: string
}

function renderFormattedText(text: string): React.ReactNode {
  const lines = text.split("\n")
  return lines.map((line, lineIdx) => {
    const parts = line.split(/(\*\*[^*]+\*\*)/g)
    return (
      <React.Fragment key={lineIdx}>
        {parts.map((part, i) => {
          if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
            return (
              <strong key={i} className="font-semibold text-inherit">
                {part.slice(2, -2)}
              </strong>
            )
          }
          return <React.Fragment key={i}>{part}</React.Fragment>
        })}
        {lineIdx < lines.length - 1 && <br />}
      </React.Fragment>
    )
  })
}

function getCitationTitle(c: Citation | string): string {
  if (typeof c === "string") return c
  return c.document_title || c.title || c.source || c.section || String(c.document_id ?? "Policy Document")
}

function CitationChip({ citation }: { citation: Citation | string }) {
  const [open, setOpen] = useState(false)
  const title = getCitationTitle(citation)
  const section = typeof citation === "object" ? citation.section : undefined
  const excerpt = typeof citation === "object" ? citation.excerpt || citation.snippet : undefined
  const page = typeof citation === "object" ? citation.page : undefined

  return (
    <div className="rounded-control border border-border bg-bg/70 overflow-hidden">
      <button
        type="button"
        onClick={() => excerpt && setOpen((prev) => !prev)}
        className={`w-full px-2.5 py-1.5 flex items-center justify-between gap-2 text-left text-[11px] ${
          excerpt ? "hover:bg-bg cursor-pointer" : "cursor-default"
        }`}
      >
        <span className="inline-flex items-center gap-1.5 font-medium text-text truncate">
          <svg className="w-3.5 h-3.5 text-primary shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <span className="truncate">{title}</span>
          {section && <span className="text-muted hidden sm:inline">· {section}</span>}
          {page ? <span className="text-muted">(p. {page})</span> : null}
        </span>
        {excerpt && (
          <span className="text-[10px] font-semibold text-primary shrink-0">
            {open ? "Hide" : "View"}
          </span>
        )}
      </button>
      {open && excerpt && (
        <div className="px-2.5 py-2 border-t border-border bg-surface text-[11px] text-muted leading-relaxed">
          {excerpt}
        </div>
      )}
    </div>
  )
}

export default function Chat() {
  const [searchParams, setSearchParams] = useSearchParams()
  const initialOrderParam = searchParams.get("order")
  const initialConvParam = searchParams.get("conversation")

  const [conversationId, setConversationId] = useState<number | null>(null)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [attachedOrderCode, setAttachedOrderCode] = useState<string | null>(initialOrderParam)
  const [attachedOrderDetail, setAttachedOrderDetail] = useState<Order | null>(null)
  const [orderSummary, setOrderSummary] = useState<OrderSummaryCompact | null>(null)

  const [messages, setMessages] = useState<UIMessage[]>([])
  const [input, setInput] = useState("")
  const [selectedItems, setSelectedItems] = useState<string[]>([])
  const [initializing, setInitializing] = useState(true)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showSidebar, setShowSidebar] = useState(false)
  const [showOrderPanel, setShowOrderPanel] = useState(false)

  const bottomRef = useRef<HTMLDivElement | null>(null)
  const didBootRef = useRef(false)

  const scrollToBottom = () => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages, sending])

  const refreshConversations = useCallback(async () => {
    try {
      const res = await fetchConversations()
      setConversations(res.conversations)
    } catch {
      // Non-fatal
    }
  }, [])

  const loadOrderDetail = useCallback(async (code: string | null) => {
    if (!code) {
      setAttachedOrderDetail(null)
      return
    }
    try {
      const detail = await fetchMyOrder(code)
      setAttachedOrderDetail(detail)
    } catch {
      setAttachedOrderDetail(null)
    }
  }, [])

  const handleNewConversation = useCallback(
    async (orderCode?: string | null) => {
      setError(null)
      setSelectedItems([])
      setSending(true)
      try {
        const res = await startNewConversation(orderCode || undefined)
        setConversationId(res.conversation_id ?? null)
        setAttachedOrderCode(res.order_code ?? orderCode ?? null)
        setOrderSummary(res.order_summary ?? null)
        setMessages([
          {
            id: `welcome_${Date.now()}`,
            role: "assistant",
            content: res.answer,
            quickReplies: res.quick_replies,
            selectableItems: res.selectable_items,
            selectableOrders: res.selectable_orders,
            refundDetails: res.refund_details,
            timestamp: new Date().toISOString(),
          },
        ])
        if (res.order_code) {
          void loadOrderDetail(res.order_code)
        } else {
          setAttachedOrderDetail(null)
        }
        await refreshConversations()
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to start conversation")
      } finally {
        setSending(false)
      }
    },
    [loadOrderDetail, refreshConversations]
  )

  const loadExistingConversation = useCallback(
    async (convId: number) => {
      setError(null)
      setSelectedItems([])
      setInitializing(true)
      try {
        const hist = await fetchConversationHistory(convId)
        setConversationId(hist.conversation_id)
        setAttachedOrderCode(hist.order_code)
        setMessages(
          hist.messages.map((m, idx) => ({
            id: `hist_${m.id ?? idx}`,
            role: m.role,
            content: m.content,
            timestamp: m.created_at ?? undefined,
          }))
        )
        if (hist.order_code) {
          void loadOrderDetail(hist.order_code)
        } else {
          setAttachedOrderDetail(null)
          setOrderSummary(null)
        }
        setShowSidebar(false)
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load conversation history")
      } finally {
        setInitializing(false)
      }
    },
    [loadOrderDetail]
  )

  // Initial boot
  useEffect(() => {
    if (didBootRef.current) return
    didBootRef.current = true

    const boot = async () => {
      setInitializing(true)
      try {
        const [ordersRes, convsRes] = await Promise.all([
          fetchMyOrders().catch(() => ({ orders: [], count: 0 })),
          fetchConversations().catch(() => ({ conversations: [] })),
        ])
        setOrders(ordersRes.orders)
        setConversations(convsRes.conversations)

        if (initialConvParam && /^\d+$/.test(initialConvParam)) {
          await loadExistingConversation(Number(initialConvParam))
        } else if (initialOrderParam) {
          await handleNewConversation(initialOrderParam)
        } else if (convsRes.conversations.length > 0 && convsRes.conversations[0].status === "active") {
          const latest = convsRes.conversations[0]
          await loadExistingConversation(latest.id)
        } else {
          await handleNewConversation(null)
        }
      } finally {
        setInitializing(false)
      }
    }
    void boot()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const submitMessage = async (opts: {
    text: string
    actionId?: string
    orderCode?: string
    items?: string[]
    confirmed?: boolean
    hideUserBubble?: boolean
  }) => {
    const trimmed = opts.text.trim()
    if (!trimmed || sending) return

    setError(null)
    if (!opts.hideUserBubble) {
      setMessages((prev) => [
        ...prev,
        {
          id: `u_${Date.now()}`,
          role: "customer",
          content: trimmed,
          timestamp: new Date().toISOString(),
        },
      ])
    }
    setInput("")
    setSelectedItems([])
    setSending(true)

    try {
      const res = await sendChatMessage({
        message: trimmed,
        conversation_id: conversationId ?? undefined,
        order_code: opts.orderCode ?? attachedOrderCode ?? undefined,
        action_id: opts.actionId,
        selected_items: opts.items && opts.items.length > 0 ? opts.items : undefined,
        confirmed: opts.confirmed,
      })

      if (res.conversation_id) {
        setConversationId(res.conversation_id)
      }
      if (res.order_code) {
        setAttachedOrderCode(res.order_code)
        void loadOrderDetail(res.order_code)
      }
      if (res.order_summary) {
        setOrderSummary(res.order_summary)
      }

      setMessages((prev) => [
        ...prev,
        {
          id: `a_${Date.now()}`,
          role: "assistant",
          content: res.answer,
          citations: res.citations,
          ticketNumber: res.ticket_number,
          needsEscalation: res.needs_escalation,
          quickReplies: res.quick_replies,
          selectableItems: res.selectable_items,
          selectableOrders: res.selectable_orders,
          refundDetails: res.refund_details,
          requiresConfirmation: res.requires_confirmation,
          pendingAction: res.pending_action,
          timestamp: new Date().toISOString(),
        },
      ])
      void refreshConversations()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message")
    } finally {
      setSending(false)
    }
  }

  const handleAttachOrderChange = async (newCode: string) => {
    const code = newCode || null
    setAttachedOrderCode(code)
    if (conversationId) {
      try {
        const res = await attachOrderToConversation(conversationId, code)
        setAttachedOrderDetail(res.order)
        if (code) {
          setSearchParams({ order: code })
          await submitMessage({
            text: `I need help with order ${code}`,
            orderCode: code,
            actionId: "select_order",
          })
        } else {
          setSearchParams({})
          setOrderSummary(null)
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not attach order")
      }
    } else if (code) {
      await handleNewConversation(code)
    }
  }

  const toggleItemSelection = (productName: string) => {
    setSelectedItems((prev) =>
      prev.includes(productName) ? prev.filter((n) => n !== productName) : [...prev, productName]
    )
  }

  const activeOrderDisplay = attachedOrderDetail
    ? {
        order_code: attachedOrderDetail.order_code,
        status: attachedOrderDetail.status,
        total_amount: attachedOrderDetail.total_amount,
        payment_method: attachedOrderDetail.payment_method,
        payment_status: attachedOrderDetail.payment_status,
        item_count: attachedOrderDetail.item_count,
        is_delayed: attachedOrderDetail.is_delayed,
        delivery: attachedOrderDetail.delivery,
        items: attachedOrderDetail.items,
      }
    : orderSummary
      ? {
          order_code: orderSummary.order_code,
          status: orderSummary.status,
          total_amount: orderSummary.total_amount,
          payment_method: orderSummary.payment_method,
          payment_status: orderSummary.payment_status,
          item_count: orderSummary.item_count,
          is_delayed: orderSummary.is_delayed,
          delivery: orderSummary.delivery,
          items: [],
        }
      : null

  return (
    <CustomerLayout fullHeight>
      <div className="h-full max-w-7xl mx-auto flex relative overflow-hidden bg-bg">
        {/* Mobile sidebar backdrop */}
        {showSidebar && (
          <div
            className="fixed inset-0 bg-black/30 z-30 lg:hidden"
            onClick={() => setShowSidebar(false)}
          />
        )}

        {/* Left Sidebar: Conversations */}
        <aside
          className={`${
            showSidebar ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
          } fixed lg:static inset-y-0 left-0 z-40 w-72 bg-surface border-r border-border flex flex-col transition-transform duration-200 shrink-0`}
        >
          <div className="p-4 border-b border-border flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-text">Support Chats</h2>
              <p className="text-[11px] text-muted">Previous conversations</p>
            </div>
            <button
              type="button"
              onClick={() => void handleNewConversation(null)}
              disabled={sending}
              className="btn btn-primary rounded-pill px-3 py-1.5 text-xs"
            >
              + New
            </button>
          </div>

          <div className="p-3 border-b border-border bg-bg/50">
            <label htmlFor="order-attach-select" className="block text-[11px] font-semibold text-muted uppercase tracking-wide mb-1.5">
              Order Context
            </label>
            <select
              id="order-attach-select"
              value={attachedOrderCode ?? ""}
              onChange={(e) => void handleAttachOrderChange(e.target.value)}
              className="w-full rounded-control border border-border bg-surface px-2.5 py-2 text-xs text-text focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <option value="">No specific order attached</option>
              {orders.map((o) => (
                <option key={o.order_code} value={o.order_code}>
                  {o.order_code} · {o.status} · {formatINR(o.total_amount)}
                </option>
              ))}
            </select>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {conversations.length === 0 ? (
              <p className="text-xs text-muted text-center py-6 px-3">
                Your past support conversations will appear here.
              </p>
            ) : (
              conversations.map((conv) => {
                const isActive = conv.id === conversationId
                return (
                  <button
                    key={conv.id}
                    type="button"
                    onClick={() => void loadExistingConversation(conv.id)}
                    className={`w-full text-left rounded-control p-2.5 transition-colors border ${
                      isActive
                        ? "bg-primary-light/70 border-primary/30"
                        : "bg-transparent border-transparent hover:bg-bg"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-text truncate">
                        {conv.order_code ? `Order ${conv.order_code}` : `Chat #${conv.id}`}
                      </span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded-pill font-medium ${
                          conv.status === "active"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-gray-100 text-gray-600"
                        }`}
                      >
                        {conv.status}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted mt-1 line-clamp-1">
                      {conv.last_message_content || "New support session"}
                    </p>
                  </button>
                )
              })
            )}
          </div>
        </aside>

        {/* Main Chat Area */}
        <section className="flex-1 flex flex-col min-w-0 bg-bg">
          {/* Chat header */}
          <div className="bg-surface border-b border-border px-4 py-3 flex items-center justify-between gap-3 shrink-0">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setShowSidebar(true)}
                className="lg:hidden p-1.5 rounded-control border border-border text-text hover:bg-bg"
                aria-label="Open conversation history"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h10" />
                </svg>
              </button>
              <div className="h-9 w-9 rounded-full bg-primary flex items-center justify-center shrink-0">
                <svg className="w-5 h-5 text-accent" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h8m-8 4h5m-7 6l-2 1V6a2 2 0 012-2h12a2 2 0 012 2v10a2 2 0 01-2 2H9l-3 2z" />
                </svg>
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h1 className="text-sm font-bold text-text truncate">AssistIQ Support Assistant</h1>
                  <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" title="Online" />
                </div>
                <p className="text-[11px] text-muted truncate">
                  {activeOrderDisplay
                    ? `Helping with ${activeOrderDisplay.order_code} (${activeOrderDisplay.status})`
                    : "Order-aware AI support • Policy backed"}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {activeOrderDisplay && (
                <button
                  type="button"
                  onClick={() => setShowOrderPanel((prev) => !prev)}
                  className="xl:hidden rounded-pill border border-primary/30 bg-primary-light px-3 py-1 text-[11px] font-semibold text-primary"
                >
                  {activeOrderDisplay.order_code}
                </button>
              )}
              <button
                type="button"
                onClick={() => void handleNewConversation(attachedOrderCode)}
                disabled={sending}
                className="btn border border-border bg-surface text-text hover:bg-bg rounded-pill px-3 py-1.5 text-xs"
              >
                New Chat
              </button>
            </div>
          </div>

          {error && (
            <div role="alert" className="mx-4 mt-3 rounded-control border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          {/* Messages scroll log */}
          <div
            className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 space-y-4"
            role="log"
            aria-live="polite"
            aria-label="Support conversation"
          >
            {initializing ? (
              <div className="h-full flex items-center justify-center text-sm text-muted">
                Starting your support session...
              </div>
            ) : (
              messages.map((msg, idx) => {
                const isCustomer = msg.role === "customer"
                const isLastAssistant = !isCustomer && idx === messages.length - 1

                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${isCustomer ? "items-end" : "items-start"} gap-2`}
                  >
                    <div
                      className={`max-w-[88%] sm:max-w-[78%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                        isCustomer
                          ? "bg-primary text-white rounded-br-sm"
                          : "bg-surface text-text border border-border rounded-bl-sm"
                      }`}
                    >
                      <div className="text-[10px] font-semibold uppercase tracking-wide opacity-75 mb-1">
                        {isCustomer ? "You" : msg.role === "agent" ? "Support Agent" : "AssistIQ Bot"}
                      </div>
                      <div className="whitespace-pre-wrap">{renderFormattedText(msg.content)}</div>

                      {/* Ticket / Escalation notice */}
                      {(msg.ticketNumber || msg.needsEscalation) && (
                        <div className="mt-3 rounded-control border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium">
                            {msg.ticketNumber
                              ? `Ticket Created: ${msg.ticketNumber}`
                              : "Escalation to a human agent recommended"}
                          </span>
                          <Link to="/tickets" className="font-semibold text-primary hover:underline">
                            Track Ticket →
                          </Link>
                        </div>
                      )}

                      {/* Refund detail cards */}
                      {msg.refundDetails && msg.refundDetails.length > 0 && (
                        <div className="mt-3 space-y-2">
                          {msg.refundDetails.map((r) => (
                            <div
                              key={r.refund_code}
                              className="rounded-control border border-border bg-bg p-3 text-xs space-y-1 text-text"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-bold">{r.refund_code}</span>
                                <span
                                  className={`px-2 py-0.5 rounded-pill text-[10px] font-semibold border ${getRefundStatusClasses(
                                    r.status
                                  )}`}
                                >
                                  {r.status}
                                </span>
                              </div>
                              <p className="font-semibold">
                                {formatINR(r.amount)} · {r.payment_method}
                              </p>
                              {r.order_code && <p className="text-muted">Order: {r.order_code}</p>}
                              {r.estimated_completion_at && (
                                <p className="text-muted">Est. credit by {formatDateTime(r.estimated_completion_at)}</p>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Source citations */}
                      {msg.citations && msg.citations.length > 0 && (
                        <div className="mt-3 pt-2.5 border-t border-border/70 space-y-1.5">
                          <p className="text-[10px] font-bold uppercase tracking-wide text-muted">
                            Policy Sources
                          </p>
                          <div className="space-y-1">
                            {msg.citations.map((c, ci) => (
                              <CitationChip key={ci} citation={c} />
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Interactive Cancellation Confirmation Card */}
                    {isLastAssistant && msg.requiresConfirmation && msg.pendingAction && (
                      <div className="max-w-[88%] sm:max-w-[78%] rounded-card border-2 border-amber-300 bg-accent-light p-4 space-y-3 shadow-sm">
                        <div className="flex items-center gap-2 text-xs font-bold text-text">
                          <span className="h-2 w-2 rounded-full bg-amber-500" />
                          Please confirm simulated cancellation for {msg.pendingAction.order_code}
                        </div>
                        <p className="text-xs text-muted">
                          Orders are never cancelled without your explicit confirmation.
                        </p>
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            disabled={sending}
                            onClick={() =>
                              void submitMessage({
                                text: `Yes, confirm cancellation for ${msg.pendingAction?.order_code}`,
                                actionId: "confirm_cancel_order",
                                orderCode: msg.pendingAction?.order_code,
                                confirmed: true,
                              })
                            }
                            className="btn bg-danger text-white hover:bg-red-700 rounded-pill px-4 py-1.5 text-xs font-semibold"
                          >
                            Confirm Cancellation
                          </button>
                          <button
                            type="button"
                            disabled={sending}
                            onClick={() =>
                              void submitMessage({
                                text: "No, keep my order",
                                actionId: "abort_cancel_order",
                                orderCode: msg.pendingAction?.order_code,
                                confirmed: false,
                              })
                            }
                            className="btn border border-border bg-surface text-text hover:bg-bg rounded-pill px-4 py-1.5 text-xs"
                          >
                            Keep Order
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Interactive Product Selection */}
                    {isLastAssistant && msg.selectableItems && msg.selectableItems.length > 0 && (
                      <div className="max-w-[92%] sm:max-w-[82%] w-full space-y-2">
                        <p className="text-[11px] font-semibold text-muted">
                          Select item(s) from your order:
                        </p>
                        <div className="grid sm:grid-cols-2 gap-2">
                          {msg.selectableItems.map((item) => {
                            const checked = selectedItems.includes(item.product_name)
                            return (
                              <button
                                key={`${item.product_id}_${item.product_name}`}
                                type="button"
                                onClick={() => toggleItemSelection(item.product_name)}
                                className={`flex items-center gap-2.5 p-2.5 rounded-control border text-left transition-colors ${
                                  checked
                                    ? "bg-primary-light border-primary shadow-sm"
                                    : "bg-surface border-border hover:border-primary/40"
                                }`}
                              >
                                <span
                                  className={`h-4 w-4 rounded flex items-center justify-center border shrink-0 text-[10px] font-bold ${
                                    checked
                                      ? "bg-primary border-primary text-white"
                                      : "border-border bg-white"
                                  }`}
                                >
                                  {checked ? "✓" : ""}
                                </span>
                                {item.image_url ? (
                                  <img
                                    src={item.image_url}
                                    alt={item.product_name}
                                    className="h-9 w-9 rounded object-cover border border-border bg-white shrink-0"
                                    onError={(e) => {
                                      ;(e.currentTarget as HTMLImageElement).style.display = "none"
                                    }}
                                  />
                                ) : null}
                                <div className="min-w-0">
                                  <p className="text-xs font-semibold text-text truncate">{item.product_name}</p>
                                  <p className="text-[11px] text-muted">
                                    {item.unit} · Qty {item.quantity} · {formatINR(item.unit_price)}
                                  </p>
                                </div>
                              </button>
                            )
                          })}
                        </div>
                        {selectedItems.length > 0 && (
                          <button
                            type="button"
                            disabled={sending}
                            onClick={() =>
                              void submitMessage({
                                text: `Selected item(s): ${selectedItems.join(", ")}`,
                                items: selectedItems,
                              })
                            }
                            className="btn btn-primary rounded-pill px-4 py-1.5 text-xs"
                          >
                            Continue with {selectedItems.length} selected item
                            {selectedItems.length > 1 ? "s" : ""} →
                          </button>
                        )}
                      </div>
                    )}

                    {/* Interactive Order Selection */}
                    {isLastAssistant && msg.selectableOrders && msg.selectableOrders.length > 0 && (
                      <div className="max-w-[92%] sm:max-w-[82%] flex flex-wrap gap-2">
                        {msg.selectableOrders.map((o) => (
                          <button
                            key={o.order_code}
                            type="button"
                            disabled={sending}
                            onClick={() =>
                              void submitMessage({
                                text: `I need help with order ${o.order_code}`,
                                orderCode: o.order_code,
                                actionId: "select_order",
                              })
                            }
                            className="rounded-control border border-border bg-surface hover:border-primary hover:bg-primary-light/50 px-3 py-2 text-left text-xs transition-colors"
                          >
                            <p className="font-bold text-text">{o.order_code}</p>
                            <p className="text-[11px] text-muted">
                              {o.status} · {o.item_count} item{o.item_count !== 1 ? "s" : ""} · {formatINR(o.total_amount)}
                            </p>
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Quick reply chips */}
                    {isLastAssistant && msg.quickReplies && msg.quickReplies.length > 0 && (
                      <div className="max-w-[92%] sm:max-w-[82%] flex flex-wrap gap-2 pt-0.5">
                        {msg.quickReplies.map((qr) => (
                          <button
                            key={qr.id}
                            type="button"
                            disabled={sending}
                            onClick={() =>
                              void submitMessage({
                                text: qr.message || qr.label,
                                actionId: qr.action_id,
                              })
                            }
                            className="rounded-pill border border-primary/40 bg-surface hover:bg-primary hover:text-white text-primary px-3.5 py-1.5 text-xs font-semibold transition-colors shadow-sm disabled:opacity-50"
                          >
                            {qr.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })
            )}

            {sending && (
              <div className="flex items-start">
                <div className="rounded-2xl rounded-bl-sm bg-surface border border-border px-4 py-3 text-xs text-muted flex items-center gap-2 shadow-sm">
                  <span className="h-2 w-2 rounded-full bg-primary animate-pulse" />
                  Checking your order and policies...
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Input composer */}
          <div className="bg-surface border-t border-border p-3 sm:p-4 shrink-0 pb-20 md:pb-4">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void submitMessage({ text: input })
              }}
              className="flex items-center gap-2"
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={sending || initializing}
                aria-label="Message input"
                placeholder={
                  attachedOrderCode
                    ? `Ask about ${attachedOrderCode} or our policies...`
                    : "Describe your issue or ask about refund/delivery policy..."
                }
                className="flex-1 rounded-pill border border-border bg-bg px-4 py-2.5 text-sm text-text placeholder:text-muted focus:outline-none focus:ring-2 focus:ring-primary focus:bg-surface disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!input.trim() || sending || initializing}
                className="btn btn-primary rounded-pill px-5 py-2.5 text-sm shrink-0"
              >
                {sending ? "Sending..." : "Send"}
              </button>
            </form>
          </div>
        </section>

        {/* Right Panel: Attached Order Details */}
        {activeOrderDisplay && (
          <aside
            className={`${
              showOrderPanel ? "block fixed right-0 inset-y-0 z-40 shadow-xl" : "hidden xl:block"
            } w-80 bg-surface border-l border-border overflow-y-auto shrink-0`}
          >
            <div className="p-4 border-b border-border flex items-center justify-between gap-2">
              <div>
                <p className="text-[10px] font-bold uppercase tracking-wide text-muted">Attached Order</p>
                <h2 className="text-sm font-bold text-text">{activeOrderDisplay.order_code}</h2>
              </div>
              <button
                type="button"
                onClick={() => setShowOrderPanel(false)}
                className="xl:hidden text-xs text-muted hover:text-text"
              >
                Close
              </button>
            </div>

            <div className="p-4 space-y-4 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`px-2.5 py-0.5 rounded-pill text-[11px] font-semibold border ${getOrderStatusClasses(
                    activeOrderDisplay.status
                  )}`}
                >
                  {activeOrderDisplay.status}
                </span>
                {activeOrderDisplay.is_delayed && (
                  <span className="px-2 py-0.5 rounded-pill text-[10px] font-semibold bg-amber-100 text-amber-800">
                    Delayed
                  </span>
                )}
              </div>

              <div className="rounded-control bg-bg p-3 space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-muted">Total Amount</span>
                  <span className="font-bold text-text">{formatINR(activeOrderDisplay.total_amount)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Items</span>
                  <span className="font-medium text-text">{activeOrderDisplay.item_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Payment</span>
                  <span className="font-medium text-text">{activeOrderDisplay.payment_method}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Pay Status</span>
                  <span className="font-medium text-text">{activeOrderDisplay.payment_status}</span>
                </div>
              </div>

              {activeOrderDisplay.delivery && (
                <div className="space-y-1">
                  <p className="font-bold uppercase tracking-wide text-[10px] text-muted">Delivery</p>
                  <div className="rounded-control border border-border p-3 space-y-1">
                    <p className="font-semibold text-text">{activeOrderDisplay.delivery.dark_store_name}</p>
                    <p className="text-muted">{activeOrderDisplay.delivery.current_status_note}</p>
                    <p className="text-muted">
                      Partner: {activeOrderDisplay.delivery.partner_name}
                      {activeOrderDisplay.delivery.eta_minutes
                        ? ` · ETA ${activeOrderDisplay.delivery.eta_minutes}m`
                        : ""}
                    </p>
                  </div>
                </div>
              )}

              {activeOrderDisplay.items.length > 0 && (
                <div className="space-y-1.5">
                  <p className="font-bold uppercase tracking-wide text-[10px] text-muted">Items</p>
                  <div className="space-y-1.5">
                    {activeOrderDisplay.items.map((item) => (
                      <div key={item.id} className="flex items-center justify-between gap-2 rounded-control border border-border p-2">
                        <div className="min-w-0">
                          <p className="font-medium text-text truncate">{item.product_name}</p>
                          <p className="text-[11px] text-muted">
                            {item.quantity} × {formatINR(item.unit_price)}
                          </p>
                        </div>
                        <span className="font-semibold text-text shrink-0">{formatINR(item.total_price)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <button
                type="button"
                onClick={() => void handleAttachOrderChange("")}
                className="btn border border-border bg-surface text-muted hover:text-text hover:bg-bg w-full rounded-pill text-xs py-1.5"
              >
                Detach Order
              </button>
            </div>
          </aside>
        )}
      </div>
    </CustomerLayout>
  )
}

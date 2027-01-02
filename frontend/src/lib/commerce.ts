import { get, patch, post } from "./api"

export interface CustomerProfile {
  customer_code: string
  username: string
  full_name: string
  first_name: string
  email: string
  phone: string
  address_line: string
  city: string
  state: string
  pincode: string
  membership_tier: string
  wallet_balance: number
  orders_count: number
  refunds_count: number
  created_at: string | null
  is_demo_data: boolean
}

export interface OrderItem {
  id: number
  product_id: number
  product_name: string
  unit: string
  quantity: number
  unit_price: number
  total_price: number
  image_url: string
}

export interface DeliveryInfo {
  partner_name: string
  partner_phone: string
  vehicle_type: string
  dark_store_name: string
  eta_minutes: number | null
  current_status_note: string
  delay_reason: string | null
  proof_of_delivery_note: string | null
  updated_at: string | null
}

export interface PaymentInfo {
  payment_code: string
  method: string
  amount: number
  status: string
  transaction_ref: string
  paid_at: string | null
}

export interface RefundRecord {
  id: number
  refund_code: string
  order_id?: number
  order_code: string | null
  payment_method: string
  amount: number
  reason: string
  status: string
  estimated_completion_at: string | null
  created_at: string | null
  updated_at?: string | null
  is_demo_data?: boolean
}

export interface SupportAction {
  id: string
  label: string
}

export interface Order {
  id: number
  order_code: string
  status: string
  payment_method: string
  payment_status: string
  subtotal: number
  delivery_fee: number
  discount_amount: number
  total_amount: number
  delivery_address: string
  placed_at: string | null
  estimated_delivery_at: string | null
  delivered_at: string | null
  cancelled_at: string | null
  cancellation_reason: string | null
  is_delayed: boolean
  can_cancel: boolean
  items: OrderItem[]
  item_count: number
  delivery: DeliveryInfo | null
  payments: PaymentInfo[]
  refunds: RefundRecord[]
  available_actions: SupportAction[]
  is_demo_data: boolean
}

export interface QuickReply {
  id: string
  label: string
  message: string
  action_id?: string
}

export interface SelectableItem {
  product_id: number
  product_name: string
  unit: string
  quantity: number
  unit_price: number
  image_url: string
}

export interface SelectableOrder {
  order_code: string
  status: string
  total_amount: number
  placed_at: string | null
  item_count: number
  label: string
}

export interface Citation {
  document_id?: string | number
  document_title?: string
  title?: string
  source?: string
  section?: string
  page?: number | null
  chunk_id?: string
  excerpt?: string
  snippet?: string
}

export interface OrderSummaryCompact {
  order_code: string
  status: string
  placed_at: string | null
  total_amount: number
  payment_method: string
  payment_status: string
  item_count: number
  is_delayed: boolean
  can_cancel: boolean
  delivery: DeliveryInfo | null
  available_actions: SupportAction[]
}

export interface PendingAction {
  type: string
  order_code: string
  [key: string]: unknown
}

export interface ChatResponse {
  conversation_id?: number | null
  answer: string
  citations: (Citation | string)[]
  ticket_number?: string | null
  needs_escalation: boolean
  reason_code: string
  intent: string
  order_code?: string | null
  order_summary?: OrderSummaryCompact | null
  quick_replies: QuickReply[]
  selectable_items: SelectableItem[]
  selectable_orders: SelectableOrder[]
  refund_details: RefundRecord[]
  requires_confirmation: boolean
  pending_action?: PendingAction | null
  is_demo_data: boolean
}

export interface ConversationSummary {
  id: number
  order_code: string | null
  status: string
  created_at: string | null
  last_message_at: string | null
  last_message_content: string
}

export interface HistoryMessage {
  id?: number
  role: "customer" | "assistant" | "agent" | "system"
  content: string
  created_at?: string | null
}

export interface ConversationHistoryResponse {
  conversation_id: number
  order_code: string | null
  messages: HistoryMessage[]
  summary: string | null
  conversation_status: string | null
  owned: boolean
}

export interface TicketRecord {
  id: number
  ticket_number: string
  conversation_id: number | null
  order_code: string | null
  customer_id: number
  assigned_agent_id: number | null
  category: string
  priority: "low" | "normal" | "high" | "urgent"
  status: "open" | "in_progress" | "waiting_for_customer" | "resolved" | "closed"
  subject: string
  summary: string | null
  created_at: string | null
  updated_at?: string | null
}

export interface TicketComment {
  id: number
  author_id: number
  author_role: string
  body: string
  visibility: "customer" | "agent"
  created_at: string | null
}

export interface TicketDetail extends TicketRecord {
  comments: TicketComment[]
}

export interface ChatMessagePayload {
  message: string
  conversation_id?: number
  order_code?: string
  action_id?: string
  selected_items?: string[]
  confirmed?: boolean
  issue_description?: string
}

// ---------- API calls ----------

export function fetchMyProfile(): Promise<CustomerProfile> {
  return get<CustomerProfile>("/commerce/me")
}

export function fetchMyOrders(statusFilter?: string): Promise<{ orders: Order[]; count: number }> {
  const qs = statusFilter && statusFilter !== "All" ? `?status=${encodeURIComponent(statusFilter)}` : ""
  return get<{ orders: Order[]; count: number }>(`/commerce/orders${qs}`)
}

export function fetchMyOrder(orderCode: string): Promise<Order> {
  return get<Order>(`/commerce/orders/${encodeURIComponent(orderCode)}`)
}

export function cancelMyOrder(
  orderCode: string,
  reason?: string
): Promise<{ order: Order; refund: RefundRecord | null; message: string; is_demo_action: boolean }> {
  return post(`/commerce/orders/${encodeURIComponent(orderCode)}/cancel`, {
    confirmed: true,
    reason,
  })
}

export function fetchMyRefunds(): Promise<{ refunds: RefundRecord[]; count: number }> {
  return get<{ refunds: RefundRecord[]; count: number }>("/commerce/refunds")
}

export function sendChatMessage(payload: ChatMessagePayload): Promise<ChatResponse> {
  return post<ChatResponse>("/chat/message", payload)
}

export function startNewConversation(orderCode?: string): Promise<ChatResponse> {
  return post<ChatResponse>("/chat/new-conversation", orderCode ? { order_code: orderCode } : {})
}

export function attachOrderToConversation(
  conversationId: number,
  orderCode: string | null
): Promise<{ conversation_id: number; order_code: string | null; order: Order | null }> {
  return patch(`/chat/${conversationId}/order`, { order_code: orderCode })
}

export function fetchConversations(): Promise<{ conversations: ConversationSummary[] }> {
  return get<{ conversations: ConversationSummary[] }>("/chat/conversations")
}

export function fetchConversationHistory(conversationId: number): Promise<ConversationHistoryResponse> {
  return get<ConversationHistoryResponse>(`/chat/history/${conversationId}`)
}

export function fetchMyTickets(statusFilter?: string): Promise<{ tickets: TicketRecord[]; count: number }> {
  const qs = statusFilter && statusFilter !== "all" ? `?status=${encodeURIComponent(statusFilter)}` : ""
  return get<{ tickets: TicketRecord[]; count: number }>(`/tickets${qs}`)
}

export function fetchTicketDetail(ticketId: number): Promise<TicketDetail> {
  return get<TicketDetail>(`/tickets/${ticketId}`)
}

export function addTicketComment(ticketId: number, body: string): Promise<TicketComment> {
  return post<TicketComment>(`/tickets/${ticketId}/comments`, {
    body,
    visibility: "customer",
  })
}

export function createSupportTicket(payload: {
  conversation_id?: number
  order_code?: string
  category: string
  priority?: "low" | "normal" | "high" | "urgent"
  subject?: string
  description?: string
}): Promise<TicketRecord> {
  return post<TicketRecord>("/tickets", payload)
}

// ---------- Formatting & UI helpers ----------

export function formatINR(amount: number): string {
  return `₹${Number(amount || 0).toFixed(amount % 1 === 0 ? 0 : 2)}`
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  })
}

export function getOrderStatusClasses(status: string): string {
  switch (status) {
    case "Delivered":
      return "bg-emerald-50 text-emerald-700 border-emerald-200"
    case "Out for Delivery":
      return "bg-blue-50 text-blue-700 border-blue-200"
    case "Preparing":
      return "bg-amber-50 text-amber-800 border-amber-200"
    case "Order Placed":
      return "bg-sky-50 text-sky-700 border-sky-200"
    case "Refund Processing":
      return "bg-purple-50 text-purple-700 border-purple-200"
    case "Cancelled":
      return "bg-red-50 text-red-700 border-red-200"
    default:
      return "bg-gray-50 text-gray-700 border-gray-200"
  }
}

export function getRefundStatusClasses(status: string): string {
  const s = status.toLowerCase()
  if (s.includes("completed") || s.includes("credited")) {
    return "bg-emerald-50 text-emerald-700 border-emerald-200"
  }
  if (s.includes("initiated") || s.includes("processing")) {
    return "bg-amber-50 text-amber-800 border-amber-200"
  }
  if (s.includes("failed") || s.includes("rejected")) {
    return "bg-red-50 text-red-700 border-red-200"
  }
  return "bg-gray-50 text-gray-700 border-gray-200"
}

export function getTicketStatusClasses(status: string): string {
  switch (status) {
    case "resolved":
    case "closed":
      return "bg-emerald-50 text-emerald-700 border-emerald-200"
    case "in_progress":
      return "bg-blue-50 text-blue-700 border-blue-200"
    case "waiting_for_customer":
      return "bg-amber-50 text-amber-800 border-amber-200"
    case "open":
    default:
      return "bg-purple-50 text-purple-700 border-purple-200"
  }
}

export function getPriorityClasses(priority: string): string {
  switch (priority) {
    case "urgent":
      return "bg-red-100 text-red-800"
    case "high":
      return "bg-orange-100 text-orange-800"
    case "normal":
      return "bg-blue-100 text-blue-800"
    case "low":
    default:
      return "bg-gray-100 text-gray-700"
  }
}

export function formatLabel(raw: string): string {
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

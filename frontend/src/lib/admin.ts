import { get, patch, post } from "./api"
import { Order, TicketComment, TicketDetail, TicketRecord } from "./commerce"

export interface SupportAgent {
  id: number
  username: string
  email: string
  role: "agent" | "admin"
}

export interface AgentOrderContext extends Order {
  customer?: {
    customer_code: string
    full_name: string
    email: string
    phone: string
    city: string
    state: string
  }
}

export interface AdminMetrics {
  conversations: {
    total: number
    active: number
    archived: number
  }
  tickets: {
    total: number
    by_status: Record<string, number>
    by_priority: Record<string, number>
    sample_count?: number
  }
  feedback: {
    helpful: number
    not_helpful: number
    total: number
    rate_percent?: number
  }
  unanswered_questions: {
    unidentified_count: number
    not_helpful_count: number
    common_intents: Array<{ intent: string; count: number }>
  }
  audit?: {
    total_actions: number
  }
}

export interface AdminAuditMetrics {
  total_actions: number
  by_action: Record<string, number>
}

export interface AdminConversation {
  id: number
  user_id: number
  username: string
  email: string | null
  order_code: string | null
  status: string
  message_count: number
  created_at: string | null
  last_message_at: string | null
}

export interface AdminCommerceOverview {
  total_customers: number
  total_orders: number
  delayed_orders: number
  total_gmv: number
  orders_by_status: Record<string, number>
  total_refunds: number
  total_refund_amount: number
  refunds_by_status: Record<string, number>
  is_demo_data: boolean
}

export interface AdminCustomer {
  id: number
  customer_code: string
  username: string | null
  full_name: string
  email: string
  phone: string
  city: string
  state: string
  pincode: string
  membership_tier: string
  wallet_balance: number
  orders_count: number
  refunds_count: number
  created_at: string | null
}

export interface AdminRefund {
  id: number
  refund_code: string
  order_code: string | null
  customer_code: string | null
  customer_name: string | null
  payment_method: string
  amount: number
  reason: string
  status: string
  estimated_completion_at: string | null
  created_at: string | null
}

export interface EvalRunSummaryLight {
  id: number
  name: string
  dataset_name: string
  dataset_version: string
  retrieval_mode: "baseline" | "advanced"
  metrics: {
    sample_count: number
    hit_rate_at_k: number
    mrr: number
    faithfulness: number
    answer_relevancy: number
    avg_latency_ms: number
    failure_count: number
  }
  created_at: string | null
}

// ---------- Agent Queue APIs ----------

export function fetchAgentQueue(params?: {
  status?: string
  priority?: string
  assignee_id?: number
}): Promise<{ tickets: TicketRecord[]; count: number }> {
  const qs = new URLSearchParams()
  if (params?.status && params.status !== "all") qs.set("status", params.status)
  if (params?.priority && params.priority !== "all") qs.set("priority", params.priority)
  if (params?.assignee_id !== undefined) qs.set("assignee_id", String(params.assignee_id))
  const suffix = qs.toString() ? `?${qs.toString()}` : ""
  return get<{ tickets: TicketRecord[]; count: number }>(`/agent/tickets${suffix}`)
}

export function fetchAgentDirectory(): Promise<{ agents: SupportAgent[] }> {
  return get<{ agents: SupportAgent[] }>("/agent/agents")
}

export function fetchAgentTicketDetail(ticketId: number): Promise<TicketDetail> {
  return get<TicketDetail>(`/tickets/${ticketId}`)
}

export function fetchAgentOrderContext(orderCode: string): Promise<AgentOrderContext> {
  return get<AgentOrderContext>(`/agent/orders/${encodeURIComponent(orderCode)}`)
}

export function updateAgentTicket(
  ticketId: number,
  payload: {
    status?: TicketRecord["status"]
    assigned_agent_id?: number
    note?: string
  }
): Promise<Partial<TicketRecord>> {
  return patch(`/agent/tickets/${ticketId}`, payload)
}

export function postAgentTicketComment(
  ticketId: number,
  body: string,
  visibility: "customer" | "agent"
): Promise<TicketComment> {
  return post<TicketComment>(`/tickets/${ticketId}/comments`, { body, visibility })
}

// ---------- Admin Dashboard APIs ----------

export function fetchAdminMetrics(params?: {
  date_start?: string
  date_end?: string
  status_filter?: string
  category_filter?: string
}): Promise<AdminMetrics> {
  const qs = new URLSearchParams()
  if (params?.date_start) qs.set("date_start", params.date_start)
  if (params?.date_end) qs.set("date_end", params.date_end)
  if (params?.status_filter && params.status_filter !== "all") {
    qs.set("status_filter", params.status_filter)
  }
  if (params?.category_filter) qs.set("category_filter", params.category_filter)
  const suffix = qs.toString() ? `?${qs.toString()}` : ""
  return get<AdminMetrics>(`/admin/metrics${suffix}`)
}

export function fetchAdminAuditMetrics(params?: {
  date_start?: string
  date_end?: string
}): Promise<AdminAuditMetrics> {
  const qs = new URLSearchParams()
  if (params?.date_start) qs.set("date_start", params.date_start)
  if (params?.date_end) qs.set("date_end", params.date_end)
  const suffix = qs.toString() ? `?${qs.toString()}` : ""
  return get<AdminAuditMetrics>(`/admin/metrics/audit${suffix}`)
}

export function fetchAdminConversations(
  statusFilter?: string
): Promise<{ conversations: AdminConversation[]; count: number }> {
  const qs = statusFilter && statusFilter !== "all" ? `?status=${encodeURIComponent(statusFilter)}` : ""
  return get<{ conversations: AdminConversation[]; count: number }>(`/admin/conversations${qs}`)
}

export function fetchAdminCommerceOverview(): Promise<AdminCommerceOverview> {
  return get<AdminCommerceOverview>("/admin/commerce/overview")
}

export function fetchAdminCustomers(): Promise<{
  customers: AdminCustomer[]
  count: number
  is_demo_data: boolean
}> {
  return get("/admin/commerce/customers")
}

export function fetchAdminRefunds(statusFilter?: string): Promise<{
  refunds: AdminRefund[]
  count: number
  is_demo_data: boolean
}> {
  const qs = statusFilter && statusFilter !== "all" ? `?status=${encodeURIComponent(statusFilter)}` : ""
  return get(`/admin/commerce/refunds${qs}`)
}

export function fetchLatestEvaluationRuns(): Promise<{ runs: EvalRunSummaryLight[] }> {
  return get<{ runs: EvalRunSummaryLight[] }>("/evaluation/runs?limit=5")
}

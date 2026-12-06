import { apiFetch, apiFetchBlob } from './httpClient'

export interface CommitmentLine {
  id: string
  source: 'AP' | 'CONTRACT' | 'MANUAL'
  title: string
  payee: string | null
  category: string
  currencyCode: string
  dueDate: string
  amount: string
  paid: string
  remaining: string
  status: string
  detailUrl: string
  planId: string | null
  accountingStatus: 'ERP' | 'UNPOSTED_MANUAL'
  scope: 'PERSONAL' | 'BUSINESS' | 'THIRD_PARTY'
  daysUntilDue: number
  alertNow: boolean
}

export interface CommitmentsOverview {
  asOf: string
  lines: CommitmentLine[]
  pendingByCurrency: Record<string, string>
  overdueByCurrency: Record<string, string>
  pendingByScope: Record<string, Record<string, string>>
  overdueByScope: Record<string, Record<string, string>>
}

export interface ObligationPlan {
  id: string
  title: string
  payee: string | null
  category: string
  scope: string
  currencyCode: string
  amount: string
  recurrence: 'ONCE' | 'MONTHLY'
  firstDueDate: string
  dueDay: number
  lastDueDate: string | null
  status: 'ACTIVE' | 'PAUSED' | 'CANCELLED'
}

export interface ObligationPlanInput {
  companyId: string
  title: string
  payee?: string
  category: string
  scope: string
  currencyCode: string
  amount: string
  recurrence: 'ONCE' | 'MONTHLY'
  firstDueDate: string
  dueDay: number
  lastDueDate?: string | null
}

export interface ManualSettlementInput {
  occurrenceDueDate: string
  paymentDate: string
  amount: string
  reference: string
}

export interface ExternalSettlement extends ManualSettlementInput {
  id: string
  planId: string
  accountingStatus: 'UNPOSTED_MANUAL' | 'POSTED' | 'REVERSED'
  accountingDocumentId?: string | null
  reversedAt: string | null
  reversalReason: string | null
}

function settlementsPath(planId: string): string {
  return `/obligation-plans/${encodeURIComponent(planId)}/settlements`
}

export const commitmentsService = {
  overview: (companyId: string, horizonDays = 90, signal?: AbortSignal) =>
    apiFetch<CommitmentsOverview>(
      `/commitments/overview?companyId=${encodeURIComponent(companyId)}&horizon_days=${horizonDays}`,
      { signal },
    ),
  plans: (companyId: string) =>
    apiFetch<ObligationPlan[]>(`/obligation-plans?companyId=${encodeURIComponent(companyId)}`),
  createPlan: (payload: ObligationPlanInput) =>
    apiFetch<ObligationPlan>('/obligation-plans', { method: 'POST', body: JSON.stringify(payload) }),
  setPlanStatus: (id: string, status: ObligationPlan['status']) =>
    apiFetch<ObligationPlan>(`/obligation-plans/${encodeURIComponent(id)}/status?status=${status}`, { method: 'PATCH' }),
  externalSettlements: (id: string, signal?: AbortSignal) =>
    apiFetch<ExternalSettlement[]>(settlementsPath(id), { signal }),
  reverseExternalSettlement: (id: string, paymentId: string, reason: string) =>
    apiFetch<ExternalSettlement>(`${settlementsPath(id)}/${encodeURIComponent(paymentId)}/reverse`, {
      method: 'POST', body: JSON.stringify({ reason }),
    }),
  downloadReceipt: (documentId: string) => apiFetchBlob(`/treasury/vouchers/${encodeURIComponent(documentId)}`),
  bookPayment: (planId: string, payload: ManualSettlementInput & {
    treasuryAccountId: string; counterAccountId: string; beneficiary: string; fxRate?: string; proofId?: string
  }) => apiFetch<ExternalSettlement>(`/obligation-plans/${encodeURIComponent(planId)}/payments`, {
    method: 'POST', body: JSON.stringify(payload),
  }),
  recordExternalSettlement: (id: string, payload: ManualSettlementInput) =>
    apiFetch<ExternalSettlement>(settlementsPath(id), {
      method: 'POST', body: JSON.stringify(payload),
    }),
}

export interface CashFlowPoint {
  period: string
  income: string
  expense: string
}

export interface ScopeAmount {
  scope: 'CENTRAL' | 'GENERAL' | 'PROJECT'
  amount: string
}

export interface TreasuryPeriod {
  dateFrom: string
  dateTo: string
  currency: string
  inflows: string
  outflows: string
  destinations: { projectId: string | null; label: string; outflow: string }[]
}

export interface DashboardSummary {
  treasuryPeriod?: TreasuryPeriod | null
  treasuryBalance: string
  periodIncome: string
  periodExpense: string
  activeProjects: number
  pendingApprovals: number
  overduePayables: number
  overduePayablesAmount: string
  receivablesOutstanding: string
  cashFlow: CashFlowPoint[]
  expensesByScope: ScopeAmount[]
  expensesByDestination?: { projectId: string | null; label: string; amount: string }[]
  currency: string
  fiscalPeriodLabel: string | null
  fiscalPeriodStatus: string | null
  fiscalPeriodStart: string | null
  fiscalPeriodEnd: string | null
}

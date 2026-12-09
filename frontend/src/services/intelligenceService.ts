import { apiFetch } from './httpClient'

export interface IntelligenceBrief { currency: string; treasuryBalance: string; periodIncome: string; periodExpense: string; activeProjects: number; readOnly: boolean; findings: Array<{ severity: 'info' | 'warning' | 'critical'; code: string; message: string }> }
export const intelligenceService = { brief: (companyId: string) => apiFetch<IntelligenceBrief>(`/intelligence/financial-brief?companyId=${companyId}`) }

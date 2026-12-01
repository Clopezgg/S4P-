import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ObligationSettlementHistory } from '../src/features/finance/ObligationSettlementHistory'
import { commitmentsService, type ExternalSettlement, type ObligationPlan } from '../src/services/commitmentsService'

vi.mock('../src/services/commitmentsService', () => ({
  commitmentsService: { externalSettlements: vi.fn(), reverseExternalSettlement: vi.fn() },
}))

describe('external settlement history', () => {
  it('requires a reason, submits a reversal and shows it in history', async () => {
    const plan: ObligationPlan = {
      id: 'qa-plan', title: 'Cuota QA', payee: null, category: 'GENERAL',
      scope: 'PERSONAL', currencyCode: 'HNL', amount: '100.00', recurrence: 'ONCE',
      firstDueDate: '2026-12-10', dueDay: 10, lastDueDate: null, status: 'ACTIVE',
    }
    const payment: ExternalSettlement = {
      id: 'qa-payment', planId: plan.id, occurrenceDueDate: plan.firstDueDate,
      paymentDate: '2026-12-01', amount: '100.00', reference: 'QA-001',
      accountingStatus: 'UNPOSTED_MANUAL', reversedAt: null, reversalReason: null,
    }
    const reversed = { ...payment, reversedAt: '2026-12-01T18:00:00Z', reversalReason: 'Referencia equivocada' }
    vi.mocked(commitmentsService.externalSettlements).mockResolvedValueOnce([payment]).mockResolvedValue([reversed])
    vi.mocked(commitmentsService.reverseExternalSettlement).mockResolvedValue(reversed)
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })

    render(<QueryClientProvider client={qc}>
      <ObligationSettlementHistory companyId="qa-company" plan={plan} />
    </QueryClientProvider>)
    const disclosure = screen.getByText('Historial de pagos externos').closest('details')!
    disclosure.open = true
    fireEvent(disclosure, new Event('toggle'))
    fireEvent.click(await screen.findByRole('button', { name: 'Revertir pago externo' }))
    const submit = screen.getByRole('button', { name: 'Confirmar reversión' })
    expect(submit).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Motivo de reversión'), { target: { value: '  Referencia equivocada  ' } })
    fireEvent.click(submit)

    expect(await screen.findByText('Revertido · Referencia equivocada')).toBeInTheDocument()
    expect(commitmentsService.reverseExternalSettlement).toHaveBeenCalledWith(plan.id, payment.id, 'Referencia equivocada')
    expect(screen.queryByRole('button', { name: 'Revertir pago externo' })).not.toBeInTheDocument()
  })
})

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { commitmentsService, type ObligationPlan } from '../../services/commitmentsService'
import { friendlyApiMessage } from '../../services/httpClient'
import { formatMoney } from '../../utils/currency'

export function ObligationSettlementHistory({
  companyId, plan,
}: { companyId: string, plan: ObligationPlan }) {
  const [open, setOpen] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [reason, setReason] = useState('')
  const qc = useQueryClient()
  const queryKey = ['obligation-settlements', companyId, plan.id]
  const history = useQuery({
    queryKey, enabled: open,
    queryFn: ({ signal }) => commitmentsService.externalSettlements(plan.id, signal),
  })
  const download = useMutation({
    mutationFn: commitmentsService.downloadReceipt,
    onSuccess: ({ blob, filename }) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename || 'Comprobante-S4P.pdf'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    },
  })
  const reverse = useMutation({
    mutationFn: ({ id, reason }: { id: string, reason: string }) =>
      commitmentsService.reverseExternalSettlement(plan.id, id, reason),
    onSuccess: () => {
      setEditingId(null)
      setReason('')
      void qc.invalidateQueries({ queryKey })
      void qc.invalidateQueries({ queryKey: ['commitments', 'overview', companyId] })
    },
  })

  return (
    <details onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>Historial de pagos</summary>
      {download.isError && <p role="alert">{friendlyApiMessage(download.error)}</p>}
      {open && (history.isPending ? <p>Cargando historial…</p> : history.isError ? (
        <p role="alert">{friendlyApiMessage(history.error)}</p>
      ) : history.data.length ? (
        <ul>
          {history.data.map(payment => (
            <li key={payment.id}>
              <p>{payment.reference} · {formatMoney(payment.amount, plan.currencyCode)} · {payment.paymentDate}</p>
              {payment.accountingDocumentId && <button type="button" disabled={download.isPending}
                onClick={() => download.mutate(payment.accountingDocumentId!)}>Descargar comprobante PDF</button>}
              {payment.reversedAt ? <p>Revertido · {payment.reversalReason}</p> : editingId === payment.id ? (
                <form onSubmit={event => {
                  event.preventDefault()
                  reverse.mutate({ id: payment.id, reason: reason.trim() })
                }}>
                  <label>Motivo de reversión
                    <input required minLength={3} maxLength={200} value={reason}
                      onChange={event => setReason(event.target.value)} />
                  </label>
                  <button type="submit" disabled={reverse.isPending || reason.trim().length < 3}>
                    Confirmar reversión
                  </button>
                  <button type="button" disabled={reverse.isPending} onClick={() => setEditingId(null)}>
                    Cancelar reversión
                  </button>
                  {reverse.isError && <p role="alert">{friendlyApiMessage(reverse.error)}</p>}
                </form>
              ) : (
                <button type="button" disabled={reverse.isPending} onClick={() => {
                  reverse.reset()
                  setReason('')
                  setEditingId(payment.id)
                }}>{payment.accountingDocumentId ? 'Revertir asiento y pago' : 'Revertir pago externo'}</button>
              )}
            </li>
          ))}
        </ul>
      ) : <p>Sin pagos registrados.</p>)}
    </details>
  )
}

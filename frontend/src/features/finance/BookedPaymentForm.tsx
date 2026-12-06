import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { commitmentsService, type CommitmentLine } from '../../services/commitmentsService'
import { documentService } from '../../services/documentService'
import { friendlyApiMessage } from '../../services/httpClient'
import { masterDataService } from '../../services/masterDataService'
import { treasuryService } from '../../services/treasuryService'
import { formatMoney } from '../../utils/currency'

interface Props {
  companyId: string
  planId: string
  currency?: string | null
  line: CommitmentLine
  close: () => void
}

export function BookedPaymentForm({ companyId, planId, currency, line, close }: Props) {
  const qc = useQueryClient()
  const [treasuryId, setTreasuryId] = useState('')
  const [counterId, setCounterId] = useState('')
  const [beneficiary, setBeneficiary] = useState(line.payee ?? '')
  const [amount, setAmount] = useState(line.remaining)
  const [date, setDate] = useState('')
  const [reference, setReference] = useState('')
  const [fx, setFx] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [proofId, setProofId] = useState('')
  const accounts = useQuery({ queryKey: ['treasury', 'accounts', companyId],
    queryFn: ({ signal }) => treasuryService.listAccounts(companyId, signal) })
  const gl = useQuery({ queryKey: ['master-data', 'accounts', companyId],
    queryFn: () => masterDataService.listAccounts(companyId) })
  const bank = accounts.data?.find(a => a.id === treasuryId)?.kind === 'BANK'
  const cashAccounts = new Set(accounts.data?.map(a => a.glAccountId))
  const pay = useMutation({
    mutationFn: async () => {
      let evidence = bank ? proofId : ''
      if (bank && file && !evidence) {
        evidence = (await documentService.uploadEvidence(companyId, file, 'PAYMENT_PROOF')).id
        setProofId(evidence)
      }
      return commitmentsService.bookPayment(planId, {
        treasuryAccountId: treasuryId, counterAccountId: counterId, beneficiary: beneficiary.trim(),
        amount, occurrenceDueDate: line.dueDate, paymentDate: date, reference: reference.trim(),
        proofId: evidence || undefined, fxRate: currency !== line.currencyCode ? fx : undefined,
      })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['commitments', 'overview', companyId] })
      void qc.invalidateQueries({ queryKey: ['obligation-settlements', companyId, planId] })
      void qc.invalidateQueries({ queryKey: ['treasury'] })
      void qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
  return <form className="s4p-commitments__settlement" onSubmit={event => { event.preventDefault(); pay.mutate() }}>
    <strong>Contabilizar pago de {line.title}</strong>
    <p>Saldo de la cuota del {line.dueDate} · {formatMoney(line.remaining, line.currencyCode)}</p>
    <label>Caja o banco de origen<select required value={treasuryId} onChange={e => setTreasuryId(e.target.value)}>
      <option value="">Seleccionar cuenta</option>
      {accounts.data?.filter(a => a.status === 'ACTIVE' && a.currencyCode === line.currencyCode && a.kind !== 'OTHER')
        .map(a => <option key={a.id} value={a.id}>{a.name} · {formatMoney(a.balance, a.currencyCode)}</option>)}
    </select></label>
    <label>Contrapartida contable<select required value={counterId} onChange={e => setCounterId(e.target.value)}>
      <option value="">Seleccionar cuenta contable</option>
      {gl.data?.filter(a => a.isPostable && !cashAccounts.has(a.id) &&
        (a.accountType === 'ASSET' || a.accountType === 'LIABILITY' || (a.accountType === 'EXPENSE' && line.category !== 'LAND')))
        .map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}
    </select></label>
    <label>Beneficiario del pago<input required minLength={2} maxLength={200} value={beneficiary} onChange={e => setBeneficiary(e.target.value)} /></label>
    <label>Importe a contabilizar<input type="number" min="0.01" max={line.remaining} step="0.01" required value={amount} onChange={e => setAmount(e.target.value)} /></label>
    <label>Fecha efectiva<input type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
    <label>Referencia de pago<input required minLength={3} maxLength={160} value={reference} onChange={e => setReference(e.target.value)} /></label>
    {currency !== line.currencyCode && <label>Tasa de cambio a {currency}
      <input required type="number" min="0.000001" step="0.000001" value={fx} onChange={e => setFx(e.target.value)} /></label>}
    {bank && <label>Comprobante bancario<input required type="file" accept="application/pdf,image/*"
      onChange={e => { setFile(e.target.files?.[0] ?? null); setProofId('') }} /></label>}
    {(pay.error || accounts.error || gl.error) && <p role="alert">{friendlyApiMessage(pay.error || accounts.error || gl.error)}</p>}
    {pay.isSuccess && <p role="status">Pago contabilizado. El comprobante está disponible en el historial del plan.</p>}
    <button type="submit" disabled={pay.isPending || pay.isSuccess || !currency}>Confirmar pago y emitir comprobante</button>
    <button type="button" disabled={pay.isPending} onClick={close}>Cerrar</button>
  </form>
}

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Input, LoadingState, Modal, Select, StatCard, Table } from '../../design-system'
import { documentService } from '../../services/documentService'
import { voucherService } from '../../services/voucherService'
import { projectService } from '../../services/projectService'
import { apiFetch } from '../../services/httpClient'
import { useMutationError } from '../../hooks/useMutationError'
import { formatMoney } from '../../utils/currency'
import { serializeCsv } from '../../utils/csvExport'
import { useActiveCompany } from '../../hooks/useActiveCompany'
import { useAuth } from '../auth/auth-context'
import { useActiveContext } from '../context/useActiveContext'
import { ProjectTreasuryEntry } from '../treasury/TreasuryPage'

export function ProjectWorkHome({ projectId }: { projectId: string }) {
  const { user } = useAuth()
  const handleMutationError = useMutationError()
  const { activeCompanyId } = useActiveCompany()
  const { setActiveProject } = useActiveContext()
  const queryClient = useQueryClient()
  const [entry, setEntry] = useState<'expense' | 'remittance' | null>(null)
  const [search, setSearch] = useSearchParams()
  const requestedEntry = search.get('project') === projectId ? search.get('entry') : null
  const activeEntry = entry ?? (requestedEntry === 'expense' || requestedEntry === 'remittance' ? requestedEntry : null)
  const [workName, setWorkName] = useState('')
  const [offset, setOffset] = useState(0)
  const [expenseSearch, setExpenseSearch] = useState('')
  const [expenseFrom, setExpenseFrom] = useState('')
  const [expenseTo, setExpenseTo] = useState('')
  const [expenseWork, setExpenseWork] = useState('')
  const [expenseStatus, setExpenseStatus] = useState('')
  const [selectedExpenseId, setSelectedExpenseId] = useState<string | null>(null)
  const [reverseDocumentId, setReverseDocumentId] = useState<string | null>(null)
  const [reversalReason, setReversalReason] = useState('')
  const [receiptError, setReceiptError] = useState('')
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [completeId, setCompleteId] = useState<string | null>(null)
  const [historicalName, setHistoricalName] = useState('')
  const [historicalType, setHistoricalType] = useState('PERSON')
  const [historicalActivity, setHistoricalActivity] = useState('')
  const [historicalMethod, setHistoricalMethod] = useState('')
  const [historicalOperation, setHistoricalOperation] = useState('DIRECT')
  const [historicalReference, setHistoricalReference] = useState('')
  const [historicalReason, setHistoricalReason] = useState('')
  const [historicalSupportType, setHistoricalSupportType] = useState('')
  const [historicalSupportNumber, setHistoricalSupportNumber] = useState('')
  const [attachment, setAttachment] = useState<File | null>(null)
  const complete = useMutation({
    mutationFn: () => apiFetch('/treasury/general-expenses/documents/' + encodeURIComponent(completeId!) + '/payment-details', {
      method: 'PATCH',
      body: JSON.stringify({ beneficiaryName: historicalName.trim(), beneficiaryType: historicalType,
        activity: historicalActivity.trim() || undefined, operationType: historicalOperation,
        paymentMethod: historicalMethod || null, supportType: historicalSupportType || undefined, supportNumber: historicalSupportNumber.trim() || undefined, reference: historicalReference.trim() || undefined, reason: historicalReason.trim() }),
    }),
    onSuccess: () => { setCompleteId(null); queryClient.invalidateQueries({queryKey: ['project']}) },
    onError: error => handleMutationError(error, 'Completar datos históricos'),
  })
  function openHistorical(id: string) {
    complete.reset(); setHistoricalName(''); setHistoricalType('PERSON'); setHistoricalActivity('')
    setHistoricalMethod(''); setHistoricalOperation('DIRECT'); setHistoricalReference(''); setHistoricalReason('')
    const row = spending.data?.expenses.find(row => row.id === id)
    setHistoricalName(row?.beneficiaryName ?? ''); setHistoricalActivity(row?.beneficiaryActivity ?? '')
    setHistoricalSupportType(row?.supportType ?? ''); setHistoricalSupportNumber(row?.supportNumber ?? '')
    setCompleteId(id)
  }
  const receipt = useMutation({mutationFn: async (id: string) => {
    const blob = await voucherService.download(id, {})
    const url = URL.createObjectURL(blob); setPreviewUrl(old => {if (old) URL.revokeObjectURL(old); return url})
  }, onError: error => setReceiptError(error instanceof Error ? error.message : 'No se pudo emitir el comprobante')})
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [parentId, setParentId] = useState<string | null>(null)
  const [batchOpen, setBatchOpen] = useState(false)
  const [batchIds, setBatchIds] = useState<string[]>([])
  const [batchName, setBatchName] = useState('')
  const [batchActivity, setBatchActivity] = useState('')
  const [batchReason, setBatchReason] = useState('')
  const batch = useMutation({mutationFn:()=>apiFetch('/treasury/general-expenses/beneficiaries',{method:'PATCH',body:JSON.stringify({projectId,documentIds:batchIds,beneficiaryName:batchName.trim(),activity:batchActivity.trim()||undefined,reason:batchReason.trim()})}),onSuccess:()=>{setBatchOpen(false);refresh()},onError:error=>handleMutationError(error,'Identificar beneficiario')})
  const [agreementOpen, setAgreementOpen] = useState(false)
  const [agreementAmount, setAgreementAmount] = useState('')
  const [agreementReason, setAgreementReason] = useState('')
  const agreement = useMutation({mutationFn: () => apiFetch('/projects/' + projectId + '/work-agreement', {method:'PATCH', body:JSON.stringify({agreedAmount:agreementAmount, reason:agreementReason.trim()})}), onSuccess: () => {setAgreementOpen(false); refresh()}, onError:error=>handleMutationError(error,'Registrar importe acordado')})
  const closeWork = useMutation({mutationFn:(target:'COMPLETED'|'CLOSED')=>projectService.transitionStatus(projectId,target), onSuccess:refresh, onError:error=>handleMutationError(error,'Actualizar estado del trabajo')})
  const grants = new Set(user?.permissions ?? [])
  const evidence = useQuery({queryKey: ['evidence', activeCompanyId, selectedExpenseId], queryFn: () => documentService.listEvidence(activeCompanyId!, 'ACCOUNTING_DOCUMENT', selectedExpenseId!), enabled: Boolean(activeCompanyId && selectedExpenseId && grants.has('document.evidence:read'))})
  const attach = useMutation({mutationFn: () => documentService.uploadEvidence(activeCompanyId!, attachment!, 'PAYMENT_PROOF', 'ACCOUNTING_DOCUMENT', selectedExpenseId!), onSuccess: () => {setAttachment(null); queryClient.invalidateQueries({queryKey:['evidence']})}, onError: error => handleMutationError(error, 'Adjuntar comprobante')})
  const project = useQuery({ queryKey: ['project', projectId], queryFn: () => projectService.get(projectId) })
  const spendingFilters = { search: expenseSearch, dateFrom: expenseFrom, dateTo: expenseTo, workProjectId: expenseWork, status: expenseStatus }
  const spending = useQuery({
    queryKey: ['project', projectId, 'spending', offset, expenseSearch, expenseFrom, expenseTo, expenseWork, expenseStatus],
    queryFn: ({ signal }) => projectService.getSpending(projectId, signal, offset, spendingFilters),
  })
  const projects = useQuery({ queryKey: ['projects', activeCompanyId], queryFn: () => projectService.list(activeCompanyId as string), enabled: Boolean(activeCompanyId) })
  const lifecycle = useQuery({ queryKey: ['project', projectId, 'lifecycle'], queryFn: () => projectService.getLifecycle(projectId) })
  function refresh() { queryClient.invalidateQueries({ queryKey: ['project'] }); queryClient.invalidateQueries({ queryKey: ['projects'] }) }
  const activate = useMutation({ mutationFn: () => projectService.transitionStatus(projectId, 'ACTIVE'), onSuccess: refresh })
  const createWork = useMutation({
    mutationFn: () => projectService.create({ companyId: project.data!.companyId, parentProjectId: projectId,
      name: workName.trim(), currencyCode: project.data!.currencyCode ?? spending.data!.currencyCode }),
    onSuccess: (created) => { refresh(); setWorkName(''); setActiveProject(created.id) },
  })
  const linkParent = useMutation({ mutationFn: () => projectService.update(projectId, { parentProjectId: parentId === null ? (project.data?.parentProjectId ?? null) : (parentId || null) }), onSuccess: refresh })
  const reverseExpense = useMutation({
    mutationFn: ({ documentId, reason }: { documentId: string; reason: string }) =>
      apiFetch('/accounting/journal-entries/' + encodeURIComponent(documentId) + '/reverse', {
        method: 'POST',
        body: JSON.stringify({ reason }),
      }),
    onSuccess: () => {
      setReverseDocumentId(null)
      setSelectedExpenseId(null)
      setReversalReason('')
      refresh()
    },
    onError: error => handleMutationError(error, 'Anular movimiento contable'),
  })
  if (project.isLoading || spending.isLoading) return <LoadingState label="Cargando gastos de la obra…" />
  if (!project.data || !spending.data || project.isError || spending.isError) return <ErrorState description="No se pudieron cargar los gastos del proyecto." onRetry={() => { project.refetch(); spending.refetch() }} />
  if (project.data.companyId !== activeCompanyId) return <EmptyState title="Selecciona un proyecto de la empresa activa" />
  const p = project.data
  const data = spending.data
  const needsAccounts = grants.has('treasury.account:read') && grants.has('accounting.account:read')
  const canActivate = grants.has('project:update') && lifecycle.data?.allowedTransitions.some(t => t.status === 'ACTIVE' && !t.sensitive)
  const currentParent = projects.data?.find(row => row.id === p.parentProjectId)
  const projectNames = new Map(data.projects.map(row => [row.id, row.name]))
  const filteredExpenses = data.expenses
  const selectedExpense = data.expenses.find(row => row.id === selectedExpenseId)
  const isFiltered = Boolean(expenseSearch || expenseFrom || expenseTo || expenseWork || expenseStatus)
  async function exportFilteredExpenses() {
    if (data.filteredExpenseCount > 10000) {
      setExportError('La exportación supera 10,000 movimientos. Reduce el período para obtener un archivo íntegro.')
      return
    }
    setExporting(true)
    setExportError(null)
    try {
      const rows = [['Fecha', 'Obra / trabajo', 'Documento', 'Concepto', 'Beneficiario', 'Método', 'Referencia', 'Tipo de pago', 'Importe', 'Moneda', 'Estado']]
      let currentOffset = 0
      while (currentOffset < data.filteredExpenseCount) {
        const page = await projectService.getSpending(projectId, undefined, currentOffset, spendingFilters, 100)
        if (!page.expenses.length) throw new Error('La consulta se interrumpió antes de completar la exportación.')
        for (const row of page.expenses) {
          rows.push([
            row.effectiveDate, projectNames.get(row.projectId) ?? '', row.documentNumber,
            row.description ?? '', row.beneficiaryName ?? '', row.paymentMethod ?? '', row.paymentReference ?? '', row.operationType ?? '', row.amount, data.currencyCode,
            row.status === 'REVERSED' ? 'Revertido' : 'Contabilizado',
          ])
        }
        currentOffset += page.expenses.length
      }
      if (currentOffset !== data.filteredExpenseCount) {
        throw new Error('Los movimientos cambiaron durante la exportación. Repite la consulta para obtener un archivo consistente.')
      }
      const url = URL.createObjectURL(new Blob([serializeCsv(rows)], { type: 'text/csv;charset=utf-8' }))
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'S4P-gastos-obra-' + projectId + '-filtrados.csv'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch (error) {
      setExportError(error instanceof Error ? error.message : 'No se pudo generar la exportación.')
    } finally {
      setExporting(false)
    }
  }
  return <div className="nx-home">
    <header className="nx-home__header"><div>
      <p className="nx-home__eyebrow">{p.parentProjectId ? 'Trabajo de la obra' : 'Obra / proyecto'}</p>
      <h1 className="nx-dashboard__title">{p.name}</h1>
      <p className="nx-home__subtitle">{p.parentProjectId ? 'Solo los movimientos de este trabajo.' : 'Gastos directos y de los trabajos vinculados. Otros proyectos quedan fuera.'}</p>
      {currentParent ? <Button variant="secondary" onClick={() => setActiveProject(currentParent.id)}>Ver toda la obra: {currentParent.name}</Button> : null}
    </div></header>
    <div className="nx-work-actions">
      {grants.has('treasury.general_expense:create') && needsAccounts ? <Button onClick={() => setEntry('expense')}>Registrar gasto</Button> : null}
      {grants.has('treasury.remittance:create') && needsAccounts ? <Button variant="secondary" onClick={() => setEntry('remittance')}>Registrar remesa</Button> : null}
      <a href="#gastos-de-la-obra">Todos los gastos</a>
      {grants.has('project:read') ? <Link to={'/proyectos/' + projectId}>Abrir expediente maestro</Link> : null}
      {grants.has('project:update') ? <Link to={'/proyectos/' + projectId}>Editar obra</Link> : null}
      {grants.has('contract.payment_schedule:read') ? <Link to="/finanzas/libro-contractual">Contratos y pagos</Link> : null}
    </div>
    {grants.has('treasury.general_expense:create') && !needsAccounts ? <p role="alert">Tu usuario necesita acceso de lectura a las cuentas pagadoras y al catálogo de cuentas para registrar gastos.</p> : null}
    {canActivate ? <Card title="Preparar el proyecto para operar"><p>El proyecto está {lifecycle.data?.currentStatusLabel.toLowerCase()}. Puedes activarlo sin configurar contratos ni fases WBS.</p><Button loading={activate.isPending} onClick={() => activate.mutate()}>Activar proyecto</Button>{activate.error ? <p role="alert">{activate.error.message}</p> : null}</Card> : null}
    {data.settlement ? <Card title="Resumen del trabajo">
      <div className="nx-work-phase"><div><strong>Estado operativo</strong><p>{({PLANNING:'Abierta',ACTIVE:'En ejecución',ON_HOLD:'Pausada',COMPLETED:'Terminada técnicamente',CLOSED:'Cerrada',CANCELLED:'Cancelada',ARCHIVED:'Archivada'} as Record<string,string>)[p.status] ?? p.status}</p></div><div><strong>Estado financiero</strong><p>{({UNCONFIRMED:'Importe por confirmar',PENDING:'Pendiente de pago',PAID:'Pagada · pendiente cierre técnico',OVERPAID:'Exceso de pago · revisar',SETTLED:'Liquidada'} as Record<string,string>)[data.settlement.state]}</p></div></div>
      <div className="nx-home__grid nx-work-summary">
        <StatCard label="Importe acordado" value={data.settlement.agreedAmount != null ? formatMoney(data.settlement.agreedAmount,data.currencyCode) : 'Por confirmar'}/>
        <StatCard valueTone="expense" label="Pagado acumulado" value={formatMoney(data.settlement.paidAmount,data.currencyCode)}/>
        <StatCard valueTone="pending" label="Saldo pendiente" value={data.settlement.balance != null ? formatMoney(data.settlement.balance,data.currencyCode) : 'Por confirmar'}/>
      </div>
      <p className="nx-field__hint">{data.settlement.basis==='CONTRACT'?'Totales derivados del contrato y sus asignaciones de pago.':'El importe acordado debe incluir el alcance completo de este trabajo. Los pagos vigentes se consultan sin duplicar gastos.'} Cerrar un trabajo no crea ningún pago.</p>
      <div className="nx-work-actions">
        {grants.has('project:update') && data.settlement.basis!=='CONTRACT' && !['CLOSED','ARCHIVED','CANCELLED'].includes(p.status) ? <Button variant="secondary" onClick={()=>{setAgreementAmount(data.settlement?.agreedAmount ?? '');setAgreementReason('');setAgreementOpen(true)}}>Definir importe acordado</Button>:null}
        {grants.has('project:update') && lifecycle.data?.allowedTransitions.some(x=>x.status==='COMPLETED'&&!x.sensitive) ? <Button variant="secondary" loading={closeWork.isPending} onClick={()=>closeWork.mutate('COMPLETED')}>Marcar trabajo terminado</Button>:null}
        {grants.has('project:update') && data.settlement.state==='SETTLED' && lifecycle.data?.allowedTransitions.some(x=>x.status==='CLOSED'&&!x.sensitive) ? <Button loading={closeWork.isPending} onClick={()=>closeWork.mutate('CLOSED')}>Cerrar fase liquidada</Button>:null}
      </div>
      {closeWork.error ? <p role="alert">{closeWork.error.message}</p>:null}
    </Card>:null}
    {p.description ? <Card title="Información del expediente"><p>{p.description}</p></Card> : null}
    <section className="nx-home__grid nx-work-summary" aria-label="Resumen de gastos de la obra">
      <StatCard valueTone="expense" label="Todos los gastos de esta obra" value={formatMoney(data.totalExpenses, data.currencyCode)} />
      {data.totalPaid != null ? <StatCard valueTone="expense" label="Desembolsos acumulados de esta obra" value={formatMoney(data.totalPaid, data.currencyCode)} /> : null}
      <StatCard valueTone="income" label="Remesas identificadas para esta obra" value={data.totalRemittances === null ? 'Sin permiso de consulta' : formatMoney(data.totalRemittances, data.currencyCode)} />
      <StatCard label="Trabajos vinculados" value={data.projects.filter(row => row.id !== projectId).length} />
      {isFiltered ? <StatCard valueTone="expense" label="Gastos con filtros" value={formatMoney(data.filteredTotalExpenses, data.currencyCode)} /> : null}
    </section>
    <p className="nx-field__hint">Los gastos reconocidos y los pagos de caja son indicadores diferentes: un anticipo o un activo puede implicar un pago sin ser un gasto. No los sumes entre sí. Las remesas identifican aportes; el dinero disponible se consulta en Tesorería.</p>
    {data.scopeLimited ? <p className="nx-field__hint">El resumen incluye únicamente los proyectos y trabajos a los que tienes acceso.</p> : null}
    <Card title="Trabajos de esta obra">
      <p>Cada trabajo conserva su propio detalle. El total de la obra los suma una sola vez.</p>
      <Table rows={data.projects} getRowKey={row => row.id} columns={[
        { key: 'name', header: 'Proyecto / trabajo', render: row => row.id === projectId ? `${row.name} · gastos directos` : <button className="nx-link-button" onClick={() => setActiveProject(row.id)}>{row.name}</button> },
        { key: 'total', header: 'Gastos contables', numeric: true, render: row => <span className="nx-financial-amount nx-financial-amount--expense">{formatMoney(row.totalExpenses, data.currencyCode)}</span> },
        { key: 'paid', header: 'Desembolsos', numeric: true, render: row => row.totalPaid != null ? <span className="nx-financial-amount nx-financial-amount--expense">{formatMoney(row.totalPaid, data.currencyCode)}</span> : '—' },
      ]} />
      {!p.parentProjectId && grants.has('project:create') ? <form className="nx-work-create" onSubmit={event => { event.preventDefault(); if (workName.trim()) createWork.mutate() }}>
        <Input label="Nuevo trabajo de esta obra" value={workName} maxLength={255} required onChange={event => setWorkName(event.target.value)} placeholder="Verjas, Cerco perimetral, Techo, Acabados…" />
        <Button type="submit" loading={createWork.isPending} disabled={!workName.trim()}>Añadir trabajo</Button>
        {createWork.error ? <p role="alert">{createWork.error.message}</p> : null}
      </form> : null}
    </Card>
    {data.payments ? <Card title="Historial de desembolsos">
      <p>Pagos vigentes imputados a esta obra y sus trabajos, incluidos anticipos y adquisición de activos. No se suman nuevamente a los gastos contables.</p>
      {data.payments.length ? <Table rows={data.payments} getRowKey={row => row.id} columns={[
        { key: 'date', header: 'Fecha', render: row => row.effectiveDate.split('-').reverse().join('/') },
        { key: 'project', header: 'Destino', render: row => projectNames.get(row.projectId) ?? '—' },
        { key: 'description', header: 'Concepto', render: row => <div className="nx-payment-cell"><strong>{row.description || row.documentNumber}</strong><small>{row.documentNumber}</small></div> },
        { key: 'amount', header: 'Desembolso', numeric: true, render: row => <span className="nx-financial-amount nx-financial-amount--expense">{formatMoney(row.amount, data.currencyCode)}</span> },
      ]} /> : <EmptyState title="Sin desembolsos registrados" />}
      {(data.paymentCount ?? 0) > data.payments.length ? <p className="nx-field__hint">Se muestran los {data.payments.length} movimientos más recientes de {data.paymentCount}. El total incluye todos.</p> : null}
    </Card> : null}
    <div id="gastos-de-la-obra"><Card title="Todos los gastos">
      <p>Gastos contabilizados de esta obra y sus trabajos. Los reversos se muestran para conservar el historial.</p>
      <div className="nx-treasury__form">
        <Input label="Buscar concepto, beneficiario o referencia" value={expenseSearch} onChange={event => { setExpenseSearch(event.target.value); setOffset(0) }} placeholder="Cemento, factura, proveedor…" />
        <div className="nx-work-actions">
          <Input label="Desde" type="date" value={expenseFrom} onChange={event => { setExpenseFrom(event.target.value); setOffset(0) }} />
          <Input label="Hasta" type="date" value={expenseTo} onChange={event => { setExpenseTo(event.target.value); setOffset(0) }} />
          <Select label="Trabajo" value={expenseWork} onChange={event => { setExpenseWork(event.target.value); setOffset(0) }}>
            <option value="">Todos los trabajos</option>
            {data.projects.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
          </Select>
          <Select label="Estado" value={expenseStatus} onChange={event => { setExpenseStatus(event.target.value); setOffset(0) }}>
            <option value="">Todos</option>
            <option value="POSTED">Contabilizado</option>
            <option value="REVERSED">Revertido</option>
          </Select>
        </div>
        <p className="nx-field__hint">Filtros aplicados en toda la obra. {data.filteredExpenseCount} movimientos coincidentes. El total general superior no se modifica.</p>
        {grants.has('treasury.general_expense:create') && data.expenses.some(row=>row.projectId===projectId && row.documentTypeCode==='GGE' && row.status==='POSTED' && !row.beneficiaryName) ? <Button variant="secondary" onClick={()=>{setBatchIds(data.expenses.filter(row=>row.projectId===projectId && row.documentTypeCode==='GGE' && row.status==='POSTED' && !row.beneficiaryName).map(row=>row.id));setBatchName('');setBatchActivity('');setBatchReason('');setBatchOpen(true)}}>Identificar beneficiario de varios pagos</Button>:null}
        {exportError ? <p role="alert">{exportError}</p> : null}
        {data.filteredExpenseCount > 0 ? <Button variant="secondary" loading={exporting} disabled={exporting} onClick={exportFilteredExpenses}>Exportar todos los filtrados (CSV para Excel)</Button> : null}
      </div>
      {filteredExpenses.length ? <Table rows={filteredExpenses} getRowKey={row => row.id} columns={[
        { key: 'date', header: 'Fecha', render: row => row.effectiveDate.split('-').reverse().join('/') },
        { key: 'description', header: 'Movimiento', render: row => <div className="nx-payment-cell"><strong>{row.description || row.documentNumber}</strong><small>{projectNames.get(row.projectId) ?? '—'} · {row.documentNumber}</small></div> },
        { key: 'beneficiary', header: 'Pagado a', render: row => <div className="nx-payment-cell"><strong>{row.beneficiaryName ?? 'Sin identificar'}</strong><small>{row.beneficiaryActivity || 'Actividad no informada'}</small></div> },
        { key: 'method', header: 'Pago / soporte', render: row => <div className="nx-payment-cell"><strong>{({CASH:'Efectivo',TRANSFER:'Transferencia',DEPOSIT:'Depósito',CHECK:'Cheque',CARD:'Tarjeta',OTHER:'Otro'} as Record<string,string>)[row.paymentMethod ?? ''] ?? 'Sin confirmar'}</strong><small>{row.supportNumber || row.paymentReference || 'Sin referencia informada'}</small></div> },
        { key: 'amount', header: 'Importe', numeric: true, render: row => <span className="nx-financial-amount nx-financial-amount--expense">{formatMoney(row.amount, data.currencyCode)}</span> },
        { key: 'status', header: 'Estado', render: row => row.status === 'REVERSED' ? 'Revertido' : 'Contabilizado' },
        { key: 'actions', header: 'Acciones', render: row => <div className="nx-payment-actions"><Button variant="secondary" onClick={() => setSelectedExpenseId(row.id)}>Ver detalle</Button>{grants.has('treasury.voucher:read') && row.beneficiaryName && row.paymentMethod && row.status === 'POSTED' ? <Button variant="secondary" loading={receipt.isPending} onClick={() => {setSelectedExpenseId(row.id); setReceiptError(''); receipt.mutate(row.id)}}>Ver recibo</Button> : null}</div> },
      ]} /> : <EmptyState title={isFiltered ? 'Sin movimientos coincidentes' : 'Aún no hay gastos en esta obra'} description={isFiltered ? 'Modifica los filtros para consultar otros movimientos.' : 'Registra el primer gasto con el botón de arriba.'} />}
      {selectedExpense ? <Modal open size="wide" title="Detalle del movimiento" onClose={() => { setSelectedExpenseId(null); setReverseDocumentId(null) }}>
        <p><strong>Documento:</strong> {selectedExpense.documentNumber}</p>
        <p><strong>Concepto:</strong> {selectedExpense.description ?? '—'}</p>
        <p><strong>Trabajo:</strong> {projectNames.get(selectedExpense.projectId) ?? '—'}</p>
        <p><strong>Pagado a:</strong> {selectedExpense.beneficiaryName ?? 'Sin identificar'}</p>
        <p><strong>Método:</strong> {selectedExpense.paymentMethod ?? 'Sin confirmar'} · <strong>Referencia:</strong> {selectedExpense.paymentReference ?? '—'}</p>
        <p><strong>Fecha:</strong> {selectedExpense.effectiveDate.split('-').reverse().join('/')} · <strong>Importe:</strong> {formatMoney(selectedExpense.amount, data.currencyCode)}</p>
        <p><strong>Factura / recibo del proveedor:</strong> {selectedExpense.supportNumber ?? 'Sin número informado'}</p>
        <p><strong>Estado:</strong> {selectedExpense.status === 'REVERSED' ? 'Revertido' : 'Contabilizado'}</p>
        {grants.has('document.evidence:read') ? <section className="nx-payment-support"><strong>Documentos adjuntos</strong>{evidence.isError ? <p role="alert">No se pudieron consultar los archivos.</p> : evidence.isLoading ? <p>Cargando…</p> : !(evidence.data ?? []).length ? <p>Sin documentos adjuntos.</p> : (evidence.data ?? []).map(file => <div key={file.id} className="nx-work-actions"><span>{file.originalFilename}</span><Button variant="secondary" onClick={async () => {try {const result=await documentService.downloadEvidence(file.id); const url=URL.createObjectURL(result.blob); const a=document.createElement('a'); a.href=url; a.download=file.originalFilename; a.click(); window.setTimeout(()=>URL.revokeObjectURL(url),30000)} catch(error) {setReceiptError(error instanceof Error ? error.message : 'No se pudo descargar el documento')}}}>Descargar soporte</Button></div>)}</section> : null}
        {grants.has('document.evidence:create') && selectedExpense.status === 'POSTED' ? <div className="nx-work-actions"><label>Adjuntar factura, recibo o respaldo<input type="file" accept="application/pdf,image/*" onChange={e=>setAttachment(e.target.files?.[0] ?? null)} /></label><Button variant="secondary" disabled={!attachment || attach.isPending} onClick={()=>attach.mutate()}>Guardar archivo</Button></div> : null}
        <p className="nx-field__hint">Los gastos contabilizados no pueden borrarse directamente. Las correcciones deben realizarse mediante una reversión autorizada, conservando el historial.</p>
        <div className="nx-work-actions">
          {grants.has('treasury.voucher:read') && selectedExpense.beneficiaryName && selectedExpense.paymentMethod && selectedExpense.status === 'POSTED' ? <Button variant="secondary" loading={receipt.isPending} onClick={() => { setReceiptError(''); receipt.mutate(selectedExpense.id) }}>Ver / descargar comprobante</Button> : null}
          {grants.has('treasury.general_expense:create') && (!selectedExpense.beneficiaryName || !selectedExpense.paymentMethod) && selectedExpense.documentTypeCode === 'GGE' && selectedExpense.status === 'POSTED' ?
            <Button variant="secondary" onClick={() => openHistorical(selectedExpense.id)}>Completar datos históricos</Button> : null}
          {receiptError ? <p role="alert">{receiptError}</p> : null}
          {grants.has('accounting.journal_entry:read') ? <Link to="/finanzas/inspector">Abrir inspector de transacciones</Link> : null}
          {selectedExpense.status === 'POSTED' && selectedExpense.documentTypeCode === 'GGE' && grants.has('accounting.journal_entry:reverse') ?
            <Button variant="secondary" onClick={() => { setReverseDocumentId(selectedExpense.id); setReversalReason('') }}>
              Anular mediante reversión
            </Button> : null}
          <Button variant="secondary" onClick={() => { setSelectedExpenseId(null); setReverseDocumentId(null) }}>Cerrar detalle</Button>
        </div>
        {reverseDocumentId === selectedExpense.id ? <div className="nx-treasury__form">
          <p role="alert">Confirmación de anulación: se registrará un asiento inverso y se conservará el movimiento original. Esta operación requiere permiso financiero y queda auditada.</p>
          <Input label="Motivo de la anulación (mínimo 10 caracteres)" value={reversalReason} onChange={event => setReversalReason(event.target.value)} required />
          <div className="nx-work-actions">
            <Button disabled={reversalReason.trim().length < 10 || reverseExpense.isPending} loading={reverseExpense.isPending}
              onClick={() => reverseExpense.mutate({ documentId: selectedExpense.id, reason: reversalReason.trim() })}>
              Confirmar reversión contable
            </Button>
            <Button variant="secondary" disabled={reverseExpense.isPending} onClick={() => setReverseDocumentId(null)}>Cancelar</Button>
          </div>
        </div> : null}
      </Modal> : null}
      {data.filteredExpenseCount > 25 ? <div className="nx-work-actions"><p>Movimientos {offset + 1}–{offset + data.expenses.length} de {data.filteredExpenseCount} filtrados. El total general incluye todos.</p>
        <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}>Anteriores</Button>
        <Button variant="secondary" disabled={offset + data.expenses.length >= data.filteredExpenseCount} onClick={() => setOffset(offset + 25)}>Siguientes</Button>
      </div> : null}
    </Card></div>
    <details><summary>Opciones avanzadas del proyecto</summary>
      <Link to={`/proyectos/${projectId}`}>Presupuesto, contratos, fases y detalle financiero</Link>
      {grants.has('project:update') && data.projects.length === 1 ? <form onSubmit={event => { event.preventDefault(); linkParent.mutate() }}>
        <Select label="Obra principal" value={parentId ?? p.parentProjectId ?? ''} onChange={event => setParentId(event.target.value)}>
          <option value="">Proyecto independiente · fuera de otras obras</option>
          {(projects.data ?? []).filter(row => row.id !== projectId && !row.parentProjectId).map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
        </Select>
        <p>Al vincularlo, sus gastos también aparecerán en el total de esa obra. Otros debe permanecer independiente.</p>
        <Button type="submit" loading={linkParent.isPending}>Guardar vínculo</Button>{linkParent.error ? <p role="alert">{linkParent.error.message}</p> : null}
      </form> : null}
    </details>
    {completeId ? <Modal open title="Completar datos del pago histórico" onClose={() => setCompleteId(null)}>
      <p className="nx-field__hint">No genera otro pago ni cambia la fecha, el importe o la cuenta original. Introduce únicamente información comprobada.</p>
      <form className="nx-treasury__form" onSubmit={event => { event.preventDefault(); complete.mutate() }}>
        <Select label="Tipo de beneficiario" value={historicalType} onChange={event => setHistoricalType(event.target.value)}>
          <option value="PERSON">Persona natural</option><option value="BUSINESS">Empresa / comercio</option><option value="CONSUMER">Compra de consumidor final</option>
        </Select>
        <Input label="Nombre del beneficiario / comercio" value={historicalName} onChange={event => setHistoricalName(event.target.value)} required maxLength={255} />
        <Input label="Actividad / servicio" value={historicalActivity} onChange={event => setHistoricalActivity(event.target.value)} maxLength={100} />
        <Select label="Tipo de operación" value={historicalOperation} onChange={event => setHistoricalOperation(event.target.value)}>
          <option value="DIRECT">Compra / pago directo</option><option value="PARTIAL">Pago parcial</option><option value="FINAL">Liquidación</option>
        </Select>
        <Select label="Método real de pago" value={historicalMethod} onChange={event => setHistoricalMethod(event.target.value)}>
          <option value="">Pendiente de confirmar</option><option value="CASH">Efectivo</option><option value="TRANSFER">Transferencia</option><option value="DEPOSIT">Depósito</option><option value="CHECK">Cheque</option><option value="CARD">Tarjeta</option><option value="OTHER">Otro</option>
        </Select>
        <Input label="Referencia de pago" value={historicalReference} required={['TRANSFER','DEPOSIT','CHECK','CARD'].includes(historicalMethod)} onChange={event => setHistoricalReference(event.target.value)} maxLength={120} />
        <Select label="Documento del proveedor" value={historicalSupportType} onChange={e=>setHistoricalSupportType(e.target.value)}><option value="">Sin documento informado</option><option value="INVOICE">Factura</option><option value="RECEIPT">Recibo</option><option value="OTHER">Otro</option></Select>
        {historicalSupportType ? <Input label="Número del documento" value={historicalSupportNumber} onChange={e=>setHistoricalSupportNumber(e.target.value)} maxLength={100}/> : null}
        <Input label="Motivo de la actualización" value={historicalReason} required minLength={10} maxLength={500} onChange={event => setHistoricalReason(event.target.value)} />
        {complete.error ? <p role="alert">{complete.error.message}</p> : null}
        <Button type="submit" loading={complete.isPending} disabled={!historicalName.trim() || historicalReason.trim().length < 10 || (['TRANSFER','DEPOSIT','CHECK','CARD'].includes(historicalMethod) && !historicalReference.trim())}>Guardar datos sin contabilizar otro pago</Button>
      </form>
    </Modal> : null}
    {batchOpen ? <Modal open title="Identificar beneficiario de pagos históricos" onClose={()=>setBatchOpen(false)}><form className="nx-treasury__form" onSubmit={e=>{e.preventDefault();batch.mutate()}}><p>Selecciona únicamente pagos del mismo beneficiario. Los métodos y referencias no se modificarán.</p>{data.expenses.filter(row=>row.projectId===projectId && row.documentTypeCode==='GGE' && row.status==='POSTED' && !row.beneficiaryName).map(row=><label key={row.id}><input type="checkbox" checked={batchIds.includes(row.id)} onChange={e=>setBatchIds(old=>e.target.checked?[...old,row.id]:old.filter(id=>id!==row.id))}/>{row.effectiveDate.split('-').reverse().join('/')} · {row.description} · {formatMoney(row.amount,data.currencyCode)}</label>)}<Input label="Nombre del beneficiario" value={batchName} onChange={e=>setBatchName(e.target.value)} maxLength={255} required/><Input label="Actividad / servicio" value={batchActivity} onChange={e=>setBatchActivity(e.target.value)} maxLength={100}/><Input label="Motivo de la identificación" value={batchReason} onChange={e=>setBatchReason(e.target.value)} minLength={10} required/>{batch.error?<p role="alert">{batch.error.message}</p>:null}<Button type="submit" loading={batch.isPending} disabled={!batchIds.length||!batchName.trim()||batchReason.trim().length<10}>Guardar beneficiario en {batchIds.length} pagos</Button></form></Modal>:null}
    {agreementOpen ? <Modal open title="Importe acordado del trabajo" onClose={()=>setAgreementOpen(false)}><form className="nx-treasury__form" onSubmit={e=>{e.preventDefault();agreement.mutate()}}><p>Registra el total realmente acordado, no el saldo ni la suma estimada de pagos. No crea un asiento ni una obligación duplicada.</p><Input label="Importe total acordado" type="number" min="0.01" step="0.01" value={agreementAmount} onChange={e=>setAgreementAmount(e.target.value)} required/><Input label="Fuente y motivo de confirmación" value={agreementReason} onChange={e=>setAgreementReason(e.target.value)} minLength={10} required/>{agreement.error?<p role="alert">{agreement.error.message}</p>:null}<Button type="submit" disabled={!(Number(agreementAmount)>0)||agreementReason.trim().length<10} loading={agreement.isPending}>Guardar importe acordado</Button></form></Modal>:null}
    {previewUrl ? <Modal open size="wide" title="Comprobante de pago S4P" onClose={() => {URL.revokeObjectURL(previewUrl); setPreviewUrl(null)}}>
      <iframe title="Vista previa del comprobante" src={previewUrl} style={{width:'100%', height:'65vh', border:0}}/>
      <a href={previewUrl} download="S4P-Comprobante.pdf">Descargar PDF</a>
    </Modal> : null}
    {activeEntry ? <ProjectTreasuryEntry key={`${projectId}-${activeEntry}`} project={p} kind={activeEntry} onClose={() => {
      setEntry(null); const next = new URLSearchParams(search); next.delete('entry'); next.delete('project'); setSearch(next, { replace: true }); refresh()
    }} /> : null}
  </div>
}

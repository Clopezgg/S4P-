import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Input, LoadingState, Modal, Select, StatCard, Table } from '../../design-system'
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
  const [completeId, setCompleteId] = useState<string | null>(null)
  const [historicalName, setHistoricalName] = useState('')
  const [historicalType, setHistoricalType] = useState('PERSON')
  const [historicalActivity, setHistoricalActivity] = useState('')
  const [historicalMethod, setHistoricalMethod] = useState('')
  const [historicalOperation, setHistoricalOperation] = useState('DIRECT')
  const [historicalReference, setHistoricalReference] = useState('')
  const [historicalReason, setHistoricalReason] = useState('')
  const complete = useMutation({
    mutationFn: () => apiFetch('/treasury/general-expenses/documents/' + encodeURIComponent(completeId!) + '/payment-details', {
      method: 'PATCH',
      body: JSON.stringify({ beneficiaryName: historicalName.trim(), beneficiaryType: historicalType,
        activity: historicalActivity.trim() || undefined, operationType: historicalOperation,
        paymentMethod: historicalMethod, reference: historicalReference.trim() || undefined, reason: historicalReason.trim() }),
    }),
    onSuccess: () => { setCompleteId(null); queryClient.invalidateQueries({queryKey: ['project']}) },
    onError: error => handleMutationError(error, 'Completar datos históricos'),
  })
  function openHistorical(id: string) {
    complete.reset(); setHistoricalName(''); setHistoricalType('PERSON'); setHistoricalActivity('')
    setHistoricalMethod(''); setHistoricalOperation('DIRECT'); setHistoricalReference(''); setHistoricalReason('')
    setCompleteId(id)
  }
  const receipt = useMutation({mutationFn: async (id: string) => {
    const blob = await voucherService.download(id, {})
    const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href=url; anchor.download='S4P-Comprobante.pdf'; anchor.click(); window.setTimeout(() => URL.revokeObjectURL(url), 30000)
  }, onError: error => setReceiptError(error instanceof Error ? error.message : 'No se pudo emitir el comprobante')})
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [parentId, setParentId] = useState<string | null>(null)
  const grants = new Set(user?.permissions ?? [])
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
      {grants.has('project:update') ? <Link to={'/proyectos/' + projectId}>Editar obra</Link> : null}
      {grants.has('contract.payment_schedule:read') ? <Link to="/finanzas/libro-contractual">Contratos y pagos</Link> : null}
    </div>
    {grants.has('treasury.general_expense:create') && !needsAccounts ? <p role="alert">Tu usuario necesita acceso de lectura a las cuentas pagadoras y al catálogo de cuentas para registrar gastos.</p> : null}
    {canActivate ? <Card title="Preparar el proyecto para operar"><p>El proyecto está {lifecycle.data?.currentStatusLabel.toLowerCase()}. Puedes activarlo sin configurar contratos ni fases WBS.</p><Button loading={activate.isPending} onClick={() => activate.mutate()}>Activar proyecto</Button>{activate.error ? <p role="alert">{activate.error.message}</p> : null}</Card> : null}
    <section className="nx-home__grid nx-work-summary" aria-label="Resumen de gastos de la obra">
      <StatCard label="Todos los gastos de esta obra" value={formatMoney(data.totalExpenses, data.currencyCode)} />
      {data.totalPaid != null ? <StatCard label="Pagos vigentes de esta obra" value={formatMoney(data.totalPaid, data.currencyCode)} /> : null}
      <StatCard label="Remesas identificadas para esta obra" value={data.totalRemittances === null ? 'Sin permiso de consulta' : formatMoney(data.totalRemittances, data.currencyCode)} />
      <StatCard label="Trabajos vinculados" value={data.projects.filter(row => row.id !== projectId).length} />
      {isFiltered ? <StatCard label="Gastos con filtros" value={formatMoney(data.filteredTotalExpenses, data.currencyCode)} /> : null}
    </section>
    <p className="nx-field__hint">Los gastos reconocidos y los pagos de caja son indicadores diferentes: un anticipo o un activo puede implicar un pago sin ser un gasto. No los sumes entre sí. Las remesas identifican aportes; el dinero disponible se consulta en Tesorería.</p>
    {data.scopeLimited ? <p className="nx-field__hint">El resumen incluye únicamente los proyectos y trabajos a los que tienes acceso.</p> : null}
    <Card title="Trabajos de esta obra">
      <p>Cada trabajo conserva su propio detalle. El total de la obra los suma una sola vez.</p>
      <Table rows={data.projects} getRowKey={row => row.id} columns={[
        { key: 'name', header: 'Proyecto / trabajo', render: row => row.id === projectId ? `${row.name} · gastos directos` : <button className="nx-link-button" onClick={() => setActiveProject(row.id)}>{row.name}</button> },
        { key: 'total', header: 'Gastos', numeric: true, render: row => formatMoney(row.totalExpenses, data.currencyCode) },
      ]} />
      {!p.parentProjectId && grants.has('project:create') ? <form className="nx-work-create" onSubmit={event => { event.preventDefault(); if (workName.trim()) createWork.mutate() }}>
        <Input label="Nuevo trabajo de esta obra" value={workName} maxLength={255} required onChange={event => setWorkName(event.target.value)} placeholder="Verjas, Cerco perimetral, Techo, Acabados…" />
        <Button type="submit" loading={createWork.isPending} disabled={!workName.trim()}>Añadir trabajo</Button>
        {createWork.error ? <p role="alert">{createWork.error.message}</p> : null}
      </form> : null}
    </Card>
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
        {exportError ? <p role="alert">{exportError}</p> : null}
        {data.filteredExpenseCount > 0 ? <Button variant="secondary" loading={exporting} disabled={exporting} onClick={exportFilteredExpenses}>Exportar todos los filtrados (CSV para Excel)</Button> : null}
      </div>
      {filteredExpenses.length ? <Table rows={filteredExpenses} getRowKey={row => row.id} columns={[
        { key: 'date', header: 'Fecha', render: row => row.effectiveDate.split('-').reverse().join('/') },
        { key: 'work', header: 'Proyecto / trabajo', render: row => projectNames.get(row.projectId) ?? '—' },
        { key: 'description', header: 'Concepto', render: row => row.description || row.documentNumber },
        { key: 'beneficiary', header: 'Pagado a', render: row => row.beneficiaryName ?? 'Sin identificar' },
        { key: 'method', header: 'Método', render: row => row.paymentMethod ?? 'Sin confirmar' },
        { key: 'reference', header: 'Referencia', render: row => row.paymentReference ?? '—' },
        { key: 'amount', header: 'Importe', numeric: true, render: row => formatMoney(row.amount, data.currencyCode) },
        { key: 'status', header: 'Estado', render: row => row.status === 'REVERSED' ? 'Revertido' : 'Contabilizado' },
        { key: 'actions', header: 'Acciones', render: row => <Button variant="secondary" onClick={() => setSelectedExpenseId(row.id)}>Ver detalle</Button> },
      ]} /> : <EmptyState title={isFiltered ? 'Sin movimientos coincidentes' : 'Aún no hay gastos en esta obra'} description={isFiltered ? 'Modifica los filtros para consultar otros movimientos.' : 'Registra el primer gasto con el botón de arriba.'} />}
      {selectedExpense ? <Card title="Detalle del movimiento">
        <p><strong>Documento:</strong> {selectedExpense.documentNumber}</p>
        <p><strong>Concepto:</strong> {selectedExpense.description ?? '—'}</p>
        <p><strong>Trabajo:</strong> {projectNames.get(selectedExpense.projectId) ?? '—'}</p>
        <p><strong>Pagado a:</strong> {selectedExpense.beneficiaryName ?? 'Sin identificar'}</p>
        <p><strong>Método:</strong> {selectedExpense.paymentMethod ?? 'Sin confirmar'} · <strong>Referencia:</strong> {selectedExpense.paymentReference ?? '—'}</p>
        <p><strong>Fecha:</strong> {selectedExpense.effectiveDate.split('-').reverse().join('/')} · <strong>Importe:</strong> {formatMoney(selectedExpense.amount, data.currencyCode)}</p>
        <p><strong>Estado:</strong> {selectedExpense.status === 'REVERSED' ? 'Revertido' : 'Contabilizado'}</p>
        <p className="nx-field__hint">Los gastos contabilizados no pueden borrarse directamente. Las correcciones deben realizarse mediante una reversión autorizada, conservando el historial.</p>
        <div className="nx-work-actions">
          {grants.has('treasury.voucher:read') && selectedExpense.beneficiaryName && selectedExpense.status === 'POSTED' ? <Button variant="secondary" loading={receipt.isPending} onClick={() => { setReceiptError(''); receipt.mutate(selectedExpense.id) }}>Ver / descargar comprobante</Button> : null}
          {grants.has('treasury.general_expense:create') && !selectedExpense.beneficiaryName && selectedExpense.documentTypeCode === 'GGE' && selectedExpense.status === 'POSTED' ?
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
      </Card> : null}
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
        <Select label="Método real de pago" value={historicalMethod} required onChange={event => setHistoricalMethod(event.target.value)}>
          <option value="">Seleccionar método confirmado</option><option value="CASH">Efectivo</option><option value="TRANSFER">Transferencia</option><option value="DEPOSIT">Depósito</option><option value="CHECK">Cheque</option><option value="CARD">Tarjeta</option><option value="OTHER">Otro</option>
        </Select>
        <Input label="Referencia de pago" value={historicalReference} required={['TRANSFER','DEPOSIT','CHECK','CARD'].includes(historicalMethod)} onChange={event => setHistoricalReference(event.target.value)} maxLength={120} />
        <Input label="Motivo de la actualización" value={historicalReason} required minLength={10} maxLength={500} onChange={event => setHistoricalReason(event.target.value)} />
        {complete.error ? <p role="alert">{complete.error.message}</p> : null}
        <Button type="submit" loading={complete.isPending} disabled={!historicalName.trim() || !historicalMethod || historicalReason.trim().length < 10 || (['TRANSFER','DEPOSIT','CHECK','CARD'].includes(historicalMethod) && !historicalReference.trim())}>Guardar datos sin contabilizar otro pago</Button>
      </form>
    </Modal> : null}
    {activeEntry ? <ProjectTreasuryEntry key={`${projectId}-${activeEntry}`} project={p} kind={activeEntry} onClose={() => {
      setEntry(null); const next = new URLSearchParams(search); next.delete('entry'); next.delete('project'); setSearch(next, { replace: true }); refresh()
    }} /> : null}
  </div>
}

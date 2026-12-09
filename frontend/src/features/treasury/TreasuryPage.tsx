import { SignatureRecordWorkspace, SignatureFacts } from '../../components/SignatureRecordWorkspace'
import { useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  MoneyInput,
  Select,
  StatCard,
  Table,
  type TableColumn,
} from '../../design-system'
import { voucherService } from '../../services/voucherService'
import { documentService } from '../../services/documentService'
import { BeneficiaryQuickCreate } from './BeneficiaryQuickCreate'
import { ApiError } from '../../services/httpClient'
import { masterDataService } from '../../services/masterDataService'
import { projectService } from '../../services/projectService'
import {
  treasuryService,
  type CreateGeneralExpensePayload,
  type CreateRemittancePayload,
  type CreateTransferPayload,
} from '../../services/treasuryService'
import type { Account } from '../../types/masterData'
import type { Project } from '../../types/project'
import type { Remittance, TreasuryAccount } from '../../types/treasury'
import { formatMoney } from '../../utils/currency'
import { useAuth } from '../auth/auth-context'
import { useActiveCompany } from '../../hooks/useActiveCompany'
import { businessTodayIso } from '../../utils/businessDate'
import { CompanyBootstrapForm } from '../settings/CompanyBootstrapForm'
import { RemittanceOverviewCard } from './RemittanceOverviewCard'
import './TreasuryPage.css'

type ModalKind = 'account' | 'remittance' | 'expense' | 'transfer' | null
const REMITTANCE_PAGE_SIZE = 25

function operationalAccounts(accounts: TreasuryAccount[]) {
  return accounts.filter(account => account.status === 'ACTIVE').sort((a, b) => {
    const rank = (name: string) => name === 'Cuenta Debbie R' ? 0 : name === 'Banco Atlántida' ? 1 : name === 'Banco Ficohsa' ? 2 : 3
    return rank(a.name) - rank(b.name) || a.name.localeCompare(b.name, 'es')
  })
}
function accountLabel(account: TreasuryAccount) {
  return ['Cuenta Debbie R', 'Banco Atlántida', 'Banco Ficohsa'].includes(account.name)
    ? account.name : `${account.name} — ${account.currencyCode}`
}

export function ProjectTreasuryEntry({ project, kind, onClose }: {
  project?: Project; kind: 'expense' | 'remittance'; onClose: () => void
}) {
  const { activeCompanyId, activeCompany } = useActiveCompany()
  const matchesCompany = Boolean(activeCompanyId) && (!project || project.companyId === activeCompanyId)
  const accounts = useQuery({ queryKey: ['master-data', 'accounts', activeCompanyId],
    queryFn: () => masterDataService.listAccounts(activeCompanyId as string), enabled: matchesCompany })
  const treasury = useQuery({ queryKey: ['treasury', 'accounts', activeCompanyId],
    queryFn: () => treasuryService.listAccounts(activeCompanyId as string), enabled: matchesCompany })
  if (!matchesCompany) return <Modal open title="Revisa la empresa" onClose={onClose}><p>Vuelve a seleccionar un proyecto de la empresa activa.</p></Modal>
  if (accounts.isLoading || treasury.isLoading) return <Modal open title="Preparando registro" onClose={onClose}><LoadingState label="Cargando cuentas…" /></Modal>
  if (accounts.isError || treasury.isError) return <Modal open title="No se pudieron cargar las cuentas" onClose={onClose}><ErrorState description="Revisa tu acceso a las cuentas de Tesorería y al catálogo contable." onRetry={() => { accounts.refetch(); treasury.refetch() }} /></Modal>
  const glAccounts = accounts.data ?? []
  const activeAccounts = operationalAccounts(treasury.data ?? [])
  const compatibleAccounts = activeAccounts.filter(account => account.currencyCode === (project?.currencyCode || activeCompany?.functionalCurrencyCode))
  return kind === 'expense' ? <GeneralExpenseModal companyId={activeCompanyId!} initialProject={project} directDestination
    treasuryAccounts={activeAccounts} expenseAccounts={glAccounts.filter(a => a.isPostable && a.accountType === 'EXPENSE')} onClose={onClose} /> :
    <RemittanceModal companyId={activeCompanyId!} initialProject={project} functionalCurrencyCode={activeCompany?.functionalCurrencyCode ?? ''}
      treasuryAccounts={project ? compatibleAccounts : activeAccounts} counterAccounts={glAccounts.filter(a => a.isPostable && ['EQUITY', 'LIABILITY', 'REVENUE'].includes(a.accountType))} onClose={onClose} />
}
const CREATE_TREASURY_ACCOUNT_ROLES = new Set(['Administrator', 'Finance Manager'])
const TREASURY_KIND_LABELS: Record<TreasuryAccount['kind'], string> = {
  BANK: 'Banco',
  CASH: 'Caja',
  OTHER: 'Otra',
}

type RemittanceOriginType = 'CAPITAL_CONTRIBUTION' | 'FINANCING' | 'OTHER_INCOME'
const REMITTANCE_ORIGIN_LABELS: Record<RemittanceOriginType, string> = {
  CAPITAL_CONTRIBUTION: 'Aporte de capital — Patrimonio',
  FINANCING: 'Préstamo / financiamiento — Pasivo',
  OTHER_INCOME: 'Otro ingreso — Ingreso',
}
const REMITTANCE_ORIGIN_ACCOUNT_TYPES: Record<RemittanceOriginType, string> = {
  CAPITAL_CONTRIBUTION: 'EQUITY',
  FINANCING: 'LIABILITY',
  OTHER_INCOME: 'REVENUE',
}
export function TreasuryPage() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [openModal, setOpenModal] = useState<ModalKind>(null)
  const [remittanceOffset, setRemittanceOffset] = useState(0)
  const [editingRemittance, setEditingRemittance] = useState<Remittance | null>(null)
  const [confirmingRemittance, setConfirmingRemittance] = useState<Remittance | null>(null)
  const [inspectAccountId, setInspectAccountId] = useState<string | null>(null)

  const { companies, activeCompany, activeCompanyId, setActiveCompanyId, isLoading: companiesLoading, isError: companiesError, refetch: refetchCompanies } = useActiveCompany()

  const accountsQuery = useQuery({
    queryKey: ['master-data', 'accounts', activeCompanyId],
    queryFn: () => masterDataService.listAccounts(activeCompanyId as string),
    enabled: Boolean(activeCompanyId),
  })
  const treasuryAccountsQuery = useQuery({
    queryKey: ['treasury', 'accounts', activeCompanyId],
    queryFn: () => treasuryService.listAccounts(activeCompanyId as string),
    enabled: Boolean(activeCompanyId),
  })
  const remittancesQuery = useQuery({
    queryKey: ['treasury', 'remittances', activeCompanyId, remittanceOffset],
    queryFn: () =>
      treasuryService.listRemittances(
        activeCompanyId as string,
        remittanceOffset,
        REMITTANCE_PAGE_SIZE,
      ),
    enabled: Boolean(activeCompanyId),
  })

  if (companiesLoading) return <LoadingState label="Cargando compañías…" />
  if (companiesError) {
    return (
      <ErrorState title="No se pudo cargar Tesorería" onRetry={() => refetchCompanies()} />
    )
  }

  if (companies.length === 0) {
    return (
      <div className="nx-treasury">
        <header className="nx-treasury__header">
          <h1 className="nx-dashboard__title">Tesorería</h1>
        </header>
        <EmptyState
          icon="bank"
          title="Aún no hay ninguna compañía configurada"
          description="Crea la primera compañía y su catálogo mínimo de cuentas para empezar a operar Tesorería."
        />
        <Card title="Registrar compañía real para Tesorería">
          <CompanyBootstrapForm />
        </Card>
      </div>
    )
  }
  if (!activeCompany?.functionalCurrencyCode) {
    return <EmptyState icon="bank" title="Selecciona una compañía" description="Selecciona una compañía con moneda funcional para operar Tesorería." />
  }

  const glAccounts = accountsQuery.data ?? []
  const allTreasuryAccounts = treasuryAccountsQuery.data ?? []
  const treasuryAccounts = operationalAccounts(allTreasuryAccounts)
  const historicalAccounts = allTreasuryAccounts.filter(account => account.status !== 'ACTIVE')
  const inspectedAccount = allTreasuryAccounts.find(row => row.id === inspectAccountId && row.companyId === activeCompanyId)
  const remittances = remittancesQuery.data ?? []
  const assignedGlAccountIds = new Set(allTreasuryAccounts.map((account) => account.glAccountId))
  const availableTreasuryGlAccounts = glAccounts.filter(
    (account) =>
      account.isPostable &&
      account.accountType === 'ASSET' &&
      !assignedGlAccountIds.has(account.id),
  )
  const canCreateTreasuryAccount = Boolean(
    user?.roles.some((role) => CREATE_TREASURY_ACCOUNT_ROLES.has(role)),
  )

  const columns: TableColumn<TreasuryAccount>[] = [
    { key: 'name', header: 'Cuenta', render: (row) => <button type="button" className="nx-signature-record-link" onClick={() => setInspectAccountId(row.id)}>{row.name}</button> },
    { key: 'kind', header: 'Tipo', render: (row) => TREASURY_KIND_LABELS[row.kind] ?? row.kind },
    { key: 'currency', header: 'Moneda', render: (row) => row.currencyCode },
    {
      key: 'balance',
      header: 'Saldo',
      render: (row) => formatMoney(row.balance, row.currencyCode),
    },
  ]

  const accountNameById = new Map(allTreasuryAccounts.map((account) => [account.id, account.name]))
  const remittanceColumns: TableColumn<Remittance>[] = [
    { key: 'edit', header: 'Acciones', render: row => user?.permissions?.includes('treasury.remittance:create') && ['DRAFT', 'POSTED'].includes(row.accountingStatus ?? '') ? <div className="nx-treasury__actions"><Button variant="secondary" onClick={() => setEditingRemittance(row)}>Editar</Button>{row.accountingStatus === 'DRAFT' ? <Button onClick={() => setConfirmingRemittance(row)}>Confirmar cobro</Button> : null}</div> : '—' },
    { key: 'date', header: 'Envío / registro', render: (row) => row.remittanceDate },
    { key: 'collection', header: 'Fecha contable', render: row => row.accountingEffectiveDate ?? '—' },
    {
      key: 'document',
      header: 'Documento',
      render: (row) => row.reference ?? row.accountingDocumentId.slice(0, 8).toUpperCase(),
    },
    { key: 'sender', header: 'Remitente', render: (row) => row.sender },
    { key: 'notes', header: 'Detalle del comprobante', render: (row) => row.notes ? <details><summary>Ver detalle</summary><p>{row.notes}</p></details> : '—' },
    {
      key: 'account',
      header: 'Cuenta',
      render: (row) => accountNameById.get(row.treasuryAccountId) ?? 'Cuenta de tesorería',
    },
    {
      key: 'amount',
      header: 'Importe',
      render: (row) => <span className={`nx-financial-amount nx-financial-amount--${row.accountingStatus === 'POSTED' ? 'income' : 'pending'}`}>{formatMoney(row.originalAmount, row.currencyCode)}</span>,
    },
    {
      key: 'method',
      header: 'Método / canal',
      render: (row) => row.channel ?? row.provider ?? '—',
    },
    {
      key: 'status',
      header: 'Estado',
      render: (row) => row.accountingStatus === 'POSTED' ? <Badge tone="success">Contabilizada</Badge>
        : row.accountingStatus === 'DRAFT' ? <Badge tone="warning">Pendiente de conciliación</Badge>
        : row.accountingStatus === 'REVERSED' ? <Badge tone="neutral">Revertida</Badge>
        : <Badge tone="neutral">Sin estado verificado</Badge>,
    },
  ]

  const balancesByCurrency = allTreasuryAccounts.reduce<Map<string, number>>((totals, account) => {
    totals.set(account.currencyCode, (totals.get(account.currencyCode) ?? 0) + account.balance)
    return totals
  }, new Map())
  const functionalCurrency = activeCompany.functionalCurrencyCode
  const functionalBalance = balancesByCurrency.get(functionalCurrency) ?? 0
  const secondaryBalances = [...balancesByCurrency.entries()].filter(([currency]) => currency !== functionalCurrency)
  const remittanceCounterAccounts = glAccounts.filter(
    (account) =>
      account.isPostable &&
      !assignedGlAccountIds.has(account.id) &&
      ['EQUITY', 'LIABILITY', 'REVENUE'].includes(account.accountType),
  )
  const remittancePage = Math.floor(remittanceOffset / REMITTANCE_PAGE_SIZE) + 1

  return (
    <div className="nx-treasury">
      <header className="nx-treasury__header">
        <h1 className="nx-dashboard__title">Tesorería</h1>
        <Select
          aria-label="Compañía activa"
          value={activeCompanyId ?? ''}
          onChange={(event) => {
            setActiveCompanyId(event.target.value)
            setRemittanceOffset(0)
            setEditingRemittance(null)
          }}
        >
          {companies.map((company) => (
            <option key={company.id} value={company.id}>
              {company.name}
            </option>
          ))}
        </Select>
      </header>

      <div className="nx-treasury__grid">
        <StatCard label={`Saldo total ${functionalCurrency}`} value={formatMoney(functionalBalance, functionalCurrency)} />
        <StatCard label="Cuentas operativas" value={treasuryAccounts.length} />
        {secondaryBalances.map(([currency, balance]) => (
          <StatCard key={currency} label={`Saldo ${currency}`} value={formatMoney(balance, currency)} />
        ))}
      </div>

      {!accountsQuery.isLoading && !treasuryAccountsQuery.isLoading && (glAccounts.length === 0 || treasuryAccounts.length === 0) ? (
        <Card title="Configuración necesaria para registrar remesas y pagos">
          <p className="nx-field__hint">
            Antes de mover dinero, configura cuentas contables registrables: una de Activo para el banco o caja, y otra de Patrimonio, Pasivo o Ingreso para el origen de la remesa. Después vincula la cuenta bancaria o de caja en Tesorería.
            La compañía y sus saldos deben ser reales; el sistema no crea movimientos de ejemplo.
          </p>
          <InitialTreasurySetup companyId={activeCompanyId!} currencyCode={functionalCurrency ?? ''} />
          {glAccounts.length === 0 ? (
            <Button variant="secondary" onClick={() => navigate('/finanzas/contabilidad')}>
              Configurar plan de cuentas
            </Button>
          ) : null}
          {treasuryAccounts.length === 0 ? (
            <Button variant="secondary" onClick={() => setOpenModal('account')}>
              Vincular cuenta de banco o caja
            </Button>
          ) : null}
        </Card>
      ) : null}

      <Card title="Acciones">
        <div className="nx-treasury__actions">
          <Button variant="secondary" onClick={() => setOpenModal('remittance')}>
            Registrar remesa
          </Button>
          <Button variant="secondary" onClick={() => setOpenModal('expense')}>
            Registrar salida / gasto
          </Button>
          <Button
            variant="secondary"
            onClick={() => setOpenModal('transfer')}
            disabled={treasuryAccounts.length < 2}
          >
            Transferencia entre cuentas
          </Button>
        </div>
      </Card>

      <SignatureRecordWorkspace title="Expediente de la cuenta" onClose={() => setInspectAccountId(null)} selected={inspectedAccount ? <><h3>{inspectedAccount.name}</h3><div className="nx-signature-balance">{formatMoney(inspectedAccount.balance, inspectedAccount.currencyCode)}</div><SignatureFacts items={[{label:'Institución',value:inspectedAccount.institution},{label:'Tipo',value:TREASURY_KIND_LABELS[inspectedAccount.kind] ?? inspectedAccount.kind},{label:'Moneda',value:inspectedAccount.currencyCode},{label:'Referencia',value:inspectedAccount.accountReference ? '••••'+inspectedAccount.accountReference.slice(-4) : null},{label:'Estado',value:inspectedAccount.status},{label:'Cuenta contable',value:glAccounts.find(row=>row.id===inspectedAccount.glAccountId)?.name}]} /></> : undefined}>
      <Card title="Cuentas de Tesorería">
        {canCreateTreasuryAccount ? (
          <div className="nx-treasury__actions">
            <Button onClick={() => setOpenModal('account')}>Nueva cuenta de Tesorería</Button>
          </div>
        ) : null}
        {treasuryAccountsQuery.isLoading ? (
          <LoadingState label="Cargando cuentas de tesorería…" />
        ) : treasuryAccountsQuery.isError ? (
          <ErrorState
            title="No se pudieron cargar las cuentas de Tesorería"
            onRetry={() => treasuryAccountsQuery.refetch()}
          />
        ) : (
          <Table
            columns={columns}
            rows={treasuryAccounts}
            getRowKey={(row) => row.id}
            emptyMessage="No hay cuentas de tesorería para esta compañía."
          />
        )}
      </Card>
      </SignatureRecordWorkspace>

      {historicalAccounts.length > 0 ? <Card title="Cuentas históricas — solo consulta"><p className="nx-field__hint">Sus saldos permanecen en el libro mayor; no son seleccionables para nuevas operaciones.</p><Table columns={columns} rows={historicalAccounts} getRowKey={row => row.id} /></Card> : null}
      {editingRemittance && editingRemittance.companyId === activeCompanyId ? <EditRemittanceModal key={editingRemittance.id} row={editingRemittance} accounts={treasuryAccounts} onClose={() => setEditingRemittance(null)} /> : null}
      {confirmingRemittance?.companyId === activeCompanyId && confirmingRemittance ? <ConfirmRemittanceModal key={confirmingRemittance.id} row={confirmingRemittance} accountName={accountNameById.get(confirmingRemittance.treasuryAccountId) ?? 'Cuenta receptora'} onClose={() => setConfirmingRemittance(null)} /> : null}
      {activeCompanyId ? <RemittanceOverviewCard companyId={activeCompanyId} showReceipts /> : null}
      <Card title="Remesas">
        {remittancesQuery.isLoading ? (
          <LoadingState label="Cargando remesas…" />
        ) : remittancesQuery.isError ? (
          <ErrorState
            title="No se pudieron cargar las remesas"
            onRetry={() => remittancesQuery.refetch()}
          />
        ) : (
          <>
            <Table
              columns={remittanceColumns}
              rows={remittances}
              getRowKey={(row) => row.id}
              emptyMessage="No hay remesas registradas para esta compañía."
            />
            <div className="nx-treasury__actions" aria-label="Paginación de remesas">
              <Button
                variant="secondary"
                disabled={remittanceOffset === 0}
                onClick={() =>
                  setRemittanceOffset((current) => Math.max(0, current - REMITTANCE_PAGE_SIZE))
                }
              >
                Anterior
              </Button>
              <span>Página {remittancePage}</span>
              <Button
                variant="secondary"
                disabled={remittances.length < REMITTANCE_PAGE_SIZE}
                onClick={() =>
                  setRemittanceOffset((current) => current + REMITTANCE_PAGE_SIZE)
                }
              >
                Siguiente
              </Button>
            </div>
          </>
        )}
      </Card>

      {openModal === 'account' && activeCompanyId ? (
        <TreasuryAccountModal
          companyId={activeCompanyId}
          functionalCurrencyCode={functionalCurrency}
          glAccounts={availableTreasuryGlAccounts}
          onClose={() => setOpenModal(null)}
        />
      ) : null}
      {openModal === 'remittance' && activeCompanyId ? (
        <RemittanceModal
          companyId={activeCompanyId}
          functionalCurrencyCode={functionalCurrency}
          treasuryAccounts={treasuryAccounts}
          counterAccounts={remittanceCounterAccounts}
          onClose={() => setOpenModal(null)}
        />
      ) : null}
      {openModal === 'expense' && activeCompanyId ? (
        <GeneralExpenseModal
          companyId={activeCompanyId}
          treasuryAccounts={treasuryAccounts}
          expenseAccounts={glAccounts.filter((a) => a.isPostable && a.accountType === 'EXPENSE')}
          onClose={() => setOpenModal(null)}
        />
      ) : null}
      {openModal === 'transfer' && activeCompanyId ? (
        <TransferModal
          companyId={activeCompanyId}
          treasuryAccounts={treasuryAccounts}
          onClose={() => setOpenModal(null)}
        />
      ) : null}
    </div>
  )
}


// Explicit setup of real master data; never creates balances or journal entries.
function InitialTreasurySetup({ companyId, currencyCode, onDone }: {
  companyId: string; currencyCode: string; onDone?: () => void
}) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const permissions = new Set(user?.permissions ?? [])
  const canSetup = ['accounting.account:create', 'treasury.account:create', 'accounting.account:read', 'treasury.account:read'].every(p => permissions.has(p))
  const setup = useMutation({
    mutationFn: async () => {
      const existing = await masterDataService.listAccounts(companyId, { includeNonPostable: true })
      const treasury = await treasuryService.listAccounts(companyId)
      const definitions = [
        { code: '1101', name: 'Caja y efectivo', accountType: 'ASSET' },
        { code: '1102', name: 'Bancos', accountType: 'ASSET' },
        { code: '2101', name: 'Préstamos y financiamiento', accountType: 'LIABILITY' },
        { code: '3101', name: 'Aportes de capital', accountType: 'EQUITY' },
        { code: '4101', name: 'Otros ingresos', accountType: 'REVENUE' },
        { code: '5101', name: 'Gastos de materiales', accountType: 'EXPENSE' },
        { code: '5102', name: 'Gastos de mano de obra y servicios', accountType: 'EXPENSE' },
        { code: '5103', name: 'Gastos de transporte', accountType: 'EXPENSE' },
        { code: '5104', name: 'Gastos generales', accountType: 'EXPENSE' },
      ]
      // Detect conflicts before making changes, including non-postable accounts.
      for (const definition of definitions) {
        const found = existing.find(account => account.code === definition.code)
        if (found && (found.accountType !== definition.accountType || !found.isPostable || found.name !== definition.name)) {
          throw new Error('La cuenta ' + definition.code + ' ya tiene otra configuración. Revisa el catálogo contable antes de continuar.')
        }
      }
      for (const definition of definitions) {
        if (!existing.some(account => account.code === definition.code)) {
          existing.push(await masterDataService.createAccount({ companyId, ...definition, isPostable: true }))
        }
      }
      // A general cash ledger is not a named bank account. No funds are assigned.
      if (!treasury.some(account => account.currencyCode === currencyCode)) {
        const cash = existing.find(account => account.code === '1101')!
        if (treasury.some(account => account.glAccountId === cash.id)) {
          throw new Error('Caja y efectivo ya está vinculada a otra moneda. Configura una cuenta específica.')
        }
        await treasuryService.createAccount({ companyId, name: 'Caja general', kind: 'CASH', currencyCode, glAccountId: cash.id })
      }
    },
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['master-data', 'accounts', companyId] }),
        queryClient.invalidateQueries({ queryKey: ['treasury', 'accounts', companyId] }),
        queryClient.invalidateQueries({ queryKey: ['dashboard', 'summary'] }),
      ])
    },
    onSuccess: () => onDone?.(),
  })
  if (!canSetup || !currencyCode) return <Link to="/finanzas/contabilidad">Configurar catálogo contable</Link>
  return <div className="nx-treasury__form">
    <p className="nx-field__hint">Crea las cuentas básicas de activo, patrimonio, ingresos y gastos, y una caja general en {currencyCode} si todavía no existe una cuenta de Tesorería en esa moneda. No crea remesas, gastos ni saldos iniciales.</p>
    {setup.isError ? <p role="alert" className="nx-field__error">{(setup.error as Error).message}</p> : null}
    {setup.isSuccess ? <p role="status">Cuentas básicas configuradas.</p> : null}
    <Button type="button" disabled={setup.isPending || setup.isSuccess} loading={setup.isPending} onClick={() => setup.mutate()}>Configurar cuentas básicas</Button>
  </div>
}

function TreasuryAccountModal({
  companyId,
  functionalCurrencyCode,
  glAccounts,
  onClose,
}: {
  companyId: string
  functionalCurrencyCode: string
  glAccounts: Account[]
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [kind, setKind] = useState<TreasuryAccount['kind']>('BANK')
  const [currencyCode, setCurrencyCode] = useState(functionalCurrencyCode)
  const [glAccountId, setGlAccountId] = useState(glAccounts[0]?.id ?? '')
  const [institution, setInstitution] = useState('')
  const [accountReference, setAccountReference] = useState('')

  const mutation = useMutation({
    mutationFn: () =>
      treasuryService.createAccount({
        companyId,
        name: name.trim(),
        kind,
        currencyCode,
        glAccountId,
        institution: institution.trim() || null,
        accountReference: accountReference.trim() || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['treasury', 'accounts', companyId] })
      onClose()
    },
  })

  if (glAccounts.length === 0) {
    return (
      <Modal open title="Nueva cuenta de Tesorería" onClose={onClose}>
        <EmptyState
          icon="bank"
          title="No hay cuentas contables disponibles"
          description="Crea primero una cuenta contable registrable de tipo Activo, como 1102 Bancos — HNL o 1101 Caja y efectivo. Las cuentas agrupadoras no pueden vincularse a Tesorería."
        />
        <InitialTreasurySetup companyId={companyId} currencyCode={functionalCurrencyCode} onDone={onClose} />
      </Modal>
    )
  }

  return (
    <Modal open title="Nueva cuenta de Tesorería" onClose={onClose}>
      <form
        className="nx-treasury__form"
        onSubmit={(event) => {
          event.preventDefault()
          mutation.mutate()
        }}
      >
        <Input
          name="treasuryAccountName"
          label="Nombre de la cuenta"
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder={kind === 'CASH' ? 'Ej. Caja general' : 'Ej. Banco principal HNL'}
          required
        />
        <Select
          name="treasuryAccountKind"
          label="Tipo de cuenta"
          value={kind}
          onChange={(event) => setKind(event.target.value as TreasuryAccount['kind'])}
          required
        >
          {Object.entries(TREASURY_KIND_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          name="currencyCode"
          label="Moneda"
          value={currencyCode}
          onChange={(event) => setCurrencyCode(event.target.value)}
          required
        >
          <option value="HNL">HNL — Lempira hondureño</option>
          <option value="USD">USD — Dólar estadounidense</option>
        </Select>
        <Select
          name="glAccountId"
          label="Cuenta contable vinculada"
          value={glAccountId}
          onChange={(event) => setGlAccountId(event.target.value)}
          required
        >
          {glAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {account.code} · {account.name}
            </option>
          ))}
        </Select>
        <p className="nx-field__hint">
          Solo aparecen cuentas registrables de tipo Activo que todavía no están vinculadas a otra
          cuenta de Tesorería.
        </p>
        <Input
          name="institution"
          label="Institución"
          value={institution}
          onChange={(event) => setInstitution(event.target.value)}
          placeholder="Opcional, ej. Banco de Occidente"
        />
        <Input
          name="accountReference"
          label="Referencia / número de cuenta"
          value={accountReference}
          onChange={(event) => setAccountReference(event.target.value)}
          placeholder="Opcional"
        />
        {mutation.isError ? (
          <p className="nx-field__error" role="alert">
            {(mutation.error as Error).message}
          </p>
        ) : null}
        <Button
          type="submit"
          loading={mutation.isPending}
          disabled={!name.trim() || !glAccountId || !currencyCode}
        >
          Crear cuenta de Tesorería
        </Button>
      </form>
    </Modal>
  )
}

function ConfirmRemittanceModal({ row, accountName, onClose }: { row: Remittance; accountName: string; onClose: () => void }) {
  const queryClient = useQueryClient()
  const [date, setDate] = useState('')
  const [reference, setReference] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const mutation = useMutation({
    mutationFn: () => treasuryService.confirmRemittance(row.id, { collectionDate: date, collectionReference: reference.trim(), confirmed: true }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['treasury'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard'] })
      queryClient.invalidateQueries({ queryKey: ['project'] })
      onClose()
    },
  })
  return <Modal open title="Confirmar cobro de remesa" onClose={onClose}>
    <form className="nx-treasury__form" onSubmit={event => { event.preventDefault(); if (confirmed) mutation.mutate() }}>
      <p>Esta operación acredita una sola vez la remesa ya registrada. No genera una transferencia bancaria real ni reconoce automáticamente ingreso propio.</p>
      <p><strong>{row.sender}</strong> · {formatMoney(row.originalAmount, row.currencyCode)} · {accountName}</p>
      <Input name="collectionDate" label="Fecha real de cobro" type="date" value={date} max={businessTodayIso()} onChange={event => setDate(event.target.value)} required />
      <Input name="collectionReference" label="Constancia o referencia de recepción" value={reference} onChange={event => setReference(event.target.value)} required />
      <label><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /> Confirmo que el dinero fue recibido en la cuenta indicada y no corresponde a un cobro previamente registrado.</label>
      {mutation.isError ? <p role="alert">{(mutation.error as Error).message}</p> : null}
      <Button type="submit" loading={mutation.isPending} disabled={!confirmed || !date || reference.trim().length < 5}>Contabilizar cobro</Button>
    </form>
  </Modal>
}

function EditRemittanceModal({ row, accounts, onClose }: { row: Remittance; accounts: TreasuryAccount[]; onClose: () => void }) {
  const queryClient = useQueryClient()
  const draft = row.accountingStatus === 'DRAFT'
  const [sender, setSender] = useState(row.sender)
  const [provider, setProvider] = useState(row.provider ?? '')
  const [channel, setChannel] = useState(row.channel ?? '')
  const [reference, setReference] = useState(row.reference ?? '')
  const [notes, setNotes] = useState(row.notes ?? '')
  const [reason, setReason] = useState('')
  const [amount, setAmount] = useState<number | null>(row.originalAmount)
  const [date, setDate] = useState(row.remittanceDate)
  const [accountId, setAccountId] = useState(row.treasuryAccountId)
  const eligible = accounts.filter(account => account.currencyCode === row.currencyCode)
  const mutation = useMutation({
    mutationFn: () => treasuryService.editRemittance(row.id, {
      sender, provider: provider || null, channel: channel || null, reference: reference || null, notes: notes || null, reason,
      ...(draft ? { originalAmount: String(amount ?? 0), remittanceDate: date, treasuryAccountId: accountId } : {}),
    }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['treasury', 'remittances'] })
      queryClient.invalidateQueries({ queryKey: ['treasury', 'accounts'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard', 'summary'] })
      queryClient.invalidateQueries({ queryKey: ['project'] })
      onClose()
    },
  })
  return <Modal open title="Editar remesa" onClose={onClose}>
    <form className="nx-treasury__form" onSubmit={event => { event.preventDefault(); mutation.mutate() }}>
      <p className="nx-field__hint">{draft ? 'La remesa permanece pendiente de conciliación; editarla no acredita dinero.' : 'El asiento contabilizado permanece intacto. Para corregir importe, fecha o cuenta, se requiere un reverso y nuevo registro.'}</p>
      <Input name="sender" label="Remitente" value={sender} disabled={!draft} onChange={event => setSender(event.target.value)} required />
      <Input name="provider" label="Proveedor" value={provider} onChange={event => setProvider(event.target.value)} />
      <Input name="channel" label="Canal / banco pagador" value={channel} onChange={event => setChannel(event.target.value)} />
      <Input name="reference" label="Referencia" value={reference} onChange={event => setReference(event.target.value)} />
      {draft ? <>
        <Select name="accountId" label="Cuenta receptora" value={accountId} onChange={event => setAccountId(event.target.value)} required>
          {!eligible.some(account => account.id === accountId) ? <option value={accountId}>Cuenta histórica — seleccionar cuenta activa</option> : null}
          {eligible.map(account => <option key={account.id} value={account.id}>{accountLabel(account)}</option>)}
        </Select>
        <Input name="date" label="Fecha" type="date" value={date} onChange={event => setDate(event.target.value)} required />
        <MoneyInput label={`Monto (${row.currencyCode})`} value={amount} onChange={setAmount} />
      </> : null}
      <label className="nx-field"><span className="nx-field__label">Notas</span><textarea className="nx-input" value={notes} maxLength={1000} onChange={event => setNotes(event.target.value)} /></label>
      <Input name="reason" label="Motivo de la corrección" value={reason} onChange={event => setReason(event.target.value)} required />
      {mutation.isError ? <p className="nx-field__error">{(mutation.error as Error).message}</p> : null}
      <Button type="submit" loading={mutation.isPending} disabled={reason.trim().length < 5 || !sender.trim() || (draft && (!amount || !date || !eligible.some(account => account.id === accountId)))}>Guardar cambios</Button>
    </form>
  </Modal>
}

function RemittanceModal({
  initialProject,
  companyId,
  functionalCurrencyCode,
  treasuryAccounts,
  counterAccounts,
  onClose,
}: {
  initialProject?: Project
  companyId: string
  functionalCurrencyCode: string
  treasuryAccounts: TreasuryAccount[]
  counterAccounts: Account[]
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [treasuryAccountId, setTreasuryAccountId] = useState(treasuryAccounts[0]?.id ?? '')
  const [originType, setOriginType] = useState<RemittanceOriginType>('CAPITAL_CONTRIBUTION')
  const initialCounter = counterAccounts.find(
    (account) => account.accountType === REMITTANCE_ORIGIN_ACCOUNT_TYPES.CAPITAL_CONTRIBUTION,
  )
  const [counterAccountId, setCounterAccountId] = useState(initialCounter?.id ?? '')
  const [sender, setSender] = useState('')
  const [provider, setProvider] = useState('')
  const [channel, setChannel] = useState('TRANSFER')
  const [reference, setReference] = useState('')
  const [notes, setNotes] = useState('')
  const [remittanceDate, setRemittanceDate] = useState(businessTodayIso())
  const [amount, setAmount] = useState<number | null>(null)
  const [fxRate, setFxRate] = useState(1)

  const effectiveTreasuryAccountId = treasuryAccounts.some(
    (account) => account.id === treasuryAccountId,
  )
    ? treasuryAccountId
    : (treasuryAccounts[0]?.id ?? '')
  const selectedTreasuryAccount = treasuryAccounts.find(
    (account) => account.id === effectiveTreasuryAccountId,
  )
  const selectedCurrency = selectedTreasuryAccount?.currencyCode ?? functionalCurrencyCode
  const eligibleCounterAccounts = useMemo(
    () => counterAccounts.filter(
      (account) => account.accountType === REMITTANCE_ORIGIN_ACCOUNT_TYPES[originType],
    ),
    [counterAccounts, originType],
  )
  const effectiveCounterAccountId = eligibleCounterAccounts.some(
    (account) => account.id === counterAccountId,
  )
    ? counterAccountId
    : (eligibleCounterAccounts[0]?.id ?? '')

  const mutation = useMutation({
    mutationFn: ({
      payload,
      idempotencyKey,
    }: {
      payload: CreateRemittancePayload
      idempotencyKey: string
    }) => treasuryService.createRemittance(payload, idempotencyKey),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['treasury', 'accounts'] })
      queryClient.invalidateQueries({ queryKey: ['treasury', 'remittances'] })
      queryClient.invalidateQueries({ queryKey: ['project'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard', 'summary'] })
      onClose()
    },
  })

  if (treasuryAccounts.length === 0 || counterAccounts.length === 0) {
    return (
      <Modal open title="Registrar remesa" onClose={onClose}>
        <EmptyState
          title="Faltan cuentas para registrar la remesa"
          description="Configura una cuenta de Tesorería y una cuenta registrable de Patrimonio, Pasivo o Ingreso antes de continuar."
        />
        <InitialTreasurySetup companyId={companyId} currencyCode={functionalCurrencyCode} onDone={onClose} />
      </Modal>
    )
  }

  return (
    <Modal open title="Registrar remesa" onClose={onClose}>
      <form
        className="nx-treasury__form"
        onSubmit={(event) => {
          event.preventDefault()
          mutation.mutate({
            payload: {
              companyId,
              attributedProjectId: initialProject?.id ?? null,
              treasuryAccountId: effectiveTreasuryAccountId,
              counterAccountId: effectiveCounterAccountId,
              originType,
              sender: sender.trim(),
              provider: provider || null,
              channel: channel || null,
              reference: reference || null,
              currencyCode: selectedCurrency,
              originalAmount: String(amount ?? 0),
              fxRate: String(selectedCurrency === functionalCurrencyCode ? 1 : fxRate),
              remittanceDate,
              notes: notes || null,
            },
            idempotencyKey: crypto.randomUUID(),
          })
        }}
      >
        <p className="nx-field__hint">
          {initialProject ? `Remesa identificada para ${initialProject.name}. El dinero se recibe en la caja o banco de Tesorería.` : 'Las remesas son entradas de Tesorería. Cobros de clientes se registran en Cuentas por cobrar y movimientos entre bancos en Transferencia entre cuentas.'}
        </p>
        <Select
          name="treasuryAccountId"
          label="Cuenta receptora"
          value={effectiveTreasuryAccountId}
          onChange={(event) => {
            setTreasuryAccountId(event.target.value)
            setFxRate(1)
          }}
          required
        >
          {treasuryAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {accountLabel(account)}
            </option>
          ))}
        </Select>
        <Select
          name="originType"
          label="Origen / naturaleza de la entrada"
          value={originType}
          onChange={(event) => {
            const next = event.target.value as RemittanceOriginType
            setOriginType(next)
            const firstMatching = counterAccounts.find(
              (account) => account.accountType === REMITTANCE_ORIGIN_ACCOUNT_TYPES[next],
            )
            setCounterAccountId(firstMatching?.id ?? '')
          }}
          required
        >
          {Object.entries(REMITTANCE_ORIGIN_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          name="counterAccountId"
          label="Cuenta contable de origen"
          value={effectiveCounterAccountId}
          onChange={(event) => setCounterAccountId(event.target.value)}
          required
        >
          {eligibleCounterAccounts.length === 0 ? (
            <option value="">No hay cuentas compatibles configuradas</option>
          ) : null}
          {eligibleCounterAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {account.code} · {account.name}
            </option>
          ))}
        </Select>
        <label className="nx-field">
          <span className="nx-field__label">Fecha</span>
          <input
            className="nx-input"
            type="date"
            value={remittanceDate}
            onChange={(event) => setRemittanceDate(event.target.value)}
            required
          />
        </label>
        <label className="nx-field">
          <span className="nx-field__label">Documento / referencia</span>
          <input
            className="nx-input"
            value={reference}
            onChange={(event) => setReference(event.target.value)}
            placeholder="Ej. transferencia o comprobante bancario"
          />
        </label>
        <Input
          name="sender"
          label="Remitente"
          value={sender}
          onChange={(event) => setSender(event.target.value)}
          placeholder="Nombre completo de quien envía los fondos"
          maxLength={255}
          required
        />
        <label className="nx-field">
          <span className="nx-field__label">Banco / proveedor del envío</span>
          <input
            className="nx-input"
            value={provider}
            onChange={(event) => setProvider(event.target.value)}
            placeholder="Opcional"
          />
        </label>
        <Select
          name="channel"
          label="Método / canal"
          value={channel}
          onChange={(event) => setChannel(event.target.value)}
        >
          <option value="REMITTANCE">Remesa</option>
          <option value="TRANSFER">Transferencia</option>
          <option value="CASH">Efectivo</option>
          <option value="CHECK">Cheque</option>
          <option value="OTHER">Otro</option>
        </Select>
        <MoneyInput label={`Monto (${selectedCurrency})`} value={amount} onChange={setAmount} />
        {selectedCurrency !== functionalCurrencyCode ? (
          <label className="nx-field">
            <span className="nx-field__label">Tipo de cambio a {functionalCurrencyCode}</span>
            <input
              className="nx-input"
              type="number"
              min="0.000001"
              step="0.000001"
              value={fxRate}
              onChange={(event) => setFxRate(Number(event.target.value))}
              required
            />
          </label>
        ) : null}
        <label className="nx-field">
          <span className="nx-field__label">Notas</span>
          <input
            className="nx-input"
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder="Opcional"
          />
        </label>
        {eligibleCounterAccounts.length === 0 ? (
          <p className="nx-field__error">
            Crea primero una cuenta registrable compatible con la naturaleza seleccionada.
          </p>
        ) : null}
        {mutation.isError ? (
          <p className="nx-field__error">{(mutation.error as Error).message}</p>
        ) : null}
        <Button
          type="submit"
          loading={mutation.isPending}
          disabled={
            !effectiveTreasuryAccountId ||
            !effectiveCounterAccountId ||
            !sender.trim() ||
            !remittanceDate ||
            !amount ||
            amount <= 0 ||
            (selectedCurrency !== functionalCurrencyCode && fxRate <= 0)
          }
        >
          Registrar remesa
        </Button>
      </form>
    </Modal>
  )
}

function GeneralExpenseModal({
  initialProject,
  directDestination = false,
  companyId,
  treasuryAccounts,
  expenseAccounts,
  onClose,
}: {
  initialProject?: Project
  directDestination?: boolean
  companyId: string
  treasuryAccounts: TreasuryAccount[]
  expenseAccounts: { id: string; name: string }[]
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const { activeCompany } = useActiveCompany()
  const submissionRef = useRef<{ payload: string; key: string } | null>(null)
  const [beneficiaryKey, setBeneficiaryKey] = useState('')
  const [beneficiaryType, setBeneficiaryType] = useState('PERSON')
  const [beneficiaryName, setBeneficiaryName] = useState('')
  const [activity, setActivity] = useState('')
  const [operationType, setOperationType] = useState('DIRECT')
  const [paymentMethod, setPaymentMethod] = useState(treasuryAccounts[0]?.kind === 'BANK' ? 'TRANSFER' : 'CASH')
  const [reference, setReference] = useState('')
  const [observations, setObservations] = useState('')
  const [supportType, setSupportType] = useState('')
  const [supportNumber, setSupportNumber] = useState('')
  const [paymentFile, setPaymentFile] = useState<File | null>(null)
  const [postedId, setPostedId] = useState<string | null>(null)
  const [receiptError, setReceiptError] = useState('')
  const [receiptBusy, setReceiptBusy] = useState(false)
  const [uploaded, setUploaded] = useState(false)
  const [generateReceipt, setGenerateReceipt] = useState(true)
  const { user } = useAuth()
  const grants = new Set(user?.permissions ?? [])
  const canVoucher = grants.has('treasury.voucher:read')
  const beneficiaries = useQuery({ queryKey: ['treasury','beneficiaries',companyId], queryFn: () => voucherService.listBeneficiaries(companyId), enabled: canVoucher })
  const beneficiaryOptions = Array.isArray(beneficiaries.data) ? beneficiaries.data : []
  const selectedBeneficiary = beneficiaryOptions.find(b => b.beneficiaryType + ':' + b.id === beneficiaryKey)
  const actualName = selectedBeneficiary?.name || (beneficiaryType === 'CONSUMER' ? beneficiaryName.trim() || 'Consumidor final (comercio no identificado)' : beneficiaryName.trim())
  const [scope, setScope] = useState<'GENERAL' | 'PROJECT'>(initialProject ? 'PROJECT' : 'GENERAL')
  const [projectId, setProjectId] = useState(initialProject?.id ?? '')
  const [treasuryAccountId, setTreasuryAccountId] = useState(treasuryAccounts[0]?.id ?? '')
  const [expenseAccountId, setExpenseAccountId] = useState(expenseAccounts[0]?.id ?? '')
  const [category, setCategory] = useState('administracion')
  const [description, setDescription] = useState('')
  const [expenseDate, setExpenseDate] = useState(businessTodayIso())
  const [amount, setAmount] = useState<number | null>(null)
  // ORDEN MAESTRA §21 — guard contractual.
  const [contractGuardMessage, setContractGuardMessage] = useState<string | null>(null)
  const [acknowledgeContractGuard, setAcknowledgeContractGuard] = useState(false)
  const [contractGuardReason, setContractGuardReason] = useState('')

  function resetContractGuard() {
    setContractGuardMessage(null)
    setAcknowledgeContractGuard(false)
    setContractGuardReason('')
  }

  const projectsQuery = useQuery({
    queryKey: ['projects', companyId],
    queryFn: () => projectService.list(companyId),
  })
  const projects = Array.isArray(projectsQuery.data) ? projectsQuery.data : []
  const selectedTreasuryAccount = treasuryAccounts.find((account) => account.id === treasuryAccountId)
  const selectedCurrency = selectedTreasuryAccount?.currencyCode
  const destination = projects.find(project => project.id === projectId)
  const referenceRequired = ['TRANSFER','DEPOSIT','CHECK','CARD'].includes(paymentMethod)
  const methodCompatible = paymentMethod === 'CASH' ? selectedTreasuryAccount?.kind === 'CASH' : referenceRequired ? selectedTreasuryAccount?.kind === 'BANK' : true
  async function prepareReceipt(documentId: string, downloadPdf = true) {
    setReceiptBusy(true); setReceiptError('')
    try {
      if (paymentFile && !uploaded) {
        await documentService.uploadEvidence(companyId, paymentFile, 'PAYMENT_PROOF', 'ACCOUNTING_DOCUMENT', documentId)
        setUploaded(true)
      }
      if (downloadPdf && canVoucher) {
        const blob = await voucherService.download(documentId, {})
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a'); a.href = url; a.download = 'S4P-Comprobante.pdf'; a.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 30000)
      }
    } catch (error) { setReceiptError(error instanceof Error ? error.message : 'No se pudo preparar el comprobante.') }
    finally { setReceiptBusy(false) }
  }
  const compatibleCurrency = scope !== 'PROJECT' || !destination?.currencyCode || destination.currencyCode === selectedCurrency

  const mutation = useMutation({
    mutationFn: ({
      payload,
      idempotencyKey,
    }: {
      payload: CreateGeneralExpensePayload
      idempotencyKey: string
    }) => treasuryService.createGeneralExpense(payload, idempotencyKey),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ['treasury', 'accounts'] })
      queryClient.invalidateQueries({ queryKey: ['project'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard', 'summary'] })
      setPostedId(saved.accountingDocumentId)
      if (generateReceipt && canVoucher) void prepareReceipt(saved.accountingDocumentId)
      else if (paymentFile) void prepareReceipt(saved.accountingDocumentId, false)
    },
    onError: (error: unknown) => {
      if (error instanceof ApiError && error.code === 'NXR-CONTRACT-GUARD-001') {
        setContractGuardMessage(error.message)
      }
    },
  })

  if (postedId) return <Modal open title="Pago contabilizado" onClose={onClose}>
    <p role="status">El pago se registró correctamente. No vuelvas a contabilizarlo.</p>
    {receiptError ? <p role="alert">{receiptError}</p> : null}
    {!uploaded ? <label className="nx-field">Adjuntar evidencia al pago ya registrado<input type="file" accept="application/pdf,image/*" onChange={e => setPaymentFile(e.target.files?.[0] ?? null)} /></label> : <p>Evidencia adjunta.</p>}
    <Button type="button" loading={receiptBusy} disabled={receiptBusy || (!canVoucher && !paymentFile)} onClick={() => void prepareReceipt(postedId)}>Preparar comprobante / evidencia</Button>
    <Button variant="secondary" onClick={onClose}>Finalizar</Button>
  </Modal>
  if (expenseAccounts.length === 0 || treasuryAccounts.length === 0) {
    return (
      <Modal open title="Registrar salida / gasto" onClose={onClose}>
        <EmptyState title="Falta una caja/banco o una cuenta de gasto" description="Primero configura una cuenta pagadora en la moneda del proyecto y una cuenta de gasto. Después podrás registrar el movimiento aquí." />
        <InitialTreasurySetup companyId={companyId} currencyCode={initialProject?.currencyCode || activeCompany?.functionalCurrencyCode || ''} onDone={onClose} />
        <Link to="/finanzas/tesoreria">Configurar cuentas en Tesorería</Link>
      </Modal>
    )
  }

  return (
    <Modal open title="Registrar salida / gasto" onClose={onClose}>
      <form
        className="nx-treasury__form"
        onSubmit={(event) => {
          event.preventDefault()
          if (mutation.isPending) return
          const payload: CreateGeneralExpensePayload = {
              companyId,
              treasuryAccountId,
              expenseAccountId,
              scope,
              projectId: scope === 'PROJECT' ? projectId : null,
              category,
              amount: String(amount ?? 0),
              currencyCode: selectedCurrency as string,
              expenseDate,
              description,
              paymentDetails: { beneficiaryType: selectedBeneficiary?.beneficiaryType ?? beneficiaryType, beneficiaryId: selectedBeneficiary?.id, beneficiaryName: actualName, activity: activity.trim() || undefined, operationType, paymentMethod, reference: reference.trim() || undefined, observations: observations.trim() || undefined, supportType: supportType || undefined, supportNumber: supportNumber.trim() || undefined },
              ...(contractGuardMessage && acknowledgeContractGuard
                ? {
                    acknowledgeContractualConflict: true,
                    contractualConflictReason: contractGuardReason.trim(),
                  }
                : {}),
          }
          const serialized = JSON.stringify(payload)
          if (submissionRef.current?.payload !== serialized) submissionRef.current = { payload: serialized, key: crypto.randomUUID() }
          mutation.mutate({ payload, idempotencyKey: submissionRef.current.key })
        }}
      >
        {(initialProject || directDestination) ? (
          <Select name="projectId" label="Destino del gasto" value={scope === 'PROJECT' ? projectId : ''}
            onChange={event => {
              const next = event.target.value
              setScope(next ? 'PROJECT' : 'GENERAL')
              setProjectId(next)
              resetContractGuard()
            }}>
            <option value="">Otros gastos · sin proyecto</option>
            {projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
          </Select>
        ) : <>
          <Select name="expenseScope" label="Alcance del gasto" value={scope}
            onChange={event => {
              const next = event.target.value as 'GENERAL' | 'PROJECT'
              setScope(next)
              if (next !== 'PROJECT') setProjectId('')
              resetContractGuard()
            }} required>
            <option value="GENERAL">General — Sin proyecto</option>
            <option value="PROJECT">Proyecto — Atribuible a una obra</option>
          </Select>
          {scope === 'PROJECT' ? <Select name="projectId" label="Proyecto" value={projectId}
            onChange={event => { setProjectId(event.target.value); resetContractGuard() }} required>
            <option value="">Selecciona un proyecto…</option>
            {projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
          </Select> : null}
        </>}
        {projectsQuery.isError ? <p role="alert">No se pudieron cargar los destinos. <Button type="button" onClick={() => projectsQuery.refetch()}>Reintentar</Button></p> : null}
        <Select label="Tipo de operación" value={operationType} onChange={e => setOperationType(e.target.value)}>
          <option value="DIRECT">Compra / pago directo</option><option value="PARTIAL">Pago parcial no contractual</option><option value="FINAL">Liquidación no contractual</option>
        </Select>
        <p className="nx-field__hint">Para anticipos a proveedores, activos o cuotas de contratos, usa el flujo correspondiente en Contratos y pagos.</p>
        {canVoucher ? <><Select label="Beneficiario registrado" value={beneficiaryKey} onChange={e => setBeneficiaryKey(e.target.value)}>
          <option value="">Seleccionar o indicar beneficiario ocasional</option>
          {beneficiaryOptions.map(b => <option key={b.beneficiaryType + ':' + b.id} value={b.beneficiaryType + ':' + b.id}>{b.name} · {b.beneficiaryType}</option>)}
        </Select><BeneficiaryQuickCreate companyId={companyId} onCreated={setBeneficiaryKey} /></> : null}
        {!beneficiaryKey ? <>
          <Select label="Tipo de beneficiario" value={beneficiaryType} onChange={e => setBeneficiaryType(e.target.value)}>
            <option value="PERSON">Persona natural</option><option value="BUSINESS">Empresa / comercio</option><option value="CONSUMER">Compra de consumidor final</option>
          </Select>
          <Input label="Nombre del beneficiario / comercio" value={beneficiaryName} required={beneficiaryType !== 'CONSUMER'} maxLength={255} onChange={e => setBeneficiaryName(e.target.value)} />
        </> : null}
        <Input label="Actividad / servicio (opcional)" value={activity} maxLength={100} onChange={e => setActivity(e.target.value)} placeholder="Herrero, soldador, técnico, gasolinera…" />
        <Select label="Método de pago" value={paymentMethod} onChange={e => setPaymentMethod(e.target.value)}>
          <option value="CASH">Efectivo</option><option value="TRANSFER">Transferencia</option><option value="DEPOSIT">Depósito</option><option value="CHECK">Cheque</option><option value="CARD">Tarjeta</option><option value="OTHER">Otro</option>
        </Select>
        <Input label="Referencia del pago" value={reference} required={referenceRequired} maxLength={120} onChange={e => setReference(e.target.value)} />
        <Select
          name="treasuryAccountId"
          label="Cuenta pagadora"
          value={treasuryAccountId}
          onChange={(event) => setTreasuryAccountId(event.target.value)}
          required
        >
          {treasuryAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {accountLabel(account)}
            </option>
          ))}
        </Select>
        {!methodCompatible ? <p role="alert">La cuenta pagadora debe corresponder al método de pago.</p> : null}
        {!compatibleCurrency ? <p role="alert">Selecciona una cuenta pagadora en la moneda del destino.</p> : null}
        <Select
          name="expenseAccountId"
          label="Cuenta de gasto"
          value={expenseAccountId}
          onChange={(event) => setExpenseAccountId(event.target.value)}
          required
        >
          {expenseAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {account.name}
            </option>
          ))}
        </Select>
        <Select
          name="category"
          label="Categoría"
          value={category}
          onChange={(event) => setCategory(event.target.value)}
          required
        >
          <option value="combustible">Combustible / gasolina</option>
          <option value="alimentacion">Alimentación / comida</option>
          <option value="suministros_servicios">Suministros y servicios</option>
          <option value="materiales">Materiales / compras generales</option>
          <option value="mano_de_obra">Mano de obra</option>
          <option value="honorarios">Honorarios / servicios personales</option>
          <option value="transporte">Transporte</option>
          <option value="herramientas">Herramientas</option>
          <option value="administracion">Administración</option>
          <option value="otros">Otros gastos</option>
        </Select>
        <label className="nx-field">
          <span className="nx-field__label">Fecha</span>
          <input
            className="nx-input"
            type="date"
            value={expenseDate}
            onChange={(event) => setExpenseDate(event.target.value)}
            required
          />
        </label>
        <label className="nx-field">
          <span className="nx-field__label">Descripción</span>
          <input
            className="nx-input"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            required
          />
        </label>
        <MoneyInput
          label={`Monto (${selectedCurrency})`}
          value={amount}
          onChange={(next) => {
            setAmount(next)
            resetContractGuard()
          }}
        />
        <p className="nx-field__hint">
          Retiros de socios, préstamos y reembolsos no deben clasificarse automáticamente como gasto: usa el flujo y la cuenta contable que corresponda a su naturaleza.
        </p>
        <Select label="Documento del proveedor" value={supportType} onChange={e => setSupportType(e.target.value)}>
          <option value="">Sin documento informado</option><option value="INVOICE">Factura</option><option value="RECEIPT">Recibo</option><option value="OTHER">Otro respaldo</option>
        </Select>
        {supportType ? <Input label="Número de factura / recibo" value={supportNumber} maxLength={100} onChange={e => setSupportNumber(e.target.value)} /> : null}
        <Input label="Observaciones (opcional)" value={observations} maxLength={500} onChange={e => setObservations(e.target.value)} />
        <label className="nx-field">Evidencia del pago (PDF o imagen)<input type="file" accept="application/pdf,image/*" onChange={e => setPaymentFile(e.target.files?.[0] ?? null)} /></label>
        {canVoucher ? <label><input type="checkbox" checked={generateReceipt} onChange={e => setGenerateReceipt(e.target.checked)} /> Generar comprobante PDF al contabilizar</label> : null}
        {referenceRequired && !paymentFile ? <p className="nx-field__hint">El comprobante bancario podrá adjuntarse después; la emisión del PDF puede requerir evidencia.</p> : null}
        {contractGuardMessage ? (
          <div className="nx-field" role="alert" style={{ borderLeft: '3px solid var(--nx-color-warning, #b26a00)', paddingLeft: 12 }}>
            <p className="nx-field__label">Este gasto parece corresponder a un contrato</p>
            <p className="nx-field__hint">{contractGuardMessage}</p>
            <label className="nx-field__checkbox" style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
              <input
                type="checkbox"
                checked={acknowledgeContractGuard}
                onChange={(event) => setAcknowledgeContractGuard(event.target.checked)}
              />
              <span>Confirmo que este gasto NO es el pago de esa cuota contractual.</span>
            </label>
            {acknowledgeContractGuard ? (
              <label className="nx-field">
                <span className="nx-field__label">Motivo (obligatorio)</span>
                <input
                  className="nx-input"
                  value={contractGuardReason}
                  onChange={(event) => setContractGuardReason(event.target.value)}
                  placeholder="Por qué este gasto no pasa por el contrato"
                  required
                />
              </label>
            ) : null}
          </div>
        ) : null}
        {mutation.isError && !contractGuardMessage ? (
          mutation.error instanceof ApiError && mutation.error.status === 428 ? <div role="alert" className="nx-field">
            <p className="nx-field__error">Autoriza la operación para registrar el gasto. Tus datos siguen en este formulario.</p>
            <Button type="button" variant="secondary" onClick={() => window.dispatchEvent(new CustomEvent('nexora:edit-access-required'))}>Desbloquear edición</Button>
            <p className="nx-field__hint">Después de desbloquear, vuelve a pulsar Registrar salida.</p>
          </div> : <p role="alert" className="nx-field__error">{(mutation.error as Error).message}</p>
        ) : null}
        <Button
          type="submit"
          loading={mutation.isPending}
          disabled={
            !amount ||
            amount <= 0 ||
            !description.trim() ||
            !actualName || (Boolean(beneficiaryKey) && !selectedBeneficiary) ||
            !methodCompatible || (referenceRequired && !reference.trim()) ||
            !expenseDate ||
            !treasuryAccountId ||
            !selectedCurrency ||
            !expenseAccountId ||
            (scope === 'PROJECT' && (!destination || projectsQuery.isError || !compatibleCurrency)) ||
            (Boolean(contractGuardMessage) &&
              (!acknowledgeContractGuard || !contractGuardReason.trim()))
          }
        >
          {contractGuardMessage ? 'Registrar de todas formas' : 'Registrar salida'}
        </Button>
      </form>
    </Modal>
  )
}

function TransferModal({
  companyId,
  treasuryAccounts,
  onClose,
}: {
  companyId: string
  treasuryAccounts: TreasuryAccount[]
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [sourceId, setSourceId] = useState(treasuryAccounts[0]?.id ?? '')
  const [destinationId, setDestinationId] = useState(
    treasuryAccounts[1]?.id ?? treasuryAccounts[0]?.id ?? '',
  )
  const [amount, setAmount] = useState<number | null>(null)

  const source = treasuryAccounts.find((a) => a.id === sourceId)

  const mutation = useMutation({
    mutationFn: ({
      payload,
      idempotencyKey,
    }: {
      payload: CreateTransferPayload
      idempotencyKey: string
    }) => treasuryService.createTransfer(payload, idempotencyKey),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['treasury', 'accounts'] })
      onClose()
    },
  })

  return (
    <Modal open title="Transferencia entre cuentas de tesorería" onClose={onClose}>
      <form
        className="nx-treasury__form"
        onSubmit={(event) => {
          event.preventDefault()
          mutation.mutate({
            payload: {
              companyId,
              sourceTreasuryAccountId: sourceId,
              destinationTreasuryAccountId: destinationId,
              amount: String(amount ?? 0),
              currencyCode: source?.currencyCode as string,
              transferDate: businessTodayIso(),
            },
            idempotencyKey: crypto.randomUUID(),
          })
        }}
      >
        <Select
          name="sourceId"
          label="Origen"
          value={sourceId}
          onChange={(e) => setSourceId(e.target.value)}
        >
          {treasuryAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {account.name}
            </option>
          ))}
        </Select>
        <Select
          name="destinationId"
          label="Destino"
          value={destinationId}
          onChange={(e) => setDestinationId(e.target.value)}
        >
          {treasuryAccounts.map((account) => (
            <option key={account.id} value={account.id}>
              {account.name}
            </option>
          ))}
        </Select>
        <MoneyInput label="Monto" value={amount} onChange={setAmount} />
        {mutation.isError ? (
          <p className="nx-field__error">{(mutation.error as Error).message}</p>
        ) : null}
        <Button
          type="submit"
          loading={mutation.isPending}
          disabled={!amount || !source || sourceId === destinationId}
        >
          Transferir
        </Button>
      </form>
    </Modal>
  )
}

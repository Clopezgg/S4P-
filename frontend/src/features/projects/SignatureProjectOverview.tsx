import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Badge, Button, Icon } from '../../design-system'
import { useAuth } from '../auth/auth-context'
import { projectService } from '../../services/projectService'
import { documentService } from '../../services/documentService'
import { contractPaymentService } from '../../services/contractPaymentService'
import type { Project, ProjectFinancialSummary } from '../../types/project'
import type { Document } from '../../types/document'
import { formatMoney } from '../../utils/currency'

function AuthorizedDocumentPreview({ evidenceId, title }: { evidenceId: string; title: string }) {
  const [preview, setPreview] = useState<{ url: string; mime: string } | null>(null)
  const [state, setState] = useState<'idle' | 'loading' | 'unsupported' | 'error'>('idle')
  useEffect(() => {
    if (state !== 'loading') return
    let disposed = false
    let objectUrl: string | undefined
    void documentService.downloadEvidence(evidenceId).then(({ blob }) => {
      if (disposed) return
      const mime = blob.type.toLowerCase().split(';')[0]
      // Never render uploaded HTML, SVG, script or unknown content in the app.
      if (!['application/pdf', 'image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(mime)) {
        setState('unsupported')
        return
      }
      objectUrl = URL.createObjectURL(blob)
      setPreview({ url: objectUrl, mime })
    }).catch(() => { if (!disposed) setState('error') })
    return () => { disposed = true; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [evidenceId, state])
  if (preview) return preview.mime === 'application/pdf'
    ? <iframe className="nx-signature-file-preview" src={preview.url} title={'Vista previa: ' + title} sandbox="" />
    : <img className="nx-signature-file-preview" src={preview.url} alt={title} />
  return <div>
    {state === 'loading' ? <p role="status">Abriendo documento…</p> : state === 'unsupported' ? <p>Formato sin vista previa segura. Utiliza Descargar.</p> : state === 'error' ? <p role="alert">No se pudo abrir el documento.</p> : null}
    {state !== 'loading' && state !== 'unsupported' ? <Button variant="secondary" onClick={() => setState('loading')}>Ver documento</Button> : null}
  </div>
}

function Progress({ label, value, description }: { label: string; value: number | null; description: string }) {
  const valid = value !== null && Number.isFinite(value)
  return <div className="nx-signature-progress">
    <span>{label}</span><strong>{valid ? value!.toFixed(1) + ' %' : '—'}</strong>
    {valid ? <progress max={100} value={Math.max(0, Math.min(100, value!))} aria-label={label} /> : null}
    <small>{description}</small>
  </div>
}

export function SignatureProjectOverview({ project, summary, currency, managerName, locationText, onActivate }: {
  project: Project; summary?: ProjectFinancialSummary; currency: string; managerName: string; locationText: string; onActivate: () => void
}) {
  const { user } = useAuth()
  const permissions = new Set(user?.permissions ?? [])
  const canPlan = permissions.has('project.planning:read')
  const canDocuments = permissions.has('document.document:read')
  const canLedger = permissions.has('contract.payment_schedule:read')
  const canEvidence = permissions.has('document.evidence:read')
  const [selected, setSelected] = useState<Document | null>(null)
  const [downloadError, setDownloadError] = useState(false)
  const milestones = useQuery({ queryKey: ['projects', project.id, 'milestones'], queryFn: () => projectService.listMilestones(project.id), enabled: canPlan })
  const documents = useQuery({ queryKey: ['signature', 'documents', project.companyId, project.id], queryFn: () => documentService.list(project.companyId, project.id), enabled: canDocuments })
  const ledger = useQuery({ queryKey: ['contract-payment-ledger', project.companyId], queryFn: () => contractPaymentService.ledger(project.companyId), enabled: canLedger })
  const entries = (ledger.data?.entries ?? []).filter(e => e.projectId === project.id && e.currencyCode === currency)
  const allocations = entries.flatMap(e => e.allocations.map((row, i) => ({ ...row, key: e.scheduleId + ':' + i, party: e.supplierLegalName }))).sort((a,b) => b.paymentDate.localeCompare(a.paymentDate))
  const files = (documents.data ?? []).filter(d => d.projectId === project.id && d.companyId === project.companyId && d.status === 'ACTIVE')
  const activeDoc = selected && files.find(d => d.id === selected.id)
  const total = summary ? Number(summary.executionContractValue) : 0
  const paid = summary ? Number(summary.executionContractPaid) : 0
  const progress = summary && total > 0 && Number.isFinite(paid / total) ? paid / total * 100 : null
  const cash = (v: string | null | undefined) => v == null ? '—' : formatMoney(v, currency)
  async function download(doc: Document) {
    if (!doc.currentVersion || !canEvidence) return
    setDownloadError(false)
    try {
      const { blob, filename } = await documentService.downloadEvidence(doc.currentVersion.evidenceId)
      const url = URL.createObjectURL(blob)
      const link = window.document.createElement('a')
      link.href = url; link.download = filename ?? doc.title; link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch { setDownloadError(true) }
  }
  return <div className="nx-signature-dossier">
    <div className="nx-signature-dossier__main">
      <div className="nx-signature-progress-row">
        <Progress label="Avance financiero contractual" value={progress} description={summary ? cash(summary.executionContractPaid) + ' de ' + cash(summary.executionContractValue) : 'Información no disponible'} />
        <Progress label="Avance físico de obra" value={summary?.progressPercent == null ? null : Number(summary.progressPercent)} description="Avance físico registrado, independiente de los pagos" />
      </div>
      <div className="nx-signature-dossier__grid">
        {canPlan ? <section className="nx-signature-panel">
          <header><h2>Hitos del proyecto</h2><Link to="/proyectos/planeacion" onClick={onActivate}>Ver todos</Link></header>
          {milestones.isPending ? <p>Cargando hitos…</p> : milestones.isError ? <p role="alert">No se pudieron consultar los hitos.</p> : (milestones.data ?? []).length === 0 ? <p>Sin hitos registrados.</p> : <ol className="nx-signature-timeline">{[...(milestones.data ?? [])].sort((a,b) => a.dueDate.localeCompare(b.dueDate)).slice(0,6).map(m => <li key={m.id} className={m.status === 'ACHIEVED' ? 'is-achieved' : ''}><span className="nx-signature-timeline__dot" aria-hidden="true" /><div><strong>{m.name}</strong><small>{m.status === 'ACHIEVED' ? 'Completado' : m.status === 'MISSED' ? 'Vencido' : m.status === 'CANCELLED' ? 'Cancelado' : 'Planificado'}</small></div><time>{m.achievedDate ?? m.dueDate}</time></li>)}</ol>}
        </section> : null}
        {canLedger ? <section className="nx-signature-panel">
          <header><h2>Pagos del contrato</h2><Link to="/finanzas/libro-contractual" onClick={onActivate}>Ver libro</Link></header>
          {ledger.isPending ? <p>Cargando aplicaciones…</p> : ledger.isError ? <p role="alert">No se pudo consultar el libro contractual.</p> : !allocations.length ? <p>Sin aplicaciones contractuales en {currency}.</p> : <div className="nx-signature-table-scroll"><table><thead><tr><th>Fecha</th><th>Beneficiario / período</th><th>Importe aplicado</th></tr></thead><tbody>{allocations.slice(0,7).map(row => <tr key={row.key}><td>{row.paymentDate}</td><td>{row.party ?? 'Sin nombre'}<small>{row.installmentPeriodLabel}{row.reversed ? ' · Revertido' : ''}</small></td><td>{cash(row.amountApplied)}</td></tr>)}</tbody></table></div>}
          <small>Aplicaciones a cuotas; un pago puede distribuirse en varias.</small>
        </section> : null}
        {canDocuments ? <section className="nx-signature-panel">
          <header><h2>Documentos principales</h2><Link to="/control/documentos" onClick={onActivate}>Ver todos</Link></header>
          {documents.isPending ? <p>Cargando documentos…</p> : documents.isError ? <p role="alert">No se pudieron consultar los documentos.</p> : !files.length ? <p>Sin documentos vinculados.</p> : <div className="nx-signature-document-list">{files.slice(0,6).map(doc => <button type="button" key={doc.id} aria-pressed={activeDoc?.id === doc.id} onClick={() => {setSelected(doc);setDownloadError(false)}}><Icon name="file" /><span><strong>{doc.title}</strong><small>{doc.currentVersion ? 'Versión ' + doc.currentVersion.versionNumber : 'Sin versión'}</small></span><span>›</span></button>)}</div>}
        </section> : null}
        {canLedger ? <section className="nx-signature-panel"><header><h2>Actividad contractual</h2></header>{ledger.isError ? <p>No disponible.</p> : !allocations.length ? <p>Sin actividad disponible.</p> : <ol className="nx-signature-timeline">{allocations.slice(0,4).map(row => <li key={row.key}><span className="nx-signature-timeline__dot" aria-hidden="true"/><div><strong>{row.reversed ? 'Aplicación revertida' : 'Aplicación contractual'}</strong><small>{row.party ?? 'Beneficiario no disponible'} · {cash(row.amountApplied)}</small></div><time>{row.paymentDate}</time></li>)}</ol>}</section> : null}
      </div>
    </div>
    <aside className="nx-signature-inspector" aria-label="Información vinculada">
      {canLedger ? <section className="nx-signature-panel"><header><h2>Contratos de ejecución</h2></header>{ledger.isError ? <p>No disponible.</p> : entries.slice(0,3).map(e => <div className="nx-signature-related" key={e.scheduleId}><strong>{e.supplierLegalName ?? e.contractNumber}</strong><small>{e.contractNumber} · {cash(e.contractValue)}</small></div>)}<dl><div><dt>Valor contratado</dt><dd>{cash(summary?.executionContractValue)}</dd></div><div><dt>Moneda</dt><dd>{currency}</dd></div></dl><Link to="/finanzas/libro-contractual" onClick={onActivate}>Abrir libro contractual</Link></section> : null}
      <section className="nx-signature-panel"><header><h2>Pagos del proyecto</h2></header><dl><div><dt>Total contractual pagado</dt><dd>{cash(summary?.executionContractPaid)}</dd></div><div><dt>Saldo contractual</dt><dd>{cash(summary?.executionContractBalance)}</dd></div><div><dt>Costo real contable</dt><dd>{cash(summary?.actualCost)}</dd></div></dl>{canLedger ? <Link className="nx-signature-action" to="/finanzas/libro-contractual" onClick={onActivate}>Gestionar pagos</Link> : null}</section>
      <section className="nx-signature-panel"><header><h2>Responsable y ubicación</h2></header><strong>{managerName}</strong><p>{locationText}</p><small>{project.code ?? 'Sin código'}</small></section>
      {activeDoc ? <section className="nx-signature-panel"><header><h2>Documento</h2><button type="button" className="nx-signature-dismiss" aria-label="Cerrar documento" onClick={() => setSelected(null)}>×</button></header><div className="nx-signature-paper"><Icon name="file"/><strong>{activeDoc.title}</strong><small>{activeDoc.description ?? activeDoc.category}</small></div><dl><div><dt>Estado</dt><dd><Badge>{activeDoc.status === 'ACTIVE' ? 'Activo' : 'Archivado'}</Badge></dd></div><div><dt>Versión</dt><dd>{activeDoc.currentVersion?.versionNumber ?? '—'}</dd></div></dl>{activeDoc.currentVersion && canEvidence ? <><AuthorizedDocumentPreview key={activeDoc.currentVersion.evidenceId} evidenceId={activeDoc.currentVersion.evidenceId} title={activeDoc.title} /><Button variant="secondary" onClick={() => void download(activeDoc)}>Descargar documento</Button></> : null}{downloadError ? <p role="alert">No se pudo descargar el documento.</p> : null}</section> : null}
    </aside>
  </div>
}

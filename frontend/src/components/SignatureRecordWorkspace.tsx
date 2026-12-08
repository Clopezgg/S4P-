import type { ReactNode } from 'react'
export function SignatureRecordWorkspace({ children, title, selected, onClose }: { children: ReactNode; title: string; selected?: ReactNode; onClose: () => void }) {
  return <div className="nx-signature-record-workspace">
    <div className="nx-signature-record-workspace__main">{children}</div>
    <aside className="nx-signature-record-workspace__inspector" aria-label={title}>
      <header><h2>{title}</h2>{selected ? <button type="button" className="nx-signature-dismiss" aria-label="Cerrar inspector" onClick={onClose}>×</button> : null}</header>
      {selected ?? <p>Selecciona un registro para consultar su expediente sin salir del listado.</p>}
    </aside>
  </div>
}
export function SignatureFacts({ items }: { items: { label: string; value: ReactNode }[] }) {
  return <dl className="nx-signature-facts">{items.map(item => <div key={item.label}><dt>{item.label}</dt><dd>{item.value ?? '—'}</dd></div>)}</dl>
}

import { useEffect, useState } from 'react'
import { Button } from '../design-system'
import { documentService } from '../services/documentService'

export function AuthorizedDocumentPreview({ evidenceId, title }: { evidenceId: string; title: string }) {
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


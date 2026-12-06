import { useEffect, useEffectEvent, useId, useRef, type ReactNode } from 'react'

import { createPortal } from 'react-dom'

interface ModalProps {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
  /** `wide` da más ancho para tablas financieras (§44). */
  size?: 'default' | 'wide'
  priority?: boolean
}

export function Modal({ open, title, onClose, children, size = 'default', priority = false }: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const closeDialog = useEffectEvent(onClose)
  const titleId = useId()
  const descriptionId = useId()

  useEffect(() => {
    if (!open) return
    const previouslyFocused = document.activeElement as HTMLElement | null
    const dialog = dialogRef.current
    const focusableSelector = 'button:not(:disabled), [href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    const focusable = () => Array.from(dialog?.querySelectorAll<HTMLElement>(focusableSelector) ?? [])
    focusable()[0]?.focus({ preventScroll: true })

    const onKeyDown = (event: KeyboardEvent) => {
      const overlays = Array.from(document.querySelectorAll<HTMLElement>('[data-nx-modal-overlay]'))
      const priorities = overlays.filter(item => item.dataset.nxModalOverlay === 'priority')
      const stack = priorities.length ? priorities : overlays
      if (stack[stack.length - 1] !== dialog?.parentElement) return
      if (event.key === 'Escape') {
        event.preventDefault()
        closeDialog()
        return
      }
      if (event.key !== 'Tab') return
      const items = focusable()
      if (items.length === 0) {
        event.preventDefault()
        dialog?.focus()
        return
      }
      const first = items[0]
      const last = items[items.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      previouslyFocused?.focus({ preventScroll: true })
    }
  }, [open])

  if (!open) return null
  return createPortal(
    <div
      className="nx-modal__overlay"
      data-nx-modal-overlay={priority ? 'priority' : 'normal'}
      role="presentation"
      onClick={onClose}
      style={{ padding: '16px', overflowY: 'auto', boxSizing: 'border-box', ...(priority ? { zIndex: 1000 } : {}) }}
    >
      <div
        ref={dialogRef}
        className="nx-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        style={{
          maxHeight: 'calc(100dvh - 32px)',
          display: 'flex',
          flexDirection: 'column',
          minHeight: 0,
          overflow: 'hidden',
          boxSizing: 'border-box',
          ...(size === 'wide' ? { width: 'min(1040px, 100%)', maxWidth: 'min(1040px, 100%)' } : {}),
        }}
      >
        <div className="nx-modal__header" style={{ flexShrink: 0 }}>
          <h2 className="nx-modal__title" id={titleId}>{title}</h2>
          <button className="nx-modal__close" onClick={onClose} aria-label="Cerrar">
            ✕
          </button>
        </div>
        <div className="nx-modal__body" id={descriptionId} style={{ minHeight: 0, overflowY: 'auto', overscrollBehavior: 'contain' }}>{children}</div>
      </div>
    </div>, document.body
  )
}

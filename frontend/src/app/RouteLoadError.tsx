/** Do not show stack traces or silently resubmit financial operations. */
export function RouteLoadError() {
  return (
    <main role="alert" style={{ maxWidth: 560, margin: '48px auto', padding: 24 }}>
      <h1>No se pudo cargar esta pantalla</h1>
      <p>Puede tratarse de una actualización o un problema de conexión. Recarga la página y verifica el estado de cualquier operación antes de repetirla.</p>
      <button type="button" onClick={() => window.location.reload()}>Recargar pantalla</button>
    </main>
  )
}

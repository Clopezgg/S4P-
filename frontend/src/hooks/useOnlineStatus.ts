import { useEffect, useState } from 'react'

function currentStatus() {
  return typeof navigator === 'undefined' ? true : navigator.onLine
}

/** Reactive connectivity hint. The backend remains authoritative after reconnect. */
export function useOnlineStatus() {
  const [online, setOnline] = useState(currentStatus)

  useEffect(() => {
    const markOnline = () => setOnline(true)
    const markOffline = () => setOnline(false)
    window.addEventListener('online', markOnline)
    window.addEventListener('offline', markOffline)
    return () => {
      window.removeEventListener('online', markOnline)
      window.removeEventListener('offline', markOffline)
    }
  }, [])

  return online
}

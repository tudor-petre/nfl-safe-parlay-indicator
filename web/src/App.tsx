import { useEffect, useState } from 'react'

export default function App() {
  const [status, setStatus] = useState('checking API…')
  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => setStatus(d.status))
      .catch((e) => setStatus(`API error: ${e}`))
  }, [])
  return (
    <main className="p-4 font-sans">
      <h1 className="text-xl font-semibold">NFL Safe Parlay Indicator</h1>
      <p>API: {status}</p>
    </main>
  )
}

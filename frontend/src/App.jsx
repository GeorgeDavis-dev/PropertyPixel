import { useState } from 'react'

// Where the backend lives. Empty means the same site (the Vite dev proxy).
// On Cloudflare Pages set VITE_API_URL to the backend's address, e.g. https://api.example.com
const API_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

const pct = (p) => (p == null ? '–' : `${Math.round(p * 100)}%`)

function Verdict({ combined }) {
  if (!combined || combined.verdict === 'unknown') return null
  const label = {
    'pre-1990': 'Built before 1990',
    'post-1990': 'Built 1990 or later',
    unsure: 'Unsure',
  }[combined.verdict]
  return (
    <div className={`verdict ${combined.verdict}`}>
      <div className="verdict-label">{label}</div>
      <div className="verdict-score">{pct(combined.p_pre1990)} chance it is pre-1990</div>
    </div>
  )
}

function Records({ records }) {
  if (!records) return null
  if (records.error) return <p className="error">{records.error}</p>
  const s = records.strata
  return (
    <section className="card">
      <h2>NSW title records</h2>
      <dl>
        <dt>Matched address</dt>
        <dd>{records.matched_address || 'Not found'}</dd>
        <dt>Plans</dt>
        <dd>{records.plans?.length ? records.plans.join(', ') : '–'}</dd>
        {s && (
          <>
            <dt>Strata plan</dt>
            <dd>
              SP{s.plannumber}, registered {s.registrationdate}, {s.lottotal} lots
            </dd>
          </>
        )}
      </dl>
      <p className="reason">{records.records_score.reason}</p>
      {records.notes?.map((n) => (
        <p key={n} className="note">
          {n}
        </p>
      ))}
    </section>
  )
}

function Aerials({ aerials }) {
  if (!aerials?.length) return null
  return (
    <section className="card">
      <h2>Aerial photos over time</h2>
      <p className="note">
        The red ring marks the lot. If the same building footprint shows up in the 1970s or 1980s
        photos, it was built before 1990.
      </p>
      <div className="aerials">
        {aerials.map((a) => (
          <figure key={a.year}>
            <div className="tile">
              <img src={a.url} alt={`Aerial ${a.year}`} loading="lazy" />
              <span className="marker" style={{ left: `${a.marker.x * 100}%`, top: `${a.marker.y * 100}%` }} />
            </div>
            <figcaption>{a.year}</figcaption>
          </figure>
        ))}
      </div>
      <p className="credit">Imagery © Spatial Services NSW, CC BY 4.0</p>
    </section>
  )
}

export default function App() {
  const [address, setAddress] = useState('')
  const [imageUrl, setImageUrl] = useState('')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  const onFile = (f) => {
    setFile(f)
    setPreview(f ? URL.createObjectURL(f) : null)
  }

  const submit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setResult(null)
    const body = new FormData()
    body.append('address', address)
    body.append('image_url', imageUrl)
    if (file) body.append('image', file)
    try {
      const r = await fetch(`${API_URL}/api/classify`, { method: 'POST', body })
      const data = await r.json()
      if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`)
      setResult(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <main>
      <header>
        <h1>PropertyPixel</h1>
        <p>Was this Sydney building built before 1990? Uses a photo, NSW title records and old aerial photos.</p>
      </header>

      <form onSubmit={submit} className="card">
        <label>
          Address
          <input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="5/20 Bayley Street Marrickville"
          />
        </label>
        <label>
          Photo of the whole building
          <input type="file" accept="image/*" onChange={(e) => onFile(e.target.files[0] || null)} />
        </label>
        <label>
          …or an image URL
          <input value={imageUrl} onChange={(e) => setImageUrl(e.target.value)} placeholder="https://…/photo.jpg" />
        </label>
        {(preview || imageUrl) && <img className="preview" src={preview || imageUrl} alt="Building" />}
        <button disabled={loading}>{loading ? 'Checking…' : 'Check building age'}</button>
        {error && <p className="error">{error}</p>}
      </form>

      {result && (
        <>
          <Verdict combined={result.combined} />
          {result.image && (
            <section className="card">
              <h2>Photo</h2>
              <p>
                <strong>{pct(result.image.p_pre1990)}</strong> looks pre-1990 ({result.image.engine})
              </p>
              <p className="reason">{result.image.reason}</p>
              {result.image.cropped_from_screenshot && <p className="note">Photo cut out of a screenshot.</p>}
            </section>
          )}
          <Records records={result.records} />
          <Aerials aerials={result.records?.aerials} />
        </>
      )}
    </main>
  )
}

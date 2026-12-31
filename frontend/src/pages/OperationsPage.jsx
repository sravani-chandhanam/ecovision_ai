import React, { useCallback, useEffect, useState } from 'react'
import { AlertCircle, Camera, CheckCircle2, Clock3, Download, Leaf, Loader2, PackagePlus, RefreshCw, Search, ShieldAlert, Thermometer, UploadCloud } from 'lucide-react'
import { useLocation } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import AppShell from '../components/AppShell'
import CameraCapture from '../components/CameraCapture'
import { useAuth } from '../context/AuthContext'
import {
  batchQrUrl,
  createBatch,
  getAnalytics,
  getBatchInsights,
  getBatches,
  getStorageReadings,
  inspectBatch,
  mediaUrl,
  pdfReportUrl,
  recordStorageReading,
  recordWaste,
} from '../services/api'

const fruitTypes = ['Apple', 'Banana', 'Grape', 'Guava', 'Jujube', 'Orange', 'Pomegranate', 'Strawberry']
const SIM_RULES = {
  Apple: { days: 21, tempMin: 0, tempMax: 4, humidity: 90 },
  Banana: { days: 7, tempMin: 13, tempMax: 15, humidity: 90 },
  Grape: { days: 10, tempMin: 0, tempMax: 2, humidity: 90 },
  Guava: { days: 7, tempMin: 8, tempMax: 10, humidity: 90 },
  Jujube: { days: 14, tempMin: 0, tempMax: 5, humidity: 75 },
  Orange: { days: 21, tempMin: 4, tempMax: 10, humidity: 85 },
  Pomegranate: { days: 30, tempMin: 5, tempMax: 7, humidity: 90 },
  Strawberry: { days: 5, tempMin: 0, tempMax: 2, humidity: 90 },
}

function ShelfLifeSimulator() {
  const [fruit, setFruit] = useState('Apple')
  const [temp, setTemp] = useState(4)
  const [humidity, setHumidity] = useState(88)
  const [gradeFactor, setGradeFactor] = useState(1.0)
  const rule = SIM_RULES[fruit]
  const excessTemp = Math.max(0, temp - rule.tempMax)
  const coldPenalty = temp < rule.tempMin ? 1 + (rule.tempMin - temp) * 0.08 : 1
  const q10Multiplier = Math.pow(2, excessTemp / 10) * coldPenalty
  const humDiff = Math.abs(humidity - rule.humidity)
  const humMultiplier = humDiff > 10 ? 1 + (humDiff - 10) * 0.025 : 1
  const estDays = Math.max(0.5, (rule.days * gradeFactor) / (q10Multiplier * humMultiplier))
  const minDays = Math.max(0, Math.floor(estDays * 0.7))
  const maxDays = Math.max(1, Math.ceil(estDays * 1.1))
  const inOptimalTemp = temp >= rule.tempMin && temp <= rule.tempMax
  const riskLabel = estDays <= 2 ? 'Critical' : estDays <= 5 ? 'High' : estDays <= 10 ? 'Medium' : 'Low'
  const riskColor = riskLabel === 'Critical' ? '#b91c1c' : riskLabel === 'High' ? '#ef4444' : riskLabel === 'Medium' ? '#f59e0b' : '#10b981'

  return <section className="content-card" style={{ marginBottom: '1.25rem' }}>
    <div className="card-heading">
      <div><span className="panel-kicker">Interactive Q10 food-science model (no IoT needed)</span><h3>Shelf-Life What-If Simulator</h3></div>
      <Thermometer size={20} />
    </div>
    <p className="form-help">Adjust fruit, storage temperature, humidity, and visual condition to compare cold storage vs. room temperature. Uses illustrative Q10 decay (rate roughly doubles per +10 °C above optimal range).</p>
    <div className="batch-create-grid" style={{ marginBottom: '0.9rem' }}>
      <label className="field-label">Fruit
        <select value={fruit} onChange={event => { const next = event.target.value; setFruit(next); setTemp(SIM_RULES[next].tempMax); setHumidity(SIM_RULES[next].humidity) }}>
          {fruitTypes.map(item => <option key={item}>{item}</option>)}
        </select>
      </label>
      <label className="field-label">Visual grade
        <select value={gradeFactor} onChange={event => setGradeFactor(Number(event.target.value))}>
          <option value={1.0}>Excellent (1.0×)</option>
          <option value={0.8}>Good (0.8×)</option>
          <option value={0.6}>Moderate (0.6×)</option>
          <option value={0.35}>Poor (0.35×)</option>
          <option value={0.1}>Severely deteriorated (0.1×)</option>
        </select>
      </label>
      <label className="field-label">Temperature: <strong>{temp} °C</strong>
        <input type="range" min="-2" max="40" step="1" value={temp} onChange={event => setTemp(Number(event.target.value))} />
        <small className="form-help">Optimal: {rule.tempMin}–{rule.tempMax} °C</small>
      </label>
      <label className="field-label">Humidity: <strong>{humidity}% RH</strong>
        <input type="range" min="30" max="100" step="1" value={humidity} onChange={event => setHumidity(Number(event.target.value))} />
        <small className="form-help">Optimal: ~{rule.humidity}% RH</small>
      </label>
    </div>
    <div className="operations-kpis">
      <div className="kpi"><span>Simulated shelf life</span><strong>{minDays}–{maxDays} days</strong><small>Baseline: {rule.days} days at optimal</small></div>
      <div className="kpi"><span>Estimated risk level</span><strong style={{ color: riskColor }}>{riskLabel}</strong><small>Illustrative Q10 simulation</small></div>
      <div className="kpi"><span>Decay rate factor</span><strong>{(q10Multiplier * humMultiplier).toFixed(2)}×</strong><small>{inOptimalTemp ? 'Within optimal temp range' : 'Outside optimal temp range'}</small></div>
    </div>
  </section>
}
const grades = ['Excellent', 'Good', 'Moderate', 'Poor', 'Severely deteriorated']
const viewOptions = ['Front', 'Back', 'Left', 'Right', 'Top', 'Other']
const visualChecks = [
  { field: 'appearance', label: 'Color / appearance', options: [['not_checked', 'Not checked'], ['normal', 'Typical'], ['minor_discoloration', 'Slight discoloration'], ['noticeable_discoloration', 'Noticeable discoloration'], ['severe_discoloration', 'Severe discoloration']] },
  { field: 'bruising', label: 'Bruising', options: [['not_checked', 'Not checked'], ['none', 'None observed'], ['minor', 'Minor'], ['moderate', 'Moderate'], ['severe', 'Severe']] },
  { field: 'surface', label: 'Surface condition', options: [['not_checked', 'Not checked'], ['intact', 'Intact'], ['minor_damage', 'Minor damage'], ['moderate_damage', 'Moderate damage'], ['severe_damage', 'Severe damage']] },
  { field: 'mold', label: 'Possible mold', options: [['not_checked', 'Not checked'], ['not_observed', 'Not observed'], ['observed', 'Observed; isolate for review']] },
]
const pageDetails = {
  inventory: { title: 'Batch Inventory', eyebrow: 'Stock operations', heading: 'Inventory by traceable batch', text: 'Record incoming stock, inspect it, and prioritize batches using their latest recorded condition.' },
  quality: { title: 'Quality Assessment', eyebrow: 'Multi-view inspection', heading: 'Inspect the fruit, not just one photo', text: 'Capture several sides. YOLO reports Fresh/Rotten detections; the visual grade and notes below are staff-recorded observations.' },
  shelf: { title: 'Shelf Life & Storage', eyebrow: 'Storage monitoring', heading: 'Storage context for every batch', text: 'Record temperature and humidity to update a transparent, unvalidated planning estimate.' },
  waste: { title: 'Waste Risk', eyebrow: 'Loss prevention', heading: 'Prioritize attention before stock is lost', text: 'Risk is a rule-based estimate. Record actual discarded quantities separately so risk is never confused with measured waste.' },
  analytics: { title: 'Analytics', eyebrow: 'Recorded data', heading: 'Insights from your project records', text: 'Model outputs, inventory estimates, and actually recorded waste are shown as separate data sources.' },
  reports: { title: 'Reports', eyebrow: 'Operational reporting', heading: 'Export traceable project records', text: 'Download PDF reports generated from the current database records.' },
}

function BatchCard({ batch, mode, onRefresh, openInspection, setOpenInspection, userRole }) {
  const isWholesaleRole = userRole === 'wholesaler' || userRole === 'retailer'
  const observedTotal = (Number(batch.fresh_count) || 0) + (Number(batch.rotten_count) || 0)
  const sampleSpoiledPct = observedTotal ? ((Number(batch.rotten_count) || 0) / observedTotal) * 100 : null
  const estAtRiskUnits = sampleSpoiledPct == null ? 0 : Math.round((Number(batch.quantity) || 0) * (sampleSpoiledPct / 100))
  const estSoundUnits = Math.max(0, (Number(batch.quantity) || 0) - estAtRiskUnits)
  const isShortLife = batch.estimated_shelf_min != null && batch.estimated_shelf_min <= 3
  const wholesaleDecision = sampleSpoiledPct == null
    ? 'Inspect before accepting'
    : sampleSpoiledPct === 0
      ? (isShortLife ? 'Accept · Fast-sell (10–15% promo)' : 'Accept · Standard price')
      : sampleSpoiledPct <= 25
        ? 'Partial accept · Sort & 20–30% markdown'
        : 'Hold / Dispute consignment'
  const farmerSplit = sampleSpoiledPct == null
    ? 'Inspect multi-view sample to estimate sorting split'
    : `${estSoundUnits} sound → ${isShortLife ? 'Quick local sale' : 'Wholesale / Cold storage'} · ${estAtRiskUnits} flagged → Review / Processing or discard`
  const isInspecting = openInspection === batch.id
  const [files, setFiles] = useState([])
  const [views, setViews] = useState([])
  const [grade, setGrade] = useState('')
  const [notes, setNotes] = useState('')
  const [visualDetails, setVisualDetails] = useState({
    appearance: 'not_checked',
    bruising: 'not_checked',
    surface: 'not_checked',
    mold: 'not_checked',
  })
  const [temperature, setTemperature] = useState(batch.storage_temperature ?? '')
  const [humidity, setHumidity] = useState(batch.humidity ?? '')
  const [readingHistory, setReadingHistory] = useState([])
  const [showReadingHistory, setShowReadingHistory] = useState(false)
  const [wasteQuantity, setWasteQuantity] = useState('')
  const [wasteReason, setWasteReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [cameraOpen, setCameraOpen] = useState(false)

  useEffect(() => {
    setTemperature(batch.storage_temperature ?? '')
    setHumidity(batch.humidity ?? '')
  }, [batch.storage_temperature, batch.humidity])

  const addFiles = (selectedFiles) => {
    const additions = Array.from(selectedFiles || [])
    if (files.length + additions.length > 8) {
      setError('A single inspection can include up to eight photos.')
      return
    }
    if (additions.some(file => !['image/jpeg', 'image/png'].includes(file.type) || file.size > 10 * 1024 * 1024)) {
      setError('Choose JPG or PNG photos, each no larger than 10 MB.')
      return
    }
    setFiles(current => [...current, ...additions])
    setViews(current => [
      ...current,
      ...additions.map((_, index) => viewOptions[(current.length + index) % viewOptions.length]),
    ])
    setError('')
    setMessage('')
  }

  const runInspection = async () => {
    if (!files.length) {
      setError('Add at least one photo before inspecting this batch.')
      return
    }
    setSaving(true)
    setError('')
    setMessage('')
    try {
      const result = await inspectBatch(batch.id, files, views, grade, notes, visualDetails)
      setMessage(`Saved ${result.inspection.views.length} view(s) and ${result.inspection.detections.length} model detection(s).`)
      setFiles([])
      setViews([])
      setGrade('')
      setVisualDetails({
        appearance: 'not_checked',
        bruising: 'not_checked',
        surface: 'not_checked',
        mold: 'not_checked',
      })
      setNotes('')
      setOpenInspection(null)
      await onRefresh()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSaving(false)
    }
  }

  const saveReading = async (event) => {
    event.preventDefault()
    setSaving(true)
    setError('')
    setMessage('')
    try {
      await recordStorageReading(batch.id, { temperature, humidity, source: 'manual' })
      setMessage('Storage reading saved; the batch estimate was refreshed.')
      await onRefresh()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSaving(false)
    }
  }

  const toggleReadingHistory = async () => {
    if (showReadingHistory) {
      setShowReadingHistory(false)
      return
    }
    setError('')
    try {
      const result = await getStorageReadings(batch.id)
      setReadingHistory(result.readings || [])
      setShowReadingHistory(true)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const saveWaste = async (event) => {
    event.preventDefault()
    setSaving(true)
    setError('')
    setMessage('')
    try {
      await recordWaste(batch.id, { quantity: wasteQuantity, reason: wasteReason })
      setWasteQuantity('')
      setWasteReason('')
      setMessage('Actual waste recorded and available stock updated.')
      await onRefresh()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSaving(false)
    }
  }

  const shelfLife = batch.estimated_shelf_min == null
    ? 'Not estimated'
    : `${batch.estimated_shelf_min}–${batch.estimated_shelf_max} days`
  const riskClass = (batch.risk_level || 'unassessed').toLowerCase()

  return <article className="batch-card" id={`batch-${batch.batch_code}`}>
    <div className="batch-card-header">
      <div>
        <span className="panel-kicker">{batch.batch_code} · {batch.fruit_type}</span>
        <h3>{batch.quantity} units on hand</h3>
        <p>Received {batch.date_received} · {batch.image_count} inspection photo(s)</p>
      </div>
      <span className={`batch-risk ${riskClass}`}>{batch.risk_level}</span>
    </div>
    <div className="batch-facts">
      <div><span>Observed condition</span><strong>{batch.last_condition}</strong></div>
      <div><span>Staff visual grade</span><strong>{batch.quality_grade || 'Not recorded'}</strong></div>
      <div><span>Planning shelf-life estimate</span><strong>{shelfLife}</strong></div>
      <div><span>Storage now</span><strong>{batch.storage_temperature == null ? 'Not recorded' : `${batch.storage_temperature} °C · ${batch.humidity}% RH`}</strong></div>
    </div>

    {batch.last_views?.length > 0 && <div className="batch-views">
      {batch.last_views.map((view, index) => <a key={`${view.filename}-${index}`} href={mediaUrl(view.annotated_url || view.uploaded_url)} target="_blank" rel="noreferrer">
        <img src={mediaUrl(view.annotated_url || view.uploaded_url)} alt={`${view.view} inspection view`} />
        <span>{view.view} · {view.detection_count} detection(s)</span>
      </a>)}
    </div>}

    {batch.estimate_basis && <p className="estimate-disclaimer">{batch.estimate_basis}</p>}
    {batch.risk_factors?.length > 0 && <ul className="risk-factors">{batch.risk_factors.map((factor, index) => <li key={`${index}-${factor}`}>{factor}</li>)}</ul>}
    {batch.quality_notes && <p className="quality-note"><strong>Staff notes:</strong> {batch.quality_notes}</p>}
    {batch.quality_details && Object.values(batch.quality_details).some(value => value !== 'not_checked') && <div className="visual-summary">
      {visualChecks.map(check => batch.quality_details[check.field] !== 'not_checked' && <span key={check.field}><b>{check.label}:</b> {batch.quality_details[check.field].replaceAll('_', ' ')}</span>)}
    </div>}
    {batch.recommended_action && <div className="recommended-action"><strong>Suggested next step</strong><span>{batch.recommended_action}</span></div>}
    {observedTotal > 0 && <div className="note" style={{ marginTop: '0.65rem', padding: '0.65rem 0.85rem', fontSize: '0.84rem' }}>
      <strong>{isWholesaleRole ? 'Wholesale consignment decision' : 'Farmer harvest sorting split'}</strong>{' '}
      <span style={{ opacity: 0.75 }}>({observedTotal} sample observation{observedTotal === 1 ? '' : 's'}, {sampleSpoiledPct.toFixed(0)}% rotten-labeled)</span>
      <p style={{ margin: '0.25rem 0 0' }}>{isWholesaleRole ? wholesaleDecision : farmerSplit}</p>
      <small className="form-help">Illustrative planning estimate scaled from inspection samples — verify physically before shipping, discounting, or discarding.</small>
    </div>}
    <div className="batch-actions">
      <button className="secondary-button" onClick={() => { setOpenInspection(isInspecting ? null : batch.id); setError(''); setMessage('') }}>
        <Camera size={16} /> {isInspecting ? 'Close inspection' : 'Inspect multiple sides'}
      </button>
      {mode === 'inventory' && <a className="secondary-button qr-link" href={batchQrUrl(batch.id)} target="_blank" rel="noreferrer">View batch QR</a>}
    </div>

    {isInspecting && <section className="batch-form-section">
      <div className="panel-kicker">Multi-view inspection</div>
      <p className="form-help">Use camera capture or select several images. Repeated views may show the same fruit; detections are observations, not a count of unique pieces.</p>
      <div className="inspection-inputs">
        <label className="secondary-button file-picker"><UploadCloud size={16} /> Add photos
          <input type="file" accept="image/jpeg,image/png" multiple onChange={event => addFiles(event.target.files)} />
        </label>
        <label className="secondary-button file-picker"><Camera size={16} /> Take a photo
          <input type="file" accept="image/jpeg,image/png" capture="environment" onChange={event => addFiles(event.target.files)} />
        </label>
        <button type="button" className="secondary-button" onClick={() => setCameraOpen(open => !open)}>
          <Camera size={16} /> {cameraOpen ? 'Hide live camera' : 'Use live camera'}
        </button>
      </div>
      {cameraOpen && <CameraCapture onCapture={file => addFiles([file])} onClose={() => setCameraOpen(false)} />}
      {files.length > 0 && <div className="view-assignment-list">
        {files.map((file, index) => <div className="view-assignment" key={`${file.name}-${index}`}>
          <span>{file.name}</span>
          <select value={views[index]} onChange={event => setViews(current => current.map((view, viewIndex) => viewIndex === index ? event.target.value : view))}>
            {viewOptions.map(view => <option key={view}>{view}</option>)}
          </select>
          <button type="button" className="text-link" onClick={() => {
            setFiles(current => current.filter((_, fileIndex) => fileIndex !== index))
            setViews(current => current.filter((_, viewIndex) => viewIndex !== index))
          }}>Remove</button>
        </div>)}
      </div>}
      <label className="field-label">Staff visual grade (not an AI grade)
        <select value={grade} onChange={event => setGrade(event.target.value)}>
          <option value="">Not assessed</option>
          {grades.map(option => <option key={option}>{option}</option>)}
        </select>
      </label>
      <div className="visual-checklist">
        <div className="panel-kicker">Staff visual checklist</div>
        <p className="form-help">These are human-entered observations and do not alter YOLO's Fresh/Rotten class output.</p>
        <div className="visual-check-grid">{visualChecks.map(check => <label className="field-label" key={check.field}>{check.label}
          <select value={visualDetails[check.field]} onChange={event => setVisualDetails(current => ({ ...current, [check.field]: event.target.value }))}>
            {check.options.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </label>)}</div>
      </div>
      <label className="field-label">Visual notes
        <textarea value={notes} onChange={event => setNotes(event.target.value)} maxLength={1000} placeholder="Record visible bruising, color changes, mold, or other observations." rows={3} />
      </label>
      <button className="primary-button" disabled={saving || !files.length} onClick={runInspection}>
        {saving ? <Loader2 className="spin" size={16} /> : <CheckCircle2 size={16} />} Save inspection
      </button>
    </section>}

    {(mode === 'shelf' || mode === 'inventory') && <form className="batch-form-section storage-form" onSubmit={saveReading}>
      <div className="panel-kicker"><Thermometer size={14} /> Storage condition reading</div>
      <p className="form-help">Manual readings now; the API records a source field for future sensor adapters. No sensor is connected.</p>
      <div className="inline-fields">
        <label className="field-label">Temperature °C<input type="number" step="0.1" min="-30" max="60" required value={temperature} onChange={event => setTemperature(event.target.value)} /></label>
        <label className="field-label">Humidity %<input type="number" step="0.1" min="0" max="100" required value={humidity} onChange={event => setHumidity(event.target.value)} /></label>
      </div>
      <div className="batch-actions">
        <button className="secondary-button" disabled={saving}>Save new reading</button>
        <button type="button" className="text-link" onClick={toggleReadingHistory}>{showReadingHistory ? 'Hide reading history' : 'View reading history'}</button>
      </div>
      {showReadingHistory && <div className="reading-history">
        {readingHistory.length ? readingHistory.map(reading => <div key={reading.id}>
          <span>{reading.observed_at}</span><strong>{reading.temperature} °C · {reading.humidity}% RH</strong><small>{reading.source}</small>
        </div>) : <p className="form-help">No storage readings recorded for this batch yet.</p>}
      </div>}
    </form>}

    {mode === 'waste' && <form className="batch-form-section" onSubmit={saveWaste}>
      <div className="panel-kicker">Record actual food waste</div>
      <p className="form-help">This creates an observed waste record and reduces stock; it does not change the predicted risk into actual waste.</p>
      <div className="inline-fields">
        <label className="field-label">Discarded units<input type="number" min="1" max={batch.quantity} required value={wasteQuantity} onChange={event => setWasteQuantity(event.target.value)} /></label>
        <label className="field-label">Reason<input required maxLength={500} value={wasteReason} onChange={event => setWasteReason(event.target.value)} placeholder="e.g. observed spoilage" /></label>
      </div>
      <button className="secondary-button" disabled={saving || batch.quantity < 1}>Record actual waste</button>
    </form>}

    {message && <div className="success-box"><CheckCircle2 size={16} />{message}</div>}
    {error && <div className="error-box"><AlertCircle size={16} />{error}</div>}
  </article>
}

function CreateBatchForm({ onCreated }) {
  const [form, setForm] = useState({
    fruit_type: 'Apple',
    quantity: '',
    date_received: new Date().toISOString().slice(0, 10),
    storage_temperature: '',
    humidity: '',
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      const batch = {
        ...form,
        quantity: Number(form.quantity),
        storage_temperature: form.storage_temperature === '' ? null : Number(form.storage_temperature),
        humidity: form.humidity === '' ? null : Number(form.humidity),
      }
      if ((batch.storage_temperature == null) !== (batch.humidity == null)) {
        throw new Error('Enter both temperature and humidity, or leave both empty.')
      }
      await createBatch(batch)
      setForm(current => ({ ...current, quantity: '' }))
      await onCreated()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSaving(false)
    }
  }

  return <form className="content-card create-batch-form" onSubmit={submit}>
    <div className="card-heading"><div><span className="panel-kicker">New intake</span><h3>Create a traceable batch</h3></div><PackagePlus size={21} /></div>
    <div className="batch-create-grid">
      <label className="field-label">Fruit type<select value={form.fruit_type} onChange={event => setForm({ ...form, fruit_type: event.target.value })}>{fruitTypes.map(fruit => <option key={fruit}>{fruit}</option>)}</select></label>
      <label className="field-label">Quantity received<input type="number" min="1" max="1000000" required value={form.quantity} onChange={event => setForm({ ...form, quantity: event.target.value })} /></label>
      <label className="field-label">Date received<input type="date" required max={new Date().toISOString().slice(0, 10)} value={form.date_received} onChange={event => setForm({ ...form, date_received: event.target.value })} /></label>
      <label className="field-label">Storage temperature °C<input type="number" step="0.1" min="-30" max="60" placeholder="Optional" value={form.storage_temperature} onChange={event => setForm({ ...form, storage_temperature: event.target.value })} /></label>
      <label className="field-label">Storage humidity %<input type="number" step="0.1" min="0" max="100" placeholder="Optional" value={form.humidity} onChange={event => setForm({ ...form, humidity: event.target.value })} /></label>
    </div>
    <button className="primary-button" disabled={saving}>{saving ? <Loader2 className="spin" size={16} /> : <PackagePlus size={16} />} Create batch</button>
    {error && <div className="error-box"><AlertCircle size={16} />{error}</div>}
  </form>
}

function SummaryPanel({ type, summary, analytics, batches }) {
  if (type !== 'analytics' && type !== 'reports') return null
  const conditions = analytics?.condition_counts || []
  const totalPredictions = conditions.reduce((sum, item) => sum + item.count, 0)
  const fresh = conditions.find(item => item.condition === 'Fresh')?.count || 0
  const rotten = conditions.find(item => item.condition === 'Rotten')?.count || 0
  const freshPercent = totalPredictions ? (fresh / totalPredictions * 100).toFixed(1) : '—'
  const conditionChart = [
    { name: 'Fresh', count: fresh, color: '#10b981' },
    { name: 'Rotten', count: rotten, color: '#ef4444' },
  ]
  const fruitChart = (analytics?.fruit_distribution || []).slice(0, 8)
  const trendChart = analytics?.trend || []
  const riskCounts = ['Critical', 'High', 'Medium', 'Low', 'Unassessed'].map(level => ({
    name: level,
    count: (batches || []).filter(batch => (batch.risk_level || 'Unassessed') === level).length,
    color: level === 'Critical' ? '#b91c1c' : level === 'High' ? '#ef4444' : level === 'Medium' ? '#f59e0b' : level === 'Low' ? '#10b981' : '#94a3b8',
  }))
  return <div className="operations-summary">
    <div className="operations-kpis">
      <div className="kpi"><span>Tracked batches</span><strong>{summary?.batch_count ?? '—'}</strong><small>From inventory_batches</small></div>
      <div className="kpi"><span>Units on hand</span><strong>{summary?.units_on_hand ?? '—'}</strong><small>Current batch quantities</small></div>
      <div className="kpi"><span>Attention batches</span><strong>{summary?.attention_batches ?? '—'}</strong><small>Rule estimate: high / critical</small></div>
      <div className="kpi"><span>Recorded actual waste</span><strong>{summary?.actual_waste_units ?? '—'}</strong><small>Units in waste-event records</small></div>
    </div>
    {type === 'analytics' && <div className="dashboard-grid" style={{ marginBottom: '1rem' }}>
      <section className="content-card">
        <div className="card-heading"><div><span className="panel-kicker">Condition split</span><h3>Fresh vs. Rotten detections</h3></div><Leaf size={18} /></div>
        {totalPredictions ? <div style={{ width: '100%', height: 240 }}>
          <ResponsiveContainer>
            <BarChart data={conditionChart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                {conditionChart.map(entry => <Cell key={entry.name} fill={entry.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div> : <p className="form-help">Run an analysis to populate this chart.</p>}
      </section>
      <section className="content-card">
        <div className="card-heading"><div><span className="panel-kicker">Batch risk profile</span><h3>Inventory batches by risk</h3></div><ShieldAlert size={18} /></div>
        {batches?.length ? <div style={{ width: '100%', height: 240 }}>
          <ResponsiveContainer>
            <BarChart data={riskCounts}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                {riskCounts.map(entry => <Cell key={entry.name} fill={entry.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div> : <p className="form-help">Create a batch to populate risk distribution.</p>}
      </section>
      <section className="content-card">
        <div className="card-heading"><div><span className="panel-kicker">Detected classes</span><h3>Top scanned fruit labels</h3></div><Leaf size={18} /></div>
        {fruitChart.length ? <div style={{ width: '100%', height: 260 }}>
          <ResponsiveContainer>
            <BarChart data={fruitChart} layout="vertical" margin={{ left: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" allowDecimals={false} />
              <YAxis type="category" dataKey="name" width={115} style={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="value" fill="#059669" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div> : <p className="form-help">No fruit label counts yet.</p>}
      </section>
      <section className="content-card">
        <div className="card-heading"><div><span className="panel-kicker">Time series</span><h3>Daily scans trend</h3></div><Clock3 size={18} /></div>
        {trendChart.length ? <div style={{ width: '100%', height: 260 }}>
          <ResponsiveContainer>
            <LineChart data={trendChart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" style={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Line type="monotone" dataKey="value" name="Scans" stroke="#0f766e" strokeWidth={2.5} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div> : <p className="form-help">Daily trends appear as scans are recorded.</p>}
      </section>
    </div>}
    <section className="content-card insight-panel">
      <div className="card-heading"><div><span className="panel-kicker">Prediction record summary</span><h3>Stored YOLO outputs</h3></div><Leaf size={19} /></div>
      <p>{totalPredictions ? `${freshPercent}% of stored prediction rows are labeled Fresh by YOLO.` : 'No YOLO prediction rows are recorded yet.'}</p>
      <p className="form-help">These are model outputs, not ground-truth accuracy measurements. Actual waste is recorded separately above.</p>
      {summary?.rejection_counts?.length > 0 && <div className="fruit-rankings">
        <strong>Rotten-labeled detections by fruit</strong>
        {summary.rejection_counts.slice(0, 5).map((item, index) => <div key={item.fruit_type}><span>{index + 1}. {item.fruit_type}</span><b>{item.rejected}</b></div>)}
      </div>}
      {type === 'reports' && <div className="report-downloads">
        <a className="secondary-button" href={pdfReportUrl('batches')}><Download size={15} /> Batch report PDF</a>
        <a className="secondary-button" href={pdfReportUrl('analyses')}><Download size={15} /> YOLO analysis PDF</a>
        <a className="secondary-button" href={pdfReportUrl('waste')}><Download size={15} /> Actual waste PDF</a>
      </div>}
    </section>
  </div>
}

export default function OperationsPage({ type }) {
  const { user } = useAuth()
  const detail = pageDetails[type]
  const location = useLocation()
  const [batches, setBatches] = useState([])
  const [summary, setSummary] = useState(null)
  const [analytics, setAnalytics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [openInspection, setOpenInspection] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [sortBy, setSortBy] = useState('priority')
  const [showAllWaste, setShowAllWaste] = useState(false)

  const refresh = useCallback(async () => {
    const [batchResult, summaryResult, analyticsResult] = await Promise.all([
      getBatches(),
      getBatchInsights(),
      getAnalytics(),
    ])
    setBatches(batchResult.batches || [])
    setSummary(summaryResult)
    setAnalytics(analyticsResult)
  }, [])

  useEffect(() => {
    let active = true
    setLoading(true)
    Promise.all([getBatches(), getBatchInsights(), getAnalytics()])
      .then(([batchResult, summaryResult, analyticsResult]) => {
        if (!active) return
        setBatches(batchResult.batches || [])
        setSummary(summaryResult)
        setAnalytics(analyticsResult)
        const batchCode = new URLSearchParams(location.search).get('batch')
        const selected = batchResult.batches?.find(batch => batch.batch_code === batchCode)
        if (selected) setOpenInspection(selected.id)
      })
      .catch(requestError => { if (active) setError(requestError.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [location.search])

  const handleRefresh = async () => {
    setError('')
    try {
      await refresh()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  if (!detail) return null
  const isAnalytics = type === 'analytics' || type === 'reports'
  const showBatches = !isAnalytics
  const filteredBatches = batches
    .filter(batch => (type !== 'waste' || showAllWaste) ? true : ['High', 'Critical', 'Unassessed'].includes(batch.risk_level))
    .filter(batch => {
      const q = searchQuery.trim().toLowerCase()
      if (!q) return true
      return `${batch.batch_code} ${batch.fruit_type} ${batch.last_condition} ${batch.risk_level}`.toLowerCase().includes(q)
    })
  const visibleBatches = [...filteredBatches].sort((a, b) => {
    if (sortBy === 'fefo') {
      const aDays = a.estimated_shelf_min ?? Number.POSITIVE_INFINITY
      const bDays = b.estimated_shelf_min ?? Number.POSITIVE_INFINITY
      return aDays - bDays
    }
    if (sortBy === 'fifo') return (a.date_received || '').localeCompare(b.date_received || '')
    if (sortBy === 'quantity') return (b.quantity || 0) - (a.quantity || 0)
    return (b.priority_score ?? -1) - (a.priority_score ?? -1)
  })

  return <AppShell title={detail.title} eyebrow={detail.eyebrow}>
    <div className="operations-hero">
      <div><span className="panel-kicker">FruiSense operations</span><h2>{detail.heading}</h2><p>{detail.text}</p></div>
      <button className="secondary-button" onClick={handleRefresh}><RefreshCw size={15} /> Refresh records</button>
    </div>
    {error && <div className="error-box"><AlertCircle size={17} />{error}</div>}
    <SummaryPanel type={type} summary={summary} analytics={analytics} batches={batches} />
    {type === 'inventory' && <CreateBatchForm onCreated={handleRefresh} />}
    {type === 'shelf' && <>
      <div className="note storage-note"><Thermometer size={17} /><span><strong>Monitoring is ready for manual readings.</strong> Sensor ingestion has a database source field, but no sensor hardware is connected.</span></div>
      <ShelfLifeSimulator />
    </>}
    {type === 'waste' && <div className="note storage-note"><ShieldAlert size={17} /><span><strong>Estimated risk is not actual waste.</strong> Record a discarded quantity on a batch to add an actual-waste event.</span></div>}
    {showBatches && <section className="operations-batches">
      <div className="card-heading"><div><span className="panel-kicker">{type === 'waste' ? 'Priority queue' : 'Current records'}</span><h3>{type === 'waste' ? (showAllWaste ? 'All batches (waste logging)' : 'Batches needing attention') : 'Inventory batches'}</h3></div><span className="batch-count">{visibleBatches.length} batch(es)</span></div>
      <div className="table-toolbar" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '0.6rem' }}>
        <div className="search-field"><Search size={16} /><input value={searchQuery} onChange={event => setSearchQuery(event.target.value)} placeholder="Search batch code, fruit, or risk" /></div>
        <select value={sortBy} onChange={event => setSortBy(event.target.value)} aria-label="Sort batches" style={{ padding: '0.5rem 0.75rem', borderRadius: '8px', border: '1px solid #cbd5e1', background: '#fff' }}>
          <option value="priority">Sort: Highest risk priority</option>
          <option value="fefo">Sort: FEFO (shortest shelf life)</option>
          <option value="fifo">Sort: FIFO (oldest received)</option>
          <option value="quantity">Sort: Largest quantity</option>
        </select>
        {type === 'waste' && <button type="button" className="secondary-button" onClick={() => setShowAllWaste(value => !value)}>
          {showAllWaste ? 'Show priority only' : 'Show all batches'}
        </button>}
      </div>
      {loading ? <div className="empty-state"><Loader2 className="spin" size={25} /><p>Loading saved batches...</p></div>
        : visibleBatches.length ? <div className="batch-list">{visibleBatches.map(batch => <BatchCard key={batch.id} batch={batch} mode={type} onRefresh={handleRefresh} openInspection={openInspection} setOpenInspection={setOpenInspection} userRole={user?.role} />)}</div>
          : <div className="empty-state"><Clock3 size={25} /><h3>{type === 'waste' ? 'No priority batches' : 'No batches yet'}</h3><p>{type === 'waste' ? 'Create or inspect a batch to populate this queue from real records.' : 'Create the first batch in Inventory to start recording stock and inspections.'}</p></div>}
    </section>}
  </AppShell>
}

import React, { useEffect, useRef, useState } from 'react'
import { AlertCircle, Camera, CheckCircle2, Download, Image as ImageIcon, Loader2, RefreshCw, ScanLine, Trash2, UploadCloud } from 'lucide-react'
import AppShell from '../components/AppShell'
import CameraCapture from '../components/CameraCapture'
import { useAuth } from '../context/AuthContext'
import { mediaUrl, pdfPredictionUrl, predictFruit } from '../services/api'

const fruitOptions = ['Apple', 'Banana', 'Grape', 'Guava', 'Jujube', 'Mango', 'Orange', 'Pomegranate', 'Strawberry', 'Other']
const MIN_GUIDANCE_CONFIDENCE = 0.6

function Stat({ label, value, tone = '' }) {
  return <div className={`result-stat ${tone}`}><span>{label}</span><strong>{value}</strong></div>
}

function getCondition(label = '') {
  if (label.startsWith('Fresh')) return 'Fresh'
  if (label.startsWith('Rotten')) return 'Rotten'
  return 'Unknown'
}

function getFruitName(label = '') {
  return label.replace(/^(Fresh|Rotten)/, '') || 'Unknown fruit'
}

function FruitSelector({ value, onChange }) {
  return <label className="field-label">
    Confirm the fruit shown
    <select value={value} onChange={event => onChange(event.target.value)}>
      <option value="">Select fruit before analysis</option>
      {fruitOptions.map(fruit => <option key={fruit} value={fruit}>{fruit}</option>)}
    </select>
  </label>
}

function ConditionSelector({ value, onChange }) {
  return <label className="field-label">
    Confirm visible condition after inspection
    <select value={value} onChange={event => onChange(event.target.value)}>
      <option value="">Select after visual inspection</option>
      <option value="Fresh">Fresh / no visible spoilage</option>
      <option value="Rotten">Spoilage observed</option>
      <option value="Unknown">Not sure</option>
    </select>
  </label>
}

function getRoleProfile(role) {
  if (role === 'farmer') {
    return {
      key: 'farmer',
      badge: 'Farmer mode',
      heading: 'Inspect harvest quality',
      subtitle: 'Upload close-up harvest or crate sample photos (2–8 fruits per shot). Get harvest grading signals, spoiled share, and best-channel guidance.',
      photoTipTitle: 'Best photos for Farmers',
      photoTip: 'Take clear daylight shots of 2–6 fruits from each harvest crate (front + back + bruised spots) so YOLO11 stays sharp and avoids dense-pile confusion.',
    }
  }
  if (role === 'wholesaler' || role === 'retailer') {
    return {
      key: 'wholesaler',
      badge: 'Wholesale retailer mode',
      heading: 'Verify inbound consignment',
      subtitle: 'Upload sample crate photos during receiving or shelf checks. Get Accept / Partial Reject / Hold guidance and markdown pricing tips.',
      photoTipTitle: 'Best photos for Wholesale Retailers',
      photoTip: 'Sample 2–3 crates per delivery (top + middle + bottom layers, 2–8 fruits per photo). Avoid 100-fruit wide pile shots that shrink individual items.',
    }
  }
  return {
    key: 'guest',
    badge: 'Customer (Guest) mode',
    heading: 'Check a fruit before you buy or eat',
    subtitle: 'Upload a quick photo of 1–3 fruits for simple freshness, home-storage tips, and shelf-life planning. No account needed.',
    photoTipTitle: 'Best photos for Customers',
    photoTip: 'Take one clear, close-up photo of the fruit in good light (avoid dark shadows or far-away piles).',
  }
}

function getActionGuidance(detection, roleKey, spoiledPercent, minDays) {
  const isFresh = getCondition(detection.label) === 'Fresh'
  if (roleKey === 'guest') {
    if (isFresh) {
      return {
        title: 'Looks good for home purchase & consumption',
        detail: 'Check for soft spots or odor by hand before eating. Store in a cool place or refrigerator crisper to maximize freshness (wash only right before eating).',
        decision: 'Buy / Use normally',
        extraLabel: 'Home storage tip',
        extraDetail: minDays <= 3 ? 'Best eaten within the next few days — keep at the front of your basket.' : 'Suitable for regular weekly meal planning; keep away from direct sunlight.',
      }
    }
    return {
      title: 'Skip purchase or inspect closely before eating',
      detail: 'Visible spoilage indicators were flagged. Do not consume moldy or soft rotting fruit; discard or compost spoiled pieces following local waste rules.',
      decision: 'Avoid / Discard spoiled fruit',
      extraLabel: 'Food-safety reminder',
      extraDetail: 'Even if only one spot looks bad, mold can spread underneath the skin. When in doubt, do not eat it.',
    }
  }

  if (roleKey === 'farmer') {
    if (isFresh && spoiledPercent === 0) {
      return {
        title: 'Ready for wholesale dispatch or cold storage',
        detail: 'Sample shows no visible rot. Group into Grade A harvest lots, log in Inventory with harvest date, and move into recommended cool storage or buyer dispatch.',
        decision: 'Send to Wholesale / Cold Storage',
        extraLabel: 'Best market channel',
        extraDetail: minDays <= 4 ? 'Short shelf life — prefer nearby local market or same-day direct buyers.' : 'Long enough shelf life for distant wholesale markets or brief cold storage.',
      }
    }
    if (spoiledPercent > 0 && spoiledPercent < 30) {
      return {
        title: 'Sort crate before packing: mixed condition observed',
        detail: `About ${spoiledPercent.toFixed(0)}% of detected fruits in this photo appear spoiled. Separate damaged fruit immediately to prevent ethylene/mold spreading to healthy stock.`,
        decision: 'Sort & Sell Locally Quickly',
        extraLabel: 'Harvest-loss tip',
        extraDetail: 'Send sound fruit to quick local sale or processing (juice/pulp) and log discarded units + cause in Waste Management.',
      }
    }
    return {
      title: 'Hold harvest lot & separate spoiled fruits',
      detail: 'High spoilage signal detected. Do not pack with Grade A crates; verify manually, redirect usable parts to processing if safe, and compost confirmed rot.',
      decision: 'Hold / Isolate Lot',
      extraLabel: 'Prevention tip',
      extraDetail: 'Check for bruising, overripeness, or heat exposure during picking and update batch inspection records to track recurring causes.',
    }
  }

  // Wholesale / Retailer
  if (isFresh && spoiledPercent === 0) {
    return {
      title: 'Accept sample — prioritize FEFO shelf rotation',
      detail: 'No visible spoilage detected in this sample. Record into Inventory by consignment batch and place ahead of newer lots using First-Expired, First-Out (FEFO).',
      decision: 'Accept Consignment',
      extraLabel: 'Pricing & dispatch',
      extraDetail: minDays <= 3 ? 'Fast-turnover shelf: assign to nearby busy outlets or offer a light 10–15% promotion.' : 'Sell at regular retail price or allocate to distant store deliveries.',
    }
  }
  if (spoiledPercent > 0 && spoiledPercent <= 25) {
    return {
      title: 'Partial accept — sort, discount & document defect %',
      detail: `Sample shows ~${spoiledPercent.toFixed(0)}% visible spoilage. Remove damaged pieces before shelving and download the PDF scan report to document condition with your supplier.`,
      decision: 'Partial Accept / Document',
      extraLabel: 'Suggested markdown',
      extraDetail: 'Consider a 20–30% quick-sale markdown on remaining sound short-life stock (or divert to juice/donation where food-safe).',
    }
  }
  return {
    title: 'Hold / Reject consignment sample pending manual check',
    detail: `High spoilage share (~${spoiledPercent.toFixed(0)}%) flagged. Do not merge into cold-room stock; verify with the supplier and attach the PDF report if raising a quality claim.`,
    decision: 'Hold / Reject Sample',
    extraLabel: 'Loss-prevention action',
    extraDetail: 'Record confirmed discarded units separately in Waste Management so predicted risk is never mixed with actual loss.',
  }
}

export default function AnalyzeFruit() {
  const { user } = useAuth()
  const roleProfile = getRoleProfile(user?.role)
  const inputRef = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [result, setResult] = useState(null)
  const [confirmedFruit, setConfirmedFruit] = useState('')
  const [confirmedCondition, setConfirmedCondition] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [cameraOpen, setCameraOpen] = useState(false)

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  const choose = (next) => {
    if (!next || !['image/jpeg', 'image/png'].includes(next.type)) {
      setError('Please choose a JPG, JPEG, or PNG image.')
      return
    }
    if (next.size > 10 * 1024 * 1024) {
      setError('Please choose an image smaller than 10 MB.')
      return
    }
    setFile(next)
    setPreview(URL.createObjectURL(next))
    setResult(null)
    setConfirmedFruit('')
    setConfirmedCondition('')
    setError('')
  }

  const analyze = async () => {
    if (!file || !confirmedFruit) return
    setLoading(true)
    setError('')
    try {
      setResult(await predictFruit(file))
    } catch (err) {
      setError(err.message || 'Unable to analyze this image.')
    } finally {
      setLoading(false)
    }
  }

  const reset = () => {
    setFile(null)
    setPreview(null)
    setResult(null)
    setConfirmedFruit('')
    setConfirmedCondition('')
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  const detections = result?.detections || []
  const detection = detections[0]
  const freshDetections = result?.summary?.fresh_count ?? detections.filter(item => getCondition(item?.label) === 'Fresh').length
  const rottenDetections = result?.summary?.rotten_count ?? detections.filter(item => getCondition(item?.label) === 'Rotten').length
  const spoiledPercent = result?.summary?.spoiled_percent ?? (detections.length ? (rottenDetections / detections.length) * 100 : 0)
  const denseScene = result?.summary?.dense_scene ?? detections.length >= 15
  const sceneWarning = result?.summary?.scene_warning || (denseScene
    ? `Dense pile/crate detected (${detections.length} objects). Resizing crowded images to 640×640 shrinks individual fruits and can cause misclassifications (e.g., red apples resembling strawberries) and missed/occluded fruits. Verify manually and capture closer single-layer photos.`
    : null)
  const classCounts = result?.summary?.class_counts || detections.reduce((acc, item) => {
    const key = item?.label || 'unknown'
    acc[key] = (acc[key] || 0) + 1
    return acc
  }, {})
  const condition = getCondition(detection?.label)
  const modelFruit = getFruitName(detection?.label)
  const fruitMatches = Boolean(detection && confirmedFruit && modelFruit.toLowerCase() === confirmedFruit.toLowerCase())
  const conditionMatches = Boolean(confirmedCondition && confirmedCondition === condition)
  const confidence = Number(detection?.confidence || 0)
  const guidance = detection && getActionGuidance(detection, roleProfile.key, spoiledPercent, Number(detection.shelf_life_min || 0))

  return <AppShell title="Analyze Fruit" eyebrow={`Computer vision · ${roleProfile.badge}`}>
    <div className="section-heading">
      <div>
        <h2>{roleProfile.heading}</h2>
        <p>{roleProfile.subtitle}</p>
      </div>
      <div className="model-chip"><span className="pulse" /> YOLOv11 ready</div>
    </div>
    {!result ? <div className="upload-layout">
      <div className="upload-panel">
        <div className="note" style={{ marginBottom: '0.8rem' }}>
          <strong>{roleProfile.photoTipTitle}</strong>
          <p>{roleProfile.photoTip}</p>
        </div>
        <div
          className="dropzone"
          role="button"
          tabIndex={0}
          aria-label="Upload a fruit image"
          onClick={() => inputRef.current?.click()}
          onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); inputRef.current?.click() } }}
          onDragOver={event => event.preventDefault()}
          onDrop={event => { event.preventDefault(); choose(event.dataTransfer.files[0]) }}
        >
          <input ref={inputRef} type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" hidden onChange={event => choose(event.target.files[0])} />
          {preview ? <img src={preview} alt="Selected fruit" /> : <>
            <UploadCloud size={33} />
            <strong>Drop a fruit image here</strong>
            <span>or browse from your device</span>
            <small>JPG, JPEG or PNG up to 10 MB</small>
          </>}
        </div>
        <div className="camera-toggle-row">
          <button type="button" className="secondary-button" onClick={() => setCameraOpen(open => !open)}>
            <Camera size={16} /> {cameraOpen ? 'Hide live camera' : 'Use live camera'}
          </button>
        </div>
        {cameraOpen && <CameraCapture onCapture={choose} onClose={() => setCameraOpen(false)} />}
        {file && <div className="file-row">
          <ImageIcon size={18} />
          <span>{file.name}</span>
          <button className="icon-button" onClick={reset} aria-label="Remove image"><Trash2 size={17} /></button>
        </div>}
        <FruitSelector value={confirmedFruit} onChange={setConfirmedFruit} />
        <div className="note">
          <strong>Check the model's supported classes</strong>
          <p>Mango is not a class in this model. If the image contains mango, a different fruit label is a mismatch, not a mango prediction. No guidance will be shown for a mismatch.</p>
        </div>
        <button className="primary-button full" disabled={!file || !confirmedFruit || loading} onClick={analyze}>
          {loading ? <><Loader2 className="spin" size={18} /> Running analysis...</> : <><ScanLine size={18} /> Analyze Fruit</>}
        </button>
        {error && <div className="error-box"><AlertCircle size={18} />{error}</div>}
      </div>
      <div className="process-panel">
        <div className="panel-kicker">Analysis pipeline</div>
        {['Image preprocessing', 'Fruit detection', 'Human verification', 'Decision support'].map((step, index) => <div className="pipeline-step" key={step}>
          <span className="step-number">0{index + 1}</span>
          <span><strong>{step}</strong><small>{index === 0 ? 'Preparing visual input' : index === 1 ? 'Returning a model candidate' : index === 2 ? 'Verify fruit identity and visible condition' : 'Only when both checks and confidence pass'}</small></span>
          <CheckCircle2 size={17} />
        </div>)}
        <div className="note">
          <strong>Decision support, not food-safety advice</strong>
          <p>Quality, shelf-life, and waste-risk values are rule-based planning estimates, not measured outcomes. The 60% confidence gate is a demo safeguard, not a validated or calibrated threshold. Staff must verify fruit condition and handling decisions.</p>
        </div>
      </div>
    </div> : <div className="analysis-result" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="result-images" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1rem', width: '100%' }}>
        <div style={{ minWidth: 0 }}><span className="image-label">Original image</span><img src={preview} alt="Original fruit" style={{ width: '100%', maxHeight: '340px', objectFit: 'contain', background: '#0f172a0d', borderRadius: '10px' }} /></div>
        <div style={{ minWidth: 0 }}><span className="image-label">Annotated YOLO output</span><img src={mediaUrl(result.annotated_url) || preview} alt="Annotated fruit" style={{ width: '100%', maxHeight: '340px', objectFit: 'contain', background: '#0f172a0d', borderRadius: '10px' }} /></div>
      </div>
      <div className="result-content" style={{ width: '100%', minWidth: 0 }}>
        <div className="result-title">
          <div>
            <div className="panel-kicker">Model output, not ground truth</div>
            <h2>{detection?.label || 'No fruit detected'}</h2>
            <p>YOLOv11 candidate for the uploaded image. Verify it against the photo.</p>
          </div>
          <button className="secondary-button" onClick={reset}><RefreshCw size={16} /> New analysis</button>
        </div>
        {detection ? <>
          {sceneWarning && <div className="error-box" style={{ background: '#fffbeb', borderColor: '#fcd34d', color: '#92400e', marginBottom: '0.9rem' }}>
            <AlertCircle size={18} style={{ flexShrink: 0 }} />
            <span><strong>Dense scene warning:</strong> {sceneWarning}</span>
          </div>}
          {detections.length > 0 && <div className="note" style={{ marginBottom: '1rem' }}>
            <strong>Bunch / crate detection summary ({detections.length} fruit{detections.length === 1 ? '' : 's'} found)</strong>
            <div className="result-stats" style={{ marginTop: '0.6rem', marginBottom: '0.65rem' }}>
              <Stat label="Total detected" value={detections.length} />
              <Stat label="Fresh detected" value={freshDetections} tone="fresh" />
              <Stat label="Rotten detected" value={rottenDetections} tone={rottenDetections ? 'danger' : ''} />
              <Stat label="Spoiled share" value={`${spoiledPercent.toFixed(0)}%`} tone={spoiledPercent >= 30 ? 'danger' : spoiledPercent > 0 ? 'warning' : 'fresh'} />
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', marginBottom: detections.length > 1 ? '0.65rem' : 0 }}>
              {Object.entries(classCounts).map(([label, count]) => <span key={label} className={`status-badge ${getCondition(label) === 'Fresh' ? 'fresh' : 'rotten'}`}>
                {label} × {count}
              </span>)}
            </div>
            {detections.length > 1 && <div className="data-table-wrap" style={{ maxHeight: '240px', overflowY: 'auto' }}>
              <table className="data-table">
                <thead><tr><th>#</th><th>Label</th><th>Condition</th><th>Confidence</th><th>Index</th></tr></thead>
                <tbody>{detections.map((item, index) => <tr key={`${item.label}-${index}`}>
                  <td>{index + 1}</td>
                  <td><strong>{item.label}</strong></td>
                  <td><span className={`status-badge ${getCondition(item.label) === 'Fresh' ? 'fresh' : 'rotten'}`}>{getCondition(item.label)}</span></td>
                  <td>{(Number(item.confidence || 0) * 100).toFixed(1)}%</td>
                  <td>{Number(item.quality_score || 0).toFixed(1)}</td>
                </tr>)}</tbody>
              </table>
            </div>}
          </div>}
          <div className="result-stats">
            <Stat label="Primary model confidence" value={`${(confidence * 100).toFixed(1)}%`} />
            <Stat label="Primary condition candidate" value={condition} tone={condition === 'Fresh' ? 'fresh' : 'danger'} />
          </div>
          <FruitSelector value={confirmedFruit} onChange={value => { setConfirmedFruit(value); setConfirmedCondition('') }} />
          <ConditionSelector value={confirmedCondition} onChange={setConfirmedCondition} />
          {!fruitMatches ? <div className="error-box">
            <AlertCircle size={18} />
            <span>Identity mismatch: the model says {modelFruit}; you confirmed {confirmedFruit || 'no fruit'}. Quality, shelf-life, waste-risk, and action guidance are withheld.</span>
          </div> : !conditionMatches ? <div className="error-box">
            <AlertCircle size={18} />
            <span>{confirmedCondition ? `Condition mismatch: the model says ${condition}; you confirmed ${confirmedCondition}.` : `The model condition is ${condition}; confirm the visible condition after inspection.`} Estimates and action guidance are withheld until the condition is verified.</span>
          </div> : confidence < MIN_GUIDANCE_CONFIDENCE ? <div className="error-box">
            <AlertCircle size={18} />
            <span>Low model confidence ({(confidence * 100).toFixed(1)}%). Verify the image or capture a clearer scan. No derived estimates or action guidance are shown.</span>
          </div> : <>
            <div className="result-stats">
              <Stat label="Rule-based quality index" value={`${Number(detection.quality_score).toFixed(1)} / 100`} />
              <Stat label="Quality band (heuristic)" value={detection.quality_level} />
              <Stat label="Estimated shelf-life range" value={`${detection.shelf_life_min}-${detection.shelf_life_max} days`} />
              <Stat label="Estimated waste-risk category" value={detection.waste_risk} tone={detection.waste_risk === 'Low' ? 'fresh' : 'warning'} />
              <Stat label="Waste-risk index (0-1)" value={Number(detection.waste_risk_score).toFixed(3)} />
            </div>
            <div className="note">
              <strong>How to read these numbers</strong>
              <p>These are unvalidated rule-based estimates, not laboratory quality grades, measured shelf life, or actual waste. The risk index is a planning signal; actual discarded quantity must be recorded separately.</p>
            </div>
            <div className="insight-grid">
              <div className="insight-card accent">
                <span>{roleProfile.badge} · {guidance.decision}</span>
                <strong>{guidance.title}</strong>
                <p>{guidance.detail}</p>
              </div>
              <div className="insight-card">
                <span>{guidance.extraLabel}</span>
                <strong>{confirmedFruit} confirmed by you</strong>
                <p>{guidance.extraDetail}</p>
              </div>
            </div>
          </>}
        </> : <div className="note">
          <strong>No detections returned</strong>
          <p>Try a clearer image with one fruit visible and centered in the frame.</p>
        </div>}
        {result.db_ids?.[0] && <a className="secondary-button" href={pdfPredictionUrl(result.db_ids[0], confirmedFruit, confirmedCondition)}>
          <Download size={16} /> Download this scan as PDF
        </a>}
      </div>
    </div>}
  </AppShell>
}
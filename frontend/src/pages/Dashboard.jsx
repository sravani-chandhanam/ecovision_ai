import React, { useEffect, useState } from 'react'
import { AlertCircle, ArrowRight, Boxes, Camera, CheckCircle2, Clock3, Leaf, Package, Recycle, Truck } from 'lucide-react'
import { Link } from 'react-router-dom'
import AppShell from '../components/AppShell'
import { useAuth } from '../context/AuthContext'
import { getAnalytics, getBatchInsights, getBatches } from '../services/api'
import AdminDashboard from './AdminDashboard'

function EmptyState({ children = 'No records yet.' }) { return <div className="empty-state"><p>{children}</p><Link to="/analyze" className="text-link">Analyze fruit <ArrowRight size={14} /></Link></div> }
function BatchRows({ batches, emptyText, getLabel }) {
  if (!batches.length) return <EmptyState>{emptyText}</EmptyState>
  return <div className="signal-list">{batches.slice(0, 5).map(batch => <div className="signal-row" key={batch.id}>
    <div className={`signal-icon ${batch.rotten_count ? 'danger' : 'fresh'}`}><Leaf size={17} /></div>
    <div><strong>{batch.fruit_type} · {batch.batch_code}</strong><span>{getLabel(batch)} · {batch.quantity} units on hand</span></div>
    <b>{batch.risk_level || 'Unassessed'}</b>
  </div>)}</div>
}
function Kpi({ icon: Icon, label, value, detail, tone = '' }) { return <div className="kpi"><div className={`kpi-icon ${tone}`}><Icon size={19} /></div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div> }

export default function Dashboard() {
  const { user, loading: authLoading } = useAuth()
  const [analytics, setAnalytics] = useState(null)
  const [insights, setInsights] = useState(null)
  const [batches, setBatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (authLoading) return
    let active = true
    const requests = user
      ? Promise.all([getAnalytics(), getBatchInsights(), getBatches()])
      : Promise.all([getAnalytics()])
    requests.then(([nextAnalytics, nextInsights, nextBatches]) => {
      if (!active) return
      setAnalytics(nextAnalytics)
      setInsights(nextInsights || null)
      setBatches(nextBatches?.batches || [])
    }).catch(requestError => { if (active) setError(requestError.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [authLoading, user])

  if (user?.role === 'administrator') return <AdminDashboard />
  const isGuest = !user
  const isFarmer = user?.role === 'farmer'
  const isWholesale = ['wholesaler', 'retailer'].includes(user?.role)
  const displayName = user?.display_name?.split(' ')[0] || 'there'
  const fresh = analytics?.fresh || 0
  const rotten = analytics?.rotten || 0
  const urgent = [...batches].sort((a, b) => (b.priority_score || 0) - (a.priority_score || 0))
  const goodBatches = batches.filter(batch => batch.fresh_count > 0 && !batch.rotten_count)
  const damagedBatches = batches.filter(batch => batch.rotten_count > 0 || batch.quality_details?.mold === 'observed')
  const fifo = [...batches].sort((a, b) => a.date_received.localeCompare(b.date_received))

  return <AppShell title={isGuest ? 'Guest overview' : isFarmer ? 'Farm dashboard' : 'Wholesale dashboard'} eyebrow={isGuest ? 'Guest access' : isFarmer ? 'Harvest and stock decisions' : 'Consignments and stock operations'}>
    <div className="welcome-row"><div><h2>{isGuest ? 'Explore fruit quality analysis.' : `Welcome, ${displayName}.`}</h2><p>{isGuest ? 'Analyze an image without creating an account. Saved guest analyses stay separate from business workspaces.' : isFarmer ? 'Use inspection records to organize harvests and decide what needs attention first.' : 'Track incoming consignments, inspection signals, storage, and dispatch priorities.'}</p></div><Link to="/analyze" className="primary-button"><Camera size={18} /> Analyze fruit</Link></div>
    {error && <div className="error-box" role="alert"><AlertCircle size={18} />{error}</div>}
    {loading ? <div className="empty-state">Loading your workspace data...</div> : isGuest ? <>
      <div className="kpi-grid compact"><Kpi icon={Camera} label="Your guest analyses" value={analytics?.total ?? 0} detail="Only this browser's guest records" /><Kpi icon={Leaf} label="Fresh detections" value={fresh} detail="From analyzed images" tone="green" /><Kpi icon={Recycle} label="Rotten detections" value={rotten} detail="Review the image result" tone="red" /></div>
      <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Guest workspace</span><h3>Try an image analysis</h3></div><Camera size={20} /></div><p className="form-help">Guest mode supports image analysis and its own history. Batch inventory and organization records require a farmer or wholesale retailer account.</p><Link className="primary-button" to="/analyze">Start analysis <ArrowRight size={16} /></Link></section>
    </> : isFarmer ? <>
      <div className="kpi-grid"><Kpi icon={Boxes} label="Your batches" value={insights?.batch_count ?? 0} detail="Harvest lots recorded" /><Kpi icon={CheckCircle2} label="Good condition" value={goodBatches.length} detail="Batches with fresh-only observations" tone="green" /><Kpi icon={AlertCircle} label="Visible damage flagged" value={damagedBatches.length} detail="Requires staff review" tone="red" /><Kpi icon={Recycle} label="Actual waste recorded" value={insights?.actual_waste_units ?? 0} detail="Units recorded as discarded" tone="amber" /></div>
      <div className="dashboard-grid">
        <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Harvest condition</span><h3>Which fruit is in good condition?</h3></div><CheckCircle2 size={20} /></div><BatchRows batches={goodBatches} emptyText="No fresh-only batch inspections yet. Inspect a batch to build this list." getLabel={batch => `${batch.fresh_count} fresh detections`} /></section>
        <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Damage review</span><h3>Which stock has visible damage?</h3></div><AlertCircle size={20} /></div><BatchRows batches={damagedBatches} emptyText="No damaged batch observations recorded. Staff observations are stored with each inspection." getLabel={batch => `${batch.rotten_count} rotten detections`} /></section>
      </div>
      <div className="dashboard-grid">
        <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Priority rotation</span><h3>Which stock should be sold first?</h3></div><Clock3 size={20} /></div><BatchRows batches={urgent} emptyText="Create and inspect a batch to calculate a planning priority." getLabel={batch => `${batch.estimated_shelf_min ?? '—'}–${batch.estimated_shelf_max ?? '—'} day estimate`} /></section>
        <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Stock organization</span><h3>How should harvest stock be organized?</h3></div><Package size={20} /></div><p className="form-help">Use first-in, first-out (FIFO): review the oldest received batch first, then bring high-risk or short-estimate batches forward for human inspection.</p><BatchRows batches={fifo} emptyText="No batches recorded yet." getLabel={batch => `Received ${batch.date_received}`} /></section>
      </div>
      <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Measured loss</span><h3>How much fruit is actually being wasted?</h3></div><Recycle size={20} /></div><strong className="large-stat">{insights?.actual_waste_units ?? 0} units</strong><p className="form-help">This comes from waste events entered by staff. Predicted risk is not counted as actual waste.</p><Link to="/waste-management" className="text-link">Record or review waste <ArrowRight size={14} /></Link></section>
    </> : isWholesale ? <>
      <div className="kpi-grid"><Kpi icon={Truck} label="Consignments" value={insights?.batch_count ?? 0} detail="Batches received" /><Kpi icon={AlertCircle} label="Needs attention" value={insights?.attention_batches ?? 0} detail="High or critical rule estimate" tone="amber" /><Kpi icon={Boxes} label="Units on hand" value={insights?.units_on_hand ?? 0} detail="Across your batches" /><Kpi icon={Recycle} label="Actual waste" value={insights?.actual_waste_units ?? 0} detail="Recorded discarded units" tone="red" /></div>
      <div className="dashboard-grid"><section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Inbound quality control</span><h3>Consignments requiring review</h3></div><AlertCircle size={20} /></div><BatchRows batches={urgent.filter(batch => ['High', 'Critical'].includes(batch.risk_level))} emptyText="No high-priority consignments are recorded." getLabel={batch => `${batch.last_condition} · ${batch.risk_level} risk`} /></section>
        <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Cold-chain records</span><h3>Storage coverage</h3></div><Truck size={20} /></div><p className="form-help">Record temperature and humidity readings for each consignment. Out-of-range readings affect planning estimates; this prototype does not have connected sensors.</p><Link to="/shelf-life" className="text-link">Review storage records <ArrowRight size={14} /></Link></section></div>
      <section className="content-card"><div className="card-heading"><div><span className="panel-kicker">Dispatch planning</span><h3>Review stock before shipment</h3></div><Package size={20} /></div><BatchRows batches={batches} emptyText="Create a consignment batch to start tracking intake, grade, and dispatch planning." getLabel={batch => `${batch.quantity} units · ${batch.recommended_action}`} /></section>
    </> : <section className="content-card"><h2>Account role unavailable</h2><p>Contact the administrator to update your account access.</p></section>}
  </AppShell>
}

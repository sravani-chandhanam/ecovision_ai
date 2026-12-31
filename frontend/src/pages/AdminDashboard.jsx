import React, { useEffect, useState } from 'react'
import { AlertCircle, ClipboardList, Loader2, ShieldCheck, Users } from 'lucide-react'
import AppShell from '../components/AppShell'
import { getAdminOverview, getAdminUsers, updateAdminUser } from '../services/api'

export default function AdminDashboard() {
  const [overview, setOverview] = useState(null)
  const [users, setUsers] = useState([])
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState(null)

  const refresh = async () => {
    const [summary, userList] = await Promise.all([getAdminOverview(), getAdminUsers()])
    setOverview(summary)
    setUsers(userList.users || [])
  }

  useEffect(() => { refresh().catch(requestError => setError(requestError.message)) }, [])

  const changeUser = async user => {
    setBusyId(user.id)
    setError('')
    try {
      await updateAdminUser(user.id, {
        role: user.role,
        status: user.status === 'active' ? 'suspended' : 'active',
      })
      await refresh()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusyId(null)
    }
  }

  const auditRows = overview?.audit || []
  const roleRows = overview?.roles || []

  return <AppShell title="Administrator overview" eyebrow="Account administration">
    <div className="welcome-row"><div><h2>Manage access to EcoVision.</h2><p>Self-registered farmers and wholesale retailers can sign in immediately. Activate pending accounts or suspend access below.</p></div><ShieldCheck size={26} /></div>
    {error && <div className="error-box" role="alert"><AlertCircle size={17} />{error}</div>}
    <div className="kpi-grid">
      <div className="kpi"><span>Total accounts</span><strong>{overview?.totals?.total_users ?? '—'}</strong><small>Registered project users</small></div>
      <div className="kpi"><span>Active</span><strong>{overview?.totals?.active_users ?? '—'}</strong><small>Can sign in</small></div>
      <div className="kpi"><span>Pending</span><strong>{overview?.totals?.pending_users ?? '—'}</strong><small>Awaiting activation</small></div>
      <div className="kpi"><span>Suspended</span><strong>{overview?.totals?.suspended_users ?? '—'}</strong><small>Access disabled</small></div>
    </div>
    {roleRows.length > 0 && <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '1rem' }}>
      {roleRows.map(item => <span key={item.role} className="status-badge fresh" style={{ textTransform: 'capitalize' }}>
        {item.role === 'wholesaler' ? 'Wholesale retailer' : item.role}: {item.count}
      </span>)}
    </div>}
    <section className="content-card" style={{ marginBottom: '1rem' }}>
      <div className="card-heading"><div><span className="panel-kicker">User directory</span><h3>Accounts and roles</h3></div><Users size={20} /></div>
      {users.length ? <div className="data-table-wrap" style={{ overflowX: 'auto' }}><table className="data-table" style={{ fontSize: '0.88rem' }}><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Created</th><th>Access</th></tr></thead><tbody>{users.map(user => <tr key={user.id}>
        <td><strong>{user.display_name}</strong></td><td style={{ wordBreak: 'break-word' }}>{user.email}</td><td>{user.role === 'wholesaler' ? 'Wholesale retailer' : user.role}</td><td><span className={`status-badge ${user.status === 'active' ? 'fresh' : 'rotten'}`}>{user.status}</span></td><td>{new Date(user.created_at).toLocaleDateString()}</td>
        <td><button className="secondary-button" disabled={busyId === user.id || user.role === 'administrator'} onClick={() => changeUser(user)}>{busyId === user.id ? <Loader2 className="spin" size={15} /> : user.status === 'active' ? 'Suspend' : 'Activate'}</button></td>
      </tr>)}</tbody></table></div> : <div className="empty-state"><Users size={23} /><p>No accounts have registered yet.</p></div>}
      <p className="form-help">Administrator accounts are provisioned on the server CLI and cannot be created or promoted from this screen.</p>
    </section>
    <section className="content-card">
      <div className="card-heading"><div><span className="panel-kicker">Security trail</span><h3>Recent audit log</h3></div><ClipboardList size={20} /></div>
      {auditRows.length ? <div className="data-table-wrap" style={{ maxHeight: '260px', overflowY: 'auto', overflowX: 'auto' }}>
        <table className="data-table" style={{ fontSize: '0.85rem' }}>
          <thead><tr><th>Event</th><th>Actor</th><th>Target</th><th>Details</th><th>Time</th></tr></thead>
          <tbody>{auditRows.map(entry => <tr key={entry.id}>
            <td><strong>{entry.event_type.replaceAll('_', ' ')}</strong></td>
            <td>{entry.actor_email || '—'}</td>
            <td>{entry.target_email || '—'}</td>
            <td>{entry.details || '—'}</td>
            <td className="table-muted">{new Date(entry.created_at).toLocaleString()}</td>
          </tr>)}</tbody>
        </table>
      </div> : <p className="form-help">No security audit events recorded yet.</p>}
    </section>
  </AppShell>
}

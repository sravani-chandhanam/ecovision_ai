import React, { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { Activity, BarChart3, Boxes, Camera, ChevronRight, ClipboardList, Clock3, FileText, Home, Leaf, LogIn, LogOut, Menu, PackageSearch, Recycle, Settings, Sparkles, User, X } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { health } from '../services/api'

const nav = [
  ['Overview', '/dashboard', Home], ['Analyze Fruit', '/analyze', Camera],
  ['Quality Assessment', '/quality', Sparkles], ['Shelf Life', '/shelf-life', Clock3],
  ['Waste Management', '/waste-management', Recycle], ['Inventory', '/inventory', Boxes],
  ['Analytics', '/analytics', BarChart3], ['History', '/history', ClipboardList],
  ['Reports', '/reports', FileText],
]

export default function AppShell({ children, title, eyebrow = 'Workspace' }) {
  const [open, setOpen] = useState(false)
  const [apiState, setApiState] = useState('checking')
  const location = useLocation()
  const navigate = useNavigate()
  const { user, logout } = useAuth()

  useEffect(() => {
    let active = true
    const checkHealth = () => {
      health()
        .then(data => {
          if (!active) return
          if (data?.model_loaded) setApiState('online')
          else if (data?.status === 'ok') setApiState('model-missing')
          else setApiState('offline')
        })
        .catch(() => { if (active) setApiState('offline') })
    }
    checkHealth()
    const timer = window.setInterval(checkHealth, 30000)
    return () => { active = false; window.clearInterval(timer) }
  }, [])

  const statusText = apiState === 'online'
    ? 'Model online'
    : apiState === 'model-missing'
      ? 'API online (model off)'
      : apiState === 'checking'
        ? 'Checking backend...'
        : 'Backend offline'
  const statusColor = apiState === 'online' ? '#10b981' : apiState === 'model-missing' ? '#f59e0b' : apiState === 'checking' ? '#94a3b8' : '#ef4444'

  const visibleNav = user?.role === 'administrator'
    ? nav.filter(([, path]) => path === '/dashboard')
    : user
      ? nav
      : nav.filter(([, path]) => ['/dashboard', '/analyze'].includes(path))

  const signOut = async () => {
    try {
      await logout()
      navigate('/', { replace: true })
    } catch (error) {
      window.alert(error.message)
    }
  }

  return <div className="app-shell">
    <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
      <div className="brand"><span className="brand-mark"><Leaf size={19} /></span><span><strong>EcoVision</strong><small>AI PLATFORM</small></span><button className="icon-button mobile-close" onClick={() => setOpen(false)} aria-label="Close navigation"><X size={19} /></button></div>
      <div className="nav-label">Workspace</div>
      <nav>{visibleNav.map(([label, path, Icon]) => <NavLink key={path} to={path} onClick={() => setOpen(false)} className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><Icon size={18} /><span>{label}</span>{location.pathname === path && <ChevronRight className="nav-arrow" size={15} />}</NavLink>)}</nav>
      <div className="sidebar-bottom">{user && user.role !== 'administrator' && <NavLink to="/profile" className="nav-item"><User size={18} /><span>Profile</span></NavLink>}<NavLink to="/about" className="nav-item"><Settings size={18} /><span>About EcoVision</span></NavLink>{user ? <button className="nav-item shell-auth-action" onClick={signOut}><LogOut size={18} /><span>Sign out</span></button> : <Link to="/login" className="nav-item"><LogIn size={18} /><span>Sign in</span></Link>}<div className="status"><span className="pulse" style={{ backgroundColor: statusColor }} /> {statusText} <span className="status-dot" style={{ backgroundColor: statusColor }} /></div></div>
    </aside>
    {open && <button className="scrim" onClick={() => setOpen(false)} aria-label="Close menu" />}
    <main className="main-content"><header className="topbar"><button className="icon-button menu-trigger" onClick={() => setOpen(true)} aria-label="Open navigation"><Menu size={21} /></button><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1></div><div className="topbar-actions"><div className="avatar">{user?.display_name?.slice(0, 1).toUpperCase() || 'G'}</div><div className="user-meta"><strong>{user?.display_name || 'Guest customer'}</strong><span>{user?.role === 'wholesaler' ? 'Wholesale retailer' : user?.role || 'No account'}</span></div></div></header><div className="page-content">{children}</div></main>
  </div>
}

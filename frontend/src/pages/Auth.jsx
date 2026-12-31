import React, { useState } from 'react'
import { ArrowRight, Eye, EyeOff, Leaf, Mail, ShieldCheck, User } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

export default function Auth({ mode = 'login' }) {
  const navigate = useNavigate()
  const location = useLocation()
  const { login, register } = useAuth()
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const isRegister = mode === 'register'
  const isForgot = mode === 'forgot'
  const returnTo = location.state?.from
    ? `${location.state.from.pathname || '/dashboard'}${location.state.from.search || ''}`
    : '/dashboard'

  const submit = async event => {
    event.preventDefault()
    if (isForgot) return
    const form = new FormData(event.currentTarget)
    setWorking(true)
    setError('')
    try {
      const credentials = {
        email: form.get('email'),
        password: form.get('password'),
      }
      if (isRegister) {
        await register({
          ...credentials,
          display_name: form.get('display_name'),
          role: form.get('role'),
        })
      } else {
        await login(credentials)
      }
      navigate(returnTo, { replace: true })
    } catch (requestError) {
      setError(requestError.message || 'Unable to continue. Please try again.')
    } finally {
      setWorking(false)
    }
  }

  const title = isForgot ? 'Password reset is not enabled' : isRegister ? 'Create your account' : 'Sign in to EcoVision'
  const description = isForgot
    ? 'Ask your administrator to help reset access for this project deployment.'
    : isRegister
      ? 'Farmer and wholesale retailer accounts are activated automatically.'
      : 'Use your farmer, wholesale retailer, or administrator account.'

  return <div className="auth-page">
    <Link to="/" className="landing-brand auth-brand"><span className="landing-mark"><Leaf size={20} /></span><span><strong>EcoVision AI</strong><small>SMART FOOD SYSTEMS</small></span></Link>
    <div className="auth-card">
      <div className="auth-heading"><span className="eyebrow">{isRegister ? 'New account' : 'Account access'}</span><h1>{title}</h1><p>{description}</p></div>
      {isRegister && <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', marginBottom: '1rem', fontSize: '0.78rem' }}>
        <div style={{ padding: '0.55rem 0.7rem', borderRadius: '10px', background: '#f0fdf4', border: '1px solid #bbf7d0', color: '#166534' }}>
          <strong>Farmer</strong>
          <div style={{ opacity: 0.85 }}>Harvest lots, grading &amp; FEFO rotation</div>
        </div>
        <div style={{ padding: '0.55rem 0.7rem', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0', color: '#334155' }}>
          <strong>Wholesale Retailer</strong>
          <div style={{ opacity: 0.85 }}>Consignments, storage &amp; waste tracking</div>
        </div>
      </div>}
      {!isRegister && !isForgot && <div style={{ padding: '0.55rem 0.75rem', marginBottom: '1rem', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: '0.8rem', color: '#475569' }}>
        One sign-in for <strong>Farmer</strong>, <strong>Wholesale Retailer</strong>, and <strong>Administrator</strong> accounts. Your role dashboard opens automatically.
      </div>}
      {!isForgot && <form onSubmit={submit}>
        {isRegister && <label><User size={16} />Full name<input name="display_name" autoComplete="name" required maxLength={100} placeholder="Your name" /></label>}
        <label><Mail size={16} />Email address<input name="email" type="email" autoComplete="email" required maxLength={254} placeholder="you@example.com" /></label>
        {isRegister && <label>Account type<select name="role" defaultValue="farmer" required><option value="farmer">Farmer</option><option value="wholesaler">Wholesale retailer</option></select></label>}
        <label style={{ position: 'relative' }}>
          <ShieldCheck size={16} />Password
          <input
            name="password"
            type={showPassword ? 'text' : 'password'}
            autoComplete={isRegister ? 'new-password' : 'current-password'}
            minLength={isRegister ? 10 : 1}
            maxLength={256}
            required
            placeholder={isRegister ? 'At least 10 characters' : 'Your password'}
            style={{ paddingRight: '2.5rem' }}
          />
          <button
            type="button"
            onClick={() => setShowPassword(value => !value)}
            aria-label={showPassword ? 'Hide password' : 'Show password'}
            style={{ position: 'absolute', right: '0.65rem', bottom: '0.65rem', background: 'none', border: 'none', cursor: 'pointer', color: '#64748b', display: 'flex', padding: 0 }}
          >
            {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
          </button>
        </label>
        {error && <div className="error-box" role="alert">{error}</div>}
        <button className="primary-button full" disabled={working}>{working ? 'Please wait...' : isRegister ? 'Create account' : 'Sign in'} <ArrowRight size={16} /></button>
      </form>}
      <div className="auth-footer">{isRegister ? <>Already have an account? <Link to="/login">Sign in</Link></> : <>Need an account? <Link to="/register">Register as a farmer or wholesale retailer</Link></>}</div>
      <p className="guest-access">Browsing as a customer? <Link to="/analyze">Continue without signing in</Link></p>
    </div>
  </div>
}

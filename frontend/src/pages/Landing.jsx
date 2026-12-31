import React from 'react'
import { ArrowRight, BarChart3, BrainCircuit, CheckCircle2, Leaf, Menu, ScanLine, ShieldCheck, Sprout, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useState } from 'react'

export default function Landing() {
  const [menuOpen, setMenuOpen] = useState(false)
  return <div className="landing-page">
    <header className="landing-nav">
      <Link to="/" className="landing-brand"><span className="landing-mark"><Leaf size={20} /></span><span><strong>EcoVision AI</strong><small>SMART FOOD SYSTEMS</small></span></Link>
      <button className="landing-menu" onClick={() => setMenuOpen(!menuOpen)} aria-label="Toggle navigation">{menuOpen ? <X size={21} /> : <Menu size={21} />}</button>
      <nav className={menuOpen ? 'landing-links open' : 'landing-links'}><a href="#features" onClick={() => setMenuOpen(false)}>Features</a><a href="#workflow" onClick={() => setMenuOpen(false)}>How it works</a><a href="#about" onClick={() => setMenuOpen(false)}>About</a><a href="#contact" onClick={() => setMenuOpen(false)}>Contact</a><Link to="/login" onClick={() => setMenuOpen(false)}>Log in</Link><Link to="/analyze" className="landing-cta" onClick={() => setMenuOpen(false)}>Get started <ArrowRight size={15} /></Link></nav>
    </header>
    <main>
      <section className="landing-hero">
        <div className="hero-copy"><div className="hero-kicker"><span className="pulse" /> AI-powered quality intelligence</div><h1>Smarter fruit quality.<br /><em>Less food waste.</em></h1><p>Intelligent fruit quality assessment, shelf-life prediction and sustainable food waste management in one focused workspace.</p><div className="hero-actions"><Link to="/analyze" className="landing-primary">Analyze fruit <ArrowRight size={17} /></Link><Link to="/dashboard" className="landing-secondary">Explore dashboard <BarChart3 size={16} /></Link></div><div className="hero-trust"><ShieldCheck size={17} /><span>Powered by YOLOv11 computer vision</span><span className="trust-separator" /> <span>Local, explainable insights</span></div></div>
        <div className="hero-visual"><div className="visual-ring" /><div className="fruit-image"><img src="https://images.unsplash.com/photo-1610832958506-aa56368176cf?auto=format&fit=crop&w=1000&q=85" alt="Fresh assorted fruit" /></div><div className="float-card detection-card"><span className="float-icon green"><ScanLine size={17} /></span><span><small>AI detection</small><strong>YOLOv11 <b>16 trained classes</b></strong></span></div><div className="float-card risk-card"><span className="float-icon mint"><Sprout size={17} /></span><span><small>Waste risk</small><strong>Low <i>●</i></strong></span></div><div className="float-card shelf-card"><span className="float-icon amber"><CheckCircle2 size={17} /></span><span><small>Estimated shelf life</small><strong>5–10 days</strong></span></div></div>
      </section>
      <section className="landing-stats" id="features"><div><strong>16</strong><span>Trained fruit classes</span></div><div><strong>YOLOv11</strong><span>Existing trained model</span></div><div><strong><BrainCircuit size={20} />On demand</strong><span>Image analysis</span></div><div><strong><Sprout size={20} />Rule-based</strong><span>Recommendations</span></div><div><strong><Leaf size={20} />Recorded</strong><span>Waste management</span></div></section>
      <section className="landing-feature-band" id="workflow"><div className="landing-section-intro"><span className="eyebrow">One clear workflow</span><h2>From image to better action.</h2><p>Turn a simple fruit photo into a decision your team can trust, understand, and act on.</p></div><div className="workflow-grid"><div className="workflow-item"><span>01</span><ScanLine size={22} /><h3>See</h3><p>Upload an image and let YOLOv11 identify fruit and condition.</p></div><div className="workflow-item"><span>02</span><BarChart3 size={22} /><h3>Understand</h3><p>Translate detections into quality, shelf-life, and waste-risk signals.</p></div><div className="workflow-item"><span>03</span><Sprout size={22} /><h3>Act</h3><p>Use practical recommendations to prioritize sale, storage, or composting.</p></div></div></section>
      <section className="landing-bottom" id="about"><div><span className="eyebrow">Built for responsible decisions</span><h2>Better visibility.<br />A lighter footprint.</h2></div><div className="bottom-copy"><p>EcoVision AI helps growers, retailers, and food teams make quality visible before a good fruit becomes waste.</p><Link to="/about" className="text-link">Explore the methodology <ArrowRight size={15} /></Link></div></section>
      <footer className="landing-footer" id="contact"><span>© 2026 EcoVision AI</span><span>Intelligent fruit quality management</span><Link to="/contact">Contact the project <ArrowRight size={14} /></Link></footer>
    </main>
  </div>
}

import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import shoppilotLogo from '../../assets/shoppilot-logo.png';
import './ExhibitionPage.css';

const HIGHLIGHTS = [
  'Smart Orders & Instant Billing',
  'Live Inventory & Low-Stock Alerts',
  'Digital Customer Khata & Reminders',
  'Real-Time Sales & Profit Reports',
] as const;

export function ExhibitionPage() {
  const navigate = useNavigate();
  const [activeIndex, setActiveIndex] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(
    () => typeof document !== 'undefined' && Boolean(document.fullscreenElement),
  );

  // Rotate feature highlights smoothly for exhibition visitors
  useEffect(() => {
    const id = window.setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % HIGHLIGHTS.length);
    }, 3400);
    return () => window.clearInterval(id);
  }, []);

  // Track fullscreen changes (including Esc exit)
  useEffect(() => {
    function handleFsChange() {
      setIsFullscreen(Boolean(document.fullscreenElement));
    }
    document.addEventListener('fullscreenchange', handleFsChange);
    return () => document.removeEventListener('fullscreenchange', handleFsChange);
  }, []);

  // Allow pressing Enter or Space to launch the dashboard
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'f' || e.key === 'F') {
        e.preventDefault();
        toggleFullscreen();
        return;
      }
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        navigate('/orders');
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  });

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {
        // Ignore if browser blocks fullscreen without gesture
      });
    } else {
      document.exitFullscreen?.().catch(() => {
        // Ignore exit errors
      });
    }
  }

  return (
    <main className="exh-root" aria-label="ShopPilot exhibition showcase">
      <div className="exh-grid" aria-hidden="true" />
      <div className="exh-orb exh-orb--one" aria-hidden="true" />
      <div className="exh-orb exh-orb--two" aria-hidden="true" />
      <div className="exh-orb exh-orb--three" aria-hidden="true" />

      <header className="exh-topbar">
        <span className="exh-status-pill">
          <span className="exh-status-dot" aria-hidden="true" />
          Live Exhibition Demo
        </span>

        <button
          type="button"
          className="exh-fs-btn"
          onClick={toggleFullscreen}
          aria-label={isFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'}
        >
          {isFullscreen ? 'Exit Fullscreen' : 'Fullscreen (F)'}
        </button>
      </header>

      <section className="exh-center">
        <div className="exh-stage" aria-hidden="true">
          <div className="exh-ring exh-ring--outer" />
          <div className="exh-ring exh-ring--dashed" />
          <div className="exh-halo" />
          <div className="exh-medallion">
            <img src={shoppilotLogo} alt="ShopPilot logo" className="exh-logo" />
          </div>
        </div>

        <h1 className="exh-title">ShopPilot</h1>
        <p className="exh-subtitle">Smart Shop Operations &amp; Automated Billing</p>

        <div className="exh-highlight-wrap" aria-live="polite">
          <div key={activeIndex} className="exh-highlight">
            <span className="exh-highlight-badge" aria-hidden="true" />
            <span>{HIGHLIGHTS[activeIndex]}</span>
          </div>
          <div className="exh-dots" aria-hidden="true">
            {HIGHLIGHTS.map((label, idx) => (
              <span
                key={label}
                className={idx === activeIndex ? 'exh-dot exh-dot--active' : 'exh-dot'}
              />
            ))}
          </div>
        </div>

        <button
          type="button"
          className="exh-cta"
          onClick={() => navigate('/orders')}
        >
          Enter Dashboard
          <span aria-hidden="true">→</span>
        </button>
      </section>

      <p className="exh-footer-hint">Press Enter to launch · F for fullscreen</p>
    </main>
  );
}


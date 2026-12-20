import React, { useState } from 'react';
import {
  Folder,
  MessageSquare,
  Sliders,
  User,
  Sparkles,
  Layers,
  Cpu,
  Home,
  ChevronRight,
  Sun,
  Moon
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import ThemeToggle from './ThemeToggle';

export default function Header({
  activeTab,
  setActiveTab,
  activeEngine,
  setActiveEngine,
  systemStatus,
  onOpenStatusModal,
  onOpenAuthModal,
  selectedDocument
}) {
  const { user } = useAuth();
  const [isHovered, setIsHovered] = useState(false);
  const isGpu = systemStatus?.device === 'cuda';

  const navItems = [
    { id: 'home', label: 'Home', icon: Home },
    { id: 'library', label: '1. Library', icon: Folder },
    {
      id: 'understanding',
      label: '2. QA & Chat',
      icon: MessageSquare,
      hasDot: Boolean(selectedDocument),
      dotTitle: selectedDocument ? `Active: ${selectedDocument.filename}` : undefined
    },
    { id: 'specs', label: '3. Specs', icon: Sliders },
    { id: 'manipulation', label: '4. Manipulation', icon: Sparkles }
  ];

  return (
    <aside
      className={`app-sidebar hoverable-sidebar ${isHovered ? 'expanded' : ''}`}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      aria-label="Application navigation"
    >
      {/* Top Section: Brand & Navigation */}
      <div className="sidebar-top">
        {/* Brand Monogram & Full Logo */}
        <div
          className="sidebar-brand cursor-pointer"
          onClick={() => setActiveTab('home')}
          title="DuoDoc // Multimodal Intelligence"
        >
          <div className="brand-icon-box">
            <Layers size={20} className="brand-logo-icon" />
          </div>
          <div className="brand-text-block">
            <span className="brand-name">DUODOC</span>
            <span className="brand-sub">MULTIMODAL INTELLIGENCE</span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="sidebar-nav-menu">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;

            return (
              <button
                key={item.id}
                type="button"
                className={`sidebar-nav-item ${isActive ? 'active' : ''}`}
                onClick={() => setActiveTab(item.id)}
                title={item.label}
              >
                <div className="nav-item-icon-wrap">
                  <Icon size={18} />
                  {item.hasDot && (
                    <span className="active-doc-badge-dot" title={item.dotTitle} />
                  )}
                </div>
                <span className="nav-item-label">{item.label}</span>
                {isActive && isHovered && (
                  <span className="active-nav-indicator" />
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Section: Controls, System, Theme & Profile */}
      <div className="sidebar-bottom">
        {/* Engine Selector */}
        <div className="sidebar-engine-box" title={`Active Engine: ${activeEngine}`}>
          <div className="sidebar-icon-wrap">
            <Cpu size={16} className="text-accent opacity-90" />
          </div>
          <div className="sidebar-engine-content">
            <span className="sidebar-engine-caption">ENGINE</span>
            <select
              className="sidebar-engine-select"
              value={activeEngine}
              onChange={(e) => setActiveEngine(e.target.value)}
            >
              <option value="qwopus-9b">Strata AI (Qwen4 / Inkling-2)</option>
              <option value="dual-layer-vlm">Dual-Layer VLM (Qwen2-VL)</option>
              <option value="custom-compact">Custom Baseline (~3.9M)</option>
            </select>
          </div>
        </div>

        {/* System Hardware Status */}
        <button
          type="button"
          className="sidebar-status-btn"
          onClick={onOpenStatusModal}
          title={isGpu ? 'RTX 4050 6GB • CUDA Active' : 'CPU Baseline Mode'}
        >
          <span className="status-dot flex-shrink-0" />
          <span className="sidebar-status-label truncate">
            {isGpu ? 'RTX 4050 CUDA' : 'CPU Mode'}
          </span>
        </button>

        {/* Theme Switcher */}
        <div className="sidebar-theme-wrap">
          <ThemeToggle />
        </div>

        {/* User Account / Profile */}
        <button
          type="button"
          className="sidebar-user-btn"
          onClick={() => setActiveTab(user && user.username !== 'guest' ? 'profile' : 'login')}
          title={user && user.username !== 'guest' ? 'Account Profile' : 'Sign In'}
        >
          <div className="sidebar-user-avatar">
            <User size={15} />
          </div>
          <div className="sidebar-user-info">
            <span className="sidebar-username truncate">
              {user && user.username !== 'guest' ? user.name || user.username : 'Sign In'}
            </span>
            <span className={`role-pill role-${user?.role || 'user'}`}>
              {(user?.role || 'user').toUpperCase()}
            </span>
          </div>
        </button>
      </div>
    </aside>
  );
}

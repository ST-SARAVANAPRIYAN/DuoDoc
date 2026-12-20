import React, { useState } from 'react';
import { X, Folder, Plus } from 'lucide-react';
import { createFolder } from '../api/libraryApi';

const COLOR_OPTIONS = [
  { label: 'Amber', value: '#f59e0b' },
  { label: 'Sunset Coral', value: '#f97316' },
  { label: 'Gold', value: '#fbbf24' },
  { label: 'Terracotta', value: '#ea580c' },
  { label: 'Emerald', value: '#10b981' },
  { label: 'Rose', value: '#f43f5e' }
];

export default function CreateFolderModal({ isOpen, onClose, onCreated }) {
  const [name, setName] = useState('');
  const [color, setColor] = useState('#f59e0b');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;

    setError(null);
    setLoading(true);
    try {
      const res = await createFolder({
        name: name.trim(),
        color,
        icon: 'folder',
        description: description.trim()
      });
      setName('');
      setDescription('');
      onCreated(res);
      onClose();
    } catch (err) {
      setError(err.message || 'Failed to create folder');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="neo-modal-backdrop" onClick={onClose}>
      <div className="neo-modal-window neo-window" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header-clean flex items-center justify-between p-4 pb-3 border-b border-[var(--border-color)]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[var(--accent)]/15 border border-[var(--accent)]/30 flex items-center justify-center text-[var(--accent)]">
              <Folder size={15} />
            </div>
            <div>
              <h3 className="text-sm font-bold text-[var(--heading)]">Create New Category</h3>
              <p className="text-[11px] text-[var(--text-dim)]">Organize documents into dedicated collections</p>
            </div>
          </div>
          <button
            type="button"
            className="w-8 h-8 rounded-lg flex items-center justify-center text-[var(--text-dim)] hover:text-[var(--heading)] hover:bg-[var(--bg-soft)] transition-colors"
            onClick={onClose}
            aria-label="Close modal"
          >
            <X size={16} />
          </button>
        </div>

        <div className="neo-window-body">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="neo-label">Category / Folder Name *</label>
              <input
                type="text"
                className="neo-input"
                placeholder="e.g. Cognitive Systems Research"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoFocus
                required
              />
            </div>

            <div>
              <label className="neo-label">Color Accent</label>
              <div className="flex gap-2 mt-1">
                {COLOR_OPTIONS.map((c) => (
                  <button
                    key={c.value}
                    type="button"
                    className={`color-pick-swatch ${color === c.value ? 'selected' : ''}`}
                    style={{ backgroundColor: c.value }}
                    onClick={() => setColor(c.value)}
                    title={c.label}
                  />
                ))}
              </div>
            </div>

            <div>
              <label className="neo-label">Description (Optional)</label>
              <input
                type="text"
                className="neo-input"
                placeholder="Brief purpose of this folder..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>

            {error && (
              <div className="neo-alert-box text-xs">
                <span>⚠️ {error}</span>
              </div>
            )}

            <div className="flex gap-2 pt-2">
              <button
                type="button"
                className="neo-btn-secondary flex-1"
                onClick={onClose}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="neo-btn-primary flex-1"
                disabled={loading || !name.trim()}
              >
                <Plus size={14} className="mr-1 inline" />
                {loading ? 'Creating...' : 'Create Folder'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

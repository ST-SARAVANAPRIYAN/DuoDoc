import React, { useState, useEffect } from 'react';
import {
  Folder,
  Plus,
  Search,
  FileText,
  Trash2,
  MoreVertical,
  ExternalLink,
  Tag,
  Upload,
  Calendar,
  Layers,
  ArrowRight,
  FolderPlus,
  Sparkles,
  Move,
  Check,
  Edit3,
  X
} from 'lucide-react';
import { getFolders, getDocuments, deleteDocument, deleteFolder, moveDocument } from '../api/libraryApi';
import { useAuth } from '../context/AuthContext';
import ThemeToggle from '../components/ThemeToggle';
import AuthModal from '../components/AuthModal';
import CreateFolderModal from '../components/CreateFolderModal';
import ImportDocumentModal from '../components/ImportDocumentModal';

export default function DocumentLibraryView({ onSelectDocument }) {
  const { user } = useAuth();
  const [folders, setFolders] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [selectedFolderId, setSelectedFolderId] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [fileTypeFilter, setFileTypeFilter] = useState('all');
  const [isLoading, setIsLoading] = useState(true);

  // Modals
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [isCreateFolderOpen, setIsCreateFolderOpen] = useState(false);
  const [isImportOpen, setIsImportOpen] = useState(false);
  const [movingDocId, setMovingDocId] = useState(null);
  const [modeModalDoc, setModeModalDoc] = useState(null);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [foldersRes, docsRes] = await Promise.all([
        getFolders(),
        getDocuments({
          folderId: selectedFolderId,
          search: searchQuery,
          fileType: fileTypeFilter
        })
      ]);
      setFolders(foldersRes.folders || []);
      setDocuments(docsRes.documents || []);
    } catch (err) {
      console.error('Failed to load library data:', err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedFolderId, fileTypeFilter]);

  // Debounced search
  useEffect(() => {
    const timer = setTimeout(() => {
      getDocuments({
        folderId: selectedFolderId,
        search: searchQuery,
        fileType: fileTypeFilter
      }).then((res) => setDocuments(res.documents || []));
    }, 200);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const handleDeleteDoc = async (e, docId) => {
    e.stopPropagation();
    if (!window.confirm('Are you sure you want to delete this document from the library?')) return;
    try {
      await deleteDocument(docId);
      loadData();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleDeleteFolder = async (e, folderId, folderName) => {
    e.stopPropagation();
    if (!window.confirm(`Delete folder '${folderName}'? Contained documents will become Uncategorized.`)) return;
    try {
      await deleteFolder(folderId);
      if (selectedFolderId === folderId) setSelectedFolderId('all');
      loadData();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleMoveDoc = async (e, docId, targetFolderId) => {
    e.stopPropagation();
    try {
      await moveDocument(docId, targetFolderId || null);
      setMovingDocId(null);
      loadData();
    } catch (err) {
      alert(err.message);
    }
  };

  const activeFolder = folders.find((f) => f.id === selectedFolderId);

  return (
    <div className="library-root portfolio-root">
      {/* Library Banner / Action Bar */}
      <div className="library-action-bar glass-panel">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[var(--accent)]/15 border border-[var(--accent)]/30 flex items-center justify-center text-[var(--accent)]">
            <Layers size={18} />
          </div>
          <div>
            <h1 className="text-sm font-bold text-[var(--heading)] tracking-wide">Document Library</h1>
            <p className="text-[11px] text-[var(--text-dim)]">Multimodal document understanding, grounding, and manipulation catalog</p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            className="neo-btn"
            onClick={() => setIsCreateFolderOpen(true)}
          >
            <FolderPlus size={14} />
            <span>New Category</span>
          </button>

          <button
            type="button"
            className="neo-btn-primary flex items-center gap-1.5"
            onClick={() => setIsImportOpen(true)}
          >
            <Upload size={14} />
            <span>Import Document</span>
          </button>
        </div>
      </div>

      {/* Main Workspace Layout */}
      <div className="library-container">
        {/* Left Sidebar: Categories & Folders */}
        <aside className="library-sidebar glass-panel">
          <div className="sidebar-header-clean">
            <span className="sidebar-header-title">Collections</span>
            <span className="text-[11px] text-[var(--text-dim)] font-medium">{documents.length} files</span>
          </div>

          <div className="sidebar-content">
            <div className="sidebar-nav-group">
              <button
                type="button"
                className={`sidebar-folder-btn ${selectedFolderId === 'all' ? 'active' : ''}`}
                onClick={() => setSelectedFolderId('all')}
              >
                <Layers size={15} className="mr-2 text-[var(--accent)]" />
                <span className="flex-1 text-left font-medium">All Documents</span>
                <span className="folder-count-badge">{documents.length}</span>
              </button>

              <button
                type="button"
                className={`sidebar-folder-btn ${selectedFolderId === 'uncategorized' ? 'active' : ''}`}
                onClick={() => setSelectedFolderId('uncategorized')}
              >
                <FileText size={15} className="mr-2 opacity-60" />
                <span className="flex-1 text-left font-medium">Uncategorized</span>
              </button>
            </div>

            {/* Custom Folders Section */}
            <div className="sidebar-section-divider">
              <span className="text-[10px] font-semibold tracking-wider text-[var(--text-dim)] uppercase">
                Categories ({folders.length})
              </span>
              <button
                type="button"
                className="category-add-icon-btn"
                onClick={() => setIsCreateFolderOpen(true)}
                title="Create New Category / Folder"
              >
                <Plus size={13} />
              </button>
            </div>

            <div className="custom-folders-list">
              {folders.map((f) => (
                <div
                  key={f.id}
                  className={`sidebar-folder-row ${selectedFolderId === f.id ? 'active' : ''}`}
                  onClick={() => setSelectedFolderId(f.id)}
                >
                  <span
                    className="folder-color-dot"
                    style={{ backgroundColor: f.color || '#f59e0b' }}
                  />
                  <span className="folder-name flex-1 truncate font-medium">
                    {f.name}
                  </span>
                  <span className="folder-count-badge mr-1">{f.doc_count || 0}</span>
                  <button
                    type="button"
                    className="folder-del-btn"
                    onClick={(e) => handleDeleteFolder(e, f.id, f.name)}
                    title="Delete Category"
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              ))}

              <button
                type="button"
                className="add-folder-dashed-btn mt-2"
                onClick={() => setIsCreateFolderOpen(true)}
              >
                <FolderPlus size={14} className="mr-1.5" />
                <span>+ Add Category</span>
              </button>
            </div>
          </div>
        </aside>

        {/* Main Content: Search Bar & Documents Grid */}
        <main className="library-main">
          {/* Filter Bar */}
          <div className="library-filter-bar glass-panel">
            <div className="search-box-wrapper flex-1 flex items-center gap-2">
              <Search size={16} className="opacity-60 text-[var(--accent)]" />
              <input
                type="text"
                className="search-input"
                placeholder="Search documents by title, tags, or file name..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>

            <div className="format-pills flex items-center gap-1">
              {['all', 'pdf', 'docx'].map((ft) => (
                <button
                  key={ft}
                  type="button"
                  className={`format-pill ${fileTypeFilter === ft ? 'active' : ''}`}
                  onClick={() => setFileTypeFilter(ft)}
                >
                  {ft.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {/* Active Folder Header */}
          <div className="category-header-banner">
            <div>
              <h2 className="text-xl font-bold flex items-center gap-2 font-sans text-[var(--heading)]">
                {activeFolder ? (
                  <>
                    <span
                      className="inline-block w-3 h-3 rounded-full"
                      style={{ backgroundColor: activeFolder.color || '#f59e0b' }}
                    />
                    <span>{activeFolder.name}</span>
                  </>
                ) : selectedFolderId === 'uncategorized' ? (
                  <span>Uncategorized Files</span>
                ) : (
                  <span>All Documents ({documents.length})</span>
                )}
              </h2>
              {activeFolder?.description && (
                <p className="text-xs text-[var(--text-dim)] mt-0.5">{activeFolder.description}</p>
              )}
            </div>

            <div className="text-xs text-[var(--text-dim)] font-medium">
              Showing {documents.length} document{documents.length !== 1 ? 's' : ''}
            </div>
          </div>

          {/* Document Cards Grid */}
          {isLoading ? (
            <div className="grid-loading-box glass-panel p-8 text-center text-sm text-[var(--text-dim)]">
              Loading document library...
            </div>
          ) : documents.length === 0 ? (
            <div className="empty-library-box glass-panel p-8 text-center">
              <FileText size={48} className="mx-auto opacity-40 mb-3 text-[var(--accent)]" />
              <h3 className="font-bold text-base text-[var(--heading)] mb-1">No documents in this view</h3>
              <p className="text-xs text-[var(--text-dim)] mb-4 max-w-md mx-auto">
                Import a research paper, Word document (.docx), or report to start exploring with multimodal AI and interactive chat.
              </p>
              <button
                type="button"
                className="neo-btn-primary"
                onClick={() => setIsImportOpen(true)}
              >
                <Upload size={14} className="mr-1.5 inline" />
                Import Document
              </button>
            </div>
          ) : (
            <div className="documents-bento-grid">
              {documents.map((doc) => {
                const isDocx = doc.file_type === 'docx';
                const isPdf = doc.file_type === 'pdf';

                return (
                  <article
                    key={doc.document_id}
                    className="doc-card glass-panel cursor-pointer group"
                    onClick={() => setModeModalDoc(doc)}
                  >
                    {/* Modern Top Row: Format Badge, Category Pill, Quick Action Buttons */}
                    <div className="doc-card-top-bar flex items-center justify-between p-3 pb-2 border-b border-[var(--border-color)]">
                      <div className="flex items-center gap-1.5 truncate mr-2">
                        <span className={`file-format-badge format-${doc.file_type}`}>
                          {doc.file_type.toUpperCase()}
                        </span>
                        {doc.folder_name && (
                          <span
                            className="doc-folder-pill truncate max-w-[120px]"
                            style={{ borderColor: doc.folder_color ? `${doc.folder_color}40` : 'rgba(245, 158, 11, 0.25)' }}
                          >
                            <span
                              className="folder-dot"
                              style={{ backgroundColor: doc.folder_color || '#f59e0b' }}
                            />
                            {doc.folder_name}
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                        {/* Move Folder Menu Toggle */}
                        <div className="relative">
                          <button
                            type="button"
                            className="card-quick-icon-btn"
                            onClick={() => setMovingDocId(movingDocId === doc.document_id ? null : doc.document_id)}
                            title="Move to Category"
                          >
                            <Move size={12} />
                          </button>

                          {movingDocId === doc.document_id && (
                            <div className="folder-move-dropdown glass-panel">
                              <div className="dropdown-title">Move to Category</div>
                              <button
                                type="button"
                                className="dropdown-item"
                                onClick={(e) => handleMoveDoc(e, doc.document_id, null)}
                              >
                                📁 Uncategorized
                              </button>
                              {folders.map((f) => (
                                <button
                                  key={f.id}
                                  type="button"
                                  className={`dropdown-item ${doc.folder_id === f.id ? 'active' : ''}`}
                                  onClick={(e) => handleMoveDoc(e, doc.document_id, f.id)}
                                >
                                  <span
                                    className="folder-dot mr-1.5"
                                    style={{ backgroundColor: f.color }}
                                  />
                                  <span>{f.name}</span>
                                  {doc.folder_id === f.id && <Check size={12} className="ml-auto text-emerald-400" />}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>

                        {/* Delete Button */}
                        <button
                          type="button"
                          className="card-quick-icon-btn hover:text-rose-400 hover:bg-rose-500/10"
                          onClick={(e) => handleDeleteDoc(e, doc.document_id)}
                          title="Delete Document"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </div>

                    {/* Card Body */}
                    <div className="doc-card-body">
                      <h3 className="doc-card-title" title={doc.title || doc.filename}>
                        {doc.title || doc.filename}
                      </h3>

                      <div className="doc-meta-row">
                        <span className="doc-meta-pill">
                          <Layers size={11} className="mr-1 inline text-[var(--accent)]" />
                          {doc.page_count} {doc.page_count === 1 ? 'Page' : 'Pages'}
                        </span>
                        <span className="doc-meta-pill">
                          {(doc.file_size / 1024 / 1024).toFixed(1)} MB
                        </span>
                        <span className="doc-meta-subtle truncate" title={doc.filename}>
                          {doc.filename}
                        </span>
                      </div>

                      {/* Card Footer Actions: Understand vs Manipulate Direct Buttons */}
                      <div className="doc-card-footer flex items-center gap-2 pt-3" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          className="card-action-btn card-action-btn-secondary"
                          onClick={() => onSelectDocument(doc, 'understanding')}
                          title="Ask questions & multimodal grounding"
                        >
                          <Sparkles size={12} className="text-cyan-400" />
                          <span>Understand</span>
                        </button>

                        <button
                          type="button"
                          className="card-action-btn card-action-btn-primary"
                          onClick={() => onSelectDocument(doc, 'manipulation')}
                          title="Open in Document Studio & Autonomous Manipulation Agent"
                        >
                          <Edit3 size={12} />
                          <span>Manipulate</span>
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </main>
      </div>

      {/* Modals */}
      <AuthModal isOpen={isAuthOpen} onClose={() => setIsAuthOpen(false)} />
      <CreateFolderModal
        isOpen={isCreateFolderOpen}
        onClose={() => setIsCreateFolderOpen(false)}
        onCreated={() => loadData()}
      />
      <ImportDocumentModal
        isOpen={isImportOpen}
        onClose={() => setIsImportOpen(false)}
        folders={folders}
        onUploaded={() => loadData()}
      />

      {/* Workspace Mode Selection Modal */}
      {modeModalDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md p-4 animate-in fade-in duration-150">
          <div className="w-full max-w-xl bg-[var(--panel)] border border-[var(--border-color)] rounded-2xl shadow-2xl p-6 animate-in zoom-in-95 duration-150">
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-[var(--border-color)] pb-3 mb-4">
              <div>
                <h3 className="text-base font-bold text-[var(--heading)]">
                  Choose Workspace Mode
                </h3>
                <p className="text-xs text-[var(--text-dim)]">Select an intelligence mode to open this document</p>
              </div>
              <button
                type="button"
                className="w-8 h-8 rounded-lg flex items-center justify-center text-[var(--text-dim)] hover:text-[var(--heading)] hover:bg-[var(--bg-soft)] transition-colors"
                onClick={() => setModeModalDoc(null)}
                title="Close"
              >
                <X size={16} />
              </button>
            </div>

            {/* Target Document Banner */}
            <div className="mb-5 p-3.5 rounded-xl bg-[var(--bg-soft)] border border-[var(--border-color)]">
              <div className="text-[10px] font-semibold text-[var(--accent)] mb-0.5 tracking-wider uppercase">
                Selected Document
              </div>
              <h3 className="text-sm font-bold text-[var(--heading)] truncate">
                {modeModalDoc.title || modeModalDoc.filename}
              </h3>
              <p className="text-xs text-[var(--text-dim)] mt-1">
                {modeModalDoc.page_count} {modeModalDoc.page_count === 1 ? 'Page' : 'Pages'} • {(modeModalDoc.file_size / 1024 / 1024).toFixed(1)} MB • Format: {modeModalDoc.file_type?.toUpperCase()}
              </p>
            </div>

            {/* Mode Choice Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-3">
              {/* Understanding Card */}
              <button
                type="button"
                className="text-left p-4 rounded-xl border border-[var(--border-color)] hover:border-cyan-400/60 bg-[var(--bg-soft)] hover:bg-cyan-500/5 transition-all cursor-pointer flex flex-col justify-between group"
                onClick={() => {
                  const target = modeModalDoc;
                  setModeModalDoc(null);
                  onSelectDocument(target, 'understanding');
                }}
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-400/30 flex items-center justify-center text-cyan-400">
                      <Sparkles size={20} />
                    </div>
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-cyan-400/10 text-cyan-400 border border-cyan-400/25">
                      QA &amp; RESEARCH
                    </span>
                  </div>
                  <h4 className="font-bold text-sm text-[var(--heading)] mb-1 group-hover:text-cyan-400 transition-colors">
                    Understanding View
                  </h4>
                  <p className="text-xs text-[var(--text-dim)] leading-relaxed">
                    Multimodal Q&amp;A, cross-page visual evidence clustering, visual region cropping, and citation verification sidecar.
                  </p>
                </div>
                <div className="mt-4 pt-3 border-t border-[var(--border-color)]/30 flex items-center justify-between text-xs font-semibold text-cyan-400">
                  <span>Open Workspace</span>
                  <ArrowRight size={14} className="group-hover:translate-x-1 transition-transform" />
                </div>
              </button>

              {/* Manipulation Card */}
              <button
                type="button"
                className="text-left p-4 rounded-xl border border-[var(--border-color)] hover:border-[var(--accent)]/60 bg-[var(--bg-soft)] hover:bg-[var(--accent)]/5 transition-all cursor-pointer flex flex-col justify-between group"
                onClick={() => {
                  const target = modeModalDoc;
                  setModeModalDoc(null);
                  onSelectDocument(target, 'manipulation');
                }}
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className="w-10 h-10 rounded-xl bg-[var(--accent)]/10 border border-[var(--accent)]/30 flex items-center justify-center text-[var(--accent)]">
                      <Edit3 size={20} />
                    </div>
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[var(--accent)]/10 text-[var(--accent)] border border-[var(--accent)]/25">
                      STUDIO AGENT
                    </span>
                  </div>
                  <h4 className="font-bold text-sm text-[var(--heading)] mb-1 group-hover:text-[var(--accent)] transition-colors">
                    Manipulation Studio
                  </h4>
                  <p className="text-xs text-[var(--text-dim)] leading-relaxed">
                    Natural language edits, autonomous instruction execution, diff review, and native document rendering.
                  </p>
                </div>
                <div className="mt-4 pt-3 border-t border-[var(--border-color)]/30 flex items-center justify-between text-xs font-semibold text-[var(--accent)]">
                  <span>Open Workspace</span>
                  <ArrowRight size={14} className="group-hover:translate-x-1 transition-transform" />
                </div>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

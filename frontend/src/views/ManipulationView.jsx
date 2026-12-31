import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  Edit3, Download, ShieldCheck, CheckCircle, CheckCircle2, AlertTriangle, ArrowRight,
  Loader2, Sparkles, RotateCcw, RotateCw, Folder, MousePointer,
  Type, AlignLeft, AlignCenter, AlignRight, Palette, Sliders, Check, X,
  FileText, Send, Bookmark, Eye, EyeOff, Columns, ZoomIn, ZoomOut,
  Maximize2, ArrowLeft, RefreshCw, Layers, History, Undo2, Redo2,
  Split, HelpCircle, ChevronDown, ChevronUp, Compass, Search, Wrench,
  Bold, Italic, Underline, Strikethrough, AlignJustify, Plus, Minus, Info,
  Subscript, Superscript, CaseSensitive, Eraser, PlusCircle, Brain, AlertCircle, Square, CornerDownRight, Save
} from 'lucide-react';

const MANIP_TOOL_LABELS = {
  get_document_outline: { running: 'Scanning Outline...', done: 'Outline', failed: 'Outline Failed' },
  inspect_page: { running: 'Scanning Page...', done: 'Page Scan', failed: 'Page Scan Failed' },
  search_document: { running: 'Searching...', done: 'Search', failed: 'Search Failed' },
  read_section: { running: 'Reading...', done: 'Read', failed: 'Read Failed' },
  locate_elements: { running: 'Locating...', done: 'Locate', failed: 'Locate Failed' },
  apply_style: { running: 'Styling...', done: 'Apply Style', failed: 'Style Failed' },
  replace_text: { running: 'Replacing...', done: 'Replace Text', failed: 'Replace Failed' },
  find_and_replace: { running: 'Replacing All...', done: 'Find & Replace', failed: 'Replace Failed' },
  clear_formatting: { running: 'Clearing Style...', done: 'Clear Style', failed: 'Clear Failed' },
  insert_content: { running: 'Inserting...', done: 'Insert', failed: 'Insert Failed' },
  delete_element: { running: 'Deleting...', done: 'Delete', failed: 'Delete Failed' },
  format_list: { running: 'Formatting List...', done: 'List Format', failed: 'List Failed' },
  set_block_type: { running: 'Converting Block...', done: 'Block Type', failed: 'Convert Failed' },
  edit_table_cell: { running: 'Editing Table...', done: 'Edit Cell', failed: 'Edit Cell Failed' },
  modify_table_structure: { running: 'Updating Table...', done: 'Table Structure', failed: 'Table Failed' },
  manage_page: { running: 'Updating Pages...', done: 'Page Layout', failed: 'Page Failed' },
  insert_chart: { running: 'Generating Chart...', done: 'Insert Chart', failed: 'Chart Failed' },
  insert_rich_section: { running: 'Inserting Section...', done: 'Rich Section', failed: 'Section Failed' },
  manage_headers_footers: { running: 'Updating Headers...', done: 'Header / Footer', failed: 'Header Failed' },
  inspect_geometry: { running: 'Auditing Layout...', done: 'Layout Audit', failed: 'Audit Failed' },
  compensate_reflow: { running: 'Reflowing...', done: 'Reflow', failed: 'Reflow Failed' },
  verify_mutation: { running: 'Verifying...', done: 'Verify', failed: 'Verify Failed' },
};

function getManipToolLabel(toolName, status) {
  const entry = MANIP_TOOL_LABELS[toolName];
  if (!entry) {
    if (status === 'running') return `${toolName}...`;
    if (status === 'failed') return `${toolName} Failed`;
    return toolName;
  }
  if (status === 'running') return entry.running;
  if (status === 'failed') return entry.failed;
  return entry.done;
}
import {
  uploadDocument, fetchDocument, runManipulation, streamManipulation,
  undoManipulation, redoManipulation, getCheckpoints, getExportUrl, saveDocument
} from '../api/client';
import { getDocuments, createBlankDocument } from '../api/libraryApi';
import ScrollableDocumentViewer from '../components/ScrollableDocumentViewer';
import OnlyOfficeDocumentViewer from '../components/OnlyOfficeDocumentViewer';
import TipTapDocumentEditor from '../components/TipTapDocumentEditor';

const withCacheBuster = (url) => {
  if (!url) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}t=${Date.now()}`;
};

export default function ManipulationView({ activeEngine, selectedDocument, onBackToLibrary }) {
  // Document State
  const [docSummary, setDocSummary] = useState(null);
  const [origPages, setOrigPages] = useState([]); // original unmodified pages backup

  // Editor Engine: 'canvas' (Exact LibreOffice/PyMuPDF Render) | 'tiptap' (Live Typing) | 'onlyoffice'
  const [editorEngine, setEditorEngine] = useState('canvas');
  const onlyOfficeRef = useRef(null);
  const tipTapRef = useRef(null);

  // View & Inspection Modes
  const [viewMode, setViewMode] = useState('modified'); // 'modified' | 'original'
  const [highlightChanges, setHighlightChanges] = useState(true);

  // Selected Target Element (from ScrollableDocumentViewer)
  const [selectedPassage, setSelectedPassage] = useState(null);

  // Last Mutation Details for Spotlight & Region Comparison
  const [lastMutationResult, setLastMutationResult] = useState(null);
  const [showComparisonModal, setShowComparisonModal] = useState(false);

  // Antigravity Checkpoint Ledger & History
  const [checkpointsList, setCheckpointsList] = useState([]);
  const [undoCount, setUndoCount] = useState(0);
  const [redoCount, setRedoCount] = useState(0);

  // Chat State
  const [messages, setMessages] = useState([]);
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [expandedDetails, setExpandedDetails] = useState({});
  const [expandedStepByMsg, setExpandedStepByMsg] = useState({});
  const [sidecarWidth, setSidecarWidth] = useState(390);
  const [isSaving, setIsSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState('idle');
  const [showNewDocModal, setShowNewDocModal] = useState(false);
  const [newDocTitle, setNewDocTitle] = useState('Untitled Document');
  const abortControllerRef = useRef(null);
  const steeringRef = useRef(false);

  const handleResizeMouseDown = (e) => {
    e.preventDefault();
    const startX = e.clientX;
    const startWidth = sidecarWidth;
    const onMouseMove = (moveEvt) => {
      const delta = startX - moveEvt.clientX;
      setSidecarWidth(Math.min(560, Math.max(320, startWidth + delta)));
    };
    const onMouseUp = () => {
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
    };
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
  };

  const handleStopStream = () => {
    steeringRef.current = false;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setMessages((prev) =>
      prev.map((m) =>
        m.status === 'running'
          ? {
              ...m,
              status: 'stopped',
              text: m.text || 'Stopped by user.',
              agentSteps: (m.agentSteps || []).map((s) => ({
                ...s,
                status: s.status === 'running' ? 'completed' : s.status,
              })),
            }
          : m
      )
    );
    setIsLoading(false);
  };

  const toggleStepDetail = (msgId, stepKey) => {
    setExpandedStepByMsg((prev) => ({
      ...prev,
      [msgId]: prev[msgId] === stepKey ? null : stepKey,
    }));
  };

  // Ribbon Formatting State
  const [activeFontFamily, setActiveFontFamily] = useState('LiberationSerif');
  const [activeFontSize, setActiveFontSize] = useState(24);
  const [isBoldActive, setIsBoldActive] = useState(false);
  const [isItalicActive, setIsItalicActive] = useState(false);
  const [isUnderlineActive, setIsUnderlineActive] = useState(false);
  const [isStrikeActive, setIsStrikeActive] = useState(false);
  const [isSubscriptActive, setIsSubscriptActive] = useState(false);
  const [isSuperscriptActive, setIsSuperscriptActive] = useState(false);
  const [showCaseDropdown, setShowCaseDropdown] = useState(false);
  const [isHighlightActive, setIsHighlightActive] = useState(false);
  const [activeTextColor, setActiveTextColor] = useState('#0F172A');
  const [activeAlign, setActiveAlign] = useState('center');
  const [activeLineSpacing, setActiveLineSpacing] = useState(1.15);
  const [showColorPicker, setShowColorPicker] = useState(false);
  const [customHexInput, setCustomHexInput] = useState('#0F172A');
  const [showInspector, setShowInspector] = useState(false);

  // Active selected element from AST
  const activeElement = useMemo(() => {
    if (!docSummary?.pages) return null;
    const targetPageIdx = selectedPassage ? selectedPassage.pageIdx : 0;
    const targetId = selectedPassage ? selectedPassage.elementId : 'heading_0_0';
    const page = docSummary.pages[targetPageIdx];
    return page?.elements?.find((e) => e.id === targetId) || null;
  }, [selectedPassage, docSummary]);

  // Two-way sync: Update Ribbon controls when a new element is clicked or AST mutates
  useEffect(() => {
    if (activeElement && activeElement.style) {
      const s = activeElement.style;
      if (s.font_family) setActiveFontFamily(s.font_family);
      if (s.font_size) setActiveFontSize(Math.round(s.font_size));
      setIsBoldActive(!!s.bold);
      setIsItalicActive(!!s.italic);
      setIsUnderlineActive(!!s.underline);
      setIsStrikeActive(!!s.strikethrough);
      setIsSubscriptActive(!!s.subscript);
      setIsSuperscriptActive(!!s.superscript);
      setIsHighlightActive(!!s.highlight);
      if (s.color) {
        setActiveTextColor(s.color);
        setCustomHexInput(s.color);
      }
      if (s.alignment) setActiveAlign(s.alignment);
      if (s.line_spacing) setActiveLineSpacing(s.line_spacing);
    }
  }, [activeElement]);

  // Library Document Picker Modal
  const [showLibraryModal, setShowLibraryModal] = useState(false);
  const [libraryDocs, setLibraryDocs] = useState([]);
  const [loadingDocs, setLoadingDocs] = useState(false);

  const fileInputRef = useRef(null);
  const viewerRef = useRef(null);
  const chatBottomRef = useRef(null);
  const textareaRef = useRef(null);

  // Auto-scroll sidecar chat to bottom
  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  // Load selected document when passed from Library or auto-load first doc
  useEffect(() => {
    if (selectedDocument) {
      loadDocById(selectedDocument.document_id);
    } else if (!docSummary) {
      getDocuments({ limit: 1 })
        .then((res) => {
          if (res.documents && res.documents.length > 0) {
            loadDocById(res.documents[0].document_id);
          }
        })
        .catch(() => {});
    }
  }, [selectedDocument]);

  const loadDocById = async (docId) => {
    setIsLoading(true);
    setError(null);
    try {
      const summary = await fetchDocument(docId);
      setDocSummary(summary);
      setOrigPages(summary.pages ? JSON.parse(JSON.stringify(summary.pages)) : []);
      setSelectedPassage(null);
      setLastMutationResult(null);
      setCheckpointsList([]);
      setViewMode('modified');

      setMessages([
        {
          id: `welcome-${Date.now()}`,
          role: 'assistant',
          text: `Loaded "${summary.filename}" (${summary.page_count} pages). Enter natural language instructions to style, format, or restructure elements.`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        }
      ]);

      const chk = await getCheckpoints(docId);
      setUndoCount(chk.undo_count || 0);
      setRedoCount(chk.redo_count || 0);
    } catch (err) {
      setError('Could not load document: ' + err.message);
    } finally {
      setIsLoading(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsLoading(true);
    setError(null);
    try {
      const summary = await uploadDocument(file);
      setDocSummary(summary);
      setOrigPages(summary.pages ? JSON.parse(JSON.stringify(summary.pages)) : []);
      setSelectedPassage(null);
      setLastMutationResult(null);
      setCheckpointsList([]);
      setViewMode('modified');

      setMessages([
        {
          id: `welcome-${Date.now()}`,
          role: 'assistant',
          text: `**Uploaded "${summary.filename}" (${summary.page_count} pages).**\n\nHigh-fidelity layout extracted via native office compiler. Enter manipulation directives below or click any element on the document canvas to target it.`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        }
      ]);

      const chk = await getCheckpoints(summary.document_id);
      setUndoCount(chk.undo_count || 0);
      setRedoCount(chk.redo_count || 0);
    } catch (err) {
      setError('Upload failed: ' + err.message);
    } finally {
      setIsLoading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleOpenLibrary = async () => {
    setShowLibraryModal(true);
    setLoadingDocs(true);
    try {
      const docs = await getDocuments();
      setLibraryDocs(docs || []);
    } catch (err) {
      setError('Could not load library documents: ' + err.message);
    } finally {
      setLoadingDocs(false);
    }
  };

  const handleCreateNewDoc = () => {
    setNewDocTitle('Untitled Document');
    setShowNewDocModal(true);
  };

  const submitCreateNewDoc = async (e) => {
    if (e) e.preventDefault();
    const titleToUse = (newDocTitle || '').trim() || 'Untitled Document';
    setShowNewDocModal(false);
    setIsLoading(true);
    setError(null);
    try {
      const res = await createBlankDocument(titleToUse);
      await loadDocById(res.document_id);
      setShowLibraryModal(false);
    } catch (err) {
      setError('Failed to create new document: ' + err.message);
      setIsLoading(false);
    }
  };

  const handleSaveDocument = async () => {
    if (!docSummary?.document_id || isSaving) return;
    setIsSaving(true);
    setSaveStatus('saving');
    setError(null);
    try {
      await saveDocument(docSummary.document_id);
      setSaveStatus('saved');
      setTimeout(() => setSaveStatus('idle'), 2500);
    } catch (err) {
      setSaveStatus('idle');
      setError('Save failed: ' + err.message);
    } finally {
      setIsSaving(false);
    }
  };

  // Element selection handler from ScrollableDocumentViewer
  const handleSelectPassage = (passageData) => {
    setSelectedPassage(passageData);
  };

  // View Mode Switcher: toggle between Modified vs Original
  const handleSwitchViewMode = (mode) => {
    setViewMode(mode);
  };

  // Compute the current display document summary based on viewMode
  const currentDisplayDocSummary = useMemo(() => {
    if (!docSummary) return null;
    if (viewMode === 'original' && origPages.length > 0) {
      return {
        ...docSummary,
        pages: origPages,
      };
    }
    return docSummary;
  }, [docSummary, origPages, viewMode]);

  // Compute activeCitation for ScrollableDocumentViewer spotlighting
  const activeCitation = useMemo(() => {
    if (!highlightChanges || !lastMutationResult || !lastMutationResult.target_bbox) {
      return null;
    }
    return {
      pageIdx: lastMutationResult.page_idx ?? 0,
      bbox: lastMutationResult.target_bbox,
      label: '✦ MODIFIED & VERIFIED',
    };
  }, [highlightChanges, lastMutationResult]);

  // Handle successful stream completion
  const handleStreamDone = (res, assistantMsgId, targetPageIdx) => {
    setUndoCount(res.undo_count || 0);
    setRedoCount(res.redo_count || 0);

    const hasMutations = Boolean(res.applied_plans && res.applied_plans.length > 0);
    let targetBbox = res.target_bbox;
    if (!targetBbox && res.target_element_id && docSummary?.pages?.[targetPageIdx]?.elements) {
      const found = docSummary.pages[targetPageIdx].elements.find((e) => e.id === res.target_element_id);
      if (found) targetBbox = found.bbox;
    }

    const mutResult = hasMutations
      ? {
          ...res,
          page_idx: targetPageIdx,
          target_bbox: targetBbox,
          before_image_url: origPages[targetPageIdx]?.image_url || docSummary?.pages?.[targetPageIdx]?.image_url,
        }
      : null;

    if (hasMutations && mutResult) {
      const effectivePageIdx = typeof res.page_idx === 'number' ? res.page_idx : targetPageIdx;
      mutResult.page_idx = effectivePageIdx;
      setLastMutationResult(mutResult);
      setViewMode('modified');
      setHighlightChanges(true);
      if (docSummary?.document_id) {
        const bustedUrl = withCacheBuster(res.re_rendered_image_url);
        const pageUrlMap = res.re_rendered_pages || {};
        fetchDocument(docSummary.document_id)
          .then((fresh) => {
            if (!fresh) return;
            Object.entries(pageUrlMap).forEach(([pKey, pUrl]) => {
              const pNum = Number(pKey);
              if (fresh.pages?.[pNum] && pUrl) {
                fresh.pages[pNum] = { ...fresh.pages[pNum], image_url: withCacheBuster(pUrl) };
              }
            });
            if (bustedUrl && fresh.pages?.[effectivePageIdx] && !pageUrlMap[String(effectivePageIdx)]) {
              fresh.pages[effectivePageIdx] = { ...fresh.pages[effectivePageIdx], image_url: bustedUrl };
            }
            setDocSummary(fresh);
          })
          .catch(() => {});
      }
    }

    // Forward planned mutation directly to ONLYOFFICE OneScript Bridge if active
    if (hasMutations && editorEngine === 'onlyoffice' && onlyOfficeRef.current) {
      const plansToExecute = res.applied_plans;

      plansToExecute.forEach((pPlan, pIdx) => {
        let targetEl = null;
        let targetElPageIdx = null;
        if (pPlan.target_id && docSummary?.pages) {
          for (let pgi = 0; pgi < docSummary.pages.length; pgi++) {
            const pg = docSummary.pages[pgi];
            const found = pg.elements?.find((e) => e.id === pPlan.target_id);
            if (found) {
              targetEl = found;
              targetElPageIdx = pgi;
              break;
            }
          }
        }
        const resolvedTargetText = pPlan.target_text || targetEl?.text || (pIdx === 0 ? selectedPassage?.selectedText : null) || null;
        const resolvedUpdates = {
          ...(pPlan.updates || {}),
          ...(pPlan.property ? { [pPlan.property]: pPlan.value } : {}),
        };
        const resolvedNewText = resolvedUpdates.text || pPlan.text || pPlan.newText || pPlan.value || '';

        onlyOfficeRef.current.executePluginAction({
          action: pPlan.operation || res.operation || 'SET_STYLE',
          paraIndex: selectedPassage?.paraIndex ?? res.target_index ?? null,
          targetText: resolvedTargetText,
          targetId: pPlan.target_id || res.target_element_id || selectedPassage?.elementId || null,
          targetType: targetEl?.type || (pPlan.target_id?.includes('heading') ? 'heading' : 'paragraph'),
          pageIdx: targetElPageIdx ?? res.page_idx ?? targetPageIdx,
          property: pPlan.property || res.property,
          value: pPlan.value ?? res.value,
          updates: resolvedUpdates,
          newText: resolvedNewText,
          text: resolvedNewText,
          bold: ('bold' in resolvedUpdates)
            ? (resolvedUpdates.bold === true || String(resolvedUpdates.bold).toLowerCase() === 'true')
            : ((pPlan.property || res.property) === 'bold' ? (pPlan.value === true || String(pPlan.value).toLowerCase() === 'true') : false),
          fontSize: (pPlan.property || res.property) === 'font_size' ? pPlan.value : (resolvedUpdates.font_size || null),
        });
      });
    }

    // Update docSummary page image & in-memory element styles
    if (res.re_rendered_image_url) {
      setDocSummary((prev) => {
        if (!prev || !prev.pages) return prev;
        const updatedPages = [...prev.pages];
        if (updatedPages[targetPageIdx]) {
          let updatedElements = updatedPages[targetPageIdx].elements || [];
          if (res.state_diff?.after && res.target_element_id) {
            const modifiedStyle = res.state_diff.after;
            updatedElements = updatedElements.map((el) => {
              if (el.id === res.target_element_id) {
                return {
                  ...el,
                  style: { ...(el.style || {}), ...modifiedStyle },
                };
              }
              return el;
            });
          }
          updatedPages[targetPageIdx] = {
            ...updatedPages[targetPageIdx],
            image_url: withCacheBuster(res.re_rendered_image_url),
            elements: updatedElements,
          };
        }
        return { ...prev, pages: updatedPages };
      });
    }

    // Scroll viewer to mutated element
    if (targetBbox && viewerRef.current) {
      viewerRef.current.scrollToPageAndBbox(targetPageIdx, targetBbox);
    }

    setMessages((prev) =>
      prev.map((m) =>
        m.id === assistantMsgId
          ? {
              ...m,
              status: res.success ? 'success' : 'failed',
              text: res.reasoning || m.text || (hasMutations ? 'Changes applied.' : 'Completed.'),
              manipResult: mutResult,
              agentSteps: (m.agentSteps || []).map((s) => ({ ...s, status: s.status === 'running' ? 'completed' : s.status })),
            }
          : m
      )
    );
    setIsLoading(false);
  };

  // Execute Grounded Manipulation Directive with Step-by-Step Streaming
  const handleSendMessage = async (instructionText) => {
    const promptToSend = instructionText || inputText;
    if (!promptToSend.trim() || !docSummary) return;

    // Steer: if agent is currently running, abort current stream and pivot cleanly
    if (isLoading && abortControllerRef.current) {
      steeringRef.current = true;
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      setMessages((prev) =>
        prev.map((m) =>
          m.status === 'running'
            ? {
                ...m,
                status: 'stopped',
                text: m.text || 'Steered to updated instruction.',
                agentSteps: (m.agentSteps || []).map((s) => ({
                  ...s,
                  status: s.status === 'running' ? 'completed' : s.status,
                })),
              }
            : m
        )
      );
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;
    steeringRef.current = false;

    const targetPageIdx = selectedPassage ? selectedPassage.pageIdx : 0;

    // 1. Append User Message
    const userMsg = {
      id: `user-${Date.now()}`,
      role: 'user',
      text: promptToSend,
      targetElement: selectedPassage
        ? {
            id: selectedPassage.elementId,
            type: selectedPassage.type,
            text: selectedPassage.text,
            pageIdx: selectedPassage.pageIdx,
          }
        : null,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    // 2. Initial Running Assistant Message
    const assistantMsgId = `asst-${Date.now()}`;
    const initialAssistantMsg = {
      id: assistantMsgId,
      role: 'assistant',
      status: 'running',
      text: '',
      agentSteps: [
        {
          id: `think_init_${Date.now()}`,
          type: 'thinking',
          content: '',
          status: 'running',
        }
      ],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg, initialAssistantMsg]);
    setInputText('');
    setIsLoading(true);
    setError(null);

    const recentHistory = messages
      .filter((m) => (m.role === 'user' || m.role === 'assistant') && m.text && !m.text.startsWith('Loaded "'))
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.text }));

    try {
      await streamManipulation({
        documentId: docSummary.document_id,
        pageIdx: targetPageIdx,
        instruction: promptToSend,
        targetId: (selectedPassage?.elementId && selectedPassage.elementId !== 'selection' && !selectedPassage.elementId.includes('undefined')) ? selectedPassage.elementId : null,
        targetText: selectedPassage?.selectedText || null,
        history: recentHistory,
        engine: activeEngine || 'qwopus-9b',
        renderEngine: 'canvas',
        abortSignal: controller.signal,
        onThoughtDelta: (delta) => {
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              const steps = [...(m.agentSteps || [])];
              const lastIdx = steps.length - 1;
              if (lastIdx >= 0 && steps[lastIdx].type === 'thinking' && steps[lastIdx].status === 'running') {
                steps[lastIdx] = { ...steps[lastIdx], content: (steps[lastIdx].content || '') + delta };
              } else {
                steps.push({ id: `think_${Date.now()}_${steps.length}`, type: 'thinking', content: delta, status: 'running' });
              }
              return { ...m, agentSteps: steps, thought: (m.thought || '') + delta };
            })
          );
        },
        onAnswerDelta: (delta) => {
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              return {
                ...m,
                text: (m.text || '') + delta,
                agentSteps: (m.agentSteps || []).map((s) =>
                  s.status === 'running' ? { ...s, status: 'completed' } : s
                ),
              };
            })
          );
        },
        onTaskDecomposition: () => {},
        onAgentStep: (stepEvt) => {
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              const steps = (m.agentSteps || []).map((s) =>
                s.type === 'thinking' && s.status === 'running' ? { ...s, status: 'completed' } : s
              );

              if (stepEvt.type === 'tool_call') {
                steps.push({
                  id: `tool_${stepEvt.tool}_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
                  type: 'tool',
                  tool: stepEvt.tool,
                  status: 'running',
                  args: stepEvt.args || {},
                  summary: '',
                });
              } else if (stepEvt.type === 'tool_result') {
                const nextStatus = stepEvt.success === false ? 'failed' : 'completed';
                const runningIdx = [...steps].reverse().findIndex((s) => s.type === 'tool' && s.status === 'running');
                if (runningIdx >= 0) {
                  const actualIdx = steps.length - 1 - runningIdx;
                  steps[actualIdx] = {
                    ...steps[actualIdx],
                    status: nextStatus,
                    summary: stepEvt.summary || '',
                    output: typeof stepEvt.output === 'string' ? stepEvt.output : JSON.stringify(stepEvt.output || '', null, 2),
                  };
                }
              }

              return { ...m, agentSteps: steps };
            })
          );
        },
        onPageUpdated: (pageEvt) => {
          const pageUrlMap = pageEvt?.pages || {};
          if (docSummary?.document_id) {
            fetchDocument(docSummary.document_id)
              .then((fresh) => {
                if (!fresh) return;
                Object.entries(pageUrlMap).forEach(([pKey, pUrl]) => {
                  const pNum = Number(pKey);
                  if (fresh.pages?.[pNum] && pUrl) {
                    fresh.pages[pNum] = { ...fresh.pages[pNum], image_url: withCacheBuster(pUrl) };
                  }
                });
                setDocSummary(fresh);
              })
              .catch(() => {});
          }
        },
        onDone: (res) => {
          if (abortControllerRef.current === controller) {
            abortControllerRef.current = null;
          }
          handleStreamDone(res, assistantMsgId, targetPageIdx);
        },
        onError: (err) => {
          if (abortControllerRef.current === controller) {
            abortControllerRef.current = null;
          }
          if (controller.signal.aborted || steeringRef.current) return;
          setError(err.message || 'Manipulation failed');
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    status: 'error',
                    text: `⚠️ Execution failed: ${err.message || 'Stream error'}`,
                    agentSteps: (m.agentSteps || []).map((s) => ({ ...s, status: s.status === 'running' ? 'failed' : s.status })),
                  }
                : m
            )
          );
          setIsLoading(false);
        }
      });
    } catch (err) {
      setError(err.message || 'Stream dispatch error');
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                status: 'error',
                text: `⚠️ Execution failed: ${err.message}`,
                agentSteps: (m.agentSteps || []).map((s) => ({ ...s, status: s.status === 'running' ? 'failed' : s.status })),
              }
            : m
        )
      );
      setIsLoading(false);
    }
  };

  // Revert / Rollback to a previous checkpoint
  const handleUndo = async () => {
    if (!docSummary || undoCount <= 0) return;
    setIsLoading(true);
    try {
      const targetPage = lastMutationResult ? lastMutationResult.page_idx : 0;
      const res = await undoManipulation({
        documentId: docSummary.document_id,
        pageIdx: targetPage,
        renderEngine: 'canvas',
      });
      if (res.success) {
        setUndoCount(res.undo_count);
        setRedoCount(res.redo_count);
        const bustedUrl = withCacheBuster(res.re_rendered_image_url);
        if (docSummary?.document_id) {
          fetchDocument(docSummary.document_id)
            .then((fresh) => {
              if (!fresh) return;
              if (bustedUrl && fresh.pages?.[targetPage]) {
                fresh.pages[targetPage] = { ...fresh.pages[targetPage], image_url: bustedUrl };
              }
              setDocSummary(fresh);
            })
            .catch(() => {});
        }

        if (bustedUrl) {
          setDocSummary((prev) => {
            if (!prev || !prev.pages) return prev;
            const updatedPages = [...prev.pages];
            if (updatedPages[targetPage]) {
              updatedPages[targetPage] = {
                ...updatedPages[targetPage],
                image_url: bustedUrl,
              };
            }
            return { ...prev, pages: updatedPages };
          });
        }

        setLastMutationResult(null);

        if (editorEngine === 'onlyoffice' && onlyOfficeRef.current) {
          onlyOfficeRef.current.reload();
        }

        setMessages((prev) => [
          ...prev,
          {
            id: `undo-${Date.now()}`,
            role: 'system',
            text: `Rolled back to previous state (${res.undo_count} undo steps remaining).`,
            timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          }
        ]);
      }
    } catch (err) {
      setError('Undo failed: ' + err.message);
    } finally {
      setIsLoading(false);
    }
  };

  // Redo previously undone checkpoint
  const handleRedo = async () => {
    if (!docSummary || redoCount <= 0) return;
    setIsLoading(true);
    try {
      const targetPage = lastMutationResult ? lastMutationResult.page_idx : 0;
      const res = await redoManipulation({
        documentId: docSummary.document_id,
        pageIdx: targetPage,
        renderEngine: 'canvas',
      });
      if (res.success) {
        setUndoCount(res.undo_count);
        setRedoCount(res.redo_count);
        const bustedUrl = withCacheBuster(res.re_rendered_image_url);
        if (docSummary?.document_id) {
          fetchDocument(docSummary.document_id)
            .then((fresh) => {
              if (!fresh) return;
              if (bustedUrl && fresh.pages?.[targetPage]) {
                fresh.pages[targetPage] = { ...fresh.pages[targetPage], image_url: bustedUrl };
              }
              setDocSummary(fresh);
            })
            .catch(() => {});
        }

        if (bustedUrl) {
          setDocSummary((prev) => {
            if (!prev || !prev.pages) return prev;
            const updatedPages = [...prev.pages];
            if (updatedPages[targetPage]) {
              updatedPages[targetPage] = {
                ...updatedPages[targetPage],
                image_url: bustedUrl,
              };
            }
            return { ...prev, pages: updatedPages };
          });
        }

        if (editorEngine === 'onlyoffice' && onlyOfficeRef.current) {
          onlyOfficeRef.current.reload();
        }

        setMessages((prev) => [
          ...prev,
          {
            id: `redo-${Date.now()}`,
            role: 'system',
            text: `Reapplied undone change (${res.redo_count} redo steps remaining).`,
            timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          }
        ]);
      }
    } catch (err) {
      setError('Redo failed: ' + err.message);
    } finally {
      setIsLoading(false);
    }
  };

  const toggleDetails = (msgId) => {
    setExpandedDetails((prev) => ({
      ...prev,
      [msgId]: !prev[msgId],
    }));
  };

  const handleAcceptMutation = (msgId) => {
    setMessages((prev) =>
      prev.map((m) => (m.id === msgId ? { ...m, decisionStatus: 'accepted' } : m))
    );
    // Remove the highlight spotlight so the clean document is displayed
    setHighlightChanges(false);
  };

  const handleRejectMutation = async (msgId) => {
    setMessages((prev) =>
      prev.map((m) => (m.id === msgId ? { ...m, decisionStatus: 'rejected' } : m))
    );
    setHighlightChanges(false);
    await handleUndo();
  };

  const getMinimalActionSummary = (manipResult) => {
    if (!manipResult) return 'Document updated cleanly';
    if (manipResult.operation === 'DELETE_ELEMENT' || manipResult.applied_plans?.[0]?.operation === 'DELETE_ELEMENT') {
      const delCount = manipResult.applied_plans?.length || 1;
      return `Deleted ${delCount > 1 ? `${delCount} elements` : 'element'} cleanly`;
    }
    const updates = manipResult.updates || manipResult.applied_plans?.[0]?.updates || {};
    const keys = Object.keys(updates);
    if (keys.length > 0) {
      const parts = [];
      if ('bold' in updates) {
        const b = updates.bold === true || String(updates.bold).toLowerCase() === 'true';
        parts.push(b ? 'Bold' : 'Debold');
      }
      if ('italic' in updates) {
        const it = updates.italic === true || String(updates.italic).toLowerCase() === 'true';
        parts.push(it ? 'Italic' : 'Normal');
      }
      if ('font_size' in updates) {
        parts.push(`${updates.font_size}pt`);
      }
      if ('color' in updates) {
        parts.push(`Color: ${updates.color}`);
      }
      if ('alignment' in updates) {
        parts.push(`Align: ${updates.alignment}`);
      }
      if ('font_family' in updates) {
        parts.push(`Font: ${updates.font_family}`);
      }
      if ('underline' in updates) {
        parts.push(updates.underline ? 'Underline' : 'No Underline');
      }
      if ('strikethrough' in updates || 'strike' in updates) {
        parts.push('Strikethrough');
      }
      if ('highlight' in updates) {
        parts.push('Highlight');
      }
      if ('text' in updates) {
        parts.push('Text updated');
      }
      if (parts.length > 0) {
        return parts.join(' • ');
      }
    }
    const prop = manipResult.property;
    const val = manipResult.value;
    if (prop === 'color') return `Set text color to ${val}`;
    if (prop === 'font_size') return `Changed font size to ${val}pt`;
    if (prop === 'font_family') return `Changed font family to ${val}`;
    if (prop === 'bold') return (val === true || String(val).toLowerCase() === 'true') ? 'Applied bold emphasis' : 'Removed bold emphasis (Debold)';
    if (prop === 'italic') return (val === true || String(val).toLowerCase() === 'true') ? 'Applied italic styling' : 'Removed italic styling';
    if (prop === 'underline') return (val === true || String(val).toLowerCase() === 'true') ? 'Applied underline' : 'Removed underline';
    if (prop === 'strikethrough') return (val === true || String(val).toLowerCase() === 'true') ? 'Applied strikethrough' : 'Removed strikethrough';
    if (prop === 'alignment') return `Aligned text to ${val}`;
    if (prop === 'highlight') return (val === true || String(val).toLowerCase() === 'true') ? 'Highlighted target region' : 'Removed highlight';
    if (prop && val) return `Updated ${prop} → ${val}`;
    return 'Document updated cleanly';
  };

  const handleRibbonAction = async (property, value) => {
    if (!docSummary) return;

    const targetPageIdx = selectedPassage ? selectedPassage.pageIdx : 0;
    const targetId = selectedPassage ? selectedPassage.elementId : 'heading_0_0';

    setIsLoading(true);
    setError(null);

    const targetSubText = selectedPassage?.selectedText || null;
    const instructionText = property === 'clear_style'
      ? `Clear all formatting on ${targetId}`
      : (targetSubText
          ? `Set ${property} to ${value} on "${targetSubText}" in ${targetId}`
          : `Set ${property} to ${value} on ${targetId}`);

    try {
      const res = await runManipulation({
        documentId: docSummary.document_id,
        pageIdx: targetPageIdx,
        instruction: instructionText,
        targetId,
        targetText: targetSubText,
        properties: property === 'clear_style' ? {} : { [property]: value },
        engine: activeEngine,
        renderEngine: 'canvas',
      });

      setUndoCount(res.undo_count || 0);
      setRedoCount(res.redo_count || 0);

      let targetBbox = res.target_bbox;
      if (!targetBbox && res.target_element_id && docSummary.pages?.[targetPageIdx]?.elements) {
        const found = docSummary.pages[targetPageIdx].elements.find((e) => e.id === res.target_element_id);
        if (found) targetBbox = found.bbox;
      }

      const mutResult = {
        ...res,
        page_idx: targetPageIdx,
        target_bbox: targetBbox,
        before_image_url: origPages[targetPageIdx]?.image_url || docSummary.pages[targetPageIdx]?.image_url,
      };

      setLastMutationResult(mutResult);
      setViewMode('modified');
      setHighlightChanges(true);

      const bustedUrl = withCacheBuster(res.re_rendered_image_url);
      if (docSummary?.document_id) {
        fetchDocument(docSummary.document_id)
          .then((fresh) => {
            if (!fresh) return;
            if (bustedUrl && fresh.pages?.[targetPageIdx]) {
              fresh.pages[targetPageIdx] = { ...fresh.pages[targetPageIdx], image_url: bustedUrl };
            }
            setDocSummary(fresh);
          })
          .catch(() => {});
      }

      // Forward planned mutation directly to ONLYOFFICE OneScript Bridge if active
      if (editorEngine === 'onlyoffice' && onlyOfficeRef.current) {
        const plansToExecute = (res.applied_plans && res.applied_plans.length > 0)
          ? res.applied_plans
          : [{
              target_id: res.target_element_id,
              target_text: res.target_text,
              operation: res.operation,
              property: res.property,
              value: res.value,
              updates: res.applied_plans?.[0]?.updates || (res.property ? { [res.property]: res.value } : {})
            }];

        plansToExecute.forEach((pPlan, pIdx) => {
          let targetEl = null;
          let targetElPageIdx = null;
          if (pPlan.target_id && docSummary?.pages) {
            for (let pgi = 0; pgi < docSummary.pages.length; pgi++) {
              const pg = docSummary.pages[pgi];
              const found = pg.elements?.find((e) => e.id === pPlan.target_id);
              if (found) {
                targetEl = found;
                targetElPageIdx = pgi;
                break;
              }
            }
          }
          const resolvedTargetText = pPlan.target_text || targetEl?.text || (pIdx === 0 ? selectedPassage?.selectedText : null) || null;
          const resolvedUpdates = {
            ...(pPlan.updates || {}),
            ...(pPlan.property ? { [pPlan.property]: pPlan.value } : {}),
          };
          const resolvedNewText = resolvedUpdates.text || pPlan.text || pPlan.newText || pPlan.value || '';

          onlyOfficeRef.current.executePluginAction({
            action: pPlan.operation || res.operation || 'SET_STYLE',
            paraIndex: selectedPassage?.paraIndex ?? res.target_index ?? null,
            targetText: resolvedTargetText,
            targetId: pPlan.target_id || res.target_element_id || selectedPassage?.elementId || null,
            targetType: targetEl?.type || (pPlan.target_id?.includes('heading') ? 'heading' : 'paragraph'),
            pageIdx: targetElPageIdx ?? res.page_idx ?? targetPageIdx,
            property: pPlan.property || res.property,
            value: pPlan.value ?? res.value,
            updates: resolvedUpdates,
            newText: resolvedNewText,
            text: resolvedNewText,
            bold: ('bold' in resolvedUpdates)
              ? (resolvedUpdates.bold === true || String(resolvedUpdates.bold).toLowerCase() === 'true')
              : ((pPlan.property || res.property) === 'bold' ? (pPlan.value === true || String(pPlan.value).toLowerCase() === 'true') : false),
            fontSize: (pPlan.property || res.property) === 'font_size' ? pPlan.value : (resolvedUpdates.font_size || null),
          });
        });
      }

      if (res.re_rendered_image_url) {
        setDocSummary((prev) => {
          if (!prev || !prev.pages) return prev;
          const updatedPages = [...prev.pages];
          if (updatedPages[targetPageIdx]) {
            const updatedElements = (updatedPages[targetPageIdx].elements || []).map((el) => {
              if (el.id === targetId) {
                if (property === 'clear_style') {
                  return {
                    ...el,
                    style: { font_size: 12, font_family: 'LiberationSerif', color: '#0F172A', alignment: 'left' },
                    metadata: { ...(el.metadata || {}), spans: [] }
                  };
                }
                if (targetSubText) {
                  const existingSpans = (el.metadata?.spans || []).filter(
                    (s) => s.text?.toLowerCase() !== targetSubText.toLowerCase()
                  );
                  return {
                    ...el,
                    metadata: {
                      ...(el.metadata || {}),
                      spans: [...existingSpans, { text: targetSubText, style: { [property]: value } }]
                    }
                  };
                }
                return {
                  ...el,
                  style: {
                    ...(el.style || {}),
                    [property]: value,
                  },
                };
              }
              return el;
            });
            updatedPages[targetPageIdx] = {
              ...updatedPages[targetPageIdx],
              image_url: bustedUrl || res.re_rendered_image_url,
              elements: updatedElements,
            };
          }
          return { ...prev, pages: updatedPages };
        });
      }

      if (targetBbox && viewerRef.current) {
        viewerRef.current.scrollToPageAndBbox(targetPageIdx, targetBbox);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  return (
    <div className="agentic-understanding-container portfolio-root">
      {/* Hidden File Input for .docx Upload */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".docx,.doc"
        style={{ display: 'none' }}
        onChange={handleFileUpload}
      />

      {/* Top Context & Status Bar */}
      <div className="understanding-top-bar glass-panel">
        <div className="understanding-top-bar-body flex items-center justify-between p-3.5" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.75rem 1rem' }}>
          <div className="top-bar-left" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            {onBackToLibrary && (
              <button
                type="button"
                className="neo-btn-back"
                onClick={onBackToLibrary}
                title="Return to Document Library"
              >
                <ArrowLeft size={14} />
                <span>&larr; Library</span>
              </button>
            )}

            <div>
              <h2 className="workspace-heading font-sans text-sm font-bold text-[var(--heading)]" style={{ margin: 0, fontSize: '0.95rem' }}>
                {docSummary?.filename || 'Document Manipulation Studio'}
              </h2>
              <div className="workspace-subheading font-sans text-xs text-[var(--text-dim)]" style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>
                {docSummary
                  ? `Active Document \u2022 ${docSummary.page_count} pages \u2022 Invertible Mutation Calculus`
                  : 'Grounded document manipulation \u2022 Select or upload a Word document'}
              </div>
            </div>
          </div>

          {/* Top Controls: Undo/Redo, Library, Upload, Export */}
          <div className="top-bar-right" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            {/* Undo / Redo */}
            <button
              type="button"
              className="neo-btn"
              onClick={handleUndo}
              disabled={isLoading || undoCount <= 0}
              title={undoCount > 0 ? `Undo (${undoCount} checkpoints)` : 'No checkpoint to undo'}
              style={{ opacity: undoCount > 0 ? 1 : 0.45 }}
            >
              <RotateCcw size={12} />
              <span>Undo</span>
              {undoCount > 0 && <span className="badge-count">{undoCount}</span>}
            </button>

            <button
              type="button"
              className="neo-btn"
              onClick={handleRedo}
              disabled={isLoading || redoCount <= 0}
              title={redoCount > 0 ? `Redo (${redoCount} steps)` : 'No steps to redo'}
              style={{ opacity: redoCount > 0 ? 1 : 0.45 }}
            >
              <RotateCw size={12} />
              <span>Redo</span>
              {redoCount > 0 && <span className="badge-count" style={{ background: '#38BDF8' }}>{redoCount}</span>}
            </button>

            <button
              type="button"
              className="neo-btn"
              onClick={handleCreateNewDoc}
              disabled={isLoading}
              title="Create Fresh Blank Document"
            >
              <PlusCircle size={13} color="#38BDF8" />
              <span>New Doc</span>
            </button>

            <button
              type="button"
              className="neo-btn"
              onClick={handleOpenLibrary}
              title="Open Document from Library"
            >
              <Folder size={13} />
              <span>Library</span>
            </button>

            <button
              type="button"
              className="neo-btn"
              onClick={() => fileInputRef.current?.click()}
              title="Upload New Word Document"
            >
              <Edit3 size={13} />
              <span>Upload .docx</span>
            </button>

            {docSummary && (
              <>
                <button
                  type="button"
                  className="neo-btn"
                  onClick={handleSaveDocument}
                  disabled={isSaving || isLoading}
                  title="Save Document & Sync .docx (Ctrl+S)"
                  style={{
                    borderColor: saveStatus === 'saved' ? '#10B981' : undefined,
                    color: saveStatus === 'saved' ? '#059669' : undefined,
                  }}
                >
                  {saveStatus === 'saved' ? <Check size={13} /> : <Save size={13} />}
                  <span>{isSaving ? 'Saving...' : saveStatus === 'saved' ? 'Saved' : 'Save'}</span>
                </button>
                <a
                  href={getExportUrl(docSummary.document_id)}
                  download
                  className="neo-btn-primary"
                  style={{ textDecoration: 'none' }}
                  title="Download Modified Document"
                >
                  <Download size={13} />
                  <span>Export .docx</span>
                </a>
              </>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className="system-error-banner-clean">
          <AlertTriangle size={15} />
          <span>{error}</span>
          <button type="button" className="error-close-btn" onClick={() => setError(null)}>
            &times;
          </button>
        </div>
      )}

      {/* Split Workspace Layout: Chat on Left, Document Rendering on Right */}
      <div className="agentic-split-layout chat-left">
        {/* =========================================================================
            LEFT PANE: SCROLLABLE MAIN DOCUMENT WINDOW
            ========================================================================= */}
        <div className="viewer-pane">
          {/* Document Editor Ribbon Toolbar (Active only in Classic Canvas mode; deprecated in ONLYOFFICE mode) */}
          {editorEngine === 'canvas' && (
            <div className="editor-ribbon-bar">
              {/* History Controls */}
            <div className="ribbon-group" title="Checkpoint History">
              <button
                type="button"
                onClick={handleUndo}
                disabled={isLoading || undoCount <= 0}
                title={undoCount > 0 ? `Undo (${undoCount} checkpoints)` : 'No checkpoint to undo'}
                className="ribbon-icon-btn"
              >
                <RotateCcw size={13} />
              </button>
              <button
                type="button"
                onClick={handleRedo}
                disabled={isLoading || redoCount <= 0}
                title={redoCount > 0 ? `Redo (${redoCount} steps)` : 'No steps to redo'}
                className="ribbon-icon-btn"
              >
                <RotateCw size={13} />
              </button>
            </div>

            <div className="ribbon-divider" />

            {/* Font Family & Size Selectors */}
            <div className="ribbon-group">
              <select
                className="ribbon-select font-family-select"
                value={activeFontFamily}
                onChange={(e) => {
                  setActiveFontFamily(e.target.value);
                  handleRibbonAction('font_family', e.target.value);
                }}
                title="Font Family"
              >
                <option value="LiberationSerif">Liberation Serif (Standard)</option>
                <option value="LiberationSans">Liberation Sans (Modern)</option>
                <option value="Times New Roman">Times New Roman</option>
                <option value="Arial">Arial</option>
                <option value="Courier New">Courier New (Mono)</option>
                <option value="DejaVu Sans">DejaVu Sans</option>
              </select>

              <div className="ribbon-size-group">
                <select
                  className="ribbon-select font-size-select"
                  value={activeFontSize}
                  onChange={(e) => {
                    const sz = parseInt(e.target.value, 10);
                    setActiveFontSize(sz);
                    handleRibbonAction('font_size', sz);
                  }}
                  title="Font Size"
                >
                  {[8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 28, 32, 36, 48].map((s) => (
                    <option key={s} value={s}>{s} pt</option>
                  ))}
                </select>

                <button
                  type="button"
                  className="ribbon-stepper-btn"
                  onClick={() => {
                    const newSz = Math.max(8, activeFontSize - 2);
                    setActiveFontSize(newSz);
                    handleRibbonAction('font_size', newSz);
                  }}
                  title="Decrease Font Size (2pt)"
                >
                  <Minus size={11} />
                </button>
                <button
                  type="button"
                  className="ribbon-stepper-btn"
                  onClick={() => {
                    const newSz = Math.min(72, activeFontSize + 2);
                    setActiveFontSize(newSz);
                    handleRibbonAction('font_size', newSz);
                  }}
                  title="Increase Font Size (2pt)"
                >
                  <Plus size={11} />
                </button>
              </div>
            </div>

            <div className="ribbon-divider" />

            {/* Typography Weights & Emphasis */}
            <div className="ribbon-group">
              <button
                type="button"
                className={`ribbon-btn-toggle ${isBoldActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isBoldActive;
                  setIsBoldActive(nxt);
                  handleRibbonAction('bold', nxt);
                }}
                title={isBoldActive ? 'Bold (Active)' : 'Bold'}
              >
                <Bold size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${isItalicActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isItalicActive;
                  setIsItalicActive(nxt);
                  handleRibbonAction('italic', nxt);
                }}
                title={isItalicActive ? 'Italic (Active)' : 'Italic'}
              >
                <Italic size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${isUnderlineActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isUnderlineActive;
                  setIsUnderlineActive(nxt);
                  handleRibbonAction('underline', nxt);
                }}
                title={isUnderlineActive ? 'Underline (Active)' : 'Underline'}
              >
                <Underline size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${isStrikeActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isStrikeActive;
                  setIsStrikeActive(nxt);
                  handleRibbonAction('strikethrough', nxt);
                }}
                title={isStrikeActive ? 'Strikethrough (Active)' : 'Strikethrough'}
              >
                <Strikethrough size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${isSubscriptActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isSubscriptActive;
                  setIsSubscriptActive(nxt);
                  if (nxt) setIsSuperscriptActive(false);
                  handleRibbonAction('subscript', nxt);
                }}
                title={isSubscriptActive ? 'Subscript (Active)' : 'Subscript'}
              >
                <Subscript size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${isSuperscriptActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isSuperscriptActive;
                  setIsSuperscriptActive(nxt);
                  if (nxt) setIsSubscriptActive(false);
                  handleRibbonAction('superscript', nxt);
                }}
                title={isSuperscriptActive ? 'Superscript (Active)' : 'Superscript'}
              >
                <Superscript size={13} />
              </button>
              <div style={{ position: 'relative', display: 'inline-flex' }}>
                <button
                  type="button"
                  className={`ribbon-btn-toggle ${showCaseDropdown ? 'active' : ''}`}
                  onClick={() => setShowCaseDropdown(!showCaseDropdown)}
                  title="Change Case (UPPERCASE, lowercase, Capitalize)"
                >
                  <CaseSensitive size={14} />
                </button>
                {showCaseDropdown && (
                  <div className="ribbon-case-dropdown">
                    <button
                      type="button"
                      className="case-dropdown-item"
                      onClick={() => {
                        setShowCaseDropdown(false);
                        handleRibbonAction('text_case', 'uppercase');
                      }}
                    >
                      UPPERCASE
                    </button>
                    <button
                      type="button"
                      className="case-dropdown-item"
                      onClick={() => {
                        setShowCaseDropdown(false);
                        handleRibbonAction('text_case', 'lowercase');
                      }}
                    >
                      lowercase
                    </button>
                    <button
                      type="button"
                      className="case-dropdown-item"
                      onClick={() => {
                        setShowCaseDropdown(false);
                        handleRibbonAction('text_case', 'capitalize');
                      }}
                    >
                      Capitalize Each Word
                    </button>
                  </div>
                )}
              </div>
              <button
                type="button"
                className="ribbon-btn-toggle"
                onClick={() => {
                  setIsBoldActive(false);
                  setIsItalicActive(false);
                  setIsUnderlineActive(false);
                  setIsStrikeActive(false);
                  setIsSubscriptActive(false);
                  setIsSuperscriptActive(false);
                  setIsHighlightActive(false);
                  setActiveTextColor('#0F172A');
                  handleRibbonAction('clear_style', true);
                }}
                title="Clear All Formatting (Reset to Default)"
              >
                <Eraser size={13} />
              </button>
            </div>

            <div className="ribbon-divider" />

            {/* Color Tools: Font Color Bar & Highlight */}
            <div className="ribbon-group" style={{ position: 'relative' }}>
              <div className="ribbon-color-btn-wrapper">
                <button
                  type="button"
                  className="ribbon-color-trigger-btn"
                  onClick={() => setShowColorPicker(!showColorPicker)}
                  title={`Text Color (Current: ${activeTextColor})`}
                >
                  <Type size={13} />
                  <span className="ribbon-color-indicator-bar" style={{ backgroundColor: activeTextColor }} />
                </button>

                {/* Office Style Popover Color Palette */}
                {showColorPicker && (
                  <div className="ribbon-color-dropdown">
                    <div className="color-dropdown-title">Theme Colors</div>
                    <div className="color-palette-grid">
                      {[
                        { name: 'Slate Black', hex: '#0F172A' },
                        { name: 'Dark Slate', hex: '#334155' },
                        { name: 'Muted Gray', hex: '#64748B' },
                        { name: 'Red', hex: '#EF4444' },
                        { name: 'Dark Red', hex: '#B91C1C' },
                        { name: 'Orange', hex: '#F97316' },
                        { name: 'Yellow', hex: '#EAB308' },
                        { name: 'Amber', hex: '#F59E0B' },
                        { name: 'Emerald', hex: '#10B981' },
                        { name: 'Dark Green', hex: '#047857' },
                        { name: 'Sky Blue', hex: '#0EA5E9' },
                        { name: 'Indigo', hex: '#6366F1' },
                        { name: 'Purple', hex: '#8B5CF6' },
                        { name: 'Pink', hex: '#EC4899' },
                      ].map((c) => (
                        <button
                          key={c.hex}
                          type="button"
                          className={`color-swatch-dot ${activeTextColor === c.hex ? 'active-swatch' : ''}`}
                          style={{ backgroundColor: c.hex }}
                          onClick={() => {
                            setActiveTextColor(c.hex);
                            setShowColorPicker(false);
                            handleRibbonAction('color', c.hex);
                          }}
                          title={`${c.name} (${c.hex})`}
                        />
                      ))}
                    </div>

                    <div className="color-custom-row">
                      <input
                        type="text"
                        className="color-hex-input font-mono"
                        placeholder="#HEX"
                        value={customHexInput}
                        onChange={(e) => setCustomHexInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && customHexInput.trim()) {
                            const val = customHexInput.startsWith('#') ? customHexInput : `#${customHexInput}`;
                            setActiveTextColor(val);
                            setShowColorPicker(false);
                            handleRibbonAction('color', val);
                          }
                        }}
                      />
                      <button
                        type="button"
                        className="color-apply-btn"
                        onClick={() => {
                          if (customHexInput.trim()) {
                            const val = customHexInput.startsWith('#') ? customHexInput : `#${customHexInput}`;
                            setActiveTextColor(val);
                            setShowColorPicker(false);
                            handleRibbonAction('color', val);
                          }
                        }}
                      >
                        Apply
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Highlight Toggle */}
              <button
                type="button"
                className={`ribbon-btn-toggle ${isHighlightActive ? 'active' : ''}`}
                onClick={() => {
                  const nxt = !isHighlightActive;
                  setIsHighlightActive(nxt);
                  handleRibbonAction('highlight', nxt);
                }}
                title={isHighlightActive ? 'Remove Highlight' : 'Highlight Text (#FEF08A)'}
              >
                <Palette size={13} />
              </button>
            </div>

            <div className="ribbon-divider" />

            {/* Alignment */}
            <div className="ribbon-group">
              <button
                type="button"
                className={`ribbon-btn-toggle ${activeAlign === 'left' ? 'active' : ''}`}
                onClick={() => {
                  setActiveAlign('left');
                  handleRibbonAction('alignment', 'left');
                }}
                title="Align Left"
              >
                <AlignLeft size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${activeAlign === 'center' ? 'active' : ''}`}
                onClick={() => {
                  setActiveAlign('center');
                  handleRibbonAction('alignment', 'center');
                }}
                title="Align Center"
              >
                <AlignCenter size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${activeAlign === 'right' ? 'active' : ''}`}
                onClick={() => {
                  setActiveAlign('right');
                  handleRibbonAction('alignment', 'right');
                }}
                title="Align Right"
              >
                <AlignRight size={13} />
              </button>
              <button
                type="button"
                className={`ribbon-btn-toggle ${activeAlign === 'justify' ? 'active' : ''}`}
                onClick={() => {
                  setActiveAlign('justify');
                  handleRibbonAction('alignment', 'justify');
                }}
                title="Justify"
              >
                <AlignJustify size={13} />
              </button>
            </div>

            <div className="ribbon-divider" />

            {/* Line Spacing */}
            <div className="ribbon-group" title="Line Spacing">
              <select
                className="ribbon-select ribbon-line-spacing-select"
                value={activeLineSpacing}
                onChange={(e) => {
                  const val = parseFloat(e.target.value);
                  setActiveLineSpacing(val);
                  handleRibbonAction('line_spacing', val);
                }}
                title="Line Spacing"
              >
                <option value={1.0}>1.0x</option>
                <option value={1.15}>1.15x</option>
                <option value={1.5}>1.5x</option>
                <option value={2.0}>2.0x</option>
              </select>
            </div>

          </div>
          )}

          {/* Main Document Window Manipulation Toolbar */}
          <div className="manipulation-toolbar">
            <div className="toolbar-controls-group">
              {/* Target Indicator Pill */}
              <div className="ribbon-target-group">
                <button
                  type="button"
                  className={`ribbon-target-pill ${selectedPassage ? 'target-active' : ''}`}
                  onClick={() => setShowInspector(!showInspector)}
                  title="Click to toggle full Format & Style Inspector"
                >
                  <span className="dot-indicator" style={{ background: selectedPassage ? '#10B981' : '#EAB308' }} />
                  <span className="target-pill-text">
                    {selectedPassage
                      ? (selectedPassage.selectedText
                          ? `🎯 ${selectedPassage.type}: “${selectedPassage.selectedText.length > 18 ? selectedPassage.selectedText.slice(0, 16) + '…' : selectedPassage.selectedText}”`
                          : `${selectedPassage.type}: ${selectedPassage.elementId}`)
                      : 'Target: Document Title'}
                  </span>
                  <Sliders size={11} className="target-inspect-icon" />
                </button>

                {selectedPassage && (
                  <button
                    type="button"
                    className="clear-target-btn"
                    onClick={() => setSelectedPassage(null)}
                    title="Deselect element"
                  >
                    <X size={12} />
                  </button>
                )}
              </div>

              {/* Document Info Badge (TipTap & ONLYOFFICE) */}
              {(editorEngine === 'tiptap' || editorEngine === 'onlyoffice') && docSummary && (
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.72rem', color: 'var(--text-dim)', paddingLeft: '0.5rem' }}>
                  <FileText size={12} color="#38BDF8" />
                  <span style={{ fontWeight: 500, color: 'var(--text-normal)' }}>{docSummary.filename}</span>
                  <span style={{ opacity: 0.6 }}>({docSummary.page_count} pages)</span>
                </div>
              )}

              {/* Legacy Canvas Controls (Shown only in Classic Canvas mode) */}
              {editorEngine === 'canvas' && (
                <>
                  <div className="toolbar-segmented-group">
                    <button
                      type="button"
                      className={`toolbar-segmented-btn ${viewMode === 'modified' ? 'active' : ''}`}
                      onClick={() => handleSwitchViewMode('modified')}
                      title="Show Modified Document (Current State)"
                    >
                      <Sparkles size={11} />
                      <span>Current (Modified)</span>
                    </button>
                    <button
                      type="button"
                      className={`toolbar-segmented-btn ${viewMode === 'original' ? 'active' : ''}`}
                      onClick={() => handleSwitchViewMode('original')}
                      title="Show Original Unmodified Document"
                    >
                      <History size={11} />
                      <span>Original (Before)</span>
                    </button>
                  </div>

                  <button
                    type="button"
                    className={`toolbar-toggle-btn ${highlightChanges ? 'active' : ''}`}
                    onClick={() => setHighlightChanges((h) => !h)}
                    title="Toggle visual spotlight on modified elements"
                  >
                    {highlightChanges ? <Eye size={12} /> : <EyeOff size={12} />}
                    <span>Highlight Changes</span>
                  </button>

                  <button
                    type="button"
                    className="toolbar-compare-btn"
                    disabled={!lastMutationResult}
                    onClick={() => setShowComparisonModal(true)}
                    title={lastMutationResult ? 'Open Before vs After comparison of the modified region' : 'Execute an edit to enable comparison'}
                  >
                    <Split size={12} />
                    <span>Compare Region</span>
                  </button>
                </>
              )}
            </div>

            {/* Editor Engine Switcher: TipTap Live vs Classic Canvas vs ONLYOFFICE */}
            <div className="toolbar-controls-group" style={{ marginLeft: 'auto' }}>
              <div style={{ display: 'inline-flex', background: 'rgba(0,0,0,0.3)', padding: '2px', borderRadius: '4px', border: '1px solid var(--border-color)' }}>
                <button
                  type="button"
                  style={{
                    fontSize: '0.68rem',
                    padding: '2px 8px',
                    borderRadius: '3px',
                    background: editorEngine === 'tiptap' ? 'var(--primary)' : 'transparent',
                    color: editorEngine === 'tiptap' ? 'white' : 'var(--text-dim)',
                    border: 'none',
                    cursor: 'pointer',
                    fontWeight: 600,
                  }}
                  onClick={() => setEditorEngine('tiptap')}
                  title="Native TipTap Editor (1:1 Python AST Sync, Zero Docker)"
                >
                  TipTap Live
                </button>
                <button
                  type="button"
                  style={{
                    fontSize: '0.68rem',
                    padding: '2px 8px',
                    borderRadius: '3px',
                    background: editorEngine === 'canvas' ? 'var(--primary)' : 'transparent',
                    color: editorEngine === 'canvas' ? 'white' : 'var(--text-dim)',
                    border: 'none',
                    cursor: 'pointer',
                    fontWeight: 600,
                  }}
                  onClick={() => setEditorEngine('canvas')}
                  title="LibreOffice + PyMuPDF Exact Page Preview"
                >
                  Classic Canvas
                </button>
                <button
                  type="button"
                  style={{
                    fontSize: '0.68rem',
                    padding: '2px 8px',
                    borderRadius: '3px',
                    background: editorEngine === 'onlyoffice' ? 'var(--primary)' : 'transparent',
                    color: editorEngine === 'onlyoffice' ? 'white' : 'var(--text-dim)',
                    border: 'none',
                    cursor: 'pointer',
                    fontWeight: 600,
                  }}
                  onClick={() => setEditorEngine('onlyoffice')}
                  title="Legacy ONLYOFFICE Docker Editor"
                >
                  ONLYOFFICE
                </button>
              </div>
            </div>
          </div>

          {/* Document Workspace Center View */}
          {editorEngine === 'tiptap' && docSummary ? (
            <TipTapDocumentEditor
              ref={tipTapRef}
              docSummary={docSummary}
              activeTargetId={lastMutationResult?.target_element_id}
              highlightChanges={highlightChanges}
              onSelectionChange={(sel) => {
                if (!sel) {
                  setSelectedPassage(null);
                  return;
                }
                const displayText = sel.selectedText
                  ? (sel.selectedText.length > 45 ? `${sel.selectedText.slice(0, 45)}...` : sel.selectedText)
                  : (sel.fullParaText ? (sel.fullParaText.length > 45 ? `${sel.fullParaText.slice(0, 45)}...` : sel.fullParaText) : sel.elementId);
                setSelectedPassage({
                  elementId: sel.elementId,
                  type: sel.type || 'paragraph',
                  text: displayText,
                  selectedText: sel.selectedText || null,
                  fullParaText: sel.fullParaText || null,
                  pageIdx: sel.pageIdx ?? 0,
                });
              }}
            />
          ) : editorEngine === 'onlyoffice' && docSummary ? (
            <OnlyOfficeDocumentViewer
              ref={onlyOfficeRef}
              documentId={docSummary?.document_id}
              onSelectionChange={(sel) => {
                const hasValidParaIndex = typeof sel?.paraIndex === 'number' && !isNaN(sel.paraIndex);
                if (sel && (sel.text || hasValidParaIndex || sel.paraText)) {
                  const displayText = sel.text || (sel.paraText ? sel.paraText.trim().substring(0, 45) + (sel.paraText.length > 45 ? '...' : '') : `Paragraph #${(sel.paraIndex ?? 0) + 1}`);
                  setSelectedPassage({
                    elementId: hasValidParaIndex ? `paragraph_0_${sel.paraIndex}` : 'selection',
                    paraIndex: hasValidParaIndex ? sel.paraIndex : null,
                    type: 'paragraph',
                    text: displayText,
                    selectedText: sel.text || null,
                    fullParaText: sel.paraText || null,
                    pageIdx: 0,
                  });
                } else {
                  setSelectedPassage(null);
                }
              }}
            />
          ) : (
            <ScrollableDocumentViewer
              ref={viewerRef}
              docSummary={currentDisplayDocSummary}
              selectedPassage={selectedPassage}
              onSelectPassage={handleSelectPassage}
              onClearPassage={() => setSelectedPassage(null)}
              activeCitation={activeCitation}
              onAskAboutPassage={() => textareaRef.current?.focus()}
            />
          )}
        </div>

        <div
          className="split-resize-handle"
          onMouseDown={handleResizeMouseDown}
          title="Drag to resize chat sidebar"
        />

        {/* =========================================================================
            RIGHT PANE: AGENTIC MANIPULATION CHAT SIDECAR
            ========================================================================= */}
        <div className="sidecar-pane" style={{ width: `${sidecarWidth}px` }}>
          <div className="agentic-sidecar neo-window">
            {/* Sidecar Window Header */}
            <div className="sidecar-header">
              <div className="agent-identity">
                <div className="agent-avatar-clean">
                  <Edit3 size={14} />
                </div>
                <div>
                  <div className="agent-name">Document Manipulation Agent</div>
                  <div className="agent-status-tag">
                    <span className="clean-status-dot" />
                    <span>Invertible Mutation Calculus &bull; {activeEngine}</span>
                  </div>
                </div>
              </div>

              <div className="sidecar-actions">
                <button
                  type="button"
                  className={`action-icon-btn ${showInspector ? 'active' : ''}`}
                  onClick={() => setShowInspector(!showInspector)}
                  title="Toggle Format & Style Inspector"
                >
                  <Sliders size={13} />
                </button>
                <button
                  type="button"
                  className="action-icon-btn"
                  onClick={handleUndo}
                  disabled={undoCount <= 0}
                  title={`Undo (${undoCount})`}
                >
                  <RotateCcw size={13} />
                </button>
                <button
                  type="button"
                  className="action-icon-btn"
                  onClick={handleRedo}
                  disabled={redoCount <= 0}
                  title={`Redo (${redoCount})`}
                >
                  <RotateCw size={13} />
                </button>
              </div>
            </div>

            {/* Format & Style Inspector Card */}
            {(showInspector || selectedPassage) && activeElement && (
              <div className="format-inspector-card">
                <div className="inspector-header">
                  <div className="inspector-title">
                    <Sliders size={12} color="#38BDF8" />
                    <span>Format Inspector &bull; <strong className="font-mono" style={{ color: '#38BDF8' }}>{activeElement.id}</strong></span>
                  </div>
                  <div className="inspector-header-actions">
                    <span className="inspector-type-pill">{activeElement.type}</span>
                    <button
                      type="button"
                      className="inspector-close-btn"
                      onClick={() => {
                        setSelectedPassage(null);
                        setShowInspector(false);
                      }}
                      title="Close Inspector"
                    >
                      <X size={12} />
                    </button>
                  </div>
                </div>

                {/* Text preview snippet */}
                {activeElement.text && (
                  <div className="inspector-text-preview" title={activeElement.text}>
                    &ldquo;{activeElement.text.length > 70 ? `${activeElement.text.slice(0, 70)}...` : activeElement.text}&rdquo;
                  </div>
                )}

                {/* Typography & Layout Attributes Grid */}
                <div className="inspector-grid">
                  <div className="inspector-cell">
                    <span className="cell-label">Font Family</span>
                    <span className="cell-value font-mono">{activeFontFamily}</span>
                  </div>
                  <div className="inspector-cell">
                    <span className="cell-label">Font Size</span>
                    <span className="cell-value font-mono">{activeFontSize} pt</span>
                  </div>
                  <div className="inspector-cell">
                    <span className="cell-label">Text Color</span>
                    <span className="cell-value font-mono" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                      <span style={{ width: 10, height: 10, borderRadius: '50%', background: activeTextColor, display: 'inline-block', border: '1px solid #475569' }} />
                      {activeTextColor}
                    </span>
                  </div>
                  <div className="inspector-cell">
                    <span className="cell-label">Alignment</span>
                    <span className="cell-value font-mono" style={{ textTransform: 'capitalize' }}>{activeAlign}</span>
                  </div>
                  <div className="inspector-cell">
                    <span className="cell-label">Styles</span>
                    <span className="cell-value font-mono">
                      {[
                        isBoldActive && 'Bold',
                        isItalicActive && 'Italic',
                        isUnderlineActive && 'Underline',
                        isStrikeActive && 'Strike',
                        isSubscriptActive && 'Subscript',
                        isSuperscriptActive && 'Superscript',
                        !isBoldActive && !isItalicActive && !isUnderlineActive && !isStrikeActive && !isSubscriptActive && !isSuperscriptActive && 'Regular'
                      ].filter(Boolean).join(', ')}
                    </span>
                  </div>
                  <div className="inspector-cell">
                    <span className="cell-label">Line Spacing</span>
                    <span className="cell-value font-mono">{activeLineSpacing}x</span>
                  </div>
                  {selectedPassage?.selectedText && (
                    <div className="inspector-cell" style={{ gridColumn: 'span 2', background: 'rgba(56, 189, 248, 0.08)', borderColor: 'rgba(56, 189, 248, 0.25)' }}>
                      <span className="cell-label" style={{ color: '#38BDF8' }}>Target Substring (Run/Span)</span>
                      <span className="cell-value font-mono" style={{ color: '#F8FAFC', fontWeight: 600 }}>
                        &ldquo;{selectedPassage.selectedText}&rdquo;
                      </span>
                    </div>
                  )}
                  {activeElement.metadata?.spans && activeElement.metadata.spans.length > 0 && (
                    <div className="inspector-cell" style={{ gridColumn: 'span 2', background: 'rgba(16, 185, 129, 0.08)', borderColor: 'rgba(16, 185, 129, 0.25)' }}>
                      <span className="cell-label" style={{ color: '#10B981' }}>Active Styled Spans ({activeElement.metadata.spans.length})</span>
                      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.2rem' }}>
                        {activeElement.metadata.spans.map((sp, idx) => (
                          <span key={idx} className="font-mono" style={{ fontSize: '0.65rem', padding: '1px 5px', borderRadius: 2, background: 'rgba(0,0,0,0.3)', border: '1px solid #334155' }}>
                            &ldquo;{sp.text}&rdquo; &rarr; {JSON.stringify(sp.style)}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                  <div className="inspector-cell" style={{ gridColumn: 'span 2' }}>
                    <span className="cell-label">Spatial Coordinates (Points)</span>
                    <span className="cell-value font-mono" style={{ fontSize: '0.67rem' }}>
                      [{activeElement.bbox?.map((v) => Math.round(v)).join(', ')}] &bull; {Math.round((activeElement.bbox?.[2] || 0) - (activeElement.bbox?.[0] || 0))} &times; {Math.round((activeElement.bbox?.[3] || 0) - (activeElement.bbox?.[1] || 0))} pt
                    </span>
                  </div>
                </div>

                {/* Quick Action Prompt Chips */}
                <div className="inspector-quick-actions">
                  <span className="quick-actions-label">Quick Actions:</span>
                  <button
                    type="button"
                    className="inspector-chip-btn"
                    onClick={() => handleSendMessage(`Make ${activeElement.id} 22pt bold`)}
                    title="Run quick prompt: Make 22pt bold"
                  >
                    22pt Bold
                  </button>
                  <button
                    type="button"
                    className="inspector-chip-btn"
                    onClick={() => handleSendMessage(`Change ${activeElement.id} to left aligned`)}
                    title="Run quick prompt: Align Left"
                  >
                    Align Left
                  </button>
                  <button
                    type="button"
                    className="inspector-chip-btn"
                    onClick={() => handleSendMessage(`Change the color of ${activeElement.id} to #eab308`)}
                    title="Run quick prompt: Color Yellow"
                  >
                    Color Yellow
                  </button>
                </div>
              </div>
            )}

            {/* Messages Feed */}
            <div className="chat-messages-container">
              {messages.length === 0 ? (
                <div className="empty-chat-welcome">
                  <div className="welcome-icon-box">
                    <Sparkles size={22} />
                  </div>
                  <h3 className="welcome-title">Document Manipulation Studio</h3>
                  <p className="welcome-description">
                    Instruct the agent to reformat headings, tables, fonts, or colors.
                    Click any element on the document to target it precisely.
                  </p>
                </div>
              ) : (
                messages.map((msg) => (
                  <div key={msg.id} className={`message-row message-row-${msg.role}`}>
                    {/* User Message */}
                    {msg.role === 'user' && (
                      <div className="user-message-bubble">
                        {msg.targetElement && (
                          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', background: 'rgba(2, 132, 199, 0.2)', border: '1px solid #0284C7', padding: '0.15rem 0.45rem', fontSize: '0.68rem', fontFamily: 'var(--font-mono)', color: '#38BDF8', marginBottom: '0.4rem' }}>
                            <MousePointer size={10} />
                            <span>Target: {msg.targetElement.type} ({msg.targetElement.id})</span>
                          </div>
                        )}
                        <p className="user-message-text" style={{ margin: 0 }}>{msg.text}</p>
                        <span className="message-timestamp" style={{ display: 'block', textAlign: 'right', fontSize: '0.65rem', opacity: 0.6, marginTop: '0.3rem' }}>
                          {msg.timestamp}
                        </span>
                      </div>
                    )}

                    {/* System Rollback Message */}
                    {msg.role === 'system' && (
                      <div style={{ padding: '0.5rem 0.75rem', background: 'rgba(148, 163, 184, 0.08)', border: '1px dashed var(--border-color)', fontSize: '0.74rem', color: 'var(--text-dim)', margin: '0.25rem 0' }}>
                        <span>{msg.text}</span>
                      </div>
                    )}

                    {/* Assistant Turn (Unboxed Borderless IDE Flow) */}
                    {msg.role === 'assistant' && (
                      <div className="assistant-turn-flow">
                        {/* 1. Unboxed Chronological Timeline with Auto-Collapse */}
                        {msg.agentSteps && msg.agentSteps.length > 0 && (
                          <div className="agent-timeline-unboxed">
                            <div className="agent-timeline">
                              {msg.agentSteps.map((step, sIdx) => {
                                const stepKey = step.id || `${msg.id}_step_${sIdx}`;
                                const isOpen = expandedStepByMsg[msg.id] === stepKey;
                                const isThinking = step.type === 'thinking' || step.tool === 'decompose_instruction';

                                if (isThinking) {
                                  return (
                                    <div key={stepKey} className={`timeline-item timeline-thinking status-${step.status}`}>
                                      <button
                                        type="button"
                                        className="timeline-row-btn"
                                        onClick={() => toggleStepDetail(msg.id, stepKey)}
                                      >
                                        {step.status === 'running' ? (
                                          <Loader2 size={14} className="step-spinner text-amber" />
                                        ) : (
                                          <Brain size={14} className="text-titanium" />
                                        )}
                                        <span className="timeline-label">
                                          {step.status === 'running' ? 'Thinking...' : 'Thinking'}
                                        </span>
                                        <ChevronDown
                                          size={13}
                                          className={`accordion-chevron ${isOpen ? 'chevron-rotated' : ''}`}
                                        />
                                      </button>
                                      {isOpen && (step.content || step.summary) && (
                                        <div className="timeline-dropdown-body timeline-thinking-body">
                                          {step.content || step.summary}
                                        </div>
                                      )}
                                    </div>
                                  );
                                }

                                const label = getManipToolLabel(step.tool, step.status);
                                return (
                                  <div key={stepKey} className={`timeline-item timeline-tool status-${step.status}`}>
                                    <button
                                      type="button"
                                      className="timeline-row-btn"
                                      onClick={() => toggleStepDetail(msg.id, stepKey)}
                                    >
                                      {step.status === 'running' ? (
                                        <Loader2 size={14} className="step-spinner text-amber" />
                                      ) : step.status === 'failed' || step.status === 'error' ? (
                                        <AlertCircle size={14} className="text-red" />
                                      ) : (
                                        <Check size={14} className="text-emerald" />
                                      )}
                                      <span className="timeline-label">{label}</span>
                                      <ChevronDown
                                        size={13}
                                        className={`accordion-chevron ${isOpen ? 'chevron-rotated' : ''}`}
                                      />
                                    </button>
                                    {isOpen && (
                                      <div className="timeline-dropdown-body">
                                        {step.args && Object.keys(step.args).length > 0 && (
                                          <div className="step-card-args">
                                            {Object.entries(step.args).map(([k, v]) => (
                                              <span key={k} className="arg-pill">
                                                <span className="arg-key">{k}:</span>
                                                <span className="arg-val">
                                                  {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                                                </span>
                                              </span>
                                            ))}
                                          </div>
                                        )}
                                        {step.summary && (
                                          <div className="step-card-obs">
                                            <span className="obs-tag">{step.status === 'failed' ? 'Error:' : 'Result:'}</span>
                                            <span className="obs-text">{step.summary}</span>
                                          </div>
                                        )}
                                        {step.output && (
                                          <pre className="timeline-raw-output">
                                            {typeof step.output === 'string' ? step.output : JSON.stringify(step.output, null, 2)}
                                          </pre>
                                        )}
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}

                        {/* 2. Assistant Response Text */}
                        {msg.text && (
                          <div className="assistant-answer-text" style={{ fontSize: '0.84rem', lineHeight: '1.55', color: 'var(--heading)', whiteSpace: 'pre-wrap' }}>
                            {msg.text}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))
              )}

              {isLoading && (!messages.length || messages[messages.length - 1]?.role !== 'assistant') && (
                <div className="message-row message-row-assistant">
                  <div className="assistant-message-bubble loading-bubble-modern" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.65rem 0.95rem' }}>
                    <Loader2 size={13} className="step-spinner" />
                    <span style={{ fontSize: '0.76rem', color: 'var(--text-dim)' }}>
                      Initializing autonomous document manipulation agent...
                    </span>
                  </div>
                </div>
              )}

              <div ref={chatBottomRef} />
            </div>

            {/* Selected Target Element Indicator (Attached above input composer) */}
            {selectedPassage && (
              <div className="composer-passage-attachment" style={{ background: 'var(--bg-soft)', borderTop: '1px solid var(--border-color)', padding: '0.4rem 0.85rem' }}>
                <div className="attachment-left" style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', minWidth: 0, overflow: 'hidden' }}>
                  <MousePointer size={12} color="#0EA5E9" />
                  <span className="attachment-page-tag">Page {selectedPassage.pageIdx + 1}</span>
                  <span className="attachment-snippet" title={selectedPassage.text} style={{ fontSize: '0.74rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    &ldquo;{selectedPassage.text?.slice(0, 45)}...&rdquo;
                  </span>
                </div>
                <button
                  type="button"
                  className="attachment-clear-btn"
                  onClick={() => setSelectedPassage(null)}
                  title="Clear element target"
                >
                  <X size={12} />
                </button>
              </div>
            )}

            {/* Quick Preset Directive Chips */}
            <div style={{ display: 'flex', gap: '0.35rem', padding: '0.4rem 0.85rem', overflowX: 'auto', background: 'var(--panel)', borderTop: '1px solid var(--border-color)' }}>
              <button
                type="button"
                className="neo-btn"
                style={{ padding: '0.2rem 0.5rem', fontSize: '0.68rem', whiteSpace: 'nowrap' }}
                onClick={() => setInputText('Make paper title 20pt bold and color #059669')}
              >
                Title &rarr; 20pt Bold Green
              </button>
              <button
                type="button"
                className="neo-btn"
                style={{ padding: '0.2rem 0.5rem', fontSize: '0.68rem', whiteSpace: 'nowrap' }}
                onClick={() => setInputText('Format Abstract paragraph with 11pt italic')}
              >
                Abstract &rarr; 11pt Italic
              </button>
              <button
                type="button"
                className="neo-btn"
                style={{ padding: '0.2rem 0.5rem', fontSize: '0.68rem', whiteSpace: 'nowrap' }}
                onClick={() => setInputText('Center align all author affiliations')}
              >
                Authors &rarr; Center Align
              </button>
            </div>

            {/* Prompt Composer */}
            <form
              className="chat-composer-form"
              onSubmit={(e) => {
                e.preventDefault();
                handleSendMessage();
              }}
              style={{ padding: '0.65rem 0.85rem', background: 'var(--panel)', borderTop: '1px solid var(--border-color)' }}
            >
              <div className="composer-container" style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                <textarea
                  ref={textareaRef}
                  className="composer-textarea"
                  rows={2}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={
                    isLoading
                      ? 'Type to steer the agent mid-run, or click Stop...'
                      : selectedPassage
                        ? `Targeting element on Page ${selectedPassage.pageIdx + 1}. Enter instruction...`
                        : 'Enter instruction (e.g. Make heading 18pt bold and color #059669)...'
                  }
                  disabled={!docSummary}
                  style={{ flex: 1 }}
                />

                {isLoading ? (
                  <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                    {inputText.trim() && (
                      <button
                        type="submit"
                        className="neo-btn-primary"
                        title="Steer agent with updated instruction"
                        style={{ padding: '0.55rem 0.7rem', display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}
                      >
                        <CornerDownRight size={13} />
                        <span style={{ fontSize: '0.72rem' }}>Steer</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={handleStopStream}
                      title="Stop current execution"
                      style={{
                        padding: '0.55rem 0.7rem',
                        borderRadius: '8px',
                        border: '1px solid rgba(239, 68, 68, 0.35)',
                        background: 'rgba(239, 68, 68, 0.12)',
                        color: '#DC2626',
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '0.25rem',
                        fontWeight: 600,
                      }}
                    >
                      <Square size={12} fill="currentColor" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="submit"
                    className="neo-btn-primary"
                    disabled={!inputText.trim() || !docSummary}
                    style={{ padding: '0.6rem 0.85rem', height: '100%' }}
                  >
                    <Send size={14} />
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      </div>

      {/* =========================================================================
          BEFORE / AFTER REGION COMPARISON MODAL
          ========================================================================= */}
      {showComparisonModal && lastMutationResult && (
        <div className="modal-overlay" onClick={() => setShowComparisonModal(false)}>
          <div className="comparison-modal-card neo-window" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header" style={{ padding: '1rem 1rem 0 1rem' }}>
              <div>
                <h3 className="modal-title font-sans text-base font-bold text-[var(--heading)]" style={{ margin: 0 }}>
                  Before vs After Region Comparison
                </h3>
                <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: '0.2rem' }}>
                  Target: <code>{lastMutationResult.target_element_id || 'Element'}</code> &bull; Page {(lastMutationResult.page_idx ?? 0) + 1}
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowComparisonModal(false)}
              >
                &times;
              </button>
            </div>

            {/* Inspection View: ONLYOFFICE Native Delta or Classic Side-by-side PIL */}
            {editorEngine === 'canvas' ? (
              <div className="comparison-split-grid">
                {/* Left: Original Before */}
                <div className="comparison-pane-card">
                  <div className="comparison-pane-header before">
                    <span>BEFORE (ORIGINAL)</span>
                    <span>Unmodified Baseline</span>
                  </div>
                  <div className="comparison-img-frame">
                    <img
                      src={lastMutationResult.before_image_url || origPages[lastMutationResult.page_idx ?? 0]?.image_url}
                      alt="Original Before"
                    />
                  </div>
                </div>

                {/* Right: Modified After */}
                <div className="comparison-pane-card">
                  <div className="comparison-pane-header after">
                    <span>AFTER (MODIFIED)</span>
                    <span>Applied &amp; Verified</span>
                  </div>
                  <div className="comparison-img-frame">
                    <img
                      src={lastMutationResult.re_rendered_image_url}
                      alt="Modified After"
                    />
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ margin: '1rem 0', padding: '1rem', background: 'rgba(15, 23, 42, 0.6)', borderRadius: '6px', border: '1px solid var(--border-color)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.8rem' }}>
                  <Sparkles size={16} color="#38BDF8" />
                  <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#F8FAFC' }}>
                    ONLYOFFICE Native Canvas Mutation
                  </span>
                </div>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-dim)', marginBottom: '0.6rem' }}>
                  <strong>Mutation Directive:</strong> <code style={{ color: '#38BDF8' }}>{lastMutationResult.instruction || lastMutationResult.reasoning}</code>
                </div>
                {lastMutationResult.target_text && (
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-dim)', marginBottom: '0.4rem' }}>
                    <strong>Target Passage:</strong> <span style={{ color: '#E2E8F0', fontStyle: 'italic' }}>&ldquo;{lastMutationResult.target_text}&rdquo;</span>
                  </div>
                )}
                <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>
                  State diff below represents atomic AST and formatting mutations synchronized to both ONLYOFFICE canvas and disk.
                </div>
              </div>
            )}

            {/* Property Mutation Diff Table */}
            {lastMutationResult.state_diff && (
              <div style={{ margin: '1rem 0' }}>
                <h4 className="font-mono text-xs font-bold" style={{ marginBottom: '0.4rem', color: 'var(--heading)' }}>
                  Applied Property State Delta:
                </h4>
                <table className="state-diff-table" style={{ width: '100%' }}>
                  <thead>
                    <tr>
                      <th>Property</th>
                      <th>Before Value</th>
                      <th></th>
                      <th>After Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(lastMutationResult.state_diff.after || {}).map(([prop, newVal]) => {
                      const oldVal = lastMutationResult.state_diff.before?.[prop] ?? 'default';
                      return (
                        <tr key={prop}>
                          <td style={{ color: 'var(--text-dim)' }}>{prop}</td>
                          <td className="diff-val-old">{String(oldVal)}</td>
                          <td className="diff-arrow">&rarr;</td>
                          <td className="diff-val-new">{String(newVal)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Modal Actions */}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem', marginTop: '1rem' }}>
              <button
                type="button"
                className="neo-btn"
                onClick={() => {
                  setShowComparisonModal(false);
                  handleUndo();
                }}
              >
                <Undo2 size={12} />
                <span>Revert This Edit</span>
              </button>
              <button
                type="button"
                className="neo-btn neo-btn-primary"
                onClick={() => setShowComparisonModal(false)}
              >
                <Check size={12} />
                <span>Keep Changes</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* =========================================================================
          NEW DOCUMENT TITLE MODAL
          ========================================================================= */}
      {showNewDocModal && (
        <div className="modal-overlay" onClick={() => setShowNewDocModal(false)}>
          <div className="modal-card neo-window" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '420px' }}>
            <div className="modal-header" style={{ padding: '1rem 1rem 0 1rem' }}>
              <h3 className="modal-title font-sans text-base font-bold text-[var(--heading)]">Create New Document</h3>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowNewDocModal(false)}
              >
                &times;
              </button>
            </div>
            <form onSubmit={submitCreateNewDoc} style={{ padding: '0.85rem 1rem 1rem 1rem' }}>
              <label style={{ display: 'block', fontSize: '0.78rem', color: 'var(--text-dim)', marginBottom: '0.4rem' }}>
                Document Title
              </label>
              <input
                type="text"
                value={newDocTitle}
                onChange={(e) => setNewDocTitle(e.target.value)}
                autoFocus
                placeholder="Untitled Document"
                style={{
                  width: '100%',
                  padding: '0.55rem 0.75rem',
                  borderRadius: '6px',
                  border: '1px solid var(--border-color)',
                  background: 'var(--panel)',
                  color: 'var(--heading)',
                  fontSize: '0.85rem',
                }}
              />
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem', marginTop: '1rem' }}>
                <button type="button" className="neo-btn" onClick={() => setShowNewDocModal(false)}>
                  Cancel
                </button>
                <button type="submit" className="neo-btn-primary" style={{ padding: '0.45rem 0.9rem' }}>
                  Create Document
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =========================================================================
          LIBRARY DOCUMENT PICKER MODAL
          ========================================================================= */}
      {showLibraryModal && (
        <div className="modal-overlay" onClick={() => setShowLibraryModal(false)}>
          <div className="modal-card neo-window" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header" style={{ padding: '1rem 1rem 0 1rem' }}>
              <h3 className="modal-title font-sans text-base font-bold text-[var(--heading)]">Select Document from Library</h3>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowLibraryModal(false)}
              >
                &times;
              </button>
            </div>

            <div style={{ maxHeight: '350px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '0.4rem', margin: '0.75rem 0' }}>
              {loadingDocs ? (
                <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-dim)' }}>
                  <Loader2 size={16} className="step-spinner" />
                  <span style={{ marginLeft: '0.5rem' }}>Loading documents...</span>
                </div>
              ) : libraryDocs.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-dim)' }}>
                  No documents found in library.
                </div>
              ) : (
                libraryDocs.map((doc) => (
                  <button
                    key={doc.document_id}
                    type="button"
                    className="neo-btn"
                    style={{ textAlign: 'left', width: '100%', justifyContent: 'space-between', padding: '0.65rem 0.85rem' }}
                    onClick={() => {
                      loadDocById(doc.document_id);
                      setShowLibraryModal(false);
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 700, color: 'var(--heading)' }}>{doc.title || doc.filename}</div>
                      <div style={{ fontSize: '0.68rem', color: 'var(--text-dim)' }}>
                        {doc.page_count} pages &bull; {doc.file_type?.toUpperCase()} &bull; ID: {doc.document_id}
                      </div>
                    </div>
                    <ArrowRight size={13} />
                  </button>
                ))
              )}
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '0.75rem' }}>
              <button
                type="button"
                className="neo-btn"
                onClick={() => setShowLibraryModal(false)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

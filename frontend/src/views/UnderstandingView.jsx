import React, { useState, useEffect, useRef } from 'react';
import {
  Upload,
  Search,
  FileText,
  AlertCircle,
  Sparkles,
  ArrowLeft
} from 'lucide-react';
import ScrollableDocumentViewer from '../components/ScrollableDocumentViewer';
import AgenticChatSidecar from '../components/AgenticChatSidecar';
import ThemeToggle from '../components/ThemeToggle';
import { uploadDocument, fetchDocument, runQA, streamQA, prefillDocument } from '../api/client';
import { getDocuments, getChatHistory, saveChatMessage } from '../api/libraryApi';

export default function UnderstandingView({ activeEngine, selectedDocument, onBackToLibrary }) {
  const [docSummary, setDocSummary] = useState(null);
  const [scopeMode, setScopeMode] = useState('whole_doc'); // 'whole_doc' | 'selected_region'
  const [selectedPassage, setSelectedPassage] = useState(null); // { pageIdx, elementId, text, bbox, type }
  const [activeCitation, setActiveCitation] = useState(null); // { pageIdx, bbox, label }

  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [splitPercent, setSplitPercent] = useState(46);
  const splitContainerRef = useRef(null);

  const handleStartResize = (e) => {
    e.preventDefault();
    const container = splitContainerRef.current;
    if (!container) return;
    const onMove = (moveEvt) => {
      const rect = container.getBoundingClientRect();
      if (!rect.width) return;
      const pct = ((moveEvt.clientX - rect.left) / rect.width) * 100;
      setSplitPercent(Math.min(68, Math.max(30, pct)));
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  // Trigger early background KV cache prefill when a document is opened
  useEffect(() => {
    if (docSummary?.document_id) {
      prefillDocument(docSummary.document_id);
    }
  }, [docSummary?.document_id]);

  const fileInputRef = useRef(null);
  const viewerRef = useRef(null);
  const composerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const activeTimerRef = useRef(null);

  // Load selected document when passed from Library
  useEffect(() => {
    if (selectedDocument) {
      setIsLoading(true);
      fetchDocument(selectedDocument.document_id)
        .then(async (doc) => {
          setDocSummary(doc);
          setSelectedPassage(null);
          setActiveCitation(null);
          setScopeMode('whole_doc');

          // Load chat history from MongoDB
          try {
            const histRes = await getChatHistory(selectedDocument.document_id);
            if (histRes.messages && histRes.messages.length > 0) {
              setMessages(histRes.messages);
            } else {
              setMessages([
                {
                  id: 'welcome-1',
                  role: 'assistant',
                  text: `### ${selectedDocument.title || selectedDocument.filename}\n\nDocument loaded into workspace. You can ask questions across the whole document, or drag to highlight specific paragraphs, tables, or architecture diagrams on the canvas.`,
                  scopeMode: 'whole_doc',
                  engine: activeEngine,
                  timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                }
              ]);
            }
          } catch (e) {
            console.warn('Could not load chat history:', e);
          }
        })
        .catch((err) => setError(err.message))
        .finally(() => setIsLoading(false));
    }
  }, [selectedDocument]);

  // Auto-load most recent document from library if none explicitly selected
  useEffect(() => {
    if (!selectedDocument && !docSummary) {
      setIsLoading(true);
      getDocuments({ limit: 1 })
        .then(async (res) => {
          if (res.documents && res.documents.length > 0) {
            const first = res.documents[0];
            const doc = await fetchDocument(first.document_id);
            setDocSummary(doc);
            setSelectedPassage(null);
            setActiveCitation(null);
            setScopeMode('whole_doc');

            try {
              const histRes = await getChatHistory(first.document_id);
              if (histRes.messages && histRes.messages.length > 0) {
                setMessages(histRes.messages);
              } else {
                setMessages([
                  {
                    id: 'welcome-1',
                    role: 'assistant',
                    text: `### ${first.title || first.filename}\n\nDocument loaded from library. You can ask questions across the whole document, or drag to highlight specific paragraphs, tables, or architecture diagrams on the canvas.`,
                    scopeMode: 'whole_doc',
                    engine: activeEngine,
                    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                  }
                ]);
              }
            } catch (e) {
              console.warn('Could not load chat history:', e);
            }
          }
        })
        .catch((err) => console.warn('Could not auto-load first document:', err))
        .finally(() => setIsLoading(false));
    }
  }, [selectedDocument]);

  // Upload Word (.docx) handler
  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsLoading(true);
    setError(null);

    try {
      const summary = await uploadDocument(file);
      setDocSummary(summary);
      setSelectedPassage(null);
      setActiveCitation(null);
      setScopeMode('whole_doc');

      setMessages([
        {
          id: `welcome-${Date.now()}`,
          role: 'assistant',
          text: `Loaded "${summary.filename}" (${summary.page_count} pages). High-fidelity layout and text extracted. Ask any question to begin analysis.`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setIsLoading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  // User sends a question in the chat
  const handleSendMessage = async (queryText) => {
    if (!docSummary) {
      setError('Please upload a document or select a sample first.');
      return;
    }

    const currentPassage = scopeMode === 'selected_region' && selectedPassage ? selectedPassage : null;
    const userMsgId = `user-${Date.now()}`;
    const userMsg = {
      id: userMsgId,
      role: 'user',
      text: queryText,
      quotedPassage: currentPassage ? currentPassage.text : null,
      scopeMode: currentPassage ? 'selected_region' : scopeMode,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg]);
    if (docSummary?.document_id) {
      saveChatMessage(docSummary.document_id, userMsg).catch((e) => console.warn('Failed saving user message:', e));
    }
    setIsLoading(true);
    setError(null);

    const assistantMsgId = `assistant-${Date.now()}`;
    const initialAssistantMsg = {
      id: assistantMsgId,
      role: 'assistant',
      text: '',
      thought: {
        reasoning: '',
        isThinking: true,
        thoughtTime: 0,
      },
      status: 'thinking',
      scopeMode: currentPassage ? 'selected_region' : 'whole_doc',
      engine: activeEngine,
      agentSteps: [],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, initialAssistantMsg]);

    const timerStart = Date.now();
    const timerInterval = setInterval(() => {
      const elapsed = (Date.now() - timerStart) / 1000;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId && m.thought?.isThinking
            ? { ...m, thought: { ...m.thought, thoughtTime: elapsed } }
            : m
        )
      );
    }, 100);
    activeTimerRef.current = timerInterval;

    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    try {
      const targetPageIdx = currentPassage ? currentPassage.pageIdx : 0;
      const targetRegionBbox = currentPassage ? currentPassage.bbox : null;

      const formattedQuery = currentPassage
        ? `[Focus Passage]: "${currentPassage.text}"\nQuestion: ${queryText}`
        : queryText;

      let hasAnswerStarted = false;

      await streamQA({
        documentId: docSummary.document_id,
        pageIdx: targetPageIdx,
        query: formattedQuery,
        engine: activeEngine,
        scopeMode: currentPassage ? 'selected_region' : 'whole_doc',
        regionBbox: targetRegionBbox,
        abortSignal: abortController.signal,
        onThoughtDelta: (delta) => {
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              const steps = [...(m.agentSteps || [])];
              const lastIdx = steps.length - 1;
              if (lastIdx >= 0 && steps[lastIdx].type === 'thinking' && steps[lastIdx].status === 'running') {
                steps[lastIdx] = { ...steps[lastIdx], content: (steps[lastIdx].content || '') + delta };
              } else {
                steps.push({ id: `think_${Date.now()}_${steps.length}`, type: 'thinking', title: 'Thinking', content: delta, status: 'running' });
              }

              const blocks = [...(m.blocks || [])];
              const lastB = blocks.length - 1;
              if (lastB >= 0 && blocks[lastB].type === 'thinking' && blocks[lastB].status === 'running') {
                blocks[lastB] = { ...blocks[lastB], content: (blocks[lastB].content || '') + delta };
              } else {
                blocks.push({ id: `blk_think_${Date.now()}_${blocks.length}`, type: 'thinking', content: delta, status: 'running' });
              }

              return {
                ...m,
                status: 'thinking',
                agentSteps: steps,
                blocks,
                thought: {
                  ...m.thought,
                  reasoning: (m.thought?.reasoning || '') + delta,
                  isThinking: true,
                },
              };
            })
          );
        },
        onAgentStep: (stepEvt) => {
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              const steps = (m.agentSteps || []).map((s) =>
                s.type === 'thinking' && s.status === 'running' ? { ...s, status: 'completed' } : s
              );
              const blocks = (m.blocks || []).map((b) =>
                b.type === 'thinking' && b.status === 'running' ? { ...b, status: 'completed' } : b
              );

              if (stepEvt.type === 'tool_call') {
                const newStep = {
                  id: `tool_${Date.now()}_${Math.random().toString(36).substr(2, 4)}`,
                  type: 'tool',
                  tool: stepEvt.tool,
                  args: stepEvt.args || {},
                  status: 'running',
                };
                steps.push(newStep);
                blocks.push({ ...newStep, id: `blk_${newStep.id}` });
              } else if (stepEvt.type === 'tool_result') {
                const nextStatus = stepEvt.success === false ? 'failed' : 'completed';
                const updateToolList = (arr) => {
                  const idx = [...arr].reverse().findIndex((s) => s.type === 'tool' && s.status === 'running');
                  if (idx !== -1) {
                    const actual = arr.length - 1 - idx;
                    arr[actual] = { ...arr[actual], status: nextStatus, summary: stepEvt.summary, output: stepEvt.output };
                  } else {
                    arr.push({ id: `res_${Date.now()}`, type: 'tool', tool: stepEvt.tool, status: nextStatus, summary: stepEvt.summary, output: stepEvt.output });
                  }
                };
                updateToolList(steps);
                updateToolList(blocks);
              }

              return {
                ...m,
                agentSteps: steps,
                blocks,
              };
            })
          );
        },
        onAnswerDelta: (delta) => {
          if (!hasAnswerStarted) {
            hasAnswerStarted = true;
            clearInterval(timerInterval);
            activeTimerRef.current = null;
          }
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              const blocks = (m.blocks || []).map((b) =>
                b.status === 'running' ? { ...b, status: 'completed' } : b
              );
              const lastB = blocks.length - 1;
              if (lastB >= 0 && blocks[lastB].type === 'text') {
                blocks[lastB] = { ...blocks[lastB], content: (blocks[lastB].content || '') + delta };
              } else {
                blocks.push({ id: `blk_text_${Date.now()}_${blocks.length}`, type: 'text', content: delta });
              }

              return {
                ...m,
                status: 'answering',
                agentSteps: (m.agentSteps || []).map((s) =>
                  s.status === 'running' ? { ...s, status: 'completed' } : s
                ),
                blocks,
                thought: {
                  ...m.thought,
                  isThinking: false,
                },
                text: (m.text || '') + delta,
              };
            })
          );
        },
        onDone: (result) => {
          clearInterval(timerInterval);
          activeTimerRef.current = null;
          abortControllerRef.current = null;
          const citationObj = result.grounded_bbox
            ? {
                pageIdx: result.page_idx ?? targetPageIdx,
                bbox: result.grounded_bbox,
                label: result.citation_label || `Page ${(result.page_idx ?? targetPageIdx) + 1}`,
                traces: result.grounding_traces || result.interpretability?.traces || [],
              }
            : null;

          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantMsgId) return m;
              const blocks = (m.blocks || []).map((b) =>
                b.status === 'running' ? { ...b, status: 'completed' } : b
              );
              const finalText = result.answer || m.text || '';
              const lastTextIdx = [...blocks].reverse().findIndex((b) => b.type === 'text');
              if (lastTextIdx !== -1 && finalText) {
                blocks[blocks.length - 1 - lastTextIdx] = { ...blocks[blocks.length - 1 - lastTextIdx], content: finalText };
              } else if (finalText) {
                blocks.push({ id: `blk_text_done_${Date.now()}`, type: 'text', content: finalText });
              }

              return {
                ...m,
                status: 'completed',
                text: finalText,
                blocks,
                evidenceText: result.evidence_text,
                citation: citationObj,
                thought: {
                  ...m.thought,
                  isThinking: false,
                  reasoning: result.reasoning || m.thought?.reasoning,
                },
                confidence: result.confidence,
                latency: result.latency_ms,
                engine: result.engine,
                interpretability: result.interpretability,
              };
            })
          );

          if (citationObj) {
            setActiveCitation(citationObj);
            viewerRef.current?.scrollToPageAndBbox(citationObj.pageIdx, citationObj.bbox);
          }

          if (docSummary?.document_id) {
            saveChatMessage(docSummary.document_id, {
              role: 'assistant',
              text: result.answer || '',
              thought: { reasoning: result.reasoning || '' },
              citation: citationObj,
              confidence: result.confidence,
              agentSteps: result.agentSteps || []
            }).catch((e) => console.warn('Failed saving assistant message:', e));
          }
        },
        onError: (err) => {
          clearInterval(timerInterval);
          activeTimerRef.current = null;
          abortControllerRef.current = null;
          if (err.name === 'AbortError' || abortController.signal.aborted) {
            return;
          }
          console.error('QA inference failed:', err);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    status: 'error',
                    text: `Inference Error: ${err.message || 'Failed to complete question answering request.'}`,
                    thought: { ...(m.thought || {}), isThinking: false },
                  }
                : m
            )
          );
        },
      });
    } catch (err) {
      clearInterval(timerInterval);
      activeTimerRef.current = null;
      abortControllerRef.current = null;
      if (err.name === 'AbortError' || abortController.signal.aborted) {
        return;
      }
      console.error('QA stream dispatch error:', err);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                status: 'error',
                text: `Inference Error: ${err.message || 'Failed to complete question answering request.'}`,
                thought: { ...(m.thought || {}), isThinking: false },
              }
            : m
        )
      );
    } finally {
      clearInterval(timerInterval);
      activeTimerRef.current = null;
      abortControllerRef.current = null;
      setIsLoading(false);
    }
  };

  const handleStopGeneration = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (activeTimerRef.current) {
      clearInterval(activeTimerRef.current);
      activeTimerRef.current = null;
    }
    setIsLoading(false);
    setMessages((prev) =>
      prev.map((m) =>
        m.status === 'thinking' || m.status === 'answering'
          ? {
              ...m,
              status: 'completed',
              text: (m.text || '') + (m.text ? '\n\n' : '') + '*(Generation stopped by user)*',
              thought: { ...(m.thought || {}), isThinking: false },
            }
          : m
      )
    );
  };

  // Citation badge clicked in chat: smooth scroll to that page & bbox
  const handleCitationClick = (citation) => {
    if (!citation) return;
    setActiveCitation(citation);
    viewerRef.current?.scrollToPageAndBbox(citation.pageIdx, citation.bbox);
  };

  // Passage selection callbacks
  const handleSelectPassage = (passageData) => {
    setSelectedPassage(passageData);
    setScopeMode('selected_region');
  };

  const handleClearPassage = () => {
    setSelectedPassage(null);
    setScopeMode('whole_doc');
  };

  const handleAskAboutPassage = () => {
    composerRef.current?.focus();
  };

  return (
    <div className="agentic-understanding-container portfolio-root">
      {/* Hidden file input for DOCX upload */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".docx,.doc,.pdf"
        style={{ display: 'none' }}
        onChange={handleFileUpload}
      />

      {/* Top Context & Status Bar */}
      <div className="understanding-top-bar glass-panel">
        <div className="understanding-top-bar-body flex items-center justify-between p-3.5">
          <div className="top-bar-left flex items-center gap-3">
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
              <div className="flex items-center gap-2">
                <h2 className="workspace-heading font-sans text-sm font-bold text-[var(--heading)]">
                  {docSummary?.filename || selectedDocument?.title || 'Document Understanding'}
                </h2>
                {selectedDocument && (
                  <span className={`file-format-badge format-${selectedDocument.file_type || 'docx'}`}>
                    {(selectedDocument.file_type || 'docx').toUpperCase()}
                  </span>
                )}
              </div>
              <div className="workspace-subheading font-sans text-xs text-[var(--text-dim)]">
                {selectedDocument
                  ? `${docSummary?.page_count || selectedDocument.page_count} pages • Dual-representation multimodal analysis`
                  : 'Multimodal analysis • Select any passage on canvas to ground queries'}
              </div>
            </div>
          </div>

          <div className="top-bar-right">
            <button
              type="button"
              className="neo-btn"
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload size={14} />
              <span>Upload Document</span>
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="system-error-banner-clean">
          <AlertCircle size={15} />
          <span>{error}</span>
          <button type="button" className="error-close-btn" onClick={() => setError(null)}>
            &times;
          </button>
        </div>
      )}

      {/* Split Workspace Layout: Chat on Left, Document Rendering on Right */}
      <div className="agentic-split-layout chat-left" ref={splitContainerRef}>
        {/* Left Pane: Agentic Chat Sidecar */}
        <div className="sidecar-pane" style={{ width: `${splitPercent}%`, flexBasis: `${splitPercent}%` }}>
          <AgenticChatSidecar
            composerRef={composerRef}
            messages={messages}
            onSendMessage={handleSendMessage}
            onStopGeneration={handleStopGeneration}
            isLoading={isLoading}
            scopeMode={scopeMode}
            setScopeMode={setScopeMode}
            selectedPassage={selectedPassage}
            onClearPassage={handleClearPassage}
            activeEngine={activeEngine}
            docSummary={docSummary}
            onCitationClick={handleCitationClick}
            onClearMessages={() => setMessages([])}
            onUploadClick={() => fileInputRef.current?.click()}
            onOpenLibrary={onBackToLibrary}
          />
        </div>

        {/* Draggable Split Handle */}
        <div
          className="split-resize-handle"
          onMouseDown={handleStartResize}
          title="Drag to resize chat and document panes"
        />

        {/* Right Pane: Scrollable Document Canvas with Interactive Text Layer */}
        <div className="viewer-pane">
          <ScrollableDocumentViewer
            ref={viewerRef}
            docSummary={docSummary}
            selectedPassage={selectedPassage}
            onSelectPassage={handleSelectPassage}
            onClearPassage={handleClearPassage}
            activeCitation={activeCitation}
            onAskAboutPassage={handleAskAboutPassage}
          />
        </div>
      </div>
    </div>
  );
}

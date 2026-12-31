import React, { useEffect, useMemo, useState, useImperativeHandle, forwardRef } from 'react';
import { useEditor, EditorContent } from '@tiptap/react';
import { Extension, Node } from '@tiptap/core';
import StarterKit from '@tiptap/starter-kit';
import { TextStyle } from '@tiptap/extension-text-style';
import Color from '@tiptap/extension-color';
import Highlight from '@tiptap/extension-highlight';
import Underline from '@tiptap/extension-underline';
import Subscript from '@tiptap/extension-subscript';
import Superscript from '@tiptap/extension-superscript';
import TextAlign from '@tiptap/extension-text-align';
import FontFamily from '@tiptap/extension-font-family';
import { Table } from '@tiptap/extension-table';
import { TableRow } from '@tiptap/extension-table-row';
import { TableCell } from '@tiptap/extension-table-cell';
import { TableHeader } from '@tiptap/extension-table-header';
import Image from '@tiptap/extension-image';

/**
 * Visual page break separator between document pages.
 */
const PageBreak = Node.create({
  name: 'pageBreak',
  group: 'block',
  atom: true,
  selectable: false,
  addAttributes() {
    return {
      pageNumber: { default: 2 },
    };
  },
  parseHTML() {
    return [{ tag: 'div[data-page-break]' }];
  },
  renderHTML({ HTMLAttributes }) {
    return [
      'div',
      { 'data-page-break': 'true', class: 'tiptap-page-divider', contenteditable: 'false' },
      ['span', {}, `Page ${HTMLAttributes.pageNumber}`],
    ];
  },
});

/**
 * Adds AST metadata (elementId, pageIdx) and layout attributes
 * (lineHeight, textIndent, marginLeft, borderless layout tables) so TipTap mirrors UnifiedDocument.
 */
const AstBlockAttributes = Extension.create({
  name: 'astBlockAttributes',
  addGlobalAttributes() {
    return [
      {
        types: ['paragraph', 'heading', 'listItem', 'table'],
        attributes: {
          elementId: {
            default: null,
            parseHTML: (el) => el.getAttribute('data-element-id'),
            renderHTML: (attrs) => (attrs.elementId ? { 'data-element-id': attrs.elementId } : {}),
          },
          pageIdx: {
            default: 0,
            parseHTML: (el) => Number(el.getAttribute('data-page-idx') || 0),
            renderHTML: (attrs) => ({ 'data-page-idx': String(attrs.pageIdx ?? 0) }),
          },
          lineHeight: {
            default: null,
            renderHTML: (attrs) => (attrs.lineHeight ? { style: `line-height: ${attrs.lineHeight}` } : {}),
          },
          textIndent: {
            default: null,
            renderHTML: (attrs) => (attrs.textIndent ? { style: `text-indent: ${attrs.textIndent}pt` } : {}),
          },
          marginLeft: {
            default: null,
            renderHTML: (attrs) => (attrs.marginLeft ? { style: `margin-left: ${attrs.marginLeft}pt` } : {}),
          },
        },
      },
      {
        types: ['table'],
        attributes: {
          layoutKind: {
            default: null,
            renderHTML: (attrs) => (attrs.layoutKind ? { 'data-layout-kind': attrs.layoutKind } : {}),
          },
        },
      },
      {
        types: ['image'],
        attributes: {
          widthPx: {
            default: null,
            renderHTML: (attrs) => (attrs.widthPx ? { style: `width: ${attrs.widthPx}px; max-width: 100%; height: auto;` } : {}),
          },
        },
      },
    ];
  },
});

/**
 * Adds fontSize support to TextStyle mark.
 */
const FontSize = Extension.create({
  name: 'fontSize',
  addGlobalAttributes() {
    return [
      {
        types: ['textStyle'],
        attributes: {
          fontSize: {
            default: null,
            parseHTML: (el) => el.style.fontSize || null,
            renderHTML: (attrs) => (attrs.fontSize ? { style: `font-size: ${attrs.fontSize}` } : {}),
          },
        },
      },
    ];
  },
});

function applyTextCase(text, textCase) {
  if (!text || !textCase || textCase === 'none') return text;
  if (textCase === 'uppercase') return text.toUpperCase();
  if (textCase === 'lowercase') return text.toLowerCase();
  if (textCase === 'capitalize' || textCase === 'titlecase') {
    return text.replace(/\b\w/g, (c) => c.toUpperCase());
  }
  return text;
}

function styleToMarks(style = {}) {
  const marks = [];
  if (style.bold) marks.push({ type: 'bold' });
  if (style.italic) marks.push({ type: 'italic' });
  if (style.underline) marks.push({ type: 'underline' });
  if (style.strikethrough) marks.push({ type: 'strike' });
  if (style.subscript) marks.push({ type: 'subscript' });
  if (style.superscript) marks.push({ type: 'superscript' });
  if (style.highlight) {
    marks.push({
      type: 'highlight',
      attrs: { color: typeof style.highlight === 'string' ? style.highlight : '#FEF08A' },
    });
  }

  const textStyleAttrs = {};
  if (style.color) textStyleAttrs.color = style.color;
  if (style.font_family) textStyleAttrs.fontFamily = style.font_family;
  if (style.font_size) textStyleAttrs.fontSize = `${style.font_size}pt`;
  if (Object.keys(textStyleAttrs).length > 0) {
    marks.push({ type: 'textStyle', attrs: textStyleAttrs });
  }
  return marks;
}

function buildTextContent(el, overrideText = null) {
  const rawText = overrideText !== null ? overrideText : (el.text || '');
  const text = applyTextCase(rawText, el.style?.text_case);
  if (!text) return [];
  const baseStyle = el.style || {};
  const spans = overrideText === null ? el.metadata?.spans : null;

  if (Array.isArray(spans) && spans.length > 0) {
    const content = [];
    let cursor = 0;
    const sorted = [...spans].sort((a, b) => (a.start ?? 0) - (b.start ?? 0));
    for (const sp of sorted) {
      const start = Math.max(cursor, sp.start ?? 0);
      const end = Math.min(text.length, sp.end ?? text.length);
      if (start > cursor) {
        content.push({ type: 'text', text: text.slice(cursor, start), marks: styleToMarks(baseStyle) });
      }
      if (end > start) {
        const merged = { ...baseStyle, ...(sp.style || {}) };
        content.push({ type: 'text', text: text.slice(start, end), marks: styleToMarks(merged) });
      }
      cursor = Math.max(cursor, end);
    }
    if (cursor < text.length) {
      content.push({ type: 'text', text: text.slice(cursor), marks: styleToMarks(baseStyle) });
    }
    return content.length > 0 ? content : [{ type: 'text', text, marks: styleToMarks(baseStyle) }];
  }

  return [{ type: 'text', text, marks: styleToMarks(baseStyle) }];
}

function computeLeftOffset(el) {
  if (!el?.bbox || el.bbox.length < 4) return null;
  if (el.style?.alignment === 'center' || el.style?.alignment === 'right') return null;
  const x0 = Number(el.bbox[0] || 0);
  if (x0 > 84 && x0 < 360) {
    return Math.round(x0 - 72);
  }
  return null;
}

function sortElementsByVisualOrder(elements = []) {
  return [...elements].sort((a, b) => {
    const ay = a.bbox?.[1] ?? 99999;
    const by = b.bbox?.[1] ?? 99999;
    // Group elements within ~10pt vertical band so side-by-side items sort left-to-right
    const yDiff = ay - by;
    if (Math.abs(yDiff) > 10) return yDiff;
    const ax = a.bbox?.[0] ?? 0;
    const bx = b.bbox?.[0] ?? 0;
    return ax - bx;
  });
}

function isKeyValueCoverLine(el) {
  const txt = (el?.text || '').trim();
  if (!txt || el.type === 'table_row' || el.type === 'image') return false;
  // Matches cover-sheet metadata lines like "NAME : SARAVANA..." or "TOPIC : SSA-1(...)"
  return /^[A-Z][A-Z0-9\s/]{1,24}\s*:\s*.+$/.test(txt);
}

function buildImageNode(el, pageIdx, pageWidth, croppedImages, align = 'center') {
  const cropKey = `${pageIdx}:${el.id}`;
  const cropped = croppedImages[cropKey];
  const imgSrc = el.metadata?.image_url || cropped?.src;
  const widthPx = el.bbox?.length === 4
    ? Math.min(670, Math.max(48, Math.round((el.bbox[2] - el.bbox[0]) * 1.18)))
    : null;

  if (imgSrc) {
    return {
      type: 'image',
      attrs: {
        src: imgSrc,
        alt: el.text || `Figure ${el.id}`,
        title: el.id,
        widthPx,
      },
    };
  }
  return {
    type: 'paragraph',
    attrs: { elementId: el.id, pageIdx, textAlign: align },
    content: [
      {
        type: 'text',
        text: `[Loading Figure #${el.id}...]`,
        marks: [{ type: 'italic' }, { type: 'textStyle', attrs: { color: '#64748B', fontSize: '10pt' } }],
      },
    ],
  };
}

export function unifiedDocToTipTapJson(docSummary, croppedImages = {}) {
  if (!docSummary?.pages?.length) {
    return { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: '' }] }] };
  }

  const content = [];

  docSummary.pages.forEach((page, pageIdx) => {
    if (pageIdx > 0) {
      content.push({ type: 'pageBreak', attrs: { pageNumber: pageIdx + 1 } });
    }

    const pageWidth = page.width || 612;
    const elements = sortElementsByVisualOrder(page.elements || []);
    let i = 0;

    while (i < elements.length) {
      const el = elements[i];

      // 1. Side-by-side images on the same horizontal row (e.g. Left & Right header logos)
      if (el.type === 'image') {
        const rowImages = [el];
        let j = i + 1;
        while (
          j < elements.length &&
          elements[j].type === 'image' &&
          el.bbox?.length === 4 &&
          elements[j].bbox?.length === 4 &&
          Math.abs(elements[j].bbox[1] - el.bbox[1]) < 45
        ) {
          rowImages.push(elements[j]);
          j += 1;
        }

        if (rowImages.length > 1) {
          content.push({
            type: 'table',
            attrs: { elementId: el.id, pageIdx, layoutKind: 'header-row' },
            content: [
              {
                type: 'tableRow',
                content: rowImages.map((imgEl, idx) => ({
                  type: 'tableCell',
                  content: [
                    buildImageNode(
                      imgEl,
                      pageIdx,
                      pageWidth,
                      croppedImages,
                      idx === 0 ? 'left' : idx === rowImages.length - 1 ? 'right' : 'center'
                    ),
                  ],
                })),
              },
            ],
          });
          i = j;
          continue;
        }

        content.push(buildImageNode(el, pageIdx, pageWidth, croppedImages, 'center'));
        i += 1;
        continue;
      }

      // 2. Group consecutive Key : Value cover lines into a clean borderless 2-column table
      if (pageIdx === 0 && isKeyValueCoverLine(el)) {
        const kvRows = [];
        const firstId = el.id;
        while (i < elements.length && isKeyValueCoverLine(elements[i])) {
          const kvEl = elements[i];
          const txt = (kvEl.text || '').trim();
          const colonIdx = txt.indexOf(':');
          const label = txt.slice(0, colonIdx).trim();
          const value = `: ${txt.slice(colonIdx + 1).trim()}`;
          kvRows.push({
            type: 'tableRow',
            content: [
              {
                type: 'tableCell',
                content: [
                  {
                    type: 'paragraph',
                    attrs: { elementId: kvEl.id, pageIdx, textAlign: 'left' },
                    content: buildTextContent(kvEl, label),
                  },
                ],
              },
              {
                type: 'tableCell',
                content: [
                  {
                    type: 'paragraph',
                    attrs: { elementId: kvEl.id, pageIdx, textAlign: 'left' },
                    content: buildTextContent(kvEl, value),
                  },
                ],
              },
            ],
          });
          i += 1;
        }
        content.push({
          type: 'table',
          attrs: { elementId: firstId, pageIdx, layoutKind: 'kv-cover' },
          content: kvRows,
        });
        continue;
      }

      // 3. Group consecutive list_item elements
      if (el.type === 'list_item') {
        const isOrdered = el.metadata?.list_type === 'ordered' || /^\s*\d+[.)]\s+/.test(el.text || '');
        const listType = isOrdered ? 'orderedList' : 'bulletList';
        const items = [];
        while (i < elements.length && elements[i].type === 'list_item') {
          const itemEl = elements[i];
          const cleaned = (itemEl.text || '').replace(/^\s*(?:[•\-*·]|\d+[.)])\s+/, '');
          items.push({
            type: 'listItem',
            attrs: { elementId: itemEl.id, pageIdx },
            content: [
              {
                type: 'paragraph',
                attrs: {
                  elementId: itemEl.id,
                  pageIdx,
                  textAlign: itemEl.style?.alignment || 'left',
                },
                content: cleaned ? buildTextContent(itemEl, cleaned) : [],
              },
            ],
          });
          i += 1;
        }
        content.push({ type: listType, content: items });
        continue;
      }

      // 4. Group consecutive table_row elements
      if (el.type === 'table_row') {
        const rows = [];
        const firstId = el.id;
        while (i < elements.length && elements[i].type === 'table_row') {
          const rowEl = elements[i];
          const cells = Array.isArray(rowEl.metadata?.cells)
            ? rowEl.metadata.cells
            : (rowEl.text || '').split('|').map((c) => c.trim());
          const cellNodes = (cells.length > 0 ? cells : ['']).map((cellText) => ({
            type: rows.length === 0 ? 'tableHeader' : 'tableCell',
            content: [
              {
                type: 'paragraph',
                attrs: { elementId: rowEl.id, pageIdx },
                content: cellText ? [{ type: 'text', text: String(cellText), marks: styleToMarks(rowEl.style) }] : [],
              },
            ],
          }));
          rows.push({ type: 'tableRow', content: cellNodes });
          i += 1;
        }
        content.push({ type: 'table', attrs: { elementId: firstId, pageIdx }, content: rows });
        continue;
      }

      // 5. Headings & Titles
      if (el.type === 'title' || el.type === 'heading') {
        const level = el.type === 'title' ? 1 : (el.metadata?.heading_level || 2);
        content.push({
          type: 'heading',
          attrs: {
            level,
            elementId: el.id,
            pageIdx,
            textAlign: el.style?.alignment || 'left',
            lineHeight: el.style?.line_spacing || null,
            marginLeft: computeLeftOffset(el),
          },
          content: buildTextContent(el),
        });
        i += 1;
        continue;
      }

      // 6. Split merged inline bullet runs (e.g. "· Item 1 · Item 2 · Item 3") into a real bulletList
      const rawPara = el.text || '';
      const bulletParts = rawPara.split(/\s*[·•]\s+/).map((s) => s.trim()).filter(Boolean);
      if (bulletParts.length >= 2 && /^\s*[·•]/.test(rawPara)) {
        content.push({
          type: 'bulletList',
          content: bulletParts.map((part) => ({
            type: 'listItem',
            attrs: { elementId: el.id, pageIdx },
            content: [
              {
                type: 'paragraph',
                attrs: {
                  elementId: el.id,
                  pageIdx,
                  textAlign: 'left',
                  lineHeight: el.style?.line_spacing || null,
                },
                content: buildTextContent(el, part),
              },
            ],
          })),
        });
        i += 1;
        continue;
      }

      // 7. Default paragraph / caption
      content.push({
        type: 'paragraph',
        attrs: {
          elementId: el.id,
          pageIdx,
          textAlign: el.style?.alignment || 'left',
          lineHeight: el.style?.line_spacing || null,
          textIndent: el.style?.indent_first_line || el.style?.indent || null,
          marginLeft: computeLeftOffset(el),
        },
        content: buildTextContent(el),
      });
      i += 1;
    }
  });

  return {
    type: 'doc',
    content: content.length > 0 ? content : [{ type: 'paragraph', content: [] }],
  };
}

const TipTapDocumentEditor = forwardRef(function TipTapDocumentEditor(
  { docSummary, onSelectionChange, activeTargetId, highlightChanges },
  ref
) {
  const [croppedImages, setCroppedImages] = useState({});

  // Crop embedded logos & figures directly from page.image_url using element bbox
  useEffect(() => {
    if (!docSummary?.pages?.length) return;
    let cancelled = false;

    const loadAndCrop = async () => {
      const nextCrops = {};
      for (let pIdx = 0; pIdx < docSummary.pages.length; pIdx++) {
        const page = docSummary.pages[pIdx];
        const imgElements = (page.elements || []).filter((e) => e.type === 'image' && e.bbox?.length === 4);
        if (!page.image_url || imgElements.length === 0) continue;

        try {
          const img = await new Promise((resolve, reject) => {
            const imageObj = new window.Image();
            imageObj.crossOrigin = 'anonymous';
            imageObj.onload = () => resolve(imageObj);
            imageObj.onerror = reject;
            imageObj.src = page.image_url;
          });

          const scaleX = img.naturalWidth / (page.width || 612);
          const scaleY = img.naturalHeight / (page.height || 792);

          for (const el of imgElements) {
            const [x0, y0, x1, y1] = el.bbox;
            const sx = Math.max(0, Math.floor(x0 * scaleX));
            const sy = Math.max(0, Math.floor(y0 * scaleY));
            const sw = Math.max(4, Math.ceil((x1 - x0) * scaleX));
            const sh = Math.max(4, Math.ceil((y1 - y0) * scaleY));

            const canvas = document.createElement('canvas');
            canvas.width = sw;
            canvas.height = sh;
            const ctx = canvas.getContext('2d');
            if (ctx) {
              ctx.drawImage(img, sx, sy, sw, sh, 0, 0, sw, sh);
              nextCrops[`${pIdx}:${el.id}`] = { src: canvas.toDataURL('image/png') };
            }
          }
        } catch (err) {
          console.debug('TipTap image crop skipped:', err);
        }
      }
      if (!cancelled && Object.keys(nextCrops).length > 0) {
        setCroppedImages(nextCrops);
      }
    };

    loadAndCrop();
    return () => {
      cancelled = true;
    };
  }, [docSummary]);

  const initialContent = useMemo(
    () => unifiedDocToTipTapJson(docSummary, croppedImages),
    [docSummary, croppedImages]
  );

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3, 4] },
      }),
      PageBreak,
      TextStyle,
      FontSize,
      Color,
      Highlight.configure({ multicolor: true }),
      Underline,
      Subscript,
      Superscript,
      FontFamily,
      TextAlign.configure({ types: ['heading', 'paragraph'] }),
      Table.configure({ resizable: true }),
      TableRow,
      TableHeader,
      TableCell,
      Image,
      AstBlockAttributes,
    ],
    content: initialContent,
    editorProps: {
      attributes: {
        class: 'tiptap-paper-editor',
      },
    },
    onSelectionUpdate: ({ editor: ed }) => {
      if (!onSelectionChange) return;
      const { from, to, $from } = ed.state.selection;
      let elementId = null;
      let pageIdx = 0;
      let blockType = 'paragraph';

      for (let d = $from.depth; d >= 0; d--) {
        const node = $from.node(d);
        if (node.attrs?.elementId) {
          elementId = node.attrs.elementId;
          pageIdx = node.attrs.pageIdx ?? 0;
          blockType = node.type.name === 'heading' ? 'heading' : 'paragraph';
          break;
        }
      }

      const selectedText = from !== to ? ed.state.doc.textBetween(from, to, ' ') : '';
      const fullParaText = $from.parent?.textContent || '';

      if (elementId || selectedText) {
        onSelectionChange({
          elementId: elementId || 'selection',
          type: blockType,
          pageIdx,
          selectedText: selectedText || null,
          fullParaText,
        });
      }
    },
  });

  // Sync updated UnifiedDocument AST + cropped images into TipTap only when changed
  const lastContentSigRef = React.useRef('');
  useEffect(() => {
    if (!editor || !docSummary) return;
    const nextJson = unifiedDocToTipTapJson(docSummary, croppedImages);
    const sig = JSON.stringify(nextJson);
    if (sig !== lastContentSigRef.current) {
      lastContentSigRef.current = sig;
      editor.commands.setContent(nextJson, false);
    }
  }, [editor, docSummary, croppedImages]);

  // Highlight & scroll to recently mutated element
  useEffect(() => {
    if (!activeTargetId || !highlightChanges) return;
    const targetEl = document.querySelector(`.tiptap-paper-editor [data-element-id="${activeTargetId}"]`);
    if (targetEl) {
      targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      targetEl.classList.add('tiptap-ast-highlight');
      const timer = setTimeout(() => targetEl.classList.remove('tiptap-ast-highlight'), 2500);
      return () => clearTimeout(timer);
    }
  }, [activeTargetId, highlightChanges, docSummary]);

  useImperativeHandle(ref, () => ({
    getEditor: () => editor,
    scrollToElement: (elementId) => {
      const targetEl = document.querySelector(`.tiptap-paper-editor [data-element-id="${elementId}"]`);
      if (targetEl) targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
    },
  }));

  return (
    <div className="tiptap-workspace-scroll">
      <div className="tiptap-paper-sheet">
        <EditorContent editor={editor} />
      </div>
    </div>
  );
});

export default TipTapDocumentEditor;

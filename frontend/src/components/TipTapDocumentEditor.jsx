import React, { useEffect, useMemo, useImperativeHandle, forwardRef } from 'react';
import { useEditor, EditorContent } from '@tiptap/react';
import { Extension } from '@tiptap/core';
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
 * Adds AST metadata (elementId, pageIdx) and paragraph layout attributes
 * (lineHeight, textIndent) to blocks so TipTap nodes stay 1:1 with UnifiedDocument.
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

function buildTextContent(el) {
  const text = el.text || '';
  if (!text) return [];
  const baseStyle = el.style || {};
  const spans = el.metadata?.spans;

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

export function unifiedDocToTipTapJson(docSummary) {
  if (!docSummary?.pages?.length) {
    return { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: '' }] }] };
  }

  const content = [];

  docSummary.pages.forEach((page, pageIdx) => {
    const elements = page.elements || [];
    let i = 0;

    while (i < elements.length) {
      const el = elements[i];

      // Group consecutive list_item elements
      if (el.type === 'list_item') {
        const isOrdered = el.metadata?.list_type === 'ordered' || /^\s*\d+[.)]\s+/.test(el.text || '');
        const listType = isOrdered ? 'orderedList' : 'bulletList';
        const items = [];
        while (i < elements.length && elements[i].type === 'list_item') {
          const itemEl = elements[i];
          const cleaned = (itemEl.text || '').replace(/^\s*(?:[•\-*]|\d+[.)])\s+/, '');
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
                content: cleaned ? [{ type: 'text', text: cleaned, marks: styleToMarks(itemEl.style) }] : [],
              },
            ],
          });
          i += 1;
        }
        content.push({ type: listType, content: items });
        continue;
      }

      // Group consecutive table_row elements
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

      // Headings & Titles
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
          },
          content: buildTextContent(el),
        });
        i += 1;
        continue;
      }

      // Embedded image / figure placeholder
      if (el.type === 'image') {
        if (el.metadata?.image_url) {
          content.push({
            type: 'image',
            attrs: { src: el.metadata.image_url, alt: el.text || 'Document Figure' },
          });
        } else {
          content.push({
            type: 'paragraph',
            attrs: { elementId: el.id, pageIdx, textAlign: 'center' },
            content: [
              {
                type: 'text',
                text: `[Figure #${el.id} — switch to Classic Canvas to view rasterized chart]`,
                marks: [{ type: 'italic' }, { type: 'textStyle', attrs: { color: '#64748B', fontSize: '10pt' } }],
              },
            ],
          });
        }
        i += 1;
        continue;
      }

      // Default paragraph / caption
      content.push({
        type: 'paragraph',
        attrs: {
          elementId: el.id,
          pageIdx,
          textAlign: el.style?.alignment || 'left',
          lineHeight: el.style?.line_spacing || null,
          textIndent: el.style?.indent_first_line || el.style?.indent || null,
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
  const initialContent = useMemo(() => unifiedDocToTipTapJson(docSummary), [docSummary]);

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3, 4] },
      }),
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

  // Sync updated UnifiedDocument AST into TipTap whenever docSummary updates
  useEffect(() => {
    if (!editor || !docSummary) return;
    const nextJson = unifiedDocToTipTapJson(docSummary);
    editor.commands.setContent(nextJson, false);
  }, [editor, docSummary]);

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

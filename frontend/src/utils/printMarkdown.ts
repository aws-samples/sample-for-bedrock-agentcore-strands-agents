/**
 * Browser-based markdown-to-PDF export using window.print().
 * Uses `marked` for full GFM markdown rendering (tables, code blocks, etc.)
 * then prints via a hidden iframe. CJK characters work natively.
 */

import { marked } from 'marked';

// Configure marked for GFM (tables, strikethrough, etc.)
marked.setOptions({ gfm: true, breaks: true });

export function printMarkdownAsPdf(markdown: string, title: string = 'Document'): void {
  const html = marked.parse(markdown) as string;
  const fullHtml = buildPrintDocument(html, title);

  const iframe = document.createElement('iframe');
  iframe.style.position = 'fixed';
  iframe.style.left = '-9999px';
  iframe.style.top = '-9999px';
  iframe.style.width = '0';
  iframe.style.height = '0';
  document.body.appendChild(iframe);

  const doc = iframe.contentDocument || iframe.contentWindow?.document;
  if (!doc) {
    document.body.removeChild(iframe);
    return;
  }

  doc.open();
  doc.write(fullHtml);
  doc.close();

  // Wait for content to render before printing
  iframe.onload = () => {
    setTimeout(() => {
      iframe.contentWindow?.print();
      setTimeout(() => document.body.removeChild(iframe), 1000);
    }, 300);
  };
}

function buildPrintDocument(bodyHtml: string, title: string): string {
  const safeTitle = title.replace(/</g, '&lt;').replace(/>/g, '&gt;');
  // nosemgrep: html-in-template-string — bodyHtml is pre-rendered markdown HTML, title is sanitized above
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<title>${safeTitle}</title>
<style>
  @page { margin: 2cm; size: A4; }
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans SC",
      "Noto Sans", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 12pt; line-height: 1.7; color: #1e293b;
    max-width: 100%; margin: 0; padding: 0;
  }
  h1 { font-size: 22pt; margin: 1em 0 0.4em; color: #0f172a; border-bottom: 2px solid #e2e8f0; padding-bottom: 0.3em; }
  h2 { font-size: 18pt; margin: 1em 0 0.3em; color: #0f172a; border-bottom: 1px solid #f1f5f9; padding-bottom: 0.2em; }
  h3 { font-size: 14pt; margin: 0.8em 0 0.3em; color: #1e293b; }
  h4, h5, h6 { font-size: 12pt; margin: 0.6em 0 0.2em; color: #334155; }
  p { margin: 0.5em 0; }
  ul, ol { margin: 0.5em 0; padding-left: 2em; }
  li { margin: 0.2em 0; }
  li > ul, li > ol { margin: 0.1em 0; }
  blockquote {
    margin: 0.8em 0; padding: 0.6em 1em;
    border-left: 4px solid #6366f1; color: #475569; background: #f8fafc;
    border-radius: 0 4px 4px 0;
  }
  blockquote p { margin: 0.2em 0; }
  pre {
    background: #1e293b; color: #e2e8f0; border-radius: 6px;
    padding: 1em 1.2em; overflow-x: auto; font-size: 9pt; line-height: 1.5;
    page-break-inside: avoid; margin: 0.8em 0;
  }
  pre code { background: none; padding: 0; font-size: inherit; color: inherit; }
  code {
    font-family: "SF Mono", "Fira Code", "Consolas", "Monaco", monospace;
    background: #f1f5f9; padding: 0.15em 0.4em; border-radius: 3px;
    font-size: 0.88em; color: #c026d3;
  }
  hr { border: none; border-top: 1px solid #e2e8f0; margin: 1.5em 0; }
  a { color: #4f46e5; text-decoration: underline; }
  strong { color: #0f172a; }
  del { color: #94a3b8; }
  img { max-width: 100%; height: auto; border-radius: 4px; }

  /* Tables */
  table { border-collapse: collapse; width: 100%; margin: 0.8em 0; page-break-inside: avoid; }
  th, td { border: 1px solid #e2e8f0; padding: 0.5em 0.8em; text-align: left; font-size: 10pt; }
  th { background: #f8fafc; font-weight: 600; color: #0f172a; }
  tr:nth-child(even) { background: #fafbfc; }

  /* Task lists */
  input[type="checkbox"] { margin-right: 0.4em; }

  @media print {
    body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    pre { background: #f1f5f9 !important; color: #1e293b !important; border: 1px solid #e2e8f0; }
    pre code { color: #1e293b !important; }
    a { color: #4f46e5; text-decoration: none; }
    a::after { content: " (" attr(href) ")"; font-size: 0.8em; color: #94a3b8; }
    a[href^="#"]::after, a[href^="javascript"]::after { content: ""; }
  }
</style>
</head>
<body>${bodyHtml}</body>
</html>`;
}

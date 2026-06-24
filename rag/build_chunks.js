/**
 * build_chunks.js
 * 
 * Extracts structured text chunks from CFA 2026 Level 1 ePub reading content files.
 * 
 * Pipeline:
 *   1. Open each ePub (V1-V10) with adm-zip
 *   2. Find all -R_CFAxxxx.xhtml reading content files
 *   3. Parse XHTML with cheerio, walk DOM to extract heading hierarchy + text
 *   4. Convert MathML <math> to LaTeX via alttext attribute
 *   5. Chunk into ~800-char segments with 100-char overlap
 *   6. Output: rag/chunks/V{vol}_{moduleCode}.json + rag/module_manifest.json
 * 
 * Usage:
 *   node rag/build_chunks.js              # Build all volumes
 *   node rag/build_chunks.js --volume 1   # Build only V1
 */

const fs = require('fs');
const path = require('path');
const AdmZip = require('adm-zip');
const cheerio = require('cheerio');

// --- Volume Definitions ---
const RESOURCES_DIR = path.join(__dirname, '..', 'resources', 'CFA2026一级原版书');
const CHUNKS_DIR = path.join(__dirname, 'chunks');
const MANIFEST_PATH = path.join(__dirname, 'module_manifest.json');

const VOLUMES = [
  { num: 1, name: 'Quantitative Methods', epub: 'cfa-program2026L1V1.ePub' },
  { num: 2, name: 'Economics', epub: 'cfa-program2026L1V2.ePub' },
  { num: 3, name: 'Corporate Issuers', epub: 'cfa-program2026L1V3.ePub' },
  { num: 4, name: 'Financial Statement Analysis', epub: 'cfa-program2026L1V4.ePub' },
  { num: 5, name: 'Equity Investments', epub: 'cfa-program2026L1V5.ePub' },
  { num: 6, name: 'Fixed Income', epub: 'cfa-program2026L1V6.ePub' },
  { num: 7, name: 'Derivatives', epub: 'cfa-program2026L1V7.ePub' },
  { num: 8, name: 'Alternative Investments', epub: 'cfa-program2026L1V8.ePub' },
  { num: 9, name: 'Portfolio Management', epub: 'cfa-program2026L1V9.ePub' },
  { num: 10, name: 'Ethics', epub: 'cfa-program2026L1V10.ePub' },
];

// --- Config ---
const CHUNK_TARGET_SIZE = 800;
const CHUNK_OVERLAP = 100;

// =============================================================
// Helper: Extract module code from filename
// e.g., "RatesandReturn-R_CFA2401.xhtml" -> "CFA2401"
// =============================================================
function extractModuleCode(filename) {
  const match = filename.match(/-R_([^.]+)\.xhtml$/i);
  return match ? match[1] : null;
}

// =============================================================
// Helper: Strip namespace prefix from tag name
// e.g., "mml:math" -> "math"
// =============================================================
function stripNs(tagName) {
  return (tagName || '').toLowerCase().split(':').pop();
}

// =============================================================
// MathML to readable text converter
// Converts MathML markup to simplified mathematical notation
// =============================================================
const MATHML_TAGS = new Set([
  'math', 'mrow', 'mi', 'mo', 'mn', 'mtext', 'ms', 'mspace',
  'mfrac', 'msub', 'msup', 'msubsup', 'mfenced', 'mover',
  'munder', 'munderover', 'msqrt', 'mroot', 'mtable', 'mtr',
  'mtd', 'mstyle', 'mpadded', 'mprescripts', 'none', 'merror',
  'maligngroup', 'malignmark', 'mglyph', 'mphantom',
]);

function isMathMLElement(tagName) {
  return MATHML_TAGS.has(stripNs(tagName));
}

function mathmlToText(node) {
  if (!node) return '';
  if (node.type === 'text') return (node.data || '').trim();
  if (node.type !== 'tag') return '';

  const tag = stripNs(node.name);
  const kids = node.children || [];

  // Terminal elements: return raw text
  if (['mi', 'mo', 'mn', 'mtext', 'ms', 'mglyph'].includes(tag)) {
    return kids.map(k => k.type === 'text' ? (k.data || '').trim() : mathmlToText(k)).join('');
  }

  if (tag === 'mspace') return ' ';

  // Get processed child texts
  const parts = kids.map(mathmlToText).filter(t => t.length > 0);

  switch (tag) {
    case 'math':
    case 'mrow':
    case 'mstyle':
    case 'mpadded':
    case 'merror':
    case 'mphantom':
      return parts.join(' ');

    case 'mfrac':
      if (parts.length >= 2) return `(${parts[0]})/(${parts[1]})`;
      return parts.join('/');

    case 'msub':
      if (parts.length >= 2) return `${parts[0]}_${parts[1]}`;
      return parts.join('');

    case 'msup':
      if (parts.length >= 2) return `${parts[0]}^${parts[1]}`;
      return parts.join('');

    case 'msubsup':
      if (parts.length >= 3) return `${parts[0]}_${parts[1]}^${parts[2]}`;
      return parts.join('');

    case 'mfenced': {
      const open = node.attribs?.open || '(';
      const close = node.attribs?.close || ')';
      return `${open}${parts.join(', ')}${close}`;
    }

    case 'mover': {
      const accent = node.attribs?.accent;
      if (parts.length >= 2) {
        // Check for bar/overline accent
        const acc = parts[1];
        if (acc === '¯' || acc === '‾' || acc === '-' || acc === '￣') {
          return `${parts[0]}bar`;
        }
        if (acc === '→' || acc === '⇀' || acc === '→') {
          return `vec(${parts[0]})`;
        }
        return `${parts[0]}^${acc}`;
      }
      return parts.join('');
    }

    case 'munder':
      if (parts.length >= 2) return `${parts[0]}_${parts[1]}`;
      return parts.join('');

    case 'munderover':
      if (parts.length >= 3) return `${parts[0]}_${parts[1]}^${parts[2]}`;
      return parts.join('');

    case 'msqrt':
      return `sqrt(${parts.join('')})`;

    case 'mroot':
      if (parts.length >= 2) return `${parts[1]}th-root(${parts[0]})`;
      return `root(${parts.join('')})`;

    case 'mtable':
      return '[' + parts.join('; ') + ']';

    case 'mtr':
      return '(' + parts.join(', ') + ')';

    case 'mtd':
      return parts.join('');

    case 'mprescripts':
    case 'none':
    case 'maligngroup':
    case 'malignmark':
      return '';

    default:
      return parts.join(' ');
  }
}

// =============================================================
// Helper: Extract text from a node (recursive), converting MathML to text
// =============================================================
function extractTextFromNode(node) {
  if (!node) return '';
  if (node.type === 'text') return node.data || '';
  if (node.type !== 'tag') return '';

  const tag = (node.name || '').toLowerCase();
  const strippedTag = stripNs(tag);

  // MathML: convert to readable text
  if (strippedTag === 'math') {
    const text = mathmlToText(node).trim();
    return text ? `$${text}$` : '';
  }

  // Skip non-content elements
  if (['script', 'style', 'link', 'meta'].includes(tag)) return '';

  // Images
  if (tag === 'img') {
    const alt = node.attribs?.alt || '';
    const src = node.attribs?.src || '';
    if (alt || src) return ` [Figure: ${alt || src}] `;
    return '';
  }

  // Recurse into children
  if (!node.children || node.children.length === 0) return '';
  return node.children.map(extractTextFromNode).join('');
}

// =============================================================
// Helper: Convert HTML table to simplified markdown
// =============================================================
function tableToMarkdown(node) {
  if (!node || !node.children) return '';
  const rows = [];
  
  function findRows(n) {
    if (!n.children) return;
    for (const child of n.children) {
      if (child.type !== 'tag') continue;
      const tag = (child.name || '').toLowerCase();
      if (tag === 'tr') {
        const cells = [];
        if (child.children) {
          for (const cell of child.children) {
            if (cell.type !== 'tag') continue;
            const cellTag = (cell.name || '').toLowerCase();
            if (cellTag === 'td' || cellTag === 'th') {
              const text = (cell.children || []).map(extractTextFromNode).join('').trim().replace(/\s+/g, ' ');
              cells.push(text);
            }
          }
        }
        if (cells.length > 0) rows.push(cells);
      } else if (['thead', 'tbody', 'tfoot'].includes(tag)) {
        findRows(child);
      }
    }
  }
  
  findRows(node);
  
  if (rows.length === 0) return '';
  
  // Build markdown table
  const header = rows[0];
  const separator = header.map(() => '---');
  const mdRows = [
    `| ${header.join(' | ')} |`,
    `| ${separator.join(' | ')} |`,
  ];
  for (let i = 1; i < rows.length; i++) {
    mdRows.push(`| ${rows[i].join(' | ')} |`);
  }
  return mdRows.join('\n');
}

// =============================================================
// Core: Extract structured sections from XHTML content
// Returns: [{ sectionPath, text }]
// =============================================================
function extractSections(htmlContent) {
  const $ = cheerio.load(htmlContent, { xmlMode: true, decodeEntities: true });
  
  const sections = [];
  let headingStack = [];
  let textBuffer = '';

  function pathStr() {
    return headingStack.map(h => h.text).join(' > ');
  }

  function flushText() {
    const trimmed = textBuffer.trim().replace(/\n{3,}/g, '\n\n');
    if (trimmed.length > 15) {
      sections.push({ sectionPath: pathStr(), text: trimmed });
    }
    textBuffer = '';
  }

  function pushHeading(level, text) {
    while (headingStack.length > 0 && headingStack[headingStack.length - 1].level >= level) {
      headingStack.pop();
    }
    headingStack.push({ level, text });
  }

  function processNode(node) {
    if (!node) return;
    if (node.type === 'text') {
      const text = (node.data || '').replace(/\s+/g, ' ');
      if (text.trim()) textBuffer += text;
      return;
    }
    if (node.type !== 'tag') return;

    const tag = (node.name || '').toLowerCase();
    const strippedTag = tag.split(':').pop();

    // MathML root element - convert to readable notation
    if (strippedTag === 'math') {
      const mathText = mathmlToText(node).trim();
      if (mathText) textBuffer += ` $${mathText}$ `;
      return; // Don't recurse into MathML children
    }

    // Skip other MathML child elements (handled by mathmlToText when encountered via <math>)
    if (isMathMLElement(strippedTag)) return;

    // Headings - flush current text and update hierarchy
    if (/^h[1-4]$/.test(strippedTag)) {
      flushText();
      const level = parseInt(strippedTag[1]);
      const headingText = extractTextFromNode(node).trim().replace(/\s+/g, ' ');
      if (headingText) {
        pushHeading(level, headingText);
      }
      return;
    }

    // Skip non-content elements
    if (['script', 'style', 'link', 'meta', 'head', 'nav'].includes(strippedTag)) return;

    // Images
    if (strippedTag === 'img') {
      const alt = node.attribs?.alt || '';
      const src = node.attribs?.src || '';
      if (alt || src) textBuffer += ` [Figure: ${alt || src}] `;
      return;
    }

    // Tables - convert to markdown
    if (strippedTag === 'table') {
      const md = tableToMarkdown(node);
      if (md) textBuffer += '\n' + md + '\n';
      return;
    }

    // Figures - extract caption
    if (strippedTag === 'figure') {
      if (node.children) {
        for (const child of node.children) {
          if (child.type === 'tag' && (child.name || '').toLowerCase().endsWith('figcaption')) {
            const caption = extractTextFromNode(child).trim();
            if (caption) textBuffer += `\n[Figure: ${caption}]\n`;
          }
        }
      }
      // Still recurse for figure content (but not figcaption)
      if (node.children) {
        for (const child of node.children) {
          if (child.type === 'tag' && !(child.name || '').toLowerCase().endsWith('figcaption')) {
            processNode(child);
          }
        }
      }
      return;
    }

    // List items
    if (strippedTag === 'li') {
      textBuffer += '\n• ';
      if (node.children) {
        for (const child of node.children) processNode(child);
      }
      textBuffer += '\n';
      return;
    }

    // Paragraphs
    if (strippedTag === 'p') {
      if (node.children) {
        for (const child of node.children) processNode(child);
      }
      textBuffer += '\n\n';
      return;
    }

    // Default: recurse into children
    if (node.children) {
      for (const child of node.children) processNode(child);
    }
  }

  // Process body content
  const body = $('body')[0];
  if (body && body.children) {
    for (const child of body.children) {
      processNode(child);
    }
  }
  
  // Flush remaining text
  flushText();

  return sections;
}

// =============================================================
// Chunking: Split sections into ~800-char chunks with overlap
// =============================================================
function chunkSections(sections, targetSize, overlap) {
  const chunks = [];
  let globalIndex = 0;

  for (const section of sections) {
    const paragraphs = section.text.split(/\n\n+/).filter(p => p.trim());
    if (paragraphs.length === 0) continue;

    let currentChunk = '';

    for (const para of paragraphs) {
      // If single paragraph is very long, split it
      if (para.length > targetSize * 2) {
        // Flush current chunk first
        if (currentChunk.trim()) {
          chunks.push({
            text: currentChunk.trim(),
            sectionPath: section.sectionPath,
            chunkIndex: globalIndex++,
          });
          currentChunk = '';
        }
        // Split long paragraph by sentences
        const sentences = para.match(/[^.!?]+[.!?]+/g) || [para];
        for (const sentence of sentences) {
          if (currentChunk.length + sentence.length > targetSize && currentChunk.length > 0) {
            chunks.push({
              text: currentChunk.trim(),
              sectionPath: section.sectionPath,
              chunkIndex: globalIndex++,
            });
            // Overlap: take last `overlap` chars of previous chunk
            const overlapText = currentChunk.slice(-overlap);
            currentChunk = overlapText + sentence;
          } else {
            currentChunk += (currentChunk ? ' ' : '') + sentence;
          }
        }
      } else {
        if (currentChunk.length + para.length > targetSize && currentChunk.length > 0) {
          // Save current chunk
          chunks.push({
            text: currentChunk.trim(),
            sectionPath: section.sectionPath,
            chunkIndex: globalIndex++,
          });
          // Start new chunk with overlap from previous
          const overlapText = currentChunk.slice(-overlap);
          currentChunk = overlapText.trim() + '\n\n' + para;
        } else {
          currentChunk += (currentChunk ? '\n\n' : '') + para;
        }
      }
    }

    // Flush remaining
    if (currentChunk.trim()) {
      chunks.push({
        text: currentChunk.trim(),
        sectionPath: section.sectionPath,
        chunkIndex: globalIndex++,
      });
    }
  }

  return chunks;
}

// =============================================================
// Main: Extract one reading content file
// =============================================================
function extractReadingContent(xhtmlContent, moduleCode) {
  // Extract module title from <title> tag and decode HTML entities
  const $ = cheerio.load(xhtmlContent, { xmlMode: true });
  const moduleName = $('title').text().trim() || moduleCode;

  // Extract structured sections
  const sections = extractSections(xhtmlContent);

  // Chunk the sections
  const chunks = chunkSections(sections, CHUNK_TARGET_SIZE, CHUNK_OVERLAP);

  return { moduleName, chunks };
}

// =============================================================
// Main Pipeline
// =============================================================
async function buildChunks(volumeFilter) {
  if (!fs.existsSync(CHUNKS_DIR)) {
    fs.mkdirSync(CHUNKS_DIR, { recursive: true });
  }

  const manifest = [];
  const volumes = volumeFilter
    ? VOLUMES.filter(v => v.num === volumeFilter)
    : VOLUMES;

  let totalChunks = 0;

  for (const vol of volumes) {
    const epubPath = path.join(RESOURCES_DIR, vol.epub);
    console.log(`\n{'='} Volume ${vol.num}: ${vol.name} (${vol.epub})`);

    if (!fs.existsSync(epubPath)) {
      console.log(`  ! WARNING: ePub file not found: ${epubPath}`);
      continue;
    }

    const zip = new AdmZip(epubPath);
    const entries = zip.getEntries();

    // Find reading content files
    const readingFiles = entries.filter(e =>
      e.entryName.includes('-R_') && e.entryName.endsWith('.xhtml')
    );

    console.log(`  Found ${readingFiles.length} reading content files`);

    for (const file of readingFiles) {
      const filename = path.basename(file.entryName);
      const moduleCode = extractModuleCode(filename);
      if (!moduleCode) {
        console.log(`  ? Skipping (no module code): ${filename}`);
        continue;
      }

      // Skip appendices
      if (moduleCode === 'CFAAPPE') {
        console.log(`  - Skipping appendices: ${filename}`);
        continue;
      }

      const xhtmlContent = file.getData().toString('utf-8');
      const { moduleName, chunks } = extractReadingContent(xhtmlContent, moduleCode);

      // Add metadata to each chunk
      const enrichedChunks = chunks.map(c => ({
        ...c,
        volume: vol.num,
        volume_name: vol.name,
        module_code: moduleCode,
        module_name: moduleName,
      }));

      // Save chunk file
      const chunkFileName = `V${vol.num}_${moduleCode}.json`;
      fs.writeFileSync(
        path.join(CHUNKS_DIR, chunkFileName),
        JSON.stringify(enrichedChunks, null, 2)
      );

      console.log(`  ✓ ${moduleCode}: ${moduleName} -> ${enrichedChunks.length} chunks`);

      // Add to manifest
      manifest.push({
        volume: vol.num,
        volume_name: vol.name,
        module_code: moduleCode,
        module_name: moduleName,
        epub_file: vol.epub,
        reading_xhtml_path: file.entryName,
        chunk_count: enrichedChunks.length,
        chunk_file: chunkFileName,
      });

      totalChunks += enrichedChunks.length;
    }
  }

  // Save manifest
  fs.writeFileSync(MANIFEST_PATH, JSON.stringify(manifest, null, 2));
  console.log(`\n${'='.repeat(60)}`);
  console.log(`Extraction complete!`);
  console.log(`  Modules: ${manifest.length}`);
  console.log(`  Total chunks: ${totalChunks}`);
  console.log(`  Manifest saved: ${MANIFEST_PATH}`);

  return { manifest, totalChunks };
}

// --- CLI ---
if (require.main === module) {
  const args = process.argv.slice(2);
  let volFilter = null;
  const volIdx = args.indexOf('--volume');
  if (volIdx !== -1 && args[volIdx + 1]) {
    volFilter = parseInt(args[volIdx + 1]);
  }

  buildChunks(volFilter).catch(err => {
    console.error('Fatal error:', err);
    process.exit(1);
  });
}

module.exports = { buildChunks, extractSections, chunkSections, VOLUMES };

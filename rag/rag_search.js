/**
 * rag_search.js
 * 
 * RAG search module for querying the CFA textbook vector database.
 * Provides semantic search over LanceDB tables indexed by Learning Module.
 * 
 * Used by:
 *   - server.js (API endpoints + AI chat enhancement)
 *   - Direct require for testing
 * 
 * Usage:
 *   const { searchChunks, listTables, getRAGStatus } = require('./rag/rag_search');
 *   const results = await searchChunks('geometric mean return', { moduleCode: 'CFA2401' });
 */

const fs = require('fs');
const path = require('path');
const lancedb = require('@lancedb/lancedb');

const DB_PATH = path.join(__dirname, '..', 'rag_db');
const MANIFEST_PATH = path.join(__dirname, 'module_manifest.json');
const CONFIG_PATH = path.join(__dirname, '..', 'config.json');

const EMBEDDING_MODEL = 'text-embedding-v3';
const EMBEDDING_DIM = 1024;
const DEFAULT_TOP_K = 5;

// =============================================================
// Load config
// =============================================================
function loadConfig() {
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf-8'));
  } catch {
    return {};
  }
}

// =============================================================
// Check if LanceDB exists and has tables
// =============================================================
function isRAGAvailable() {
  return fs.existsSync(DB_PATH);
}

// =============================================================
// Connect to LanceDB (lazy singleton)
// =============================================================
let _db = null;
async function getDB() {
  if (!_db) {
    if (!isRAGAvailable()) return null;
    _db = await lancedb.connect(DB_PATH);
  }
  return _db;
}

// =============================================================
// Get table name from volume + module code
// =============================================================
function getTableName(volume, moduleCode) {
  return `V${volume}_${moduleCode}`;
}

// =============================================================
// Embed a query text using Zhipu API
// =============================================================
async function embedQuery(text, config) {
  const apiKey = config.embedding_api_key || config.zhipu_api_key;
  if (!apiKey) throw new Error('embedding_api_key not configured in config.json');

  // Use Aliyun DashScope if configured, otherwise fall back to Zhipu
  const useAliyun = !!config.embedding_base_url;
  const baseUrl = useAliyun
    ? config.embedding_base_url
    : (config.zhipu_base_url || 'https://open.bigmodel.cn/api/paas/v4');
  const model = config.embedding_model || EMBEDDING_MODEL;
  const url = `${baseUrl}/embeddings`;

  const body = { model, input: [text] };
  if (useAliyun) body.dimensions = EMBEDDING_DIM;

  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    const errText = await response.text();
    throw new Error(`Embedding API error ${response.status}: ${errText}`);
  }

  const data = await response.json();
  return data.data[0].embedding;
}

// =============================================================
// Determine which tables to search based on options
// =============================================================
function resolveTableNames(options, manifest, availableTables) {
  const { moduleCode, volume, tableNames: explicitTables } = options;

  // Explicit table names override everything
  if (explicitTables && explicitTables.length > 0) {
    return explicitTables.filter(t => availableTables.includes(t));
  }

  // Single module
  if (moduleCode) {
    // Find in manifest to get volume
    const mod = manifest.find(m => m.module_code === moduleCode);
    if (mod) {
      const tableName = getTableName(mod.volume, mod.module_code);
      return availableTables.includes(tableName) ? [tableName] : [];
    }
    // Try common patterns
    const patterns = [
      `V1_${moduleCode}`, `V2_${moduleCode}`, `V3_${moduleCode}`,
      `V4_${moduleCode}`, `V5_${moduleCode}`, `V6_${moduleCode}`,
      `V7_${moduleCode}`, `V8_${moduleCode}`, `V9_${moduleCode}`, `V10_${moduleCode}`,
    ];
    return patterns.filter(t => availableTables.includes(t));
  }

  // Single volume
  if (volume) {
    const prefix = `V${volume}_`;
    return availableTables.filter(t => t.startsWith(prefix));
  }

  // All tables
  return availableTables;
}

// =============================================================
// Search for relevant chunks
// 
// options: {
//   moduleCode: 'CFA2401',       // search single module
//   volume: 1,                    // search single volume
//   tableNames: ['V1_CFA2401'],  // explicit tables
//   topK: 5,                      // results per table (default 5)
// }
// 
// Returns: [{ text, module_name, module_code, volume, volume_name,
//             section_path, chunk_index, _distance, _table }]
// =============================================================
async function searchChunks(query, options = {}) {
  const config = loadConfig();
  const db = await getDB();
  if (!db) return [];

  const topK = options.topK || DEFAULT_TOP_K;

  // Get available tables
  const availableTables = await db.tableNames();
  if (availableTables.length === 0) return [];

  // Load manifest for table resolution
  let manifest = [];
  try {
    manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf-8'));
  } catch { /* ignore */ }

  // Determine which tables to search
  const tablesToSearch = resolveTableNames(options, manifest, availableTables);
  if (tablesToSearch.length === 0) return [];

  // Embed the query
  const queryVector = await embedQuery(query, config);

  // Search each table and collect results
  const allResults = [];
  for (const tableName of tablesToSearch) {
    try {
      const table = await db.openTable(tableName);
      const results = await table
        .vectorSearch(queryVector)
        .limit(topK)
        .toArray();

      for (const row of results) {
        allResults.push({
          text: row.text,
          module_name: row.module_name,
          module_code: row.module_code,
          volume: row.volume,
          volume_name: row.volume_name,
          section_path: row.section_path,
          chunk_index: row.chunk_index,
          _distance: row._distance,
          _table: tableName,
        });
      }
    } catch (err) {
      console.error(`Search error for table ${tableName}: ${err.message}`);
    }
  }

  // Sort all results by distance and return top results
  allResults.sort((a, b) => a._distance - b._distance);

  // Limit total results
  const totalLimit = options.totalLimit || topK * 3;
  return allResults.slice(0, totalLimit);
}

// =============================================================
// Build RAG context string from search results
// Formats results as context text for LLM prompt injection
// =============================================================
function buildRAGContext(results) {
  if (!results || results.length === 0) return '';

  const contextParts = results.map((r, i) => {
    const header = `[${i + 1}] Module: ${r.module_name} | Section: ${r.section_path || 'N/A'}`;
    return `${header}\n${r.text}`;
  });

  return contextParts.join('\n\n---\n\n');
}

// =============================================================
// List all indexed tables with row counts
// =============================================================
async function listTables() {
  const db = await getDB();
  if (!db) return [];

  const tableNames = await db.tableNames();
  const tables = [];

  for (const name of tableNames) {
    try {
      const table = await db.openTable(name);
      const count = await table.countRows();
      tables.push({ name, rowCount: count });
    } catch {
      tables.push({ name, rowCount: 0, error: true });
    }
  }

  return tables.sort((a, b) => a.name.localeCompare(b.name));
}

// =============================================================
// Get RAG status (summary info)
// =============================================================
async function getRAGStatus() {
  const db = await getDB();
  if (!db) {
    return {
      available: false,
      totalTables: 0,
      totalRows: 0,
      tables: [],
    };
  }

  const tableNames = await db.tableNames();
  let totalRows = 0;
  const tables = [];

  for (const name of tableNames) {
    try {
      const table = await db.openTable(name);
      const count = await table.countRows();
      totalRows += count;
      
      // Parse volume and module from table name
      const match = name.match(/^V(\d+)_(.+)$/);
      tables.push({
        name,
        rowCount: count,
        volume: match ? parseInt(match[1]) : null,
        module_code: match ? match[2] : null,
      });
    } catch {
      // Skip problematic tables
    }
  }

  // Load manifest for comparison
  let manifestCount = 0;
  try {
    const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf-8'));
    manifestCount = manifest.length;
  } catch { /* ignore */ }

  return {
    available: true,
    totalTables: tableNames.length,
    totalRows,
    totalModulesExpected: manifestCount,
    tables: tables.sort((a, b) => {
      if (a.volume !== b.volume) return a.volume - b.volume;
      return (a.module_code || '').localeCompare(b.module_code || '');
    }),
  };
}

module.exports = {
  searchChunks,
  buildRAGContext,
  listTables,
  getRAGStatus,
  isRAGAvailable,
  getTableName,
};

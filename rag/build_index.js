/**
 * build_index.js
 * 
 * Embeds text chunks using Zhipu embedding-3 API and stores them in LanceDB.
 * 
 * Pipeline:
 *   1. Read chunk JSON files from rag/chunks/
 *   2. Batch texts (up to 64 per API call)
 *   3. Call Zhipu embedding-3 API for vector embeddings (1024-dim)
 *   4. Store in LanceDB: one table per Learning Module (V{vol}_{moduleCode})
 *   5. Resume capability: skip already-indexed tables
 * 
 * Usage:
 *   node rag/build_index.js              # Index all modules
 *   node rag/build_index.js --volume 1   # Index only V1 modules
 *   node rag/build_index.js --module CFA2401  # Index single module
 *   node rag/build_index.js --rebuild    # Force rebuild (drop existing tables)
 */

const fs = require('fs');
const path = require('path');
const lancedb = require('@lancedb/lancedb');

const CHUNKS_DIR = path.join(__dirname, 'chunks');
const MANIFEST_PATH = path.join(__dirname, 'module_manifest.json');
const DB_PATH = path.join(__dirname, '..', 'rag_db');
const CONFIG_PATH = path.join(__dirname, '..', 'config.json');

const EMBEDDING_MODEL = 'text-embedding-v3'; // Aliyun DashScope
const EMBEDDING_DIM = 1024;
const BATCH_SIZE = 10; // Aliyun DashScope max batch size
const API_DELAY_MS = 200; // delay between batches to respect rate limits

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
// Sleep helper
// =============================================================
function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// =============================================================
// Aliyun DashScope Embedding API call
// Returns: Float32Array[] (array of embedding vectors)
// =============================================================
async function getEmbeddings(texts, config) {
  const apiKey = config.embedding_api_key || config.zhipu_api_key;
  if (!apiKey) throw new Error('embedding_api_key not configured in config.json');

  // Use Aliyun DashScope if configured, otherwise fall back to Zhipu
  const useAliyun = !!config.embedding_base_url;
  const baseUrl = useAliyun
    ? config.embedding_base_url
    : (config.zhipu_base_url || 'https://open.bigmodel.cn/api/paas/v4');
  const model = config.embedding_model || EMBEDDING_MODEL;
  const url = `${baseUrl}/embeddings`;

  const body = { model, input: texts };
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

  // Sort by index to ensure order matches input
  const sorted = data.data.sort((a, b) => a.index - b.index);
  return sorted.map(item => new Float32Array(item.embedding));
}

// =============================================================
// Embed a single text (for query-time)
// =============================================================
async function embedQuery(text, config) {
  const apiKey = config.embedding_api_key || config.zhipu_api_key;
  if (!apiKey) throw new Error('embedding_api_key not configured in config.json');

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
  return new Float32Array(data.data[0].embedding);
}

// =============================================================
// Embed all chunks for a single module with batching
// =============================================================
async function embedModuleChunks(chunks, config, tableName) {
  const texts = chunks.map(c => c.text);
  const allVectors = [];
  let processed = 0;

  for (let i = 0; i < texts.length; i += BATCH_SIZE) {
    const batch = texts.slice(i, i + BATCH_SIZE);
    const batchNum = Math.floor(i / BATCH_SIZE) + 1;
    const totalBatches = Math.ceil(texts.length / BATCH_SIZE);
    process.stdout.write(`\r  Embedding batch ${batchNum}/${totalBatches}...`);

    try {
      const vectors = await getEmbeddings(batch, config);
      allVectors.push(...vectors);
      processed += batch.length;
    } catch (err) {
      console.error(`\n  ! Error in batch ${batchNum}: ${err.message}`);
      // Retry once after delay
      await sleep(2000);
      try {
        const vectors = await getEmbeddings(batch, config);
        allVectors.push(...vectors);
        processed += batch.length;
        console.log(`  ✓ Retry succeeded for batch ${batchNum}`);
      } catch (retryErr) {
        console.error(`  ✗ Retry also failed for batch ${batchNum}: ${retryErr.message}`);
        throw retryErr;
      }
    }

    // Rate limit delay
    if (i + BATCH_SIZE < texts.length) {
      await sleep(API_DELAY_MS);
    }
  }

  if (texts.length > 0) process.stdout.write('\n');
  return allVectors;
}

// =============================================================
// Store chunks + vectors in LanceDB
// =============================================================
async function storeInLanceDB(db, tableName, chunks, vectors, forceRebuild) {
  const existingTables = await db.tableNames();

  if (existingTables.includes(tableName)) {
    if (forceRebuild) {
      console.log(`  Dropping existing table: ${tableName}`);
      await db.dropTable(tableName);
    } else {
      // Check if already has correct number of rows
      const table = await db.openTable(tableName);
      const count = await table.countRows();
      if (count === chunks.length) {
        console.log(`  Already indexed (${count} rows), skipping`);
        return false; // not rebuilt
      }
      console.log(`  Row count mismatch (${count} vs ${chunks.length}), rebuilding...`);
      await db.dropTable(tableName);
    }
  }

  // Build records for LanceDB
  const records = chunks.map((chunk, i) => ({
    vector: Array.from(vectors[i]),
    text: chunk.text,
    volume: chunk.volume,
    volume_name: chunk.volume_name,
    module_code: chunk.module_code,
    module_name: chunk.module_name,
    section_path: chunk.sectionPath || chunk.section_path || '',
    chunk_index: chunk.chunkIndex ?? chunk.chunk_index ?? i,
  }));

  // Create table
  await db.createTable(tableName, records, { mode: 'overwrite' });
  console.log(`  Stored ${records.length} vectors in ${tableName}`);
  return true; // rebuilt
}

// =============================================================
// Get table name from module info
// =============================================================
function getTableName(volume, moduleCode) {
  return `V${volume}_${moduleCode}`;
}

// =============================================================
// Main Pipeline
// =============================================================
async function buildIndex(options = {}) {
  const { volumeFilter, moduleFilter, forceRebuild } = options;
  const config = loadConfig();

  if (!config.embedding_api_key && !config.zhipu_api_key) {
    console.error('ERROR: No embedding API key found in config.json');
    process.exit(1);
  }

  // Load manifest
  if (!fs.existsSync(MANIFEST_PATH)) {
    console.error('ERROR: module_manifest.json not found. Run build_chunks.js first.');
    process.exit(1);
  }
  const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf-8'));

  // Filter modules
  let modules = manifest;
  if (volumeFilter) modules = modules.filter(m => m.volume === volumeFilter);
  if (moduleFilter) modules = modules.filter(m => m.module_code === moduleFilter);

  console.log(`\nBuilding RAG index for ${modules.length} modules...`);
  console.log(`Database: ${DB_PATH}`);

  // Connect to LanceDB
  const db = await lancedb.connect(DB_PATH);

  let totalIndexed = 0;
  let totalSkipped = 0;
  let totalFailed = 0;

  for (const mod of modules) {
    const tableName = getTableName(mod.volume, mod.module_code);
    console.log(`\n--- ${tableName}: ${mod.module_name} (${mod.chunk_count} chunks) ---`);

    // Load chunks
    const chunkPath = path.join(CHUNKS_DIR, mod.chunk_file);
    if (!fs.existsSync(chunkPath)) {
      console.log(`  ! Chunk file not found: ${chunkPath}`);
      totalFailed++;
      continue;
    }

    const chunks = JSON.parse(fs.readFileSync(chunkPath, 'utf-8'));
    if (chunks.length === 0) {
      console.log('  No chunks to index, skipping');
      totalSkipped++;
      continue;
    }

    // Check if already indexed BEFORE embedding (saves API calls on resume)
    const existingTables = await db.tableNames();
    if (existingTables.includes(tableName) && !forceRebuild) {
      try {
        const table = await db.openTable(tableName);
        const count = await table.countRows();
        if (count === chunks.length) {
          console.log(`  Already indexed (${count} rows), skipping`);
          totalSkipped++;
          continue;
        }
        console.log(`  Row count mismatch (${count} vs ${chunks.length}), will rebuild...`);
      } catch {
        console.log(`  Table exists but unreadable, will rebuild...`);
      }
    }

    try {
      // Embed chunks only if needed
      const vectors = await embedModuleChunks(chunks, config, tableName);

      // Store in LanceDB
      await storeInLanceDB(db, tableName, chunks, vectors, forceRebuild);

      totalIndexed++;
    } catch (err) {
      console.error(`  ✗ FAILED: ${err.message}`);
      totalFailed++;
    }
  }

  console.log(`\n${'='.repeat(60)}`);
  console.log(`Index build complete!`);
  console.log(`  Indexed: ${totalIndexed}`);
  console.log(`  Skipped (already indexed): ${totalSkipped}`);
  console.log(`  Failed: ${totalFailed}`);
  console.log(`  Database: ${DB_PATH}`);

  // Print all table names
  const allTables = await db.tableNames();
  console.log(`  Total tables in DB: ${allTables.length}`);

  return { totalIndexed, totalSkipped, totalFailed };
}

// --- CLI ---
if (require.main === module) {
  const args = process.argv.slice(2);
  const options = { forceRebuild: args.includes('--rebuild') };

  const volIdx = args.indexOf('--volume');
  if (volIdx !== -1 && args[volIdx + 1]) {
    options.volumeFilter = parseInt(args[volIdx + 1]);
  }

  const modIdx = args.indexOf('--module');
  if (modIdx !== -1 && args[modIdx + 1]) {
    options.moduleFilter = args[modIdx + 1];
  }

  buildIndex(options).catch(err => {
    console.error('Fatal error:', err);
    process.exit(1);
  });
}

module.exports = { buildIndex, embedQuery, getTableName };

/**
 * build_all.js
 *
 * Orchestration script that runs the full RAG build pipeline:
 *   1. build_chunks.js  — Extract text from ePub files into JSON chunks
 *   2. build_index.js   — Embed chunks via Zhipu API and store in LanceDB
 *   3. Print summary stats
 *
 * Usage:
 *   node rag/build_all.js                            # Full build (all volumes)
 *   node rag/build_all.js --volume 1                 # Build only Volume 1
 *   node rag/build_all.js --volume 1 --module CFA2401  # Single Learning Module
 *   node rag/build_all.js --force                    # Force re-index everything
 *   node rag/build_all.js --skip-chunks              # Skip extraction, only index
 *   node rag/build_all.js --skip-index               # Only extract chunks, skip indexing
 */

const { buildChunks } = require('./build_chunks');
const { buildIndex } = require('./build_index');
const fs = require('fs');
const path = require('path');

const MANIFEST_PATH = path.join(__dirname, 'module_manifest.json');
const CHUNKS_DIR = path.join(__dirname, 'chunks');
const DB_DIR = path.join(__dirname, '..', 'rag_db');

// =============================================================
// Parse CLI arguments
// =============================================================
function parseArgs() {
  const args = process.argv.slice(2);
  const options = {
    volumeFilter: null,
    moduleFilter: null,
    forceRebuild: false,
    skipChunks: false,
    skipIndex: false,
  };

  const volIdx = args.indexOf('--volume');
  if (volIdx !== -1 && args[volIdx + 1]) {
    options.volumeFilter = parseInt(args[volIdx + 1]);
  }

  const modIdx = args.indexOf('--module');
  if (modIdx !== -1 && args[modIdx + 1]) {
    options.moduleFilter = args[modIdx + 1];
  }

  if (args.includes('--force') || args.includes('--rebuild')) {
    options.forceRebuild = true;
  }
  if (args.includes('--skip-chunks')) {
    options.skipChunks = true;
  }
  if (args.includes('--skip-index')) {
    options.skipIndex = true;
  }

  return options;
}

// =============================================================
// Print summary stats
// =============================================================
function printSummary(chunkResult, indexResult) {
  console.log('\n' + '='.repeat(60));
  console.log('  RAG BUILD PIPELINE SUMMARY');
  console.log('='.repeat(60));

  // Chunks summary
  if (chunkResult) {
    console.log('\n  [1] Text Extraction (ePub -> Chunks)');
    console.log(`      Modules processed: ${chunkResult.manifest.length}`);
    console.log(`      Total chunks:      ${chunkResult.totalChunks}`);
    const chunkFiles = fs.existsSync(CHUNKS_DIR)
      ? fs.readdirSync(CHUNKS_DIR).filter(f => f.endsWith('.json'))
      : [];
    console.log(`      Chunk files:       ${chunkFiles.length}`);
  }

  // Index summary
  if (indexResult) {
    console.log('\n  [2] Embedding + Indexing (Chunks -> LanceDB)');
    console.log(`      Modules indexed:   ${indexResult.totalIndexed}`);
    console.log(`      Modules skipped:   ${indexResult.totalSkipped}`);
    console.log(`      Modules failed:    ${indexResult.totalFailed}`);
  }

  // Database stats
  if (fs.existsSync(DB_DIR)) {
    const tables = fs.readdirSync(DB_DIR).filter(d => d.endsWith('.lance'));
    console.log('\n  [Database]');
    console.log(`      LanceDB tables:    ${tables.length}`);
    console.log(`      DB path:           ${DB_DIR}`);
  }

  // Manifest stats
  if (fs.existsSync(MANIFEST_PATH)) {
    const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf-8'));
    const totalChunks = manifest.reduce((sum, m) => sum + (m.chunk_count || 0), 0);
    console.log('\n  [Manifest]');
    console.log(`      Total modules:     ${manifest.length}`);
    console.log(`      Total chunks:      ${totalChunks}`);
  }

  console.log('\n' + '='.repeat(60) + '\n');
}

// =============================================================
// Main pipeline
// =============================================================
async function main() {
  const options = parseArgs();

  console.log('\n' + '='.repeat(60));
  console.log('  CFA RAG Knowledge Base Build Pipeline');
  console.log('='.repeat(60));

  if (options.volumeFilter) {
    console.log(`  Volume filter:  V${options.volumeFilter}`);
  }
  if (options.moduleFilter) {
    console.log(`  Module filter:  ${options.moduleFilter}`);
  }
  if (options.forceRebuild) {
    console.log('  Mode:           FORCE REBUILD');
  }
  if (options.skipChunks) {
    console.log('  Skipping:       Text extraction');
  }
  if (options.skipIndex) {
    console.log('  Skipping:       Embedding + indexing');
  }

  console.log('');

  let chunkResult = null;
  let indexResult = null;

  // Step 1: Extract chunks from ePub
  if (!options.skipChunks) {
    console.log('\n--- Step 1: Extracting text from ePub files ---\n');
    try {
      chunkResult = await buildChunks(options.volumeFilter);
    } catch (err) {
      console.error('Chunk extraction failed:', err.message);
      process.exit(1);
    }
  } else {
    console.log('\n--- Step 1: SKIPPED (chunks already exist) ---');
  }

  // Step 2: Embed and index in LanceDB
  if (!options.skipIndex) {
    console.log('\n--- Step 2: Embedding chunks and indexing in LanceDB ---\n');
    try {
      indexResult = await buildIndex({
        volumeFilter: options.volumeFilter,
        moduleFilter: options.moduleFilter,
        forceRebuild: options.forceRebuild,
      });
    } catch (err) {
      console.error('Indexing failed:', err.message);
      // Still print summary of what we have
    }
  } else {
    console.log('\n--- Step 2: SKIPPED (indexing not requested) ---');
  }

  // Step 3: Print summary
  printSummary(chunkResult, indexResult);
}

// Run
main().catch(err => {
  console.error('Fatal error:', err);
  process.exit(1);
});

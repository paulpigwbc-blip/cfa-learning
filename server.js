/**
 * CFA Quiz Hub - Backend Server
 * - Serves static files from quiz_app/
 * - User login + state persistence (JSON files)
 * - AI chat proxy (Zhipu GLM-4 API) with SSE streaming
 */
const express = require('express');
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');

// RAG search module (gracefully degrades if LanceDB not yet indexed)
let searchChunks, buildRAGContext, getRAGStatus, isRAGAvailable;
try {
  const rag = require('./rag/rag_search');
  searchChunks = rag.searchChunks;
  buildRAGContext = rag.buildRAGContext;
  getRAGStatus = rag.getRAGStatus;
  isRAGAvailable = rag.isRAGAvailable;
} catch (e) {
  console.warn('RAG module not available:', e.message);
}

const app = express();
const PORT = process.env.PORT || 3000;

// --- Middleware ---
app.use(express.json({ limit: '50mb' }));
app.use(express.static(path.join(__dirname, 'quiz_app')));

// --- Config ---
const CONFIG_PATH = path.join(__dirname, 'config.json');
function loadConfig() {
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf-8'));
  } catch {
    return {};
  }
}

// --- Users directory ---
const USERS_DIR = path.join(__dirname, 'users');
if (!fs.existsSync(USERS_DIR)) fs.mkdirSync(USERS_DIR, { recursive: true });

// --- Sanitize username for filesystem ---
function sanitizeUsername(name) {
  return name.trim().toLowerCase()
    .replace(/[^\w\u4e00-\u9fa5]/g, '_')
    .replace(/_+/g, '_')
    .substring(0, 50);
}

// ===== API: Login =====
app.post('/api/login', (req, res) => {
  const { username } = req.body;
  if (!username || username.trim().length < 1) {
    return res.status(400).json({ error: 'Username required' });
  }

  const cleanName = sanitizeUsername(username);
  if (!cleanName) return res.status(400).json({ error: 'Invalid username' });

  const userFile = path.join(USERS_DIR, `${cleanName}.json`);
  let state = null;
  if (fs.existsSync(userFile)) {
    try {
      const data = JSON.parse(fs.readFileSync(userFile, 'utf-8'));
      state = data.state;
    } catch (e) {
      console.error('Error reading user file:', e);
    }
  }

  res.json({ username: cleanName, state });
});

// ===== API: Save State =====
app.post('/api/state/:username', (req, res) => {
  const username = sanitizeUsername(req.params.username);
  const { state } = req.body;

  if (!username) return res.status(400).json({ error: 'Invalid username' });

  const userFile = path.join(USERS_DIR, `${username}.json`);
  try {
    fs.writeFileSync(userFile, JSON.stringify({
      state,
      savedAt: new Date().toISOString()
    }, null, 2));
    res.json({ success: true });
  } catch (e) {
    console.error('Error saving state:', e);
    res.status(500).json({ error: 'Failed to save state' });
  }
});

// ===== API: AI Chat Cache (per-user, per-question) =====

// ===== API: Get AI Chat Cache =====
app.get('/api/ai/cache/:username', (req, res) => {
  const username = sanitizeUsername(req.params.username);
  if (!username) return res.status(400).json({ error: 'Invalid username' });

  const cacheFile = path.join(USERS_DIR, `${username}_aichat.json`);
  let cache = {};
  if (fs.existsSync(cacheFile)) {
    try {
      const data = JSON.parse(fs.readFileSync(cacheFile, 'utf-8'));
      cache = data.cache || {};
    } catch (e) {
      console.error('Error reading AI cache:', e);
    }
  }
  res.json({ cache });
});

// ===== API: Save AI Chat Cache =====
app.post('/api/ai/cache/:username', (req, res) => {
  const username = sanitizeUsername(req.params.username);
  const { cache } = req.body;
  if (!username) return res.status(400).json({ error: 'Invalid username' });

  const cacheFile = path.join(USERS_DIR, `${username}_aichat.json`);
  try {
    fs.writeFileSync(cacheFile, JSON.stringify({
      cache,
      savedAt: new Date().toISOString()
    }, null, 2));
    res.json({ success: true });
  } catch (e) {
    console.error('Error saving AI cache:', e);
    res.status(500).json({ error: 'Failed to save AI cache' });
  }
});

// ===== API: RAG Search =====
// GET /api/rag/search?q=...&volume=1&module=CFA2401&topK=5
app.get('/api/rag/search', async (req, res) => {
  try {
    if (!isRAGAvailable || !isRAGAvailable()) {
      return res.json({ available: false, results: [], message: 'RAG database not yet indexed. Run node rag/build_all.js first.' });
    }

    const query = req.query.q;
    if (!query || query.trim().length < 2) {
      return res.status(400).json({ error: 'Query parameter "q" is required (min 2 chars)' });
    }

    const options = { topK: parseInt(req.query.topK) || 5 };
    if (req.query.volume) options.volume = parseInt(req.query.volume);
    if (req.query.module) options.moduleCode = req.query.module;

    const results = await searchChunks(query, options);
    res.json({ available: true, query, count: results.length, results });
  } catch (err) {
    console.error('RAG search error:', err);
    res.status(500).json({ error: 'RAG search failed: ' + err.message });
  }
});

// ===== API: RAG Status =====
app.get('/api/rag/status', async (req, res) => {
  try {
    if (!isRAGAvailable || !isRAGAvailable()) {
      return res.json({ available: false, totalTables: 0, totalRows: 0, tables: [] });
    }
    const status = await getRAGStatus();
    res.json(status);
  } catch (err) {
    console.error('RAG status error:', err);
    res.status(500).json({ error: 'Failed to get RAG status: ' + err.message });
  }
});

// ===== API: AI Chat (SSE Streaming) =====
app.post('/api/ai/chat', async (req, res) => {
  const config = loadConfig();

  if (!config.zhipu_api_key) {
    return res.status(500).json({
      error: 'Zhipu API key not configured. Please set "zhipu_api_key" in config.json'
    });
  }

  const { messages, stream, ragQuery, moduleCode, volume } = req.body;

  if (!messages || !Array.isArray(messages)) {
    return res.status(400).json({ error: 'messages array required' });
  }

  // RAG enhancement: if ragQuery provided, search textbook and inject context
  let enhancedMessages = messages;
  if (ragQuery && isRAGAvailable && isRAGAvailable()) {
    try {
      const ragOptions = { topK: 5 };
      if (moduleCode) ragOptions.moduleCode = moduleCode;
      if (volume) ragOptions.volume = parseInt(volume);

      const results = await searchChunks(ragQuery, ragOptions);
      if (results.length > 0) {
        const context = buildRAGContext(results);
        // Prepend RAG context to the first system message (or insert one)
        const systemIdx = messages.findIndex(m => m.role === 'system');
        const ragPrefix = `You are a CFA exam tutor. The following CFA textbook passages were retrieved as relevant context for this question. Use them to enrich your answer:\n- In 💡 解题思路: ground your explanation in the textbook's definitions and methods\n- In 📚 考点: identify knowledge points that are actually covered in the textbook\n- In ✏️ 练习题: create practice questions that test the same concepts described in the textbook\n\n[Relevant Textbook Content]\n${context}\n\n[End of Textbook Content]\n\n`;

        if (systemIdx >= 0) {
          enhancedMessages = [...messages];
          enhancedMessages[systemIdx] = { role: 'system', content: ragPrefix + messages[systemIdx].content };
        } else {
          enhancedMessages = [{ role: 'system', content: ragPrefix }, ...messages];
        }
        console.log(`RAG: injected ${results.length} chunks for query "${ragQuery}"`);
      }
    } catch (ragErr) {
      console.warn('RAG enhancement skipped:', ragErr.message);
      // Continue with original messages if RAG fails
    }
  }

  const useStream = stream !== false; // Default to streaming
  const baseUrl = config.zhipu_base_url || 'https://open.bigmodel.cn/api/paas/v4';
  const chatUrl = `${baseUrl}/chat/completions`;

  try {
    if (useStream) {
      // Set up SSE response
      res.setHeader('Content-Type', 'text/event-stream');
      res.setHeader('Cache-Control', 'no-cache');
      res.setHeader('Connection', 'keep-alive');
      res.flushHeaders();

      const apiResponse = await fetch(chatUrl, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${config.zhipu_api_key}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          model: config.zhipu_model || 'glm-4-flash',
          messages: enhancedMessages,
          stream: true,
          temperature: 0.7,
        }),
      });

      if (!apiResponse.ok) {
        const errText = await apiResponse.text();
        res.write(`data: ${JSON.stringify({ error: `API error ${apiResponse.status}: ${errText}` })}\n\n`);
        res.end();
        return;
      }

      // Pipe SSE from Zhipu to client
      const reader = apiResponse.body.getReader();
      const decoder = new TextDecoder();

      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          // Forward raw SSE data
          res.write(chunk);
        }
      } catch (streamErr) {
        console.error('Stream error:', streamErr);
      }

      res.end();
    } else {
      // Non-streaming
      const apiResponse = await fetch(chatUrl, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${config.zhipu_api_key}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          model: config.zhipu_model || 'glm-4-flash',
          messages: enhancedMessages,
          stream: false,
          temperature: 0.7,
        }),
      });

      const data = await apiResponse.json();
      res.json(data);
    }
  } catch (err) {
    console.error('AI API error:', err);
    if (!res.headersSent) {
      res.status(500).json({ error: 'AI service error: ' + err.message });
    } else {
      res.write(`data: ${JSON.stringify({ error: err.message })}\n\n`);
      res.end();
    }
  }
});

// ===== Catch-all: serve index.html for SPA =====
app.use((req, res) => {
  res.sendFile(path.join(__dirname, 'quiz_app', 'index.html'));
});

// --- Start ---
app.listen(PORT, () => {
  console.log(`\n  CFA Quiz Hub server running at http://localhost:${PORT}`);
  console.log(`  Press Ctrl+C to stop.\n`);
});

// ===== CFA Quiz Hub - App Logic =====

// --- State ---
const DAILY_COUNT = 10;
let quizState = {
  mode: null,         // 'module' | 'daily' | 'wrongbook'
  questions: [],
  currentIndex: 0,
  userAnswers: {},    // { questionId: selectedOption | 'revealed' | {A:'III',B:'I',...} }
  matchSelections: {},// { questionId: { A:'III', B:'I' } } intermediate before submit
  sourceQuestions: [], // for retry
};

// --- Auth & Session ---
let currentUser = null;
const SESSION_KEY = 'cfa_quiz_session';

// --- View History (for back button) ---
let viewHistory = ['dashboard'];
let currentView = 'dashboard';

// --- Route persistence (survive F5 refresh) ---
const ROUTE_KEY = 'cfa_quiz_route';
const LAST_QUIZ_KEY = 'cfa_quiz_last_session';

function saveRoute() {
  try {
    const route = { view: currentView, history: viewHistory };
    if (currentView === 'quiz') {
      route.quiz = {
        mode: quizState.mode,
        questionIds: quizState.questions.map(q => q.id),
        currentIndex: quizState.currentIndex,
        userAnswers: quizState.userAnswers,
        matchSelections: quizState.matchSelections,
      };
      // Persist last quiz session separately (survives navigation away)
      localStorage.setItem(LAST_QUIZ_KEY, JSON.stringify(route.quiz));
    }
    localStorage.setItem(ROUTE_KEY, JSON.stringify(route));
  } catch (e) {}
}
function loadRoute() {
  try {
    return JSON.parse(localStorage.getItem(ROUTE_KEY));
  } catch (e) { return null; }
}
function clearRoute() {
  localStorage.removeItem(ROUTE_KEY);
}
function loadLastQuizSession() {
  try {
    return JSON.parse(localStorage.getItem(LAST_QUIZ_KEY));
  } catch (e) { return null; }
}

// --- AI Chat State ---
let aiContext = null;      // current question for AI context
let aiMessages = [];       // conversation history [{role, content}]
let aiStreaming = false;   // is AI currently generating?

// --- AI Chat Cache (per-question, per-user) ---
let aiChatCache = {};        // { questionId: { messages: [...], timestamp: "..." } }
let _aiCacheSaveTimer = null;
const AI_CACHE_LS_PREFIX = 'cfa_quiz_ai_cache_';

// --- localStorage Helpers ---
const STORAGE_KEY = 'cfa_quiz_hub';

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) {}
  return {
    totalAnswered: 0,
    totalCorrect: 0,
    questionsSeen: [],
    wrongAnswers: [],     // array of question IDs
    daily: {},            // { date: { completed: bool, correct: n, total: n } }
    streak: 0,
    lastActiveDate: null,
  };
}

// --- Server State Sync (debounced) ---
let _saveTimer = null;
function syncToServer() {
  if (!currentUser) return;
  if (_saveTimer) clearTimeout(_saveTimer);
  _saveTimer = setTimeout(async () => {
    try {
      await fetch(`/api/state/${currentUser}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ state: appState }),
      });
    } catch (e) { console.warn('State sync failed:', e); }
  }, 2000);
}

function saveState(s) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
  syncToServer();
}

let appState = loadState();

// --- Login / Logout ---
async function doLogin() {
  const input = document.getElementById('login-username');
  const username = input.value.trim();
  if (!username) { input.focus(); return; }
  try {
    const resp = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username }),
    });
    const data = await resp.json();
    if (data.error) { alert(data.error); return; }
    currentUser = data.username;
    localStorage.setItem(SESSION_KEY, JSON.stringify({ username: currentUser }));
    if (data.state) {
      appState = data.state;
      localStorage.setItem(STORAGE_KEY, JSON.stringify(appState));
    }
    // Load AI chat cache: first localStorage (instant), then merge from server
    loadAICacheFromStorage();
    loadAICacheFromServer(currentUser); // async merge
    document.getElementById('login-overlay').style.display = 'none';
    document.getElementById('app').style.display = '';
    document.getElementById('nav-username').textContent = currentUser;
    restoreRouteOrDashboard();
  } catch (e) { alert('Login failed: ' + e.message); }
}

function doLogout() {
  // Force immediate sync before logout
  if (_saveTimer) { clearTimeout(_saveTimer); _saveTimer = null; }
  if (_aiCacheSaveTimer) { clearTimeout(_aiCacheSaveTimer); _aiCacheSaveTimer = null; }
  if (currentUser) {
    // Sync quiz state
    fetch(`/api/state/${currentUser}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: appState }),
    }).catch(() => {});
    // Sync AI chat cache
    if (Object.keys(aiChatCache).length > 0) {
      fetch(`/api/ai/cache/${currentUser}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cache: aiChatCache }),
      }).catch(() => {});
    }
  }
  setTimeout(() => {
    localStorage.removeItem(SESSION_KEY);
    clearRoute();
    currentUser = null;
    aiChatCache = {};
    location.reload();
  }, 500);
}

function checkSession() {
  try {
    const session = JSON.parse(localStorage.getItem(SESSION_KEY));
    if (session && session.username) {
      document.getElementById('login-username').value = session.username;
      doLogin();
      return true;
    }
  } catch (e) {}
  return false;
}

// --- Date Helpers ---
function todayStr() {
  return new Date().toISOString().split('T')[0];
}

function updateStreak() {
  const today = todayStr();
  if (appState.lastActiveDate === today) return;
  
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const yStr = yesterday.toISOString().split('T')[0];
  
  if (appState.lastActiveDate === yStr) {
    appState.streak += 1;
  } else {
    appState.streak = 1;
  }
  appState.lastActiveDate = today;
  saveState(appState);
}

// --- Restore route after F5 refresh ---
function restoreRouteOrDashboard() {
  const route = loadRoute();
  if (!route || !route.view) {
    navigate('dashboard');
    return;
  }
  // Restore view history
  if (route.history && route.history.length > 0) {
    viewHistory = route.history;
  }
  // Restore quiz state if we were in a quiz
  if (route.view === 'quiz' && route.quiz && route.quiz.questionIds) {
    const questions = route.quiz.questionIds
      .map(id => QUIZ_DATA.find(q => q.id === id))
      .filter(Boolean);
    if (questions.length > 0) {
      quizState = {
        mode: route.quiz.mode,
        questions,
        currentIndex: Math.min(route.quiz.currentIndex || 0, questions.length - 1),
        userAnswers: route.quiz.userAnswers || {},
        matchSelections: route.quiz.matchSelections || {},
        sourceQuestions: questions,
      };
      currentView = 'quiz';
      document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
      document.getElementById('view-quiz').classList.add('active');
      renderQuestion();
      updateAIContext('quiz');
      return;
    }
  }
  // Restore non-quiz views
  navigate(route.view);
}

// --- Navigation ---
function navigate(view) {
  // Track view history (avoid duplicates in a row)
  if (viewHistory[viewHistory.length - 1] !== view) {
    viewHistory.push(view);
  }

  currentView = view;
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById('view-' + view).classList.add('active');
  
  document.querySelectorAll('.nav-links a').forEach(a => a.classList.remove('active'));
  const navEl = document.getElementById('nav-' + view);
  if (navEl) navEl.classList.add('active');
  
  window.scrollTo(0, 0);
  
  // Update AI sidebar context
  updateAIContext(view);
  
  if (view === 'dashboard') renderDashboard();
  if (view === 'modules') renderModules();
  if (view === 'daily') renderDaily();
  if (view === 'wrongbook') renderWrongBook();

  // Persist route for F5 refresh
  saveRoute();
}

function goBack() {
  // Remove current view from history
  viewHistory.pop();
  // Go to previous view, default to dashboard
  const prev = viewHistory[viewHistory.length - 1] || 'dashboard';
  // Clear history to avoid re-navigating to quiz from results etc.
  viewHistory = [prev];
  navigate(prev);
}

// --- Data Helpers ---
function getVolumes() {
  const map = {};
  QUIZ_DATA.forEach(q => {
    if (!map[q.volume_id]) {
      map[q.volume_id] = { id: q.volume_id, name: q.volume_name, modules: {} };
    }
    const vol = map[q.volume_id];
    if (!vol.modules[q.module_id]) {
      vol.modules[q.module_id] = { id: q.module_id, name: q.module_name, questions: [] };
    }
    vol.modules[q.module_id].questions.push(q);
  });
  return Object.values(map).sort((a, b) => a.id - b.id);
}

// --- Background Group Lookup ---
// Key: "volumeId|moduleId|backgroundGroup" to avoid cross-volume collisions
// (bg_counter resets per volume in the extraction script)
let _bgGroupMap = null;
function getBgGroupKey(q) {
  return `${q.volume_id}|${q.module_id}|${q.background_group}`;
}
function getBackgroundGroups() {
  if (_bgGroupMap) return _bgGroupMap;
  _bgGroupMap = {};
  QUIZ_DATA.forEach(q => {
    if (q.background_group) {
      const key = getBgGroupKey(q);
      if (!_bgGroupMap[key]) _bgGroupMap[key] = [];
      _bgGroupMap[key].push(q);
    }
  });
  return _bgGroupMap;
}

function shuffle(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function getDailyQuestions() {
  // Deterministic based on date so refreshing doesn't change questions
  const today = todayStr();
  const seed = today.split('-').join('');
  const seedNum = parseInt(seed);
  
  // Simple seeded shuffle
  const shuffled = [...QUIZ_DATA];
  let s = seedNum;
  for (let i = shuffled.length - 1; i > 0; i--) {
    s = (s * 9301 + 49297) % 233280;
    const j = Math.floor((s / 233280) * (i + 1));
    [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
  }
  
  // Prioritize questions with options or matching (gradable)
  const mc = shuffled.filter(q => q.options || q.question_type === 'matching');
  const oe = shuffled.filter(q => !q.options && q.question_type !== 'matching');
  
  const result = mc.slice(0, DAILY_COUNT);
  // Fill remaining with open-ended if needed
  let idx = 0;
  while (result.length < DAILY_COUNT && idx < oe.length) {
    result.push(oe[idx]);
    idx++;
  }
  return result.slice(0, DAILY_COUNT);
}

// --- Dashboard ---
function renderDashboard() {
  document.getElementById('stat-total').textContent = QUIZ_DATA.length;
  document.getElementById('hero-subtitle').textContent = `Master ${QUIZ_DATA.length.toLocaleString()} questions across 10 volumes`;
  document.getElementById('stat-answered').textContent = appState.totalAnswered;
  
  const acc = appState.totalAnswered > 0
    ? Math.round((appState.totalCorrect / appState.totalAnswered) * 100)
    : 0;
  document.getElementById('stat-accuracy').textContent = acc + '%';
  document.getElementById('stat-streak').textContent = appState.streak;
  
  // Daily challenge status
  const today = todayStr();
  const dailyDone = appState.daily[today]?.completed;
  const dailyDesc = document.getElementById('daily-desc');
  const dailyBtn = document.getElementById('daily-btn');
  if (dailyDone) {
    const d = appState.daily[today];
    dailyDesc.textContent = `Today's challenge complete! Score: ${d.correct}/${d.total}`;
    dailyBtn.textContent = 'Redo Today\'s Challenge →';
  } else {
    dailyDesc.textContent = `${DAILY_COUNT} random questions every day. Keep your streak going!`;
    dailyBtn.textContent = 'Start Today\'s Challenge →';
  }
  
  // Wrong book count
  const wbBtn = document.getElementById('wrongbook-btn');
  const wbCount = [...new Set(appState.wrongAnswers)].length;
  wbBtn.textContent = wbCount > 0 ? `Review ${wbCount} Wrong Answers →` : 'Review Mistakes →';
  
  // Resume last session
  renderResumeCard();
  
  // Volume bars
  renderVolumeBars();
}

function renderResumeCard() {
  const resumeCard = document.getElementById('resume-card');
  const resumeDetail = document.getElementById('resume-detail');
  if (!resumeCard || !resumeDetail) return;

  const session = loadLastQuizSession();
  if (!session || !session.questionIds?.length) {
    resumeCard.style.display = 'none';
    return;
  }

  const qIds = session.questionIds;
  const idx = Math.min(session.currentIndex || 0, qIds.length - 1);
  const currentQId = qIds[idx];
  const q = QUIZ_DATA.find(x => x.id === currentQId);
  if (!q) {
    resumeCard.style.display = 'none';
    return;
  }

  // Build detail text
  const modeLabel = { module: 'Module', daily: 'Daily', wrongbook: 'Wrong Book', single: 'Quick View' }[session.mode] || 'Practice';
  const progress = `${idx + 1} / ${qIds.length}`;
  const volName = q.volume_name || '';
  const modName = q.module_name || '';
  const answered = Object.keys(session.userAnswers || {}).length;
  const stemPreview = q.question_stem ? q.question_stem.replace(/<[^>]+>/g, '').slice(0, 80) : '';

  resumeDetail.innerHTML = `
    <span class="resume-tag">${modeLabel}</span>
    <span class="resume-progress">${progress}</span>
    <span class="resume-answered">${answered} answered</span>
    ${volName ? `<span class="resume-vol">${volName}</span>` : ''}
    ${modName ? `<span class="resume-mod">${modName}</span>` : ''}
    ${stemPreview ? `<div class="resume-stem">${stemPreview}...</div>` : ''}
  `;
  resumeCard.style.display = 'flex';
}

function resumeLastQuiz() {
  const session = loadLastQuizSession();
  if (!session || !session.questionIds?.length) return;

  const questions = session.questionIds
    .map(id => QUIZ_DATA.find(q => q.id === id))
    .filter(Boolean);
  if (questions.length === 0) return;

  quizState = {
    mode: session.mode,
    questions,
    currentIndex: Math.min(session.currentIndex || 0, questions.length - 1),
    userAnswers: session.userAnswers || {},
    matchSelections: session.matchSelections || {},
    sourceQuestions: questions,
  };
  currentView = 'quiz';
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById('view-quiz').classList.add('active');
  renderQuestion();
  updateAIContext('quiz');
  saveRoute();
}

function renderVolumeBars() {
  const container = document.getElementById('volume-bars');
  const volumes = getVolumes();
  const maxQ = Math.max(...volumes.map(v => 
    Object.values(v.modules).reduce((s, m) => s + m.questions.length, 0)
  ));
  
  const seen = new Set(appState.questionsSeen);
  
  container.innerHTML = volumes.map(vol => {
    const total = Object.values(vol.modules).reduce((s, m) => s + m.questions.length, 0);
    const done = vol.questions ? 0 : 0; // placeholder
    const widthPct = (total / maxQ) * 100;
    
    // Count done for this volume
    let doneCount = 0;
    Object.values(vol.modules).forEach(m => {
      m.questions.forEach(q => {
        if (seen.has(q.id)) doneCount++;
      });
    });
    const donePct = total > 0 ? (doneCount / total) * 100 : 0;
    
    return `
      <div class="vol-bar">
        <div class="vol-bar-name">Vol ${vol.id}: ${vol.name}</div>
        <div class="vol-bar-track">
          <div class="vol-bar-fill" style="width: ${widthPct}%; opacity: 0.3;"></div>
          <div class="vol-bar-fill done" style="width: ${donePct}%; position: absolute; top: 0; left: 0;"></div>
        </div>
        <div class="vol-bar-count">${doneCount}/${total}</div>
      </div>
    `;
  }).join('');
}

// --- Module Browser ---
function renderModules() {
  const container = document.getElementById('volume-list');
  const volumes = getVolumes();
  const seen = new Set(appState.questionsSeen);
  const wrong = new Set(appState.wrongAnswers);
  
  container.innerHTML = volumes.map(vol => {
    const modules = Object.values(vol.modules).sort((a, b) => a.id - b.id);
    const totalQ = modules.reduce((s, m) => s + m.questions.length, 0);
    
    return `
      <div class="volume-item" id="vol-${vol.id}">
        <div class="volume-header" onclick="toggleVolume(${vol.id})">
          <div class="volume-header-left">
            <div class="volume-number">${vol.id}</div>
            <div>
              <div class="volume-name">${vol.name}</div>
              <div class="volume-meta">${modules.length} modules · ${totalQ} questions</div>
            </div>
          </div>
          <span class="expand-arrow">▶</span>
        </div>
        <div class="module-list">
          ${modules.map(m => {
            const done = m.questions.filter(q => seen.has(q.id)).length;
            const wrongCount = m.questions.filter(q => wrong.has(q.id)).length;
            return `
              <div class="module-row" onclick="startModuleQuiz(${vol.id}, ${m.id})">
                <div class="module-info">
                  <div class="m-name">${m.name}</div>
                  <div class="m-stats">${m.questions.length} questions · ${done} done${wrongCount > 0 ? ' · ' + wrongCount + ' wrong' : ''}</div>
                </div>
                <button class="module-start">Practice</button>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    `;
  }).join('');
}

function toggleVolume(volId) {
  const el = document.getElementById('vol-' + volId);
  el.classList.toggle('open');
}

// --- Quiz Engine ---
function startModuleQuiz(volId, modId) {
  const volumes = getVolumes();
  const vol = volumes.find(v => v.id === volId);
  if (!vol) return;
  const mod = vol.modules[modId];
  if (!mod) return;
  
  const questions = shuffle(mod.questions);
  startQuiz('module', questions);
}

function startDailyChallenge() {
  const questions = getDailyQuestions();
  startQuiz('daily', questions);
}

function startWrongBookQuiz() {
  const wrongIds = [...new Set(appState.wrongAnswers)];
  const questions = wrongIds.map(id => QUIZ_DATA.find(q => q.id === id)).filter(Boolean);
  if (questions.length === 0) {
    alert('No wrong answers to review. Great job!');
    return;
  }
  startQuiz('wrongbook', shuffle(questions));
}

function startQuiz(mode, questions) {
  quizState = {
    mode,
    questions,
    currentIndex: 0,
    userAnswers: {},
    matchSelections: {},
    sourceQuestions: questions,
  };
  navigate('quiz');
  renderQuestion();
}

function renderQuestion() {
  const q = quizState.questions[quizState.currentIndex];
  if (!q) return;
  
  // Update AI context for sidebar
  aiContext = q;

  // Sync AI sidebar: restore cached chat or clear display for this question
  if (!aiStreaming) {
    const restored = restoreChatFromCache(q.id);
    if (!restored) clearAIDisplay();
  }
  
  const total = quizState.questions.length;
  const idx = quizState.currentIndex;
  const progress = ((idx + 1) / total) * 100;
  
  document.getElementById('progress-fill').style.width = progress + '%';
  document.getElementById('quiz-counter').textContent = `${idx + 1} / ${total}`;
  
  const answered = quizState.userAnswers[q.id];
  
  // Background info box (collapsible)
  let bgInfoHtml = '';
  if (q.background_info) {
    bgInfoHtml = `
      <div class="bg-info-box">
        <div class="bg-info-header" onclick="toggleBgInfo(this)">
          <span class="bg-info-icon">📋</span>
          <span class="bg-info-label">Background Information</span>
          <span class="bg-info-arrow">▼</span>
        </div>
        <div class="bg-info-content">${renderMarkdown(q.background_info)}</div>
      </div>
    `;
  }
  
  let optionsHtml = '';
  
  if (q.question_type === 'matching') {
    // ===== Matching Question =====
    const selections = quizState.matchSelections[q.id] || {};
    const itemKeys = Object.keys(q.match_items).sort();
    const targetKeys = Object.keys(q.match_targets).sort();
    
    // Targets reference panel
    const targetsHtml = targetKeys.map(t => 
      `<div class="match-target"><span class="target-numeral">${t}.</span> ${escapeHtml(q.match_targets[t])}</div>`
    ).join('');
    
    optionsHtml = `
      <div class="match-container">
        <div class="match-targets-panel">
          <div class="match-targets-label">Match to:</div>
          ${targetsHtml}
        </div>
        <div class="match-rows">
          ${itemKeys.map(key => {
            const userSel = selections[key] || '';
            
            if (answered) {
              const userAns = answered[key] || userSel;
              const isCorrect = q.correct_matches[key] === userAns;
              let rowCls = 'match-row';
              if (isCorrect) rowCls += ' correct';
              else rowCls += ' incorrect';
              
              return `
                <div class="${rowCls}">
                  <div class="match-item">
                    <span class="match-letter">${key}</span>
                    <span class="match-text">${escapeHtml(q.match_items[key])}</span>
                  </div>
                  <div class="match-result-display">
                    <span class="match-user-answer ${isCorrect ? 'right' : 'wrong'}">${userAns || '—'}</span>
                    ${!isCorrect ? `<span class="match-correct-arrow">→</span><span class="match-correct-answer">${q.correct_matches[key]}</span>` : '<span class="match-check">✓</span>'}
                  </div>
                </div>
              `;
            }
            
            return `
              <div class="match-row">
                <div class="match-item">
                  <span class="match-letter">${key}</span>
                  <span class="match-text">${escapeHtml(q.match_items[key])}</span>
                </div>
                <div class="match-select-wrapper">
                  <select class="match-select" onchange="selectMatch('${key}', this.value)">
                    <option value="">— Select —</option>
                    ${targetKeys.map(t => `<option value="${t}" ${userSel === t ? 'selected' : ''}>${t}</option>`).join('')}
                  </select>
                </div>
              </div>
            `;
          }).join('')}
        </div>
        ${!answered ? `<button class="match-submit-btn" onclick="submitMatch()">Submit Matches</button>` : ''}
      </div>
    `;
  } else if (q.options) {
    // ===== Multiple Choice =====
    const letters = Object.keys(q.options).sort();
    optionsHtml = `
      <div class="options-list">
        ${letters.map(letter => {
          const isSelected = answered === letter;
          const isCorrect = q.correct_answer === letter;
          
          let cls = 'option-item';
          if (answered) {
            if (isCorrect) cls += ' correct';
            else if (isSelected) cls += ' incorrect';
          } else if (isSelected) {
            cls += ' selected';
          }
          
          return `
            <div class="${cls}" onclick="${answered ? '' : `selectAnswer('${letter}')`}">
              <div class="option-letter">${letter}</div>
              <div class="option-text">${escapeHtml(q.options[letter])}</div>
            </div>
          `;
        }).join('')}
      </div>
    `;
  } else {
    // ===== Open-ended =====
    if (!answered) {
      optionsHtml = `<button class="reveal-btn" onclick="revealAnswer()">Reveal Answer</button>`;
    }
  }
  
  // Explanation (shown after answering)
  let explanationHtml = '';
  if (answered) {
    let isCorrect = false;
    let isRevealed = answered === 'revealed';
    
    if (q.question_type === 'matching') {
      const itemKeys = Object.keys(q.correct_matches);
      isCorrect = itemKeys.every(k => answered[k] === q.correct_matches[k]);
    } else {
      isCorrect = q.correct_answer && answered === q.correct_answer;
    }
    
    let badge = '';
    if (isCorrect) {
      badge = '<span class="answer-badge correct">✓ Correct</span>';
    } else if (isRevealed) {
      badge = '<span class="answer-badge correct">Answer Revealed</span>';
    } else if (q.question_type === 'matching') {
      badge = '<span class="answer-badge incorrect">✗ Some matches incorrect</span>';
    } else if (q.correct_answer) {
      badge = `<span class="answer-badge incorrect">✗ Incorrect — Correct: ${q.correct_answer}</span>`;
    }
    
    explanationHtml = `
      <div class="explanation show">
        ${badge}
        <div class="explanation-label">Explanation</div>
        <div class="explanation-text markdown-body">${renderMarkdown(q.solution)}</div>
      </div>
    `;
  }
  
  // Prev/Next buttons
  let navHtml = '';
  if (answered) {
    const isLast = idx === total - 1;
    const isFirst = idx === 0;
    navHtml = `
      <div class="quiz-nav">
        ${!isFirst ? '<button class="btn-prev" onclick="prevQuestion()">← Previous</button>' : ''}
        <button class="btn-next" onclick="${isLast ? 'finishQuiz()' : 'nextQuestion()'}">
          ${isLast ? 'See Results →' : 'Next Question →'}
        </button>
      </div>
    `;
  }
  
  // Related questions panel (based on background_group within same volume+module)
  let relatedHtml = '';
  if (q.background_group) {
    const bgKey = getBgGroupKey(q);
    const group = getBackgroundGroups()[bgKey] || [];
    const related = group.filter(rq => rq.id !== q.id);
    if (related.length > 0) {
      relatedHtml = `
        <div class="related-questions">
          <div class="related-header">
            <span class="related-icon">🔗</span>
            <span class="related-title">Related Questions</span>
            <span class="related-count">${related.length} question${related.length > 1 ? 's' : ''} share this background</span>
          </div>
          <div class="related-list">
            ${related.map(rq => `
              <div class="related-item" onclick="jumpToQuestion('${rq.id}')">
                <div class="related-item-meta">${rq.volume_name} · ${rq.module_name} · Q${rq.question_number}</div>
                <div class="related-item-preview">${escapeHtml(rq.question_stem.substring(0, 120))}${rq.question_stem.length > 120 ? '...' : ''}</div>
              </div>
            `).join('')}
          </div>
          <button class="related-practice-btn" onclick="practiceRelatedGroup('${bgKey}')">
            Practice All Related (${related.length + 1} questions) →
          </button>
        </div>
      `;
    }
  }
  
  document.getElementById('quiz-card').innerHTML = `
    <div class="quiz-meta">
      <span>${q.volume_name}</span>
      <span>${q.module_name}</span>
      ${q.background_group ? '<span class="meta-bg-group">Shared Background</span>' : ''}
      ${q.question_type === 'matching' ? '<span class="meta-match">Matching</span>' : ''}
    </div>
    ${bgInfoHtml}
    <div class="question-text markdown-body">${renderMarkdown(q.question_stem)}</div>
    ${optionsHtml}
    ${explanationHtml}
    ${navHtml}
    ${relatedHtml}
  `;

  renderQuizNavigator();
}

function renderQuizNavigator() {
  const navEl = document.getElementById('quiz-navigator');
  if (!navEl) return;

  // Get all questions from the current question's module
  const currentQ = quizState.questions[quizState.currentIndex];
  if (!currentQ) { navEl.innerHTML = ''; return; }

  const moduleQuestions = QUIZ_DATA
    .filter(q => q.volume_id === currentQ.volume_id && q.module_id === currentQ.module_id)
    .sort((a, b) => (a.question_number || 0) - (b.question_number || 0));

  if (moduleQuestions.length <= 1) { navEl.innerHTML = ''; return; }

  // Build a map of question id → index in current session
  const sessionMap = {};
  quizState.questions.forEach((q, i) => { sessionMap[q.id] = i; });

  const items = moduleQuestions.map((q, i) => {
    let cls = 'qnav-dd-item';
    const preview = escapeHtml((q.question_stem || '').substring(0, 80).replace(/\n/g, ' '));

    // Check if in current session
    if (q.id === currentQ.id) {
      cls += ' current';
    } else if (sessionMap[q.id] !== undefined) {
      const ans = quizState.userAnswers[q.id];
      if (ans) {
        let isCorrect = false;
        if (q.question_type === 'matching' && typeof ans === 'object') {
          const keys = Object.keys(q.correct_matches || {});
          isCorrect = keys.length > 0 && keys.every(k => ans[k] === q.correct_matches[k]);
        } else if (ans === 'revealed') {
          isCorrect = true;
        } else {
          isCorrect = q.correct_answer === ans;
        }
        cls += isCorrect ? ' correct' : ' incorrect';
      }
    }

    // Click handler: jump within session or start single quiz
    const onclick = sessionMap[q.id] !== undefined
      ? `jumpToQuizIndex(${sessionMap[q.id]}); closeQuizNavigator();`
      : `closeQuizNavigator(); jumpToQuestion('${q.id}');`;

    return `
      <div class="${cls}" onclick="${onclick}">
        <span class="qnav-dd-num">${q.question_number || (i + 1)}</span>
        <span class="qnav-dd-preview">${preview}${(q.question_stem || '').length > 80 ? '...' : ''}</span>
      </div>
    `;
  }).join('');

  navEl.innerHTML = `
    <div class="qnav-wrap">
      <button class="qnav-trigger" onclick="toggleQuizNavigator()">
        <span class="qnav-icon">☰</span>
        <span>Questions (${moduleQuestions.length})</span>
      </button>
      <div class="qnav-dropdown" id="qnav-dropdown">
        <div class="qnav-dd-header">
          <span>${currentQ.volume_name} · ${currentQ.module_name}</span>
          <button class="qnav-dd-close" onclick="closeQuizNavigator()">✕</button>
        </div>
        <div class="qnav-dd-list">${items}</div>
      </div>
    </div>
  `;
}

function toggleQuizNavigator() {
  const dd = document.getElementById('qnav-dropdown');
  if (!dd) return;
  dd.classList.toggle('open');
}

function closeQuizNavigator() {
  const dd = document.getElementById('qnav-dropdown');
  if (dd) dd.classList.remove('open');
}

function jumpToQuizIndex(index) {
  if (index < 0 || index >= quizState.questions.length) return;
  quizState.currentIndex = index;
  renderQuestion();
  window.scrollTo(0, 0);
  saveRoute();
}

function selectAnswer(letter) {
  const q = quizState.questions[quizState.currentIndex];
  if (!q || quizState.userAnswers[q.id]) return;
  
  quizState.userAnswers[q.id] = letter;
  
  // Record stats
  const isCorrect = q.correct_answer === letter;
  appState.totalAnswered++;
  if (isCorrect) {
    appState.totalCorrect++;
    // Remove from wrong answers if previously there
    appState.wrongAnswers = appState.wrongAnswers.filter(id => id !== q.id);
  } else {
    appState.wrongAnswers.push(q.id);
  }
  if (!appState.questionsSeen.includes(q.id)) {
    appState.questionsSeen.push(q.id);
  }
  
  // Update streak on first answer of the day
  updateStreak();
  
  saveState(appState);
  saveRoute();
  renderQuestion();
}

function revealAnswer() {
  const q = quizState.questions[quizState.currentIndex];
  if (!q || quizState.userAnswers[q.id]) return;
  
  quizState.userAnswers[q.id] = 'revealed';
  
  appState.totalAnswered++;
  if (!appState.questionsSeen.includes(q.id)) {
    appState.questionsSeen.push(q.id);
  }
  updateStreak();
  saveState(appState);
  renderQuestion();
}

// --- Matching Question Functions ---
function toggleBgInfo(el) {
  const box = el.parentElement;
  box.classList.toggle('collapsed');
}

function selectMatch(itemKey, value) {
  const q = quizState.questions[quizState.currentIndex];
  if (!q || quizState.userAnswers[q.id]) return;
  
  if (!quizState.matchSelections[q.id]) {
    quizState.matchSelections[q.id] = {};
  }
  if (value) {
    quizState.matchSelections[q.id][itemKey] = value;
  } else {
    delete quizState.matchSelections[q.id][itemKey];
  }
}

function submitMatch() {
  const q = quizState.questions[quizState.currentIndex];
  if (!q || quizState.userAnswers[q.id]) return;
  
  const selections = quizState.matchSelections[q.id] || {};
  const itemKeys = Object.keys(q.match_items);
  
  // Require all items to be matched
  const allMatched = itemKeys.every(k => selections[k]);
  if (!allMatched) {
    alert('Please match all items before submitting.');
    return;
  }
  
  // Store as answered
  quizState.userAnswers[q.id] = { ...selections };
  
  // Check correctness
  const isCorrect = itemKeys.every(k => selections[k] === q.correct_matches[k]);
  
  appState.totalAnswered++;
  if (isCorrect) {
    appState.totalCorrect++;
    appState.wrongAnswers = appState.wrongAnswers.filter(id => id !== q.id);
  } else {
    appState.wrongAnswers.push(q.id);
  }
  if (!appState.questionsSeen.includes(q.id)) {
    appState.questionsSeen.push(q.id);
  }
  updateStreak();
  saveState(appState);
  saveRoute();
  renderQuestion();
}

function prevQuestion() {
  if (quizState.currentIndex > 0) {
    quizState.currentIndex--;
    renderQuestion();
    window.scrollTo(0, 0);
    saveRoute();
  }
}

function nextQuestion() {
  if (quizState.currentIndex < quizState.questions.length - 1) {
    quizState.currentIndex++;
    renderQuestion();
    window.scrollTo(0, 0);
    saveRoute();
  }
}

function jumpToQuestion(qId) {
  const q = QUIZ_DATA.find(x => x.id === qId);
  if (!q) return;
  startQuiz('single', [q]);
}

function practiceRelatedGroup(bgKey) {
  const group = getBackgroundGroups()[bgKey] || [];
  if (group.length === 0) return;
  startQuiz('related', shuffle(group));
}

function quitQuiz() {
  if (confirm('Quit this practice session? Your progress will not be saved for this quiz.')) {
    goBack();
  }
}

function finishQuiz() {
  const total = quizState.questions.length;
  let correct = 0;
  let answered = 0;
  
  quizState.questions.forEach(q => {
    const ans = quizState.userAnswers[q.id];
    if (ans) {
      answered++;
      if (q.question_type === 'matching' && typeof ans === 'object') {
        const itemKeys = Object.keys(q.correct_matches);
        if (itemKeys.every(k => ans[k] === q.correct_matches[k])) {
          correct++;
        }
      } else if (q.correct_answer && ans === q.correct_answer) {
        correct++;
      }
    }
  });
  
  const percent = answered > 0 ? Math.round((correct / answered) * 100) : 0;
  
  // Daily challenge tracking
  if (quizState.mode === 'daily') {
    const today = todayStr();
    appState.daily[today] = { completed: true, correct, total: answered };
    saveState(appState);
  }
  
  // Render results
  const circle = document.getElementById('score-circle');
  circle.className = 'score-circle';
  if (percent >= 80) circle.classList.add('high');
  else if (percent >= 50) circle.classList.add('mid');
  else circle.classList.add('low');
  
  document.getElementById('score-percent').textContent = percent + '%';
  
  const wrongCount = answered - correct;
  document.getElementById('score-detail').textContent = 
    `You got ${correct} out of ${answered} correct.`;
  
  document.getElementById('results-stats').innerHTML = `
    <div class="r-stat">
      <div class="r-stat-value green">${correct}</div>
      <div class="r-stat-label">Correct</div>
    </div>
    <div class="r-stat">
      <div class="r-stat-value red">${wrongCount}</div>
      <div class="r-stat-label">Incorrect</div>
    </div>
    <div class="r-stat">
      <div class="r-stat-value">${total - answered}</div>
      <div class="r-stat-label">Skipped</div>
    </div>
  `;
  
  // Title based on performance
  let title = 'Practice Complete!';
  if (percent >= 90) title = 'Outstanding! 🌟';
  else if (percent >= 80) title = 'Great Job! 👏';
  else if (percent >= 60) title = 'Good Effort! 💪';
  else if (percent >= 40) title = 'Keep Practicing! 📚';
  else title = 'Don\'t Give Up! 📖';
  document.getElementById('score-title').textContent = title;
  
  navigate('results');
}

function retryQuiz() {
  if (quizState.sourceQuestions.length > 0) {
    startQuiz(quizState.mode, shuffle(quizState.sourceQuestions));
  }
}

function reviewWrong() {
  startWrongBookQuiz();
}

// --- Daily View ---
function renderDaily() {
  const today = todayStr();
  const dailyDone = appState.daily[today]?.completed;
  const container = document.getElementById('daily-info');
  
  const todayFmt = new Date().toLocaleDateString('en-US', {
    weekday: 'long', year: 'numeric', month: 'long', day: 'numeric'
  });
  
  let streakBadge = '';
  if (appState.streak > 0) {
    streakBadge = `<div class="daily-streak-badge">🔥 ${appState.streak} Day Streak</div>`;
  }
  
  let content = `
    <div class="daily-date">${todayFmt}</div>
    ${streakBadge}
  `;
  
  if (dailyDone) {
    const d = appState.daily[today];
    content += `
      <div class="daily-status">✓ Challenge Complete!</div>
      <div class="daily-desc">You scored ${d.correct}/${d.total} today.</div>
      <div class="daily-done-msg">Great work! Come back tomorrow for a new set of questions.</div>
      <button class="btn-primary" onclick="startDailyChallenge()">Redo Today's Challenge</button>
    `;
  } else {
    content += `
      <div class="daily-status">Today's Challenge</div>
      <div class="daily-desc">${DAILY_COUNT} random questions from across all volumes. Test your knowledge!</div>
      <button class="btn-primary" onclick="startDailyChallenge()">Start Challenge →</button>
    `;
  }
  
  // History
  const dates = Object.keys(appState.daily).sort().reverse().slice(0, 7);
  if (dates.length > 0) {
    content += '<div style="margin-top:32px;text-align:left;"><h3 style="font-size:15px;margin-bottom:12px;">Recent History</h3>';
    dates.forEach(d => {
      const entry = appState.daily[d];
      const pct = entry.total > 0 ? Math.round((entry.correct / entry.total) * 100) : 0;
      const color = pct >= 80 ? 'var(--green)' : pct >= 50 ? 'var(--gold-dark)' : 'var(--red)';
      content += `
        <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--gray-100);">
          <span style="font-size:13px;color:var(--gray-500);">${d}</span>
          <span style="font-size:13px;font-weight:600;color:${color};">${entry.correct}/${entry.total} (${pct}%)</span>
        </div>
      `;
    });
    content += '</div>';
  }
  
  container.innerHTML = content;
}

// --- Wrong Answer Book ---
function renderWrongBook() {
  const container = document.getElementById('wrongbook-content');
  const wrongIds = [...new Set(appState.wrongAnswers)];
  
  if (wrongIds.length === 0) {
    container.innerHTML = `
      <div class="wb-empty">
        <div class="wb-empty-icon">🎉</div>
        <p>No wrong answers yet. Start practicing!</p>
      </div>
    `;
    return;
  }
  
  const wrongQuestions = wrongIds.map(id => QUIZ_DATA.find(q => q.id === id)).filter(Boolean);
  
  let html = `
    <div class="wb-summary">
      <span class="wb-count">${wrongQuestions.length} wrong answer${wrongQuestions.length > 1 ? 's' : ''}</span>
      <div style="display:flex;gap:10px;">
        <button class="btn-primary" onclick="startWrongBookQuiz()">Practice Wrong Answers</button>
        <button class="wb-clear" onclick="clearWrongBook()">Clear All</button>
      </div>
    </div>
  `;
  
  wrongQuestions.forEach(q => {
    const preview = q.question_stem.length > 120 
      ? q.question_stem.substring(0, 120) + '...' 
      : q.question_stem;
    html += `
      <div class="wb-item">
        <div class="wb-item-meta">${q.volume_name} · ${q.module_name}</div>
        <div class="wb-item-text">${escapeHtml(preview)}</div>
      </div>
    `;
  });
  
  container.innerHTML = html;
}

function clearWrongBook() {
  if (confirm('Clear all wrong answers? This cannot be undone.')) {
    appState.wrongAnswers = [];
    saveState(appState);
    renderWrongBook();
  }
}

// --- Utility ---

// Configure marked.js for GFM tables + line breaks
if (typeof marked !== 'undefined') {
  marked.setOptions({
    breaks: true,   // convert \n to <br>
    gfm: true,      // GitHub Flavored Markdown (tables, etc.)
  });
}

function escapeHtml(text) {
  if (!text) return '';
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

/**
 * Render text as markdown (tables, bold, lists, etc.)
 * Also renders LaTeX math ($$...$$ and $...$) via KaTeX.
 * Math expressions are protected from marked.js to prevent
 * underscore/asterisk/backslash mangling.
 */
function renderMarkdown(text) {
  if (!text) return '';

  // Step 1: Extract math expressions and replace with placeholders
  // to protect them from marked.js processing
  const mathStore = [];
  // $$...$$ (display math)
  text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_, math) => {
    const id = `MATHPLACEHOLDER${mathStore.length}ENDMATH`;
    mathStore.push({ math: math, display: true });
    return id;
  });
  // $...$ (inline math) - avoid matching empty or currency amounts
  text = text.replace(/\$([^\$\n]+?)\$/g, (_, math) => {
    // Skip if it looks like a currency amount (e.g., $5.00)
    if (/^\d/.test(math.trim())) return `$${math}$`;
    const id = `MATHPLACEHOLDER${mathStore.length}ENDMATH`;
    mathStore.push({ math: math, display: false });
    return id;
  });

  // Step 2: Render markdown
  let html;
  if (typeof marked !== 'undefined') {
    try {
      html = marked.parse(text);
    } catch (e) {
      html = escapeHtml(text).replace(/\n/g, '<br>');
    }
  } else {
    html = escapeHtml(text).replace(/\n/g, '<br>');
  }

  // Step 3: Restore math placeholders and render with KaTeX
  if (typeof katex !== 'undefined') {
    html = html.replace(/MATHPLACEHOLDER(\d+)ENDMATH/g, (_, idx) => {
      const item = mathStore[parseInt(idx)];
      if (!item) return '';
      try {
        return katex.renderToString(item.math, {
          displayMode: item.display,
          throwOnError: false,
        });
      } catch (e) {
        return `<code>$${item.math}$</code>`;
      }
    });
  } else {
    // KaTeX not loaded yet - restore raw math
    html = html.replace(/MATHPLACEHOLDER(\d+)ENDMATH/g, (_, idx) => {
      const item = mathStore[parseInt(idx)];
      if (!item) return '';
      return item.display ? `$$${item.math}$$` : `$${item.math}$`;
    });
  }

  return html;
}

// ===== AI CHAT CACHE (per-question persistence) =====

function _aiCacheLSKey() {
  return AI_CACHE_LS_PREFIX + (currentUser || 'guest');
}

function loadAICacheFromStorage() {
  try {
    const raw = localStorage.getItem(_aiCacheLSKey());
    aiChatCache = raw ? JSON.parse(raw) : {};
  } catch (e) { aiChatCache = {}; }
}

function saveAICacheToStorage() {
  try {
    localStorage.setItem(_aiCacheLSKey(), JSON.stringify(aiChatCache));
  } catch (e) { /* quota exceeded */ }
}

function syncAICacheToServer() {
  if (!currentUser) return;
  if (_aiCacheSaveTimer) clearTimeout(_aiCacheSaveTimer);
  _aiCacheSaveTimer = setTimeout(async () => {
    try {
      await fetch(`/api/ai/cache/${currentUser}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cache: aiChatCache }),
      });
    } catch (e) { console.warn('AI cache sync failed:', e); }
  }, 2000);
}

function getCachedAIChat(questionId) {
  if (!questionId) return null;
  return aiChatCache[questionId] || null;
}

function saveCachedAIChat(questionId, messages) {
  if (!questionId || !messages || !messages.length) return;
  aiChatCache[questionId] = {
    messages: messages,
    timestamp: new Date().toISOString(),
  };
  saveAICacheToStorage();
  syncAICacheToServer();
}

async function loadAICacheFromServer(username) {
  try {
    const resp = await fetch(`/api/ai/cache/${username}`);
    const data = await resp.json();
    if (data.cache && Object.keys(data.cache).length > 0) {
      // Merge: server wins for entries not in localStorage
      for (const key of Object.keys(data.cache)) {
        if (!aiChatCache[key]) aiChatCache[key] = data.cache[key];
      }
      saveAICacheToStorage();
    }
  } catch (e) {
    // Offline — use whatever's in localStorage
    console.warn('Could not load AI cache from server:', e);
  }
}

/** Restore the AI chat UI from a cached conversation. Returns true if restored. */
function restoreChatFromCache(questionId) {
  const cached = getCachedAIChat(questionId);
  if (!cached || !cached.messages || cached.messages.length === 0) return false;

  const container = document.getElementById('ai-messages');
  if (!container) return false;
  container.innerHTML = '';

  let isFirstUser = true;
  for (const msg of cached.messages) {
    if (msg.role === 'system') continue;

    if (msg.role === 'user') {
      if (isFirstUser) {
        // First user message is the long analysis prompt — show summary instead
        const q = aiContext;
        appendAIMessage('user', `🔍 Analyzing question from ${q?.volume_name || ''} - ${q?.module_name || ''}...`);
        isFirstUser = false;
      } else {
        appendAIMessage('user', msg.content);
      }
    } else if (msg.role === 'assistant') {
      appendAIMessage('assistant', msg.content);
    }
  }

  // Restore working conversation for follow-up Q&A
  aiMessages = cached.messages.slice();

  container.scrollTop = container.scrollHeight;
  return true;
}

/** Clear the AI chat display (when no cache exists for current question). */
function clearAIDisplay() {
  const container = document.getElementById('ai-messages');
  if (container) container.innerHTML = '';
  aiMessages = [];
}

// ===== AI CHAT FUNCTIONS =====

const SIDEBAR_WIDTH_KEY = 'cfa_quiz_sidebar_width';
const SIDEBAR_COLLAPSED_KEY = 'cfa_quiz_sidebar_collapsed';

function saveSidebarState() {
  const sidebar = document.getElementById('ai-sidebar');
  if (!sidebar) return;
  try {
    if (sidebar.classList.contains('collapsed')) {
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, '1');
    } else {
      localStorage.removeItem(SIDEBAR_COLLAPSED_KEY);
      const w = sidebar.style.width || '400px';
      localStorage.setItem(SIDEBAR_WIDTH_KEY, w);
    }
  } catch (e) {}
}

function restoreSidebarState() {
  const sidebar = document.getElementById('ai-sidebar');
  if (!sidebar) return;
  try {
    // Restore collapsed state
    const collapsed = localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1';
    const resizer = document.getElementById('ai-sidebar-resizer');
    const toggleBtn = document.querySelector('.sidebar-collapsed-toggle');
    if (collapsed) {
      sidebar.classList.add('collapsed');
      if (resizer) resizer.style.display = 'none';
      if (toggleBtn) toggleBtn.style.display = 'flex';
    } else {
      sidebar.classList.remove('collapsed');
      if (resizer) resizer.style.display = '';
      if (toggleBtn) toggleBtn.style.display = 'none';
      // Restore custom width
      const savedWidth = localStorage.getItem(SIDEBAR_WIDTH_KEY);
      if (savedWidth) {
        sidebar.style.width = savedWidth;
        sidebar.style.minWidth = savedWidth;
      }
    }
  } catch (e) {}
}

function toggleSidebar() {
  const sidebar = document.getElementById('ai-sidebar');
  const resizer = document.getElementById('ai-sidebar-resizer');
  const toggleBtn = document.querySelector('.sidebar-collapsed-toggle');
  if (sidebar.classList.contains('collapsed')) {
    sidebar.classList.remove('collapsed');
    if (resizer) resizer.style.display = '';
    if (toggleBtn) toggleBtn.style.display = 'none';
    // Restore saved width
    const savedWidth = localStorage.getItem(SIDEBAR_WIDTH_KEY);
    if (savedWidth) {
      sidebar.style.width = savedWidth;
      sidebar.style.minWidth = savedWidth;
    }
  } else {
    sidebar.classList.add('collapsed');
    if (resizer) resizer.style.display = 'none';
    if (toggleBtn) toggleBtn.style.display = 'flex';
  }
  saveSidebarState();
}

// --- Sidebar Resize Drag ---
function initSidebarResizer() {
  const resizer = document.getElementById('ai-sidebar-resizer');
  const sidebar = document.getElementById('ai-sidebar');
  if (!resizer || !sidebar) return;

  // Restore persisted state on init
  restoreSidebarState();

  let isDragging = false;

  resizer.addEventListener('mousedown', (e) => {
    if (sidebar.classList.contains('collapsed')) return;
    isDragging = true;
    resizer.classList.add('dragging');
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
    e.preventDefault();
  });

  document.addEventListener('mousemove', (e) => {
    if (!isDragging) return;
    // Sidebar width = distance from left edge of viewport to mouse position
    const newWidth = e.clientX;
    const minWidth = 280;
    const maxWidth = Math.min(800, window.innerWidth - 400);
    const clampedWidth = Math.max(minWidth, Math.min(maxWidth, newWidth));
    sidebar.style.width = clampedWidth + 'px';
    sidebar.style.minWidth = clampedWidth + 'px';
  });

  document.addEventListener('mouseup', () => {
    if (!isDragging) return;
    isDragging = false;
    resizer.classList.remove('dragging');
    document.body.style.cursor = '';
    document.body.style.userSelect = '';
    // Persist width after drag ends
    saveSidebarState();
  });
}

function updateAIContext(view) {
  const analyzeBtn = document.getElementById('ai-analyze-btn');
  if (view === 'quiz') {
    const q = quizState.questions[quizState.currentIndex];
    if (q) {
      aiContext = q;
      if (analyzeBtn) analyzeBtn.disabled = false;
      // Restore cached AI chat or clear display
      if (aiStreaming) return; // don't interrupt active streaming
      const restored = restoreChatFromCache(q.id);
      if (!restored) clearAIDisplay();
      return;
    }
  }
  aiContext = null;
  if (analyzeBtn) analyzeBtn.disabled = true;
}

function renderAIMarkdown(text) {
  // Use the existing renderMarkdown which handles GFM tables + KaTeX
  return renderMarkdown(text);
}

function processAIMath(html) {
  // KaTeX already handled by renderMarkdown, return as-is
  return html;
}

function finalizeAIMessage(el) {
  // Already rendered via renderMarkdown during streaming
}

function appendAIMessage(role, content) {
  const container = document.getElementById('ai-messages');
  const msgDiv = document.createElement('div');
  msgDiv.className = `ai-msg ${role === 'user' ? 'user' : 'assistant'}`;

  if (role === 'user') {
    msgDiv.innerHTML = escapeHtml(content).replace(/\n/g, '<br>');
  } else {
    msgDiv.innerHTML = renderAIMarkdown(content);
    msgDiv.classList.add('ai-msg-md');
  }

  container.appendChild(msgDiv);
  container.scrollTop = container.scrollHeight;
  return msgDiv;
}

function htmlToMarkdown(html) {
  // Convert HTML tables to GFM markdown tables, preserve the rest as text
  const tmp = document.createElement('div');
  tmp.innerHTML = html;

  // Process each <table>
  tmp.querySelectorAll('table').forEach(table => {
    const rows = table.querySelectorAll('tr');
    if (rows.length === 0) return;
    const mdRows = [];
    rows.forEach((row, rowIdx) => {
      const cells = row.querySelectorAll('td, th');
      const cellTexts = Array.from(cells).map(c => (c.textContent || '').trim().replace(/\|/g, '\\|').replace(/\n/g, ' '));
      mdRows.push('| ' + cellTexts.join(' | ') + ' |');
      if (rowIdx === 0) {
        // Add separator after first row (header)
        mdRows.push('| ' + cellTexts.map(() => '---').join(' | ') + ' |');
      }
    });
    // Create a text node with the markdown table
    const mdText = document.createTextNode('\n\n' + mdRows.join('\n') + '\n\n');
    table.parentNode.replaceChild(mdText, table);
  });

  return (tmp.textContent || '').replace(/\n{3,}/g, '\n\n').trim();
}

function getCurrentQuestionText() {
  if (!aiContext) return null;
  const q = aiContext;
  let text = '';

  // Background info
  if (q.background_info) {
    // Convert HTML tables to markdown for AI readability
    const bgText = htmlToMarkdown(q.background_info);
    if (bgText) text += `Background Information:\n${bgText}\n\n`;
  }

  // Question stem
  if (q.question_stem) {
    const tmp = document.createElement('div');
    tmp.innerHTML = q.question_stem;
    const stemText = tmp.textContent || tmp.innerText || '';
    text += `Question:\n${stemText.trim()}\n\n`;
  }

  // Options
  if (q.options) {
    text += 'Options:\n';
    Object.keys(q.options).sort().forEach(k => {
      const tmp = document.createElement('div');
      tmp.innerHTML = q.options[k];
      text += `${k}. ${tmp.textContent || tmp.innerText || ''}\n`;
    });
    text += '\n';
  }

  // Solution
  if (q.solution) {
    const tmp = document.createElement('div');
    tmp.innerHTML = q.solution;
    const solText = tmp.textContent || tmp.innerText || '';
    text += `Solution:\n${solText.trim()}\n`;
  }

  // Correct answer
  if (q.correct_answer) {
    text += `\nCorrect Answer: ${q.correct_answer}\n`;
  }

  // Module/volume context
  if (q.volume_name) text += `\nVolume: ${q.volume_name}`;
  if (q.module_name) text += `\nModule: ${q.module_name}`;

  return text;
}

// Strip HTML tags from a string and return plain text
function stripHtml(html) {
  if (!html) return '';
  const tmp = document.createElement('div');
  tmp.innerHTML = html;
  return (tmp.textContent || '').trim();
}

// Build a rich RAG query from question context + optional user follow-up text.
// Includes module_name, question_stem, background_info, and solution
// to find the most relevant textbook passages for 解题思路, 考点, and 练习题.
function buildRagQuery(q, extraText) {
  if (!q) return extraText || '';

  const parts = [];

  // Module name provides topical context
  if (q.module_name) parts.push(q.module_name);

  // Question stem — the core of what's being asked
  const stemText = stripHtml(q.question_stem);
  if (stemText) parts.push(stemText.substring(0, 200));

  // Background info — shared scenario/context that the question builds on
  const bgText = stripHtml(q.background_info);
  if (bgText) parts.push(bgText.substring(0, 300));

  // Solution — the correct answer explanation helps find the exact knowledge point
  const solText = stripHtml(q.solution);
  if (solText) parts.push(solText.substring(0, 300));

  // User's follow-up text (for aiSend)
  if (extraText) parts.push(extraText);

  return parts.filter(Boolean).join(' ');
}

function buildAnalysisPrompt(questionText, hasBackground) {
  const bgSection = hasBackground ? `
**Background:**
- English: [original English background text — copy exactly, keep all formulas/LaTeX. If there is a markdown table, keep it as a markdown table.]
- 中文: [Translate the above English into Chinese — you MUST write Chinese here, not English. Keep all formulas/LaTeX and table format exactly.]
` : '';

  return `You are an expert CFA Level I tutor. Analyze the following CFA question:

${questionText}

You MUST respond in EXACTLY the following format. Do NOT add, remove, or reorder any section. Follow this template strictly every time:

## 📝 中英对照翻译
${bgSection}
**Question:**
- English: [original English question text — copy exactly, keep all formulas/LaTeX]
- 中文: [Translate the above English into Chinese — you MUST write Chinese here, not English. Keep all formulas/LaTeX exactly.]

**Solution:**
- English: [original English solution text — copy exactly, keep all formulas/LaTeX]
- 中文: [Translate the above English into Chinese — you MUST write Chinese here, not English. Keep all formulas/LaTeX exactly.]

Do NOT translate the options.

## 💡 解题思路

用一段完整连贯的中文来解释这道题的解题过程。要求逻辑清晰：先说明题目在问什么，再分析正确答案为什么对，然后逐一说明其他选项为什么错。保留所有公式/LaTeX。不要用分步列表，直接用一段或几段完整的话来解释。

## 📚 考点

Each point must have two parts:
- **关键词**: [knowledge point keyword] — [一句话简要解释这个知识点是什么]
- **与本题的关联**: [说明这个知识点如何应用到本题，为什么相关]

## ✏️ 练习题

Create 3 new practice questions on the same knowledge points. All questions must be in English:

**Q1.** [English question text]
A. [option] / B. [option] / C. [option]
**Answer:** [letter]
**Explanation:** [brief, in English]

**Q2.** [English question text]
A. [option] / B. [option] / C. [option]
**Answer:** [letter]
**Explanation:** [brief, in English]

**Q3.** [English question text]
A. [option] / B. [option] / C. [option]
**Answer:** [letter]
**Explanation:** [brief, in English]

Use LaTeX ($...$ or $$...$$) for all math. Every response MUST contain all 4 sections in this exact order.`;
}

async function aiAnalyzeCurrent() {
  if (!aiContext || aiStreaming) return;

  // Check cache first — if conversation exists for this question, restore it
  const questionId = aiContext.id;
  if (questionId && getCachedAIChat(questionId)) {
    const restored = restoreChatFromCache(questionId);
    if (restored) return; // No API call needed
  }

  const questionText = getCurrentQuestionText();
  if (!questionText) return;

  aiStreaming = true;
  const analyzeBtn = document.getElementById('ai-analyze-btn');
  analyzeBtn.disabled = true;
  analyzeBtn.textContent = '⏳ Analyzing...';

  // Build conversation
  const systemMsg = { role: 'system', content: 'You are an expert CFA Level I tutor. You MUST always respond with exactly 4 sections in this strict order: (1) 📝 中英对照翻译 — if the question includes Background Information, translate it first (English original AND Chinese translation), then for Question and Solution, provide the English original AND its Chinese translation (中文). The Chinese translation MUST be in Chinese, not a repeat of English. (2) 💡 解题思路 — entirely in Chinese (完全用中文). (3) 📚 考点 — each point has two parts: 关键词 (keyword + brief explanation) and 与本题的关联 (relevance to this question). (4) ✏️ 练习题 — exactly 3 practice questions, all in English. Keep all formulas/LaTeX in both English and Chinese. Use markdown.' };
  const userMsg = { role: 'user', content: buildAnalysisPrompt(questionText, !!aiContext.background_info) };

  // Reset conversation for new analysis
  aiMessages = [systemMsg, userMsg];

  // Clear previous messages and show user "question summary"
  const container = document.getElementById('ai-messages');
  container.innerHTML = '';
  appendAIMessage('user', `🔍 Analyzing question from ${aiContext.volume_name || ''} - ${aiContext.module_name || ''}...`);

  // Create streaming message element
  const msgDiv = document.createElement('div');
  msgDiv.className = 'ai-msg assistant ai-msg-md';
  container.appendChild(msgDiv);
  const bubble = msgDiv;

  let fullResponse = '';

  try {
    // Build RAG query: module_name + question_stem + background_info + solution
    const ragQuery = buildRagQuery(aiContext);

    const resp = await fetch('/api/ai/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: aiMessages,
        stream: true,
        ...(ragQuery ? { ragQuery, volume: aiContext.volume_id } : {}),
      }),
    });

    if (!resp.ok) {
      const errData = await resp.json().catch(() => ({}));
      bubble.innerHTML = `<span class="ai-error">Error: ${errData.error || resp.statusText}</span>`;
      throw new Error(errData.error || 'AI request failed');
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.trim() || !line.startsWith('data:')) continue;
        const dataStr = line.slice(5).trim();
        if (dataStr === '[DONE]') continue;

        try {
          const data = JSON.parse(dataStr);
          if (data.error) {
            bubble.innerHTML += `<span class="ai-error">${data.error}</span>`;
            continue;
          }
          const delta = data.choices?.[0]?.delta?.content;
          if (delta) {
            fullResponse += delta;
            bubble.innerHTML = processAIMath(renderAIMarkdown(fullResponse));
            container.scrollTop = container.scrollHeight;
          }
        } catch (e) {}
      }
    }

    aiMessages.push({ role: 'assistant', content: fullResponse });
    finalizeAIMessage(bubble);
    container.scrollTop = container.scrollHeight;

    // Save conversation to cache
    if (fullResponse && questionId) {
      saveCachedAIChat(questionId, aiMessages);
    }

  } catch (err) {
    console.error('AI analysis error:', err);
    if (!fullResponse) {
      bubble.innerHTML = `<span class="ai-error">❌ Failed to get AI response. Please check your API key in config.json.</span>`;
    }
  } finally {
    aiStreaming = false;
    analyzeBtn.disabled = false;
    analyzeBtn.textContent = '🔍 Analyze Current Question';
  }
}

async function aiSend() {
  const input = document.getElementById('ai-input');
  const userText = input.value.trim();
  if (!userText || aiStreaming) return;

  input.value = '';

  // If no prior conversation, start with analysis context
  if (aiMessages.length === 0 && aiContext) {
    const questionText = getCurrentQuestionText();
    if (questionText) {
      aiMessages.push({
        role: 'system',
        content: 'You are an expert CFA Level I tutor. You provide detailed bilingual (English + Chinese) analysis. Use markdown formatting with LaTeX math notation where appropriate.',
      });
      aiMessages.push({
        role: 'user',
        content: `Here is a CFA question for context:\n\n${questionText}\n\nPlease briefly acknowledge this context.`,
      });
    }
  }

  // Add user's follow-up question
  aiMessages.push({ role: 'user', content: userText });
  appendAIMessage('user', userText);

  aiStreaming = true;
  const sendBtn = document.querySelector('.ai-send-btn');
  if (sendBtn) { sendBtn.disabled = true; sendBtn.textContent = '⏳'; }

  // Create streaming message element
  const container = document.getElementById('ai-messages');
  const msgDiv = document.createElement('div');
  msgDiv.className = 'ai-msg assistant ai-msg-md';
  container.appendChild(msgDiv);
  const bubble = msgDiv;

  let fullResponse = '';

  try {
    // Build RAG query: module_name + question_stem + background_info + solution + user's follow-up
    const ragQuery = buildRagQuery(aiContext, userText);

    const resp = await fetch('/api/ai/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: aiMessages,
        stream: true,
        ragQuery,
        ...(aiContext?.volume_id ? { volume: aiContext.volume_id } : {}),
      }),
    });

    if (!resp.ok) {
      const errData = await resp.json().catch(() => ({}));
      bubble.innerHTML = `<span class="ai-error">❌ Error: ${errData.error || resp.statusText}</span>`;
      throw new Error(errData.error || 'AI request failed');
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.trim() || !line.startsWith('data:')) continue;
        const dataStr = line.slice(5).trim();
        if (dataStr === '[DONE]') continue;

        try {
          const data = JSON.parse(dataStr);
          if (data.error) {
            bubble.innerHTML += `<span class="ai-error">❌ ${data.error}</span>`;
            continue;
          }
          const delta = data.choices?.[0]?.delta?.content;
          if (delta) {
            fullResponse += delta;
            bubble.innerHTML = processAIMath(renderAIMarkdown(fullResponse));
            container.scrollTop = container.scrollHeight;
          }
        } catch (e) {}
      }
    }

    aiMessages.push({ role: 'assistant', content: fullResponse });
    finalizeAIMessage(bubble);
    container.scrollTop = container.scrollHeight;

    // Update cache with the extended conversation
    if (fullResponse && aiContext && aiContext.id) {
      saveCachedAIChat(aiContext.id, aiMessages);
    }

  } catch (err) {
    console.error('AI send error:', err);
    if (!fullResponse) {
      bubble.innerHTML = `<span class="ai-error">❌ Failed to get response. Please try again.</span>`;
    }
  } finally {
    aiStreaming = false;
    if (sendBtn) { sendBtn.disabled = false; sendBtn.textContent = 'Send →'; }
  }
}

// Handle Enter key in AI input (Shift+Enter for newline)
if (typeof document !== 'undefined') {
  document.addEventListener('DOMContentLoaded', () => {
    const aiInput = document.getElementById('ai-input');
    if (aiInput) {
      aiInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          aiSend();
        }
      });
    }
  });
}

// ===== END AI CHAT =====

// --- Init ---
document.addEventListener('DOMContentLoaded', () => {
  // Init sidebar drag resizer
  initSidebarResizer();
  // Check for saved session, otherwise show login
  if (!checkSession()) {
    // Login overlay is visible by default, nothing to do
  }
});

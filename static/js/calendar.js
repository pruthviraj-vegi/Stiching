/* ════════════════════════════════════════════════
   BOUTIQUE CALENDAR — calendar.js
   Tracks Stitchy Deliveries (Items & Services)
   ════════════════════════════════════════════════ */

// ─── Check for SSR Data ──────────────────────────
const ssrDataEl = document.getElementById('calendar-data');
let isSSR = false;
let ssrData = null;

if (ssrDataEl) {
  try {
    ssrData = JSON.parse(ssrDataEl.textContent);
    isSSR = true;
  } catch (e) {
    console.error("Error parsing calendar data:", e);
  }
}

// ─── State ───────────────────────────────────────
const state = {
  today:       new Date(),
  current:     new Date(),          // month/year in view
  salesData:   {},                  // { "YYYY-MM-DD": { amount, completed, events[] } }
  selectedKey: null,
  loaded:      false,
};

// Initialize State from SSR or Defaults
if (isSSR && ssrData) {
  state.current = new Date(ssrData.year, ssrData.month, 1);
  state.salesData = ssrData.data;
  state.loaded = true;
}

// ─── Helpers ─────────────────────────────────────
const fmt = (n) => `${n.toLocaleString('en-US')}`;

const dateKey = (y, m, d) =>
  `${y}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;

const todayKey = () =>
  dateKey(state.today.getFullYear(), state.today.getMonth(), state.today.getDate());

// ─── Data Simulation (Fallback Only) ──────────────
const EVENT_POOL = [
  { time: 'Invoice: BQ-2026-042', title: 'Blouse (Stitching)',       sub: 'Priya Sharma',   type: 'danger' },
  { time: 'Invoice: BQ-2026-043', title: 'Saree Fall (Alteration)',  sub: 'Anita Patel',    type: 'success' },
  { time: 'Invoice: BQ-2026-044', title: 'Lehenga (Cutting)',        sub: 'Kavitha Ram',    type: 'danger' },
  { time: 'Invoice: BQ-2026-045', title: 'Salwar Kameez (Ready)',    sub: 'Sneha Reddy',    type: 'success' },
  { time: 'Invoice: BQ-2026-046', title: 'Designer Gown (Finishing)',sub: 'Preethi Rao',    type: 'danger' },
];

function generateMonthData(year, month) {
  const days = new Date(year, month + 1, 0).getDate();
  const data = {};
  for (let d = 1; d <= days; d++) {
    const key = dateKey(year, month, d);
    
    // 0–3 events per day
    const count = Math.floor(Math.random() * 4);
    const shuffled = [...EVENT_POOL].sort(() => Math.random() - 0.5);
    const events = shuffled.slice(0, count);

    // Count completed (success) vs in-process (danger)
    const total = events.length;
    const completed = events.filter(e => e.type === 'success').length;

    data[key] = { amount: total, completed, events };
  }
  return data;
}

function fetchData(year, month) {
  return new Promise((resolve) => {
    setTimeout(() => {
      resolve(generateMonthData(year, month));
    }, 800);
  });
}

// ─── DOM Refs ────────────────────────────────────
const calGrid         = document.getElementById('calGrid');
const calMonth        = document.getElementById('calMonth');
const calYear         = document.getElementById('calYear');
const loadingBadge    = document.getElementById('loadingBadge');
const prevBtn         = document.getElementById('prevBtn');
const nextBtn         = document.getElementById('nextBtn');
const todayBtn        = document.getElementById('todayBtn');

// Sidebar
const selectedDateDisplay = document.getElementById('selectedDateDisplay');
const sidebarSalesAmount  = document.getElementById('sidebarSalesAmount');
const metricBar           = document.getElementById('metricBar');
const sidebarMetricPercentage = document.getElementById('sidebarMetricPercentage');
const sidebarEvents       = document.getElementById('sidebarEvents');
const monthTotal          = document.getElementById('monthTotal');
const peakDay             = document.getElementById('peakDay');
const avgDay              = document.getElementById('avgDay');
const monthCompleted      = document.getElementById('monthCompleted');

// ─── Calendar Rendering ──────────────────────────
const MONTH_NAMES = [
  'January','February','March','April','May','June',
  'July','August','September','October','November','December'
];

function renderHeader() {
  const y = state.current.getFullYear();
  const m = state.current.getMonth();
  calMonth.textContent = MONTH_NAMES[m];
  calYear.textContent  = y;
}

function renderSkeletonGrid(year, month) {
  calGrid.innerHTML = '';
  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const prevDays = new Date(year, month, 0).getDate();

  const totalCells = Math.ceil((firstDay + daysInMonth) / 7) * 7;

  for (let i = 0; i < totalCells; i++) {
    const cell = document.createElement('div');
    cell.className = 'cal-cell skeleton';

    cell.innerHTML = `
      <div class="skel-date"></div>
      <div class="skel-sales"></div>
      <div class="skel-dot"></div>
    `;
    calGrid.appendChild(cell);
  }
}

function renderRealGrid(year, month, data) {
  calGrid.innerHTML = '';

  const firstDay    = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const prevDays    = new Date(year, month, 0).getDate();
  const totalCells  = Math.ceil((firstDay + daysInMonth) / 7) * 7;

  const tk = todayKey();

  for (let i = 0; i < totalCells; i++) {
    const cell = document.createElement('div');
    cell.className = 'cal-cell';

    let dayNum, cellKey, isOther = false;

    if (i < firstDay) {
      dayNum = prevDays - firstDay + i + 1;
      isOther = true;
      const prevMonth = month === 0 ? 11 : month - 1;
      const prevYear  = month === 0 ? year - 1 : year;
      cellKey = dateKey(prevYear, prevMonth, dayNum);
    } else if (i >= firstDay + daysInMonth) {
      dayNum = i - firstDay - daysInMonth + 1;
      isOther = true;
      const nextMonth = month === 11 ? 0 : month + 1;
      const nextYear  = month === 11 ? year + 1 : year;
      cellKey = dateKey(nextYear, nextMonth, dayNum);
    } else {
      dayNum  = i - firstDay + 1;
      cellKey = dateKey(year, month, dayNum);
    }

    if (isOther) cell.classList.add('other-month');
    if (cellKey === tk) cell.classList.add('today');
    if (cellKey === state.selectedKey) cell.classList.add('selected');

    cell.dataset.date = cellKey;

    const dayData = data[cellKey] || state.salesData[cellKey];

    if (dayData && dayData.amount > 0 && dayData.completed === dayData.amount) {
      cell.classList.add('all-completed');
    }

    cell.innerHTML = `
      <span class="cell-date">${dayNum}</span>
      <span class="cell-sales">${dayData && dayData.amount > 0 ? `${dayData.completed}/${dayData.amount}` : ''}</span>
    `;

    if (!isOther) {
      cell.addEventListener('click', () => selectDate(cell, cellKey));
    }

    calGrid.appendChild(cell);
  }

  // Auto-select today if in current month view
  const autoKey = (month === state.today.getMonth() && year === state.today.getFullYear())
    ? tk
    : null;

  if (!state.selectedKey && autoKey && data[autoKey]) {
    const todayCell = calGrid.querySelector(`[data-date="${autoKey}"]`);
    if (todayCell) selectDate(todayCell, autoKey);
  } else if (state.selectedKey && data[state.selectedKey]) {
    updateSidebar(state.selectedKey);
  }
}

// ─── Date Selection ──────────────────────────────
function selectDate(cell, key) {
  calGrid.querySelectorAll('.cal-cell.selected').forEach(c => c.classList.remove('selected'));
  cell.classList.add('selected');
  state.selectedKey = key;
  updateSidebar(key);
}

// ─── Sidebar Update ──────────────────────────────
function updateSidebar(key) {
  const data = state.salesData[key];

  // Format date nicely
  const [y, m, d] = key.split('-').map(Number);
  const dateObj = new Date(y, m - 1, d);
  const formatted = dateObj.toLocaleDateString('en-US', {
    weekday: 'long', month: 'long', day: 'numeric'
  });
  selectedDateDisplay.textContent = formatted;

  if (!data || data.amount === 0) {
    sidebarSalesAmount.textContent = '0 / 0';
    metricBar.style.width = '0%';
    if (sidebarMetricPercentage) {
      sidebarMetricPercentage.textContent = '0% of tasks completed';
    }
    sidebarEvents.innerHTML = `<p class="events-placeholder">No deliveries scheduled for this day.</p>`;
    return;
  }

  sidebarSalesAmount.textContent = `${data.completed} / ${data.amount}`;

  // Bar: % of completed deliveries
  const pct = data.amount > 0 ? (data.completed / data.amount) * 100 : 0;
  metricBar.style.width = pct.toFixed(1) + '%';
  if (sidebarMetricPercentage) {
    sidebarMetricPercentage.textContent = `${Math.round(pct)}% of tasks completed`;
  }
  if (pct === 100) {
    metricBar.style.backgroundColor = 'var(--success)';
  } else {
    metricBar.style.backgroundColor = 'var(--accent)';
  }

  // Events
  let html = '';
  if (data.amount > 0 && data.completed === data.amount) {
    html += `
      <div class="event-all-done-banner">
        <span style="font-size: 1.1rem; font-weight: bold; line-height: 1;">✓</span>
        <span>All deliveries completed!</span>
      </div>
    `;
  }

  if (!data.events || data.events.length === 0) {
    sidebarEvents.innerHTML = html + `<p class="events-placeholder">No deliveries scheduled for this day.</p>`;
  } else {
    sidebarEvents.innerHTML = html + data.events.map(e => `
      <a href="${e.url || '#'}" target="_blank" class="event-item event-${e.type}" style="display:block; text-decoration:none; color:inherit;">
        <p class="event-time">${e.time}</p>
        <p class="event-title">${e.title}</p>
        <p class="event-sub">${e.sub}</p>
      </a>
    `).join('');
  }
}

function updateFooterStats() {
  const entries = Object.entries(state.salesData);
  if (!entries.length) {
    monthTotal.textContent = '0 / 0';
    avgDay.textContent = '0.0';
    peakDay.textContent = '—';
    if (monthCompleted) monthCompleted.textContent = '0';
    return;
  }

  let totalDeliveries = 0;
  let completedDeliveries = 0;
  let maxDeliveries = 0;
  let peakKey = null;

  for (const [key, d] of entries) {
    const total = d.amount || 0;
    const completed = d.completed || 0;
    totalDeliveries += total;
    completedDeliveries += completed;
    if (total > maxDeliveries) {
      maxDeliveries = total;
      peakKey = key;
    }
  }

  monthTotal.textContent = `${totalDeliveries} / ${completedDeliveries}`;
  
  // Calculate average deliveries per day for days that have deliveries
  const activeDays = entries.filter(([, d]) => d.amount > 0).length;
  const avg = activeDays > 0 ? (totalDeliveries / activeDays).toFixed(1) : '0.0';
  avgDay.textContent = avg;
  if (monthCompleted) {
    monthCompleted.textContent = completedDeliveries;
  }

  if (peakKey && maxDeliveries > 0) {
    const [y, m, d] = peakKey.split('-').map(Number);
    const peakDate = new Date(y, m - 1, d);
    peakDay.textContent = peakDate.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ` (${maxDeliveries})`;
  } else {
    peakDay.textContent = '—';
  }
}

// ─── Load Month ──────────────────────────────────
async function loadMonth(year, month) {
  if (isSSR && ssrData) {
    renderHeader();
    loadingBadge.classList.add('hidden');
    renderRealGrid(year, month, state.salesData);
    updateFooterStats();
    return;
  }

  state.loaded = false;
  state.salesData = {};

  renderHeader();
  renderSkeletonGrid(year, month);
  loadingBadge.classList.remove('hidden');

  const data = await fetchData(year, month);

  state.salesData = data;
  state.loaded    = true;

  loadingBadge.classList.add('hidden');
  renderRealGrid(year, month, data);
  updateFooterStats();
}

// ─── Navigation ──────────────────────────────────
prevBtn.addEventListener('click', () => {
  if (isSSR && ssrData) {
    let y = state.current.getFullYear();
    let m = state.current.getMonth();
    m -= 1;
    if (m < 0) { m = 11; y -= 1; }
    window.location.href = `?year=${y}&month=${m + 1}`;
    return;
  }
  state.current.setMonth(state.current.getMonth() - 1);
  state.selectedKey = null;
  loadMonth(state.current.getFullYear(), state.current.getMonth());
});

nextBtn.addEventListener('click', () => {
  if (isSSR && ssrData) {
    let y = state.current.getFullYear();
    let m = state.current.getMonth();
    m += 1;
    if (m > 11) { m = 0; y += 1; }
    window.location.href = `?year=${y}&month=${m + 1}`;
    return;
  }
  state.current.setMonth(state.current.getMonth() + 1);
  state.selectedKey = null;
  loadMonth(state.current.getFullYear(), state.current.getMonth());
});

todayBtn.addEventListener('click', () => {
  if (isSSR && ssrData) {
    window.location.href = '?';
    return;
  }
  state.current = new Date(state.today);
  state.selectedKey = null;
  loadMonth(state.current.getFullYear(), state.current.getMonth());
});

async function loadOverallStats() {
  const textEl = document.getElementById('overallProgressText');
  const fillEl = document.getElementById('overallProgressFill');
  
  if (!textEl || !fillEl) return;
  
  if (!isSSR) {
    textEl.textContent = '145 / 200 (73%)';
    fillEl.style.width = '73%';
    return;
  }
  
  try {
    const res = await fetch('/calendar/api/stats/');
    if (!res.ok) throw new Error('API error');
    const data = await res.json();
    
    textEl.textContent = `${data.overall_completed} / ${data.overall_total} (${Math.round(data.overall_pct)}%)`;
    fillEl.style.width = `${data.overall_pct}%`;
  } catch (e) {
    console.error("Failed to load overall stats:", e);
    textEl.textContent = 'Error';
  }
}

// Boot
loadMonth(state.current.getFullYear(), state.current.getMonth());
loadOverallStats();

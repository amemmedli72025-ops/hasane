/* ==========================================================
   AquaGuard AI - frontend
   Backend hazır olanda yalnız USE_MOCK = false edin.
   ========================================================== */

const USE_MOCK = false;                      // true = saxta data, false = real backend
const API_BASE = "";                       // eyni domen (Vercel və lokal server)
const REFRESH_MS = 15000;                   // datanın yenilənmə intervalı

const RISK_LABEL = { low: "Normal", medium: "Diqqət", high: "Təcili" };
const ISSUE_LABEL = { none: "Problem yoxdur", leak: "Sızma ehtimalı", flood: "Daşqın riski" };
const REPORT_TYPE = {
  leak: "Su sızması",
  burst: "Boru partlayışı",
  flood: "Daşqın",
  other: "Digər problem",
};

/* ----------------------------------------------------------
   1. SAXTA DATA (API formatı ilə eynidir)
   ---------------------------------------------------------- */
const MOCK_SENSORS = [
  { id: "S1", name: "Nizami küçəsi",       lat: 40.4052, lng: 49.8360, pressure: 4.6, flow: 38.0, risk: "low",    issue: "none"  },
  { id: "S2", name: "Neftçilər prospekti", lat: 40.3685, lng: 49.8430, pressure: 3.9, flow: 52.4, risk: "medium", issue: "leak"  },
  { id: "S3", name: "28 May küçəsi",       lat: 40.3800, lng: 49.8520, pressure: 4.4, flow: 41.2, risk: "low",    issue: "none"  },
  { id: "S4", name: "Azadlıq prospekti",   lat: 40.4180, lng: 49.8700, pressure: 3.1, flow: 71.5, risk: "high",   issue: "leak"  },
  { id: "S5", name: "Bakıxanov küçəsi",    lat: 40.3950, lng: 49.8200, pressure: 4.5, flow: 44.0, risk: "medium", issue: "flood" },
];

const MOCK_ALERTS = [
  { sensor_id: "S4", street: "Azadlıq prospekti",   time: "02:40", level: "high",   message: "Təzyiq kəskin düşüb, sızma ehtimalı 92%. Ekipaj göndərilməlidir." },
  { sensor_id: "S2", street: "Neftçilər prospekti", time: "14:10", level: "medium", message: "Axın qeyri-adi artır. Əlavə yoxlama tövsiyə olunur." },
  { sensor_id: "S5", street: "Bakıxanov küçəsi",    time: "16:30", level: "medium", message: "Güclü yağış proqnozu var, drenaj zəifdir. Daşqın riski artır." },
];

function mockHistory(id) {
  const leakStart = { S4: 2, S2: 14 }[id];
  const strength = { S4: 1, S2: 0.5 }[id] || 0;
  const base = 4.4 + (id.charCodeAt(1) % 3) * 0.2;
  const out = [];
  for (let i = 0; i < 48; i++) {
    const h = i / 2;
    const demand = 0.35 + 0.65 * Math.max(
      Math.exp(-((h - 7.5) ** 2) / 3),
      Math.exp(-((h - 19.5) ** 2) / 4)
    );
    let p = base - 0.5 * demand + Math.sin(i * 1.7) * 0.04;
    let f = 50 * demand + Math.cos(i * 2.3) * 1.2;
    if (leakStart !== undefined && h >= leakStart) {
      const ramp = Math.min(1, h - leakStart);
      p -= 1.6 * strength * ramp;
      f += 22 * strength * ramp;
    }
    out.push({ hour: h, pressure: +p.toFixed(2), flow: +f.toFixed(1) });
  }
  return out;
}

function mockRoute(path) {
  if (path === "/api/sensors") return MOCK_SENSORS;
  if (path === "/api/alerts") return MOCK_ALERTS;
  const m = path.match(/^\/api\/sensors\/([^/]+)\/history$/);
  if (m) return mockHistory(m[1]);
  if (path === "/api/report") {
    return {
      type: "leak",
      urgency: "high",
      description: "Küçədə su sızması görünür. Yaxınlıqdakı sensor da təzyiq düşməsini təsdiqləyir.",
    };
  }
  throw new Error("Naməlum yol: " + path);
}

/* ----------------------------------------------------------
   2. API ÇAĞIRIŞI
   ---------------------------------------------------------- */
async function api(path, options) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 250));
    return mockRoute(path);
  }
  const res = await fetch(API_BASE + path, options);
  if (!res.ok) throw new Error("Server xətası: " + res.status);
  return res.json();
}

/* ----------------------------------------------------------
   3. KÖMƏKÇİ FUNKSİYALAR
   ---------------------------------------------------------- */
const $ = (id) => document.getElementById(id);

function esc(text) {
  const d = document.createElement("div");
  d.textContent = String(text ?? "");
  return d.innerHTML;
}

function toHour(p) {
  if (typeof p.hour === "number") return p.hour;
  const d = new Date(p.time);
  return d.getHours() + d.getMinutes() / 60;
}

/* ----------------------------------------------------------
   4. XƏRİTƏ
   ---------------------------------------------------------- */
const map = L.map("map", { zoomControl: true }).setView([40.395, 49.85], 12);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "© OpenStreetMap",
}).addTo(map);

const markers = {};   // id -> L.marker
let sensors = [];
let selectedId = null;

function pinIcon(risk, selected) {
  return L.divIcon({
    className: "pin-wrap",
    html: `<span class="pin pin-${risk}${selected ? " pin-selected" : ""}"></span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function drawMarkers() {
  sensors.forEach((s) => {
    const icon = pinIcon(s.risk, s.id === selectedId);
    if (markers[s.id]) {
      markers[s.id].setIcon(icon);
    } else {
      markers[s.id] = L.marker([s.lat, s.lng], { icon, title: s.name })
        .addTo(map)
        .on("click", () => selectSensor(s.id));
    }
  });
}

/* ----------------------------------------------------------
   5. YAN PANEL: xülasə + bildirişlər
   ---------------------------------------------------------- */
function renderSummary() {
  const count = (r) => sensors.filter((s) => s.risk === r).length;
  $("summary").innerHTML = `
    <div class="stat stat-high"><b>${count("high")}</b><span>Təcili</span></div>
    <div class="stat stat-medium"><b>${count("medium")}</b><span>Diqqət</span></div>
    <div class="stat stat-low"><b>${count("low")}</b><span>Normal</span></div>`;
}

function renderAlerts(alerts) {
  const list = $("alerts");
  if (!alerts.length) {
    list.innerHTML = '<li class="empty">Hazırda bildiriş yoxdur. Şəbəkə normaldır.</li>';
    return;
  }
  list.innerHTML = alerts
    .map(
      (a, i) => `
      <li>
        <button class="alert alert-${esc(a.level)}" type="button" data-index="${i}">
          <div class="alert-top"><span>${esc(a.street)}</span><span class="alert-time">${esc(a.time)}</span></div>
          <div class="alert-msg">${esc(a.message)}</div>
        </button>
      </li>`
    )
    .join("");

  list.querySelectorAll(".alert").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = alerts[Number(btn.dataset.index)];
      if (a.sensor_id) selectSensor(a.sensor_id);
    });
  });
}

/* ----------------------------------------------------------
   6. SENSOR DETALI + QRAFİKLƏR (SVG, kitabxanasız)
   ---------------------------------------------------------- */
function chartSVG(points, key, unit, color) {
  const W = 320, H = 130, pl = 34, pr = 8, pt = 8, pb = 22;
  const vals = points.map((p) => p[key]);
  const min = Math.min(...vals), max = Math.max(...vals);
  const pad = (max - min) * 0.12 || 1;
  const lo = min - pad, hi = max + pad;
  const x = (h) => pl + (h / 24) * (W - pl - pr);
  const y = (v) => pt + (1 - (v - lo) / (hi - lo)) * (H - pt - pb);

  const line = points.map((p) => `${x(toHour(p)).toFixed(1)},${y(p[key]).toFixed(1)}`).join(" ");
  const xTicks = [0, 6, 12, 18, 24]
    .map((h) => `<text x="${x(h)}" y="${H - 6}" text-anchor="middle">${String(h).padStart(2, "0")}:00</text>`)
    .join("");
  const grid = [lo + pad, (lo + hi) / 2, hi - pad]
    .map((v) => `
      <line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="#d6e4e3" stroke-width="1"/>
      <text x="${pl - 5}" y="${y(v) + 3}" text-anchor="end">${v.toFixed(1)}</text>`)
    .join("");

  return `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(key)} qrafiki, ${esc(unit)}">
      ${grid}
      <polyline points="${line}" fill="none" stroke="${color}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>
      ${xTicks}
    </svg>`;
}

async function selectSensor(id) {
  selectedId = id;
  drawMarkers();

  const s = sensors.find((x) => x.id === id);
  if (!s) return;
  map.flyTo([s.lat, s.lng], Math.max(map.getZoom(), 13), { duration: 0.6 });

  $("detail").hidden = false;
  $("detailName").textContent = s.name;
  $("detailStatus").textContent = `${RISK_LABEL[s.risk]}: ${ISSUE_LABEL[s.issue]}`;
  $("readings").innerHTML = `
    <div class="reading"><b>${s.pressure.toFixed(1)}</b> bar<span>Təzyiq</span></div>
    <div class="reading"><b>${s.flow.toFixed(1)}</b> L/s<span>Axın sürəti</span></div>`;
  $("chartPressure").innerHTML = "";
  $("chartFlow").innerHTML = "";
  $("detail").scrollIntoView({ behavior: "smooth", block: "nearest" });

  try {
    const history = await api(`/api/sensors/${encodeURIComponent(id)}/history`);
    if (selectedId !== id) return;  // arada başqa sensor seçilibsə
    $("chartPressure").innerHTML = chartSVG(history, "pressure", "bar", "#1D6E8C");
    $("chartFlow").innerHTML = chartSVG(history, "flow", "L/s", "#C8283F");
  } catch (err) {
    $("chartPressure").textContent = "Qrafik yüklənmədi. Backend işləyir?";
  }
}

$("detailClose").addEventListener("click", () => {
  selectedId = null;
  $("detail").hidden = true;
  drawMarkers();
});

/* ----------------------------------------------------------
   7. VƏTƏNDAŞ FOTO-BİLDİRİŞİ
   ---------------------------------------------------------- */
const dialog = $("reportDialog");
const photo = $("photo");

function resetReport() {
  $("reportForm").reset();
  $("preview").hidden = true;
  $("reportResult").hidden = true;
  $("fileLabel").textContent = "Şəkil seçin";
}

$("reportBtn").addEventListener("click", () => { resetReport(); dialog.showModal(); });
$("reportCancel").addEventListener("click", () => dialog.close());

photo.addEventListener("change", () => {
  const file = photo.files[0];
  if (!file) return;
  $("fileLabel").textContent = file.name;
  $("preview").src = URL.createObjectURL(file);
  $("preview").hidden = false;
  $("reportResult").hidden = true;
});

// Telefon şəkilləri 5-10 MB olur, Vercel isə 4.5 MB-dan böyük sorğunu qəbul etmir.
// Ona görə göndərməzdən əvvəl şəkli kiçildib JPEG-ə çeviririk.
async function shrinkImage(file, maxSide = 1600, quality = 0.82) {
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((r) => canvas.toBlob(r, "image/jpeg", quality));
    return blob || file;
  } catch {
    return file;  // brauzer formatı aça bilmirsə (məs. HEIC), olduğu kimi göndəririk
  }
}

// İstifadəçinin yeri (icazə verməsə və ya 8 saniyəyə tapılmasa, yersiz göndəririk)
function getLocation() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve(null);
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 }
    );
  });
}

$("reportForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const file = photo.files[0];
  if (!file) return;

  const send = $("reportSend");
  const box = $("reportResult");
  send.disabled = true;
  send.textContent = "Təhlil edilir…";

  try {
    const body = new FormData();
    const small = await shrinkImage(file);
    body.append("photo", small, "photo.jpg");
    const note = $("note").value.trim();
    if (note) body.append("note", note);
    if ($("useLocation").checked) {
      const pos = await getLocation();
      if (pos) {
        body.append("lat", pos.lat);
        body.append("lng", pos.lng);
      }
    }
    const r = await api("/api/report", { method: "POST", body });
    box.className = `result ${r.urgency}`;
    box.innerHTML = `
      <b>${esc(REPORT_TYPE[r.type] || REPORT_TYPE.other)}, təcililik: ${esc(RISK_LABEL[r.urgency] || r.urgency)}</b>
      ${esc(r.description)}
      ${r.saved ? `<small>Bildiriş nömrəsi: ${esc(String(r.id).slice(0, 8).toUpperCase())}</small>` : ""}`;
  } catch (err) {
    box.className = "result high";
    box.textContent = "Bildiriş göndərilmədi. İnterneti yoxlayıb yenidən cəhd edin.";
  } finally {
    box.hidden = false;
    send.disabled = false;
    send.textContent = "Bildirişi göndər";
  }
});

/* ----------------------------------------------------------
   8. BAŞLANĞIC + AVTOMATİK YENİLƏMƏ
   ---------------------------------------------------------- */
async function loadAll() {
  try {
    const [s, a] = await Promise.all([api("/api/sensors"), api("/api/alerts")]);
    sensors = s;
    drawMarkers();
    renderSummary();
    renderAlerts(a);
  } catch (err) {
    $("alerts").innerHTML = '<li class="empty">Data yüklənmədi. Backend işləyirmi?</li>';
  }
}

loadAll();
setInterval(loadAll, REFRESH_MS);
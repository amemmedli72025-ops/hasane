/* ==========================================================
   AquaGuard AI - admin paneli (Supabase Auth + Database + Storage)
   Supabase ayarları /api/config-dan gəlir (Vercel mühit dəyişənləri).
   ========================================================== */

const BUCKET = "report-photos";
const SENSOR_REFRESH_MS = 30000;

const TYPE_LABEL = { leak: "Su sızması", burst: "Boru partlayışı", flood: "Daşqın", other: "Digər problem" };
const URGENCY_LABEL = { high: "Təcili", medium: "Diqqət", low: "Aşağı" };
const STATUS_LABEL = { new: "Yeni", in_progress: "İcrada", resolved: "Həll olunub", rejected: "Rədd edildi" };
const OPEN = new Set(["new", "in_progress"]);

const $ = (id) => document.getElementById(id);

function esc(text) {
  const d = document.createElement("div");
  d.textContent = String(text ?? "");
  return d.innerHTML;
}

function fmtTime(iso) {
  return new Date(iso).toLocaleString("az-AZ", {
    timeZone: "Asia/Baku", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
  });
}

function show(view) {
  for (const v of ["loginView", "messageView", "dashView"]) $(v).hidden = v !== view;
  if (view === "dashView") setTimeout(() => map && map.invalidateSize(), 50);
}

function showMessage(text, withLogout) {
  $("messageText").textContent = text;
  $("messageLogout").hidden = !withLogout;
  show("messageView");
}

/* ----------------------------------------------------------
   1. SUPABASE QOŞULMASI
   ---------------------------------------------------------- */
let sb = null;
let reports = [];
let selectedId = null;
let channel = null;
let sensorTimer = null;

async function init() {
  let cfg;
  try {
    const res = await fetch("/api/config");
    cfg = await res.json();
  } catch {
    return showMessage("Server ilə əlaqə yoxdur. Backend işləyirmi?");
  }
  if (!cfg.supabase_url || !cfg.supabase_key) {
    return showMessage("Supabase qoşulmayıb. Vercel-də SUPABASE_URL və SUPABASE_PUBLISHABLE_KEY dəyişənlərini təyin edin.");
  }

  sb = supabase.createClient(cfg.supabase_url, cfg.supabase_key);

  sb.auth.onAuthStateChange((event, session) => {
    if (event === "SIGNED_OUT") onSignedOut();
    else if (event === "SIGNED_IN" && session) setTimeout(() => onSignedIn(session), 0);
  });

  const { data } = await sb.auth.getSession();
  if (data.session) onSignedIn(data.session);
  else show("loginView");
}

let signingIn = false;
async function onSignedIn(session) {
  if (signingIn || !$("dashView").hidden) return;
  signingIn = true;
  try {
    const { data: isAdmin, error } = await sb.rpc("is_admin");
    if (error) return showMessage("Yoxlama alınmadı: " + error.message + ". schema.sql işə salınıbmı?", true);
    if (!isAdmin) return showMessage(`${session.user.email} admin deyil. Admin əlavə etmək üçün README-yə baxın.`, true);

    $("whoami").textContent = session.user.email;
    show("dashView");
    await loadReports();
    subscribe();
    loadSensors();
    clearInterval(sensorTimer);
    sensorTimer = setInterval(loadSensors, SENSOR_REFRESH_MS);
  } finally {
    signingIn = false;
  }
}

function onSignedOut() {
  if (channel) sb.removeChannel(channel);
  channel = null;
  clearInterval(sensorTimer);
  reports = [];
  selectedId = null;
  $("reportDetail").hidden = true;
  show("loginView");
}

/* ----------------------------------------------------------
   2. GİRİŞ / ÇIXIŞ
   ---------------------------------------------------------- */
$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("loginBtn");
  btn.disabled = true;
  $("loginError").hidden = true;
  const { error } = await sb.auth.signInWithPassword({
    email: $("email").value.trim(),
    password: $("password").value,
  });
  btn.disabled = false;
  if (error) {
    $("loginError").textContent = error.message === "Invalid login credentials"
      ? "E-poçt və ya şifrə yanlışdır."
      : error.message;
    $("loginError").hidden = false;
  } else {
    $("password").value = "";
  }
});

const logout = () => sb.auth.signOut();
$("logoutBtn").addEventListener("click", logout);
$("messageLogout").addEventListener("click", logout);

/* ----------------------------------------------------------
   3. XƏRİTƏ
   ---------------------------------------------------------- */
const map = L.map("map").setView([40.395, 49.85], 12);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "© OpenStreetMap",
}).addTo(map);

const reportLayer = L.layerGroup().addTo(map);
const sensorLayer = L.layerGroup().addTo(map);

function reportIcon(r, selected) {
  const cls = OPEN.has(r.status) ? `pin-${r.urgency}` : "pin-done";
  return L.divIcon({
    className: "pin-wrap",
    html: `<span class="pin ${cls}${selected ? " pin-selected" : ""}"></span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function drawReportMarkers() {
  reportLayer.clearLayers();
  for (const r of filtered()) {
    if (r.lat == null || r.lng == null) continue;
    L.marker([r.lat, r.lng], { icon: reportIcon(r, r.id === selectedId), title: TYPE_LABEL[r.type] })
      .on("click", () => openReport(r.id))
      .addTo(reportLayer);
  }
}

/* ----------------------------------------------------------
   4. BİLDİRİŞLƏR
   ---------------------------------------------------------- */
async function loadReports() {
  const { data, error } = await sb
    .from("reports")
    .select("*")
    .order("created_at", { ascending: false })
    .limit(300);
  if (error) {
    $("reportList").innerHTML = `<li class="empty">Yüklənmədi: ${esc(error.message)}</li>`;
    return;
  }
  reports = data;
  render();
}

function filtered() {
  const f = $("statusFilter").value;
  if (f === "all") return reports;
  if (f === "open") return reports.filter((r) => OPEN.has(r.status));
  return reports.filter((r) => r.status === f);
}

function render() {
  const n = (s) => reports.filter((r) => r.status === s).length;
  $("adminSummary").innerHTML = `
    <div class="stat stat-high"><b>${n("new")}</b><span>Yeni</span></div>
    <div class="stat stat-medium"><b>${n("in_progress")}</b><span>İcrada</span></div>
    <div class="stat stat-low"><b>${n("resolved")}</b><span>Həll olunub</span></div>`;

  const list = filtered();
  $("reportList").innerHTML = list.length
    ? list.map((r) => `
      <li>
        <button class="alert alert-${OPEN.has(r.status) ? esc(r.urgency) : "low"}${r.id === selectedId ? " alert-active" : ""}" type="button" data-id="${esc(r.id)}">
          <div class="alert-top">
            <span>${esc(TYPE_LABEL[r.type] || r.type)} · ${esc(URGENCY_LABEL[r.urgency] || r.urgency)}</span>
            <span class="alert-time">${esc(fmtTime(r.created_at))}</span>
          </div>
          <div class="alert-msg">${esc(r.note || r.description || "")}</div>
          <span class="badge badge-${esc(r.status)}">${esc(STATUS_LABEL[r.status] || r.status)}</span>
        </button>
      </li>`).join("")
    : '<li class="empty">Bu filtrə uyğun bildiriş yoxdur.</li>';

  $("reportList").querySelectorAll(".alert").forEach((b) =>
    b.addEventListener("click", () => openReport(b.dataset.id)));
  drawReportMarkers();
}

$("statusFilter").addEventListener("change", render);

/* ----------------------------------------------------------
   5. BİLDİRİŞ DETALI
   ---------------------------------------------------------- */
async function openReport(id) {
  const r = reports.find((x) => x.id === id);
  if (!r) return;
  selectedId = id;
  render();

  $("reportDetail").hidden = false;
  $("rdTitle").textContent = `${TYPE_LABEL[r.type] || r.type} · ${URGENCY_LABEL[r.urgency] || r.urgency}`;
  $("rdMeta").textContent = `${fmtTime(r.created_at)} · №${r.id.slice(0, 8).toUpperCase()}`;
  $("rdDesc").textContent = r.description || "—";
  $("rdNoteWrap").hidden = !r.note;
  $("rdNote").textContent = r.note || "";
  $("rdStatus").value = r.status;
  $("rdAdminNote").value = r.admin_note || "";
  $("rdMsg").textContent = "";

  if (r.lat != null && r.lng != null) {
    $("rdLocation").innerHTML =
      `<a href="https://www.google.com/maps?q=${r.lat},${r.lng}" target="_blank" rel="noopener">Xəritədə aç (${r.lat.toFixed(5)}, ${r.lng.toFixed(5)})</a>`;
    map.flyTo([r.lat, r.lng], Math.max(map.getZoom(), 15), { duration: 0.6 });
  } else {
    $("rdLocation").textContent = "Yer göstərilməyib.";
  }

  $("rdPhotoLink").hidden = true;
  $("rdNoPhoto").hidden = true;
  if (r.photo_path) {
    const { data, error } = await sb.storage.from(BUCKET).createSignedUrl(r.photo_path, 3600);
    if (selectedId !== id) return;
    if (error || !data) {
      $("rdNoPhoto").textContent = "Şəkil açılmadı.";
      $("rdNoPhoto").hidden = false;
    } else {
      $("rdPhoto").src = data.signedUrl;
      $("rdPhotoLink").href = data.signedUrl;
      $("rdPhotoLink").hidden = false;
    }
  } else {
    $("rdNoPhoto").textContent = "Şəkil yoxdur.";
    $("rdNoPhoto").hidden = false;
  }
  $("reportDetail").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

$("rdClose").addEventListener("click", () => {
  selectedId = null;
  $("reportDetail").hidden = true;
  render();
});

$("rdForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = selectedId;
  if (!id) return;
  $("rdSave").disabled = true;
  const { data, error } = await sb
    .from("reports")
    .update({ status: $("rdStatus").value, admin_note: $("rdAdminNote").value.trim() || null })
    .eq("id", id)
    .select()
    .single();
  $("rdSave").disabled = false;
  if (error) {
    $("rdMsg").textContent = "Saxlanmadı: " + error.message;
    return;
  }
  upsertLocal(data);
  $("rdMsg").textContent = "Yadda saxlanıldı.";
});

$("rdDelete").addEventListener("click", async () => {
  const r = reports.find((x) => x.id === selectedId);
  if (!r || !confirm("Bu bildiriş və şəkli birdəfəlik silinsin? Geri qaytarmaq mümkün olmayacaq.")) return;
  if (r.photo_path) await sb.storage.from(BUCKET).remove([r.photo_path]);
  const { error } = await sb.from("reports").delete().eq("id", r.id);
  if (error) {
    $("rdMsg").textContent = "Silinmədi: " + error.message;
    return;
  }
  reports = reports.filter((x) => x.id !== r.id);
  selectedId = null;
  $("reportDetail").hidden = true;
  render();
});

function upsertLocal(row) {
  const i = reports.findIndex((x) => x.id === row.id);
  if (i >= 0) reports[i] = row;
  else reports.unshift(row);
  render();
}

/* ----------------------------------------------------------
   6. CANLI YENİLƏNMƏ (Supabase Realtime)
   ---------------------------------------------------------- */
function subscribe() {
  if (channel) sb.removeChannel(channel);
  channel = sb
    .channel("reports-admin")
    .on("postgres_changes", { event: "*", schema: "public", table: "reports" }, (p) => {
      if (p.eventType === "DELETE") {
        reports = reports.filter((x) => x.id !== p.old.id);
        render();
      } else {
        upsertLocal(p.new);
        if (p.eventType === "INSERT") flashTitle();
      }
    })
    .subscribe();
}

let flashTimer = null;
function flashTitle() {
  const base = "AquaGuard AI · Admin";
  let on = true, n = 0;
  clearInterval(flashTimer);
  flashTimer = setInterval(() => {
    document.title = on ? "● Yeni bildiriş" : base;
    on = !on;
    if (++n > 9) { clearInterval(flashTimer); document.title = base; }
  }, 700);
}

/* ----------------------------------------------------------
   7. SENSOR HƏYƏCANLARI (FastAPI + AI)
   ---------------------------------------------------------- */
async function loadSensors() {
  try {
    const [sensors, alerts] = await Promise.all([
      fetch("/api/sensors").then((r) => r.json()),
      fetch("/api/alerts").then((r) => r.json()),
    ]);

    sensorLayer.clearLayers();
    for (const s of sensors) {
      L.marker([s.lat, s.lng], {
        title: s.name,
        icon: L.divIcon({ className: "pin-wrap", html: `<span class="sq sq-${s.risk}"></span>`, iconSize: [16, 16], iconAnchor: [8, 8] }),
      })
        .bindTooltip(`${s.name}: ${s.pressure.toFixed(1)} bar, ${s.flow.toFixed(1)} L/s`)
        .addTo(sensorLayer);
    }

    $("sensorAlerts").innerHTML = alerts.length
      ? alerts.map((a) => `
        <li>
          <div class="alert alert-${esc(a.level)} alert-static">
            <div class="alert-top"><span>${esc(a.street)}</span><span class="alert-time">${esc(a.time)}</span></div>
            <div class="alert-msg">${esc(a.message)}</div>
          </div>
        </li>`).join("")
      : '<li class="empty">Sensorlarda problem yoxdur.</li>';
  } catch {
    $("sensorAlerts").innerHTML = '<li class="empty">Sensor datası yüklənmədi.</li>';
  }
}

init();

# AquaGuard AI

Şəhər su şəbəkəsi üçün sızma/daşqın monitorinqi.

| Tərəf | Ünvan | Nə edir |
|---|---|---|
| **İstifadəçi (vətəndaş)** | `/` | Risk xəritəsi, sensor bildirişləri, şəkil + qeyd + yer ilə problem bildirmək |
| **Admin** | `/admin` | Supabase ilə giriş. **Bildirişlər:** vətəndaş bildirişləri (şəkil, AI təhlili, xəritə), status, daxili qeyd. **Elanlar:** problemli ərazini seçib (sensor, vətəndaş bildirişi və ya xəritədən) hazır şablonla rəsmi elan göndərmək, dayandırmaq, silmək. **Sensorlar:** AI həyəcanları, bir kliklə elan hazırlamaq |

İstifadəçilər adminin göndərdiyi elanları ana səhifədə **"Rəsmi elanlar"** bölməsində və xəritədə rəngli dairə kimi görür.

## Struktur

```
public/index.html, app.js          → istifadəçi tərəfi
public/admin.html, admin.js        → admin paneli (supabase-js, CDN-dən)
public/sensors.js                  → sensor datasını oxuyan ortaq modul
public/data/sensors.json           → SİNTETİK sensor datası + AI nəticələri (statik)
public/style.css                   → ümumi stillər
api/index.py                       → Vercel serverless giriş nöqtəsi
backend/main.py                    → FastAPI marşrutları (/api/...)
backend/sensors.py                 → /api/sensors üçün sensors.json oxuyur
backend/vision.py                  → şəkil təhlili (Claude, istəyə görə)
backend/supa.py                    → bildiriş və elanlar üçün Supabase
scripts/generate_sensor_data.py    → sensors.json generatoru (lokal işə salınır)
supabase/schema.sql                → 1) adminlər, bildirişlər, Storage bucket
supabase/02_announcements.sql      → 2) rəsmi elanlar cədvəli
supabase/03_demo_announcements.sql → 3) nümunə elanlar (istəyə görə)
vercel.json, requirements.txt
run_local.py                       → lokal işə salmaq üçün
```

## Sensor datası necə işləyir

Sensorlar **sintetikdir**: 15 sensor Bakının müxtəlif küçələrində yerləşdirilib. Hər 10 dəqiqədən bir təzyiq, axın sürəti və drenaj doluluğu ölçülür.

- `scripts/generate_sensor_data.py` sensorlar üçün 14 normal gün və "bu gün"ün datasını yaradır. "Bu gün"ə ssenarilər qoyulur:

  | Sensor | Ssenari |
  |---|---|
  | Azadlıq prospekti | 02:00-dan böyük sızma |
  | Hüseyn Cavid prospekti | 09:30-da boru partlayışı, 13:00-da təmir olunur |
  | Neftçilər prospekti | 14:00-dan orta sızma |
  | Babək prospekti | 17:00-dan kiçik sızma |
  | Xətai prospekti | gecə 00:30–05:00 aşağı təzyiq (nasos/klapan) |
  | Bakıxanov küçəsi | 15:00-dan güclü yağış, daşqın riski |
  | H. Zərdabi prospekti | səhər qısa daşqın riski |
  | Zığ şosesi | axşam 19:30-dan daşqın riski |

- Skript hər sensor üçün **IsolationForest** modelini normal günlərdə öyrədir. Sonra bu günün hər anı üçün risk, problem növü və ehtimal hesablanır və nəticə `public/data/sensors.json` faylına yazılır.
- Sayt bu faylı **statik** oxuyur və cari Bakı vaxtına uyğun anı göstərir. Ona görə xəritə gün ərzində dəyişir: hər gün eyni ssenari təkrarlanır.
- **Nəticə:** sensor hissəsi backend-dən asılı deyil. Server cavab verməsə də sensorlar görünür. Vercel-ə ağır AI kitabxanaları (numpy, scikit-learn) yüklənmir, ona görə funksiya kiçik qalır və tez açılır.

Datanı yenidən yaratmaq və ya ssenariləri dəyişmək üçün:
```bash
pip install -r scripts/requirements.txt
python scripts/generate_sensor_data.py
```
Sonra `public/data/sensors.json` faylını commit edin.

**Təhlükəsizlik modeli:** vətəndaş Supabase-ə birbaşa yazmır. Bildiriş backend-ə gəlir, backend onu secret açarla Supabase-ə yazır. Admin paneli publishable açar və istifadəçi girişi ilə işləyir. RLS yalnız `admin_users` cədvəlində olanlara bildirişləri oxumaq, dəyişmək və şəkilləri görmək icazəsi verir. Şəkillər gizli bucket-də saxlanılır, admin onları 1 saatlıq imzalı linklə görür.

---

## 1. Supabase-i qurmaq

1. [supabase.com](https://supabase.com) → **New project**.
2. **SQL Editor**-da bu faylları **ardıcıl** işə salın (hər birini yapışdırın → **Run**):
   1. `supabase/schema.sql`
   2. `supabase/02_announcements.sql`
   3. `supabase/03_demo_announcements.sql`. Bu fayl istəyə görədir: problemli ərazilər üçün 4 nümunə elan əlavə edir. Silmək üçün: `delete from public.announcements where title like '[DEMO]%';`
3. **Authentication → Sign In / Providers → Email**: **"Allow new users to sign up"** seçimini **söndürün**. Belə olanda adminləri yalnız siz əlavə edə bilərsiniz.
4. **Authentication → Users → Add user → Create new user**: admin üçün e-poçt və şifrə yazın, "Auto Confirm User" seçin.
5. **SQL Editor**-da bu istifadəçini admin edin:
   ```sql
   insert into public.admin_users (user_id)
   select id from auth.users where email = 'admin@example.com';
   ```
6. **Project Settings → API Keys** bölməsindən bunları götürün:
   - Project URL
   - **Publishable key** (`sb_publishable_...`)
   - **Secret key** (`sb_secret_...`). Bu açar gizlidir, heç vaxt frontend-ə qoymayın.

## 2. Vercel-ə deploy

1. Bu qovluğu GitHub repo-ya yükləyin.
2. vercel.com → **Add New → Project** → repo-nu seçin. Framework Preset **Other** və ya **FastAPI** ola bilər, hər ikisi işləyir.
3. Deploy etməzdən əvvəl **Environment Variables** bölməsinə bunları əlavə edin:

| Dəyişən | Dəyər | Məcburi |
|---|---|---|
| `SUPABASE_URL` | `https://xxxx.supabase.co` | bəli |
| `SUPABASE_PUBLISHABLE_KEY` | `sb_publishable_...` | bəli |
| `SUPABASE_SECRET_KEY` | `sb_secret_...` | bəli |
| `ANTHROPIC_API_KEY` | Claude API açarı | xeyr: şəkillərin avtomatik təhlili üçün |
| `ANTHROPIC_MODEL` | default `claude-sonnet-5-5` | xeyr |

> Köhnə Supabase layihəsində yeni açarlar yoxdursa, `SUPABASE_ANON_KEY` və `SUPABASE_SERVICE_ROLE_KEY` adları ilə köhnə açarları da yaza bilərsiniz. Bu adlar da işləyir.

4. **Deploy**. Sonra:
   - `https://<layihə>.vercel.app/` ünvanı istifadəçi tərəfini açır.
   - `https://<layihə>.vercel.app/admin` ünvanı admin panelini açır.

Dəyişənləri sonradan əlavə etsəniz və ya dəyişsəniz, **Redeploy** edin.

CLI ilə də deploy etmək olar: `npm i -g vercel && vercel --prod`. Dəyişənləri `vercel env add` əmri ilə əlavə edin.

## 3. Lokal işə salmaq

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt uvicorn
export SUPABASE_URL=... SUPABASE_PUBLISHABLE_KEY=... SUPABASE_SECRET_KEY=...
python run_local.py
```
İstifadəçi tərəfi http://localhost:8000, admin paneli http://localhost:8000/admin ünvanındadır.

Supabase dəyişənləri olmadan da istifadəçi tərəfi işləyir. Bu halda bildirişlər yadda saxlanılmır, admin paneli isə "Supabase qoşulmayıb" yazır.

## Yoxlama ünvanları
- `/api/health`: `supabase: true/false` göstərir.
- `/data/sensors.json`: sintetik sensor datası (statik fayl).
- `/api/sensors`: sensor siyahısı.
- `/api/announcements`: istifadəçilərə görünən elanlar.

## Qeydlər
- Vaxtlar Bakı vaxtı ilə (UTC+4) göstərilir.
- Şəkillər göndərilməzdən əvvəl brauzerdə kiçildilir, çünki Vercel 4.5 MB-dan böyük sorğunu qəbul etmir.
- `/api/report` ictimai endpoint-dir. Real istifadədə spam-a qarşı limit (məs. Vercel Firewall rate limit) əlavə etmək tövsiyə olunur.

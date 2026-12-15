# AquaGuard AI

Şəhər su şəbəkəsi üçün sızma/daşqın monitorinqi.

| Tərəf | Ünvan | Nə edir |
|---|---|---|
| **İstifadəçi (vətəndaş)** | `/` | Risk xəritəsi, sensor bildirişləri, şəkil + qeyd + yer ilə problem bildirmək |
| **Admin** | `/admin` | Supabase ilə giriş, vətəndaş bildirişləri (şəkil, AI təhlili, xəritə), status dəyişmək, daxili qeyd, silmək, sensor həyəcanları; yeni bildirişlər canlı gəlir |

## Struktur

```
public/index.html, app.js   → istifadəçi tərəfi
public/admin.html, admin.js → admin paneli (supabase-js, CDN-dən)
public/style.css            → ümumi stillər
api/index.py                → Vercel serverless giriş nöqtəsi
backend/main.py             → FastAPI marşrutları (/api/...)
backend/ai.py, data.py      → IsolationForest + simulyasiya datası
backend/vision.py           → şəkil təhlili (Claude, istəyə görə)
backend/supa.py             → bildirişi Supabase-ə yazır (secret açarla)
supabase/schema.sql         → cədvəllər, RLS, Storage bucket
vercel.json, requirements.txt
run_local.py                → lokal işə salmaq üçün
```

**Təhlükəsizlik modeli:** vətəndaş Supabase-ə birbaşa yazmır. Bildiriş backend-ə gəlir, backend onu secret açarla Supabase-ə yazır. Admin paneli publishable açar və istifadəçi girişi ilə işləyir. RLS yalnız `admin_users` cədvəlində olanlara bildirişləri oxumaq, dəyişmək və şəkilləri görmək icazəsi verir. Şəkillər gizli bucket-də saxlanılır, admin onları 1 saatlıq imzalı linklə görür.

---

## 1. Supabase-i qurmaq

1. [supabase.com](https://supabase.com) → **New project**.
2. **SQL Editor** → `supabase/schema.sql` faylının hamısını yapışdırın → **Run**.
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

## Qeydlər
- Sensor datası simulyasiyadır və hər "soyuq start"da yenidən yaradılır. Vaxtlar Bakı vaxtı ilə (UTC+4) göstərilir.
- Şəkillər göndərilməzdən əvvəl brauzerdə kiçildilir, çünki Vercel 4.5 MB-dan böyük sorğunu qəbul etmir.
- `/api/report` ictimai endpoint-dir. Real istifadədə spam-a qarşı limit (məs. Vercel Firewall rate limit) əlavə etmək tövsiyə olunur.

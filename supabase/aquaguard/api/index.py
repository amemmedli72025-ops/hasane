"""Vercel giriş nöqtəsi: backend/ qovluğundakı FastAPI tətbiqini yükləyir.

Frontend faylları public/ qovluğundadır. Vercel onları adətən özü (CDN-dən) verir;
sorğu buraya gəlib çatsa belə, aşağıdakı ehtiyat marşrutlar səhifələri qaytarır.
Beləliklə layihə həm "Other", həm də "FastAPI" framework rejimində işləyir.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")
sys.path.insert(0, os.path.join(ROOT, "backend"))

from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from main import app  # noqa: E402

if os.path.isdir(PUBLIC):
    @app.get("/admin", include_in_schema=False)
    def admin_page():
        return FileResponse(os.path.join(PUBLIC, "admin.html"))

    # API marşrutlarından sonra: qalan hər şey public/ qovluğundan
    app.mount("/", StaticFiles(directory=PUBLIC, html=True), name="static")

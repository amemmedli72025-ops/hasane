"""Lokal işə salmaq üçün: frontend + backend eyni ünvanda (http://localhost:8000).

    pip install -r requirements.txt uvicorn
    python run_local.py

Supabase üçün əvvəlcə mühit dəyişənlərini təyin edin (README-yə baxın).
"""
import uvicorn

from api.index import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)

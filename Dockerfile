FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DB=/storage/twiggy.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home twiggy && mkdir /storage && chown twiggy /storage
COPY app.py auth.py storage.py commerce.py groups.py agent.py provider.py policy.py support.py support_topics.py index.html developer.html ./
COPY static/ static/
COPY data/ data/
USER twiggy
CMD ["sh","-c","exec python -m uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt requirements-cloud.txt ./
RUN pip install -r requirements-cloud.txt && groupadd -g 10001 careerpilot && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin careerpilot && mkdir /data && chown 10001:10001 /data
COPY app.py workspace.py advanced.py discovery.py workflow.py vault.py forms.py coach.py intelligence.py private_auth.py ./
COPY static ./static
USER 10001:10001
ENV CAREERPILOT_DB=/data/workspace.sqlite3 CAREERPILOT_GOOGLE_REDIRECT=http://127.0.0.1:8001/api/workspace/google/callback
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/api/health',timeout=3).close()"]
CMD ["python","-m","uvicorn","workspace:app","--host","0.0.0.0","--port","8001","--no-access-log","--workers","1","--no-proxy-headers"]

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt requirements-cloud.txt ./
RUN --mount=type=secret,id=build_ca if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; pip install -r requirements-cloud.txt && groupadd -g 10001 careerpilot && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin careerpilot && mkdir /data && chown 10001:10001 /data
COPY app.py workspace.py advanced.py discovery.py workflow.py vault.py forms.py coach.py intelligence.py private_auth.py library_store.py pipeline_page.py public_catalogue.py tenancy.py accounts.py skills.py mailer.py demo.py google_jobs.py resume_draft.py ./
COPY static ./static
RUN chmod 755 /app /app/static && chmod 644 /app/*.py /app/static/*
USER 10001:10001
ENV CAREERPILOT_DB=/data/workspace.sqlite3 CAREERPILOT_GOOGLE_REDIRECT=http://127.0.0.1:8001/api/workspace/google/callback
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/api/health',timeout=3).close()"]
CMD ["python","-m","uvicorn","workspace:app","--host","0.0.0.0","--port","8001","--no-access-log","--workers","1","--no-proxy-headers"]

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && useradd --create-home app && mkdir /state && chown app /state
COPY ska ./ska
COPY data/docs ./data/docs
COPY scripts/entrypoint.sh ./entrypoint.sh
USER app
ENV SKA_KEYS_FILE=/state/keys.json SKA_AUDIT_LOG=/state/audit.jsonl SKA_DOCS_DIR=/app/data/docs
EXPOSE 8000 8001
ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["api"]

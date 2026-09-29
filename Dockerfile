FROM python:3.12-slim
WORKDIR /app
COPY server.py index.html opportunity_catalog.json ./
ENV PORT=4173
ENV DATABASE_PATH=/data/clearpath.db
RUN mkdir -p /data && useradd --create-home --uid 10001 appuser && chown -R appuser:appuser /app /data
USER appuser
EXPOSE 4173
CMD ["python", "server.py"]

FROM python:3.11-slim
WORKDIR /app
COPY src ./src
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 18571
CMD ["python3", "-m", "reachlag", "serve", "--state", "/state/warnings.json", "--host", "0.0.0.0", "--port", "18571"]

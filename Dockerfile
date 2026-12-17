FROM python:3.13-slim
WORKDIR /app
COPY . .
ENV DB_PATH=/data/bots.db PORT=8080
CMD ["python","server.py"]

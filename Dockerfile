FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# firebase-admin-sdk.json은 환경변수로 주입
ENV PORT=10000

CMD ["python", "main.py"]

FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source files
COPY . .

# Expose Render PORT
EXPOSE 8000

ENV PORT=8000
ENV APP_PORT=8001
ENV APP_CMD="python app.py --port 8001"

CMD ["python", "arc.py"]

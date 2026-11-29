FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8080
CMD python -m uvicorn ops_assist.main:create_app --factory --host ${SERVICE_HOST} --port ${PORT}


FROM python:3.12-slim

WORKDIR /app
COPY . .

EXPOSE 8080
ENV HOST=0.0.0.0
ENV PORT=8080

CMD ["python", "app.py"]

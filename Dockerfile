FROM python:3.11-slim
WORKDIR /review
ENV PYTHONPATH=/review/src PYTHONDONTWRITEBYTECODE=1
COPY . .
EXPOSE 8073
CMD ["python3", "-m", "blindrank", "--docket", "/docket/review.sqlite", "serve", "--bind", "0.0.0.0"]

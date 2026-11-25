FROM python:3.12-slim
WORKDIR /app
COPY monitoring/ monitoring/
COPY data/ data/
RUN useradd --uid 10001 --create-home monitor && mkdir /app/results && chown monitor:monitor /app/results
USER monitor
CMD ["python", "-m", "monitoring", "--input", "data/demo.json"]

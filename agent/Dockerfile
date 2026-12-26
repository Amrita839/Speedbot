# Container for LiveKit Cloud agent hosting (`lk agent create`) or any Docker host.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
# Downloads the Silero voice-activity model at build time so calls start fast.
RUN python agent.py download-files
CMD ["python", "agent.py", "start"]

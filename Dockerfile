# Official Higgsfield and OpenAI Codex CLIs, pinned. Only their binaries go into the final image.
FROM node:22-slim AS cli
RUN npm install -g @higgsfield/cli@1.2.2 && cp "$(npm root -g)/@higgsfield/cli/vendor/hf" /hf
RUN npm install -g @openai/codex@0.178.0 && cp "$(find "$(npm root -g)/@openai" -type f -path '*/bin/codex' -size +5M | head -1)" /codex && /codex --version

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=cli /hf /usr/local/bin/higgsfield
COPY --from=cli /codex /usr/local/bin/codex
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY tools/pc_runner tools/pc_runner
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
CMD ["python", "-m", "app.main"]

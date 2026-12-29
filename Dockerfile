# syntax=docker/dockerfile:1
#
# Imaginea vedit: site (React, construit) + API FastAPI + toolkit (ffmpeg, OpenCV).
#
#   docker build -t vedit .
#   docker build -t vedit --build-arg INSTALL_WHISPER=1 .                        # + transcriere locală
#   docker build -t vedit --build-arg INSTALL_WHISPER=1 --build-arg INSTALL_DIARIZE=1 .   # + pyannote (torch CPU, imagine mare)
#   docker build -t vedit --build-arg INSTALL_CRAFT=0 .                         # fără EffectCraft/FilmCraft (-130 MB)
#
# Datele (proiecte, SQLite, cache de modele) stau în volumul /data.

ARG PYTHON_VERSION=3.12

# ---------------------------------------------------------------- 1. frontend
FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# ---------------------------------------------------------------- 2. dependențe Python (într-un venv)
FROM python:${PYTHON_VERSION}-slim AS py
ARG INSTALL_WHISPER=0
ARG INSTALL_DIARIZE=0
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /src
# Întâi doar metadatele, ca stratul cu dependențe să rămână în cache când se schimbă doar codul.
# Pentru diarize instalăm întâi torch doar pentru CPU (de câteva ori mai mic decât varianta CUDA implicită).
COPY pyproject.toml README.md ./
RUN set -eux; \
    extras="server,reframe,tts"; \
    if [ "$INSTALL_WHISPER" = "1" ]; then extras="$extras,whisper"; fi; \
    if [ "$INSTALL_DIARIZE" = "1" ]; then \
        pip install --index-url https://download.pytorch.org/whl/cpu torch torchaudio; \
        extras="$extras,diarize"; \
    fi; \
    mkdir -p vedit && touch vedit/__init__.py; \
    pip install ".[${extras}]"; \
    pip uninstall -y vedit
COPY vedit/ ./vedit/
RUN pip install --no-deps . && rm -rf /src

# ---------------------------------------------------------------- 3. EffectCraft + FilmCraft (doar CLI-urile)
# effectcraft-cli randează blocurile ae_* (fără ecran, fără GPU, doar libc); filmcraft-cli face montaj.fcproj
# din pachetul de predare (handoff_export). Versiunile sunt cele testate în tests/test_effectcraft.py și
# tests/test_handoff.py; SHA256 din SHA256SUMS.txt al fiecărui release (github.com/storytold).
FROM debian:bookworm-slim AS craft
ARG INSTALL_CRAFT=1
ARG EFFECTCRAFT_VERSION=0.13.0
ARG EFFECTCRAFT_SHA256=cb9c007f80802549f11efcf1e030c56c2a44ab11870a588850355dadfa5ab18c
ARG FILMCRAFT_VERSION=0.10.0
ARG FILMCRAFT_SHA256=95d7a1afcb9e2021d3371a011700af6ce2ffe1af0e1cfe99c6fb98b3aa320f80
RUN set -eux; mkdir -p /opt/craft/bin /opt/craft/licenses; \
    if [ "$INSTALL_CRAFT" = "1" ]; then \
        apt-get update; apt-get install -y --no-install-recommends ca-certificates curl; \
        for x in "effectcraft $EFFECTCRAFT_VERSION $EFFECTCRAFT_SHA256" "filmcraft $FILMCRAFT_VERSION $FILMCRAFT_SHA256"; do \
            set -- $x; f="$1-$2-linux-x86_64"; \
            curl -fsSL -o /tmp/$f.tar.gz "https://github.com/storytold/$1/releases/download/v$2/$f.tar.gz"; \
            echo "$3  /tmp/$f.tar.gz" | sha256sum -c -; \
            tar -xzf /tmp/$f.tar.gz -C /tmp; \
            install -m 0755 /tmp/$f/bin/$1-cli /opt/craft/bin/; \
            cp -r /tmp/$f/share/doc/$1 /opt/craft/licenses/; \
        done; \
        rm -rf /tmp/* /var/lib/apt/lists/*; \
    fi

# ---------------------------------------------------------------- 4. runtime
FROM python:${PYTHON_VERSION}-slim AS runtime
# ffmpeg din Debian are libass (subtitrări) și libx264; fonturile DejaVu pentru diacritice în fallback;
# chromium randează blocurile de motion (vedit/motion), fără rețea, cu fundal transparent.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core chromium \
 && rm -rf /var/lib/apt/lists/*
ENV VEDIT_CHROME=/usr/bin/chromium VEDIT_CHROME_NO_SANDBOX=1 VEDIT_SFX_DIR=/data/sfx VEDIT_MUSIC_DIR=/data/music

RUN groupadd --gid 1000 vedit \
 && useradd --uid 1000 --gid vedit --home-dir /home/vedit --create-home --shell /usr/sbin/nologin vedit \
 && mkdir -p /data/projects /data/cache \
 && chown -R vedit:vedit /data

COPY --from=py /opt/venv /opt/venv
COPY --from=craft /opt/craft /opt/craft
COPY skills/ /app/skills/
COPY --from=web /web/dist /app/web/dist

ENV PATH=/opt/venv/bin:/opt/craft/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    VEDIT_HOST=0.0.0.0 \
    VEDIT_PORT=8000 \
    VEDIT_HOME=/data/projects \
    VEDIT_WEB_DIST=/app/web/dist \
    VEDIT_SKILLS_DIR=/app/skills \
    XDG_CACHE_HOME=/data/cache \
    HF_HOME=/data/cache/huggingface

WORKDIR /app
USER vedit
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

CMD ["vedit-server"]

# Yerleşik dört ajanın sabit sürümlü imajı. Kendi imajını kullanan deney buna bağlı değildir.
# Kur: docker build --tag evalcore-agents images/agents
FROM node:22-bookworm-slim

ARG CLAUDE_VERSION=2.1.358
ARG CODEX_VERSION=0.180.0
ARG GEMINI_VERSION=0.74.1
ARG AGY_VERSION=1.6.4-4620199824064512
ARG AGY_SHA512_ARM64=4ccca64dd7eb8aafcc0513350f4d7f3b46c71c2a71751eca329a0c492b4c59fe627d9e741786dcba0fb02c70143747392eb1380573ce0629690868afee409265
ARG AGY_SHA512_X64=ec5844c3130cd78b9ccdb10ec9bf6f6ec960933b4cc3efe7c23c6a80b4635591d2a4b3cc9d8e25c5afe0b60adddca3452cbea67112bade42f09240ad5e1d3272

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates curl git python3 ripgrep \
    && rm -rf /var/lib/apt/lists/*

RUN npm install --global --no-fund --no-audit \
        "@anthropic-ai/claude-code@${CLAUDE_VERSION}" \
        "@openai/codex@${CODEX_VERSION}" \
        "@google/gemini-cli@${GEMINI_VERSION}" \
    && npm cache clean --force

# Adres ve özet, resmî kurulum betiğinin (antigravity.google/cli/install.sh) okuduğu listeden.
RUN set -eu; \
    case "$(uname -m)" in \
        aarch64) folder=linux-arm; file=cli_linux_arm64; sum="$AGY_SHA512_ARM64" ;; \
        x86_64) folder=linux-x64; file=cli_linux_x64; sum="$AGY_SHA512_X64" ;; \
        *) echo "desteklenmeyen işlemci: $(uname -m)" >&2; exit 1 ;; \
    esac; \
    curl -fsSL -o /tmp/agy.tar.gz "https://storage.googleapis.com/antigravity-public/antigravity-cli/${AGY_VERSION}/${folder}/${file}.tar.gz"; \
    echo "${sum}  /tmp/agy.tar.gz" | sha512sum --check --quiet; \
    tar -xzf /tmp/agy.tar.gz -C /tmp antigravity; \
    install -m 0755 /tmp/antigravity /usr/local/bin/agy; \
    rm /tmp/agy.tar.gz /tmp/antigravity

# Deney sürerken sürüm değişmesin.
ENV DISABLE_AUTOUPDATER=1 AGY_CLI_DISABLE_AUTO_UPDATE=true

# OpenCode sandbox image.
#
# The only host path this container ever sees is the project directory, mounted
# by the launcher at its real host path so OpenCode keys sessions by folder like
# the native binary does. Everything else (home outside the session volume,
# other projects, dotfiles, SSH keys) is not mounted.

FROM debian:bookworm-slim

ARG OPENCODE_VERSION=2.1.4
ARG DEBIAN_FRONTEND=noninteractive

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    SHELL=/bin/bash \
    PATH=/opt/conda/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    OPENCODE_DISABLE_AUTOUPDATE=1 \
    XDG_CONFIG_HOME=/home/oc/.config \
    XDG_DATA_HOME=/home/oc/.local/share \
    XDG_STATE_HOME=/home/oc/.local/state \
    XDG_CACHE_HOME=/home/oc/.cache

# ---------------------------------------------------------------------------
# System tooling
# ---------------------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash ca-certificates curl git ripgrep fd-find jq less unzip zip tar \
      gzip xz-utils tree make build-essential pkg-config procps rsync \
      openssh-client sqlite3 gnupg tmux vim-tiny \
      libpq-dev libjpeg-dev zlib1g-dev libssl-dev libffi-dev libbz2-dev \
      liblzma-dev libreadline-dev \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# Miniconda (conda-forge only: no Anaconda default-channel package licensing)
# ---------------------------------------------------------------------------
RUN curl -fsSL \
      "https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-$(uname -m).sh" \
      -o /tmp/miniconda.sh \
 && bash /tmp/miniconda.sh -b -p /opt/conda \
 && printf 'channels:\n  - conda-forge\nchannel_priority: strict\n' > /opt/conda/.condarc \
 && /opt/conda/bin/conda clean -afy \
 && rm -f /tmp/miniconda.sh

COPY environment.yml /tmp/environment.yml
RUN conda env create -n sandbox -f /tmp/environment.yml \
 && conda clean -afy \
 && rm -f /tmp/environment.yml

ENV PATH=/opt/conda/envs/sandbox/bin:/opt/conda/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    CONDA_DEFAULT_ENV=sandbox

RUN printf '%s\n' 'source /opt/conda/etc/profile.d/conda.sh' 'conda activate sandbox' >> /etc/bash.bashrc

# ---------------------------------------------------------------------------
# Node 22 (npm, pnpm, yarn via corepack)
# ---------------------------------------------------------------------------
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && npm install -g corepack --silent \
 && corepack enable \
 && npm cache clean --force \
 && rm -rf /var/lib/apt/lists/*

# uv for per-project Python environments
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh \
 && uv --version

# ---------------------------------------------------------------------------
# OpenCode V2, pinned. Updates happen by rebuilding, never at runtime.
# ---------------------------------------------------------------------------
RUN mkdir -p /opt/oc-install \
 && curl -fsSL https://opencode.ai/v2/install \
      | HOME=/opt/oc-install bash -s -- --version "${OPENCODE_VERSION}" --no-modify-path \
 && install -m 0755 /opt/oc-install/.opencode/bin/opencode /usr/local/bin/opencode \
 && rm -rf /opt/oc-install

# ---------------------------------------------------------------------------
# Sandbox user and mount points
# ---------------------------------------------------------------------------
RUN useradd --create-home --uid 1000 --shell /bin/bash oc \
 && mkdir -p /home/oc/.config /home/oc/.local/share \
 && chown -R oc:oc /home/oc

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
COPY container-notes.md /opt/opencode_docker/container-notes.md
COPY merge-config.py /opt/opencode_docker/merge-config.py
RUN chmod 0755 /usr/local/bin/entrypoint.sh

USER oc
WORKDIR /home/oc

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["opencode"]

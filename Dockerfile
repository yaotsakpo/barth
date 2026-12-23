# The public try-it site: `barth serve --sandbox`. Each visitor gets a throwaway Barth with a
# preset policy, deleted after 30 minutes idle. Not meant for real children's use.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git nodejs ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# CPU-only PyTorch: the mind is tiny, and the default wheel would pull in GPU libraries
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml README.md ./
COPY barth ./barth
RUN pip install --no-cache-dir .

# inbin-gate, pinned, fetched once into the image (it needs only Node's built-in modules)
ENV BARTH_HOME=/app/.barth
RUN python -c "from barth.gate import check; print(check())"
ENV INBIN_GATE_DIR=/app/.barth/vendor/inbin-gate

RUN useradd --create-home barth && chown -R barth /app
USER barth
ENV PORT=8000 PYTHONWARNINGS=ignore PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh", "-c", "barth serve --sandbox --host 0.0.0.0 --port ${PORT}"]

# pvvigil: firmware simulator, analysis and the full code/00-05 pipeline.
#
# Contains everything the pipeline needs: Python with numpy, pandas,
# matplotlib and pytest; ngspice for the front-end validation (01); and
# Node.js with the npm package docx for the report (05).
#
#   docker build -t pvvigil .
#   docker run --rm pvvigil            # tests, then the whole pipeline
#
# ./run-docker.sh wraps these commands and can write outputs back into the
# repository.

FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ngspice nodejs npm \
 && rm -rf /var/lib/apt/lists/*

COPY docker/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# 05_report.js does require("docx"); install it outside /app so that a
# bind-mounted checkout does not hide it.
RUN mkdir -p /opt/node && cd /opt/node \
 && npm install --no-audit --no-fund --silent docx@9.21.0 \
 && npm cache clean --force
ENV NODE_PATH=/opt/node/node_modules

# Matplotlib needs a writable config dir when the container runs as the
# host user (see run-docker.sh). PYTHONPATH makes `import pvvigil` and
# `import pvvigil_analysis` work in a shell or a one-off command.
ENV MPLCONFIGDIR=/tmp/matplotlib \
    PYTHONPATH=/app/firmware:/app/analysis \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY . /app
RUN chmod +x /app/docker/entrypoint.sh

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["all"]

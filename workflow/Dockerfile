FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-21-jre-headless bash procps && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /opt/requirements.txt
RUN pip install --no-cache-dir -r /opt/requirements.txt
COPY .runtime/tools/nextflow /usr/local/bin/nextflow
RUN echo 'c6e54be98b86b67d9f4fe994c2d87748d2de3c70bbcac2e594dd9ccdc78fb72b  /usr/local/bin/nextflow' | sha256sum -c - && chmod 755 /usr/local/bin/nextflow
ENV NXF_OFFLINE=true NXF_DISABLE_CHECK_LATEST=true NXF_OPTS="-Xms64m -Xmx384m -XX:ActiveProcessorCount=2" OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 NUMEXPR_NUM_THREADS=2 PYTHONPATH=/workspace
WORKDIR /run
ENTRYPOINT ["nextflow"]

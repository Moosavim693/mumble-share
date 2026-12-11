# Ice 3.7 from Ubuntu apt: Murmur's slice needs Ice 3.7 (3.8 dropped SliceChecksumDict),
# and PyPI has no Linux wheels for zeroc-ice.
FROM ubuntu:24.04

ARG MUMBLE_SLICE_REF=v1.5.939

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-zeroc-ice zeroc-ice-slice ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN python3 -m venv --system-site-packages /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

RUN curl -fsSL -o MumbleServer.ice \
    "https://raw.githubusercontent.com/mumble-voip/mumble/${MUMBLE_SLICE_REF}/src/murmur/MumbleServer.ice"

COPY app.py murmur.py ./

USER nobody
EXPOSE 8000
CMD ["/venv/bin/uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

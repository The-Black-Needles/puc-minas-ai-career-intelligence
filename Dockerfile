FROM prefecthq/prefect:3.7.6-python3.12@sha256:1ad8e51f8cdbf49bf0f4fdea2f9d59cd96c20b9d689de55d1eb03e3ffbb3f894
WORKDIR /opt/aici
ENV PYTHONPATH=/opt/aici PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir --no-deps -r requirements.lock && python -c "import prefect,asyncpg,platform; assert (prefect.__version__,asyncpg.__version__,platform.python_version())==('3.7.6','0.31.0','3.12.13')"
COPY aici/ aici/
COPY db/ db/
COPY data/ data/
RUN python -c "import aici.flow; import aici.demo"

FROM python:3.11-slim
WORKDIR /app
# Todo se instala al construir: la imagen no descarga nada al ejecutarse
ENV PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 MPLBACKEND=Agg
COPY requirements-torch.txt requirements.txt ./
# PyTorch para CPU desde su índice oficial, luego lo demás
RUN pip install --no-cache-dir -r requirements-torch.txt \
 && pip install --no-cache-dir -r requirements.txt
COPY *.py pytest.ini ./
COPY resultados/ resultados/
COPY modelos_entrenados/ modelos_entrenados/
COPY tests/ tests/
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]

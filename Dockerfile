FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY mod/townwhisper_invitation_text.py mod/townwhisper_slice.py mod/
COPY tools/run_server.py tools/run_server.py
COPY db db
COPY ui/phone ui/phone
CMD ["python", "-m", "tools.run_server"]

FROM python:3.12-slim
WORKDIR /service
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY next_control ./next_control
EXPOSE 8022
CMD ["uvicorn", "next_control.app:app", "--host", "0.0.0.0", "--port", "8022"]

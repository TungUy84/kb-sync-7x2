FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY scraper.py store.py ask.py main.py ./

RUN printf '#!/bin/sh\ncase "$1" in\n  *.py) exec python -u "$@" ;;\n  "") exec python -u main.py ;;\n  *) exec "$@" ;;\nesac\n' > /entrypoint.sh \
    && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["main.py"]

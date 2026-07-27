web: gunicorn run:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120
worker: celery -A app.tasks worker --loglevel=info --pool=solo

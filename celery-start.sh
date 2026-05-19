#!/bin/bash
python -m celery -A app.tasks worker --loglevel=info --pool=solo

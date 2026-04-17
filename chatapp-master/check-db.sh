#!/bin/bash
# Script to check and restart database if it's down

cd /home/chatapp/public_html

# Check if database container is running
if ! docker compose ps db | grep -q "Up.*healthy"; then
    echo "$(date): Database container is not running or not healthy. Restarting..."
    docker compose up -d db
    sleep 10
    docker compose restart app
    echo "$(date): Database and app restarted"
else
    echo "$(date): Database is running and healthy"
fi


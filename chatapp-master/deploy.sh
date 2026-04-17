#!/bin/bash

echo "Stopping old containers..."
docker compose -p chatapp down

echo "Building and starting new containers..."
#docker compose -p drivergo down
docker compose -p chatapp up --build -d

echo "Code Deployed Successfully!"


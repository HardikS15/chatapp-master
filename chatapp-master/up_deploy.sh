#!/bin/bash

echo "Building and starting new containers..."
docker compose -p chatapp up --build -d

echo "Code Deployed Successfully!"


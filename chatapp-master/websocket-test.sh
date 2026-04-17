#!/bin/bash
# Quick test script for WebSocket connection

echo "Testing WebSocket connections..."
echo ""

# Test direct port access
echo "1. Testing direct port access (should work):"
echo "   ws://163.61.38.78:8800/ws?token=YOUR_TOKEN"
echo ""

# Test domain access
echo "2. Testing domain access (may not work due to Apache limitations):"
echo "   wss://chatapp.webspidy.in/ws?token=YOUR_TOKEN"
echo ""

# Check if app is running
echo "3. Checking application status:"
docker compose -p chatapp ps | grep chatapp-app
echo ""

# Check recent logs
echo "4. Recent WebSocket connection attempts:"
docker compose -p chatapp logs app --tail 5 | grep -E "(ws|WebSocket|404)" || echo "   No recent WebSocket attempts"
echo ""

echo "=========================================="
echo "RECOMMENDATION:"
echo "Use direct port access for reliable WebSocket:"
echo "  ws://163.61.38.78:8800/ws?token=YOUR_TOKEN"
echo "=========================================="


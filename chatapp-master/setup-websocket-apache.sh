#!/bin/bash
# Script to help configure Apache for WebSocket support

echo "=========================================="
echo "WebSocket Apache Configuration Helper"
echo "=========================================="
echo ""

# Check if running as root or with sudo
if [ "$EUID" -ne 0 ]; then 
    echo "⚠️  This script needs sudo/root access"
    echo "Run with: sudo bash setup-websocket-apache.sh"
    exit 1
fi

echo "Step 1: Checking Apache modules..."
echo "-----------------------------------"

# Check for required modules
modules=("proxy" "proxy_http" "proxy_wstunnel" "rewrite" "headers")
missing_modules=()

for module in "${modules[@]}"; do
    if apache2ctl -M 2>/dev/null | grep -q "$module" || httpd -M 2>/dev/null | grep -q "$module"; then
        echo "✅ $module is enabled"
    else
        echo "❌ $module is NOT enabled"
        missing_modules+=("$module")
    fi
done

if [ ${#missing_modules[@]} -gt 0 ]; then
    echo ""
    echo "⚠️  Missing modules detected. For cPanel servers, modules are usually managed via WHM."
    echo "   Contact your hosting provider or use WHM to enable:"
    for mod in "${missing_modules[@]}"; do
        echo "   - $mod"
    done
fi

echo ""
echo "Step 2: Configuration file location"
echo "-----------------------------------"
echo "For cPanel, add WebSocket config to:"
echo "  /usr/local/apache/conf/userdata/std/2/webspidy/chatapp.webspidy.in.conf"
echo ""
echo "Or use cPanel → Apache Configuration → Include Editor"
echo ""

echo "Step 3: Configuration content"
echo "-----------------------------------"
echo "See: cpanel-websocket-config.txt for the configuration to add"
echo ""

echo "Step 4: After adding configuration"
echo "-----------------------------------"
echo "Rebuild Apache config:"
echo "  sudo /usr/local/cpanel/scripts/rebuildhttpdconf"
echo "  sudo /usr/local/cpanel/scripts/restartsrv_httpd"
echo ""

echo "=========================================="
echo "Quick Test (Direct Port Access)"
echo "=========================================="
echo "While configuring Apache, you can test WebSocket directly:"
echo "  ws://163.61.38.78:8800/ws?token=YOUR_TOKEN"
echo ""

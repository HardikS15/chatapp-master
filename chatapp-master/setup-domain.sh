#!/bin/bash

# Script to set up chatapp.webspidy.in domain
# This script helps configure the domain to point to the FastAPI application

DOMAIN="chatapp.webspidy.in"
APP_PORT="8800"

echo "Setting up domain: $DOMAIN"
echo "=================================="

# Check if domain DNS is configured
echo "1. Checking DNS configuration..."
if dig +short $DOMAIN | grep -q .; then
    echo "   ✓ DNS is configured"
    dig +short $DOMAIN
else
    echo "   ✗ DNS not configured. Please add A record pointing to this server's IP"
    echo "   You can find your server IP with: curl ifconfig.me"
fi

# Check if app is running
echo ""
echo "2. Checking application status..."
if curl -s http://localhost:$APP_PORT/health > /dev/null; then
    echo "   ✓ Application is running on port $APP_PORT"
else
    echo "   ✗ Application is not running. Start it with: docker compose up -d"
    exit 1
fi

# Setup SSL with certbot
echo ""
echo "3. Setting up SSL certificate..."
if [ -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]; then
    echo "   ✓ SSL certificate already exists"
else
    echo "   Setting up SSL certificate with certbot..."
    certbot certonly --standalone -d $DOMAIN --non-interactive --agree-tos --email admin@webspidy.in || {
        echo "   ⚠ Could not automatically set up SSL. Please run manually:"
        echo "   certbot certonly --standalone -d $DOMAIN"
    }
fi

# Instructions for web server configuration
echo ""
echo "4. Web Server Configuration"
echo "=================================="
echo ""
echo "Option A: If using Apache, add this to your Apache config:"
echo "  Include /home/chatapp/public_html/nginx/apache-vhost.conf"
echo ""
echo "Option B: If using Nginx on the host, create a config file:"
echo "  /etc/nginx/sites-available/chatapp.webspidy.in"
echo "  Then symlink: ln -s /etc/nginx/sites-available/chatapp.webspidy.in /etc/nginx/sites-enabled/"
echo ""
echo "Option C: Use cPanel to add the domain and point it to this directory"
echo ""
echo "After configuration, test with:"
echo "  curl http://$DOMAIN/health"
echo ""


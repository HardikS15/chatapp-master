# WebSocket Connection Fix

## Problem
WebSocket connections through the domain (`chatapp.webspidy.in`) are returning 404 because Apache's `.htaccess` file cannot properly handle WebSocket upgrades.

## Solutions

### Solution 1: Direct Port Access (Quick Fix - Works Immediately)

Access WebSocket directly on port 8800:

**WebSocket URL:**
```
ws://YOUR_SERVER_IP:8800/ws?token=YOUR_JWT_TOKEN
```

**To find your server IP:**
```bash
curl ifconfig.me
```

**Or use the domain IP directly:**
```
ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**Note:** Make sure port 8800 is open in your firewall.

### Solution 2: Configure Apache for WebSocket (Recommended for Production)

Apache needs `mod_proxy_wstunnel` to properly handle WebSocket upgrades.

#### Step 1: Enable Required Apache Modules

If you have SSH access:
```bash
sudo a2enmod proxy
sudo a2enmod proxy_http
sudo a2enmod proxy_wstunnel
sudo a2enmod rewrite
sudo a2enmod headers
sudo systemctl reload apache2
```

#### Step 2: Configure Apache Virtual Host

**Option A: If you have cPanel/WHM access:**
1. Go to cPanel → Apache Configuration
2. Add the WebSocket proxy configuration for `chatapp.webspidy.in`
3. Use the configuration from `apache-websocket.conf`

**Option B: If you have direct Apache access:**
1. Copy the configuration:
   ```bash
   sudo cp /home/chatapp/public_html/apache-websocket.conf /etc/apache2/sites-available/chatapp-webspidy-in.conf
   ```
2. Enable the site:
   ```bash
   sudo a2ensite chatapp-webspidy-in.conf
   sudo systemctl reload apache2
   ```

**Option C: Add to existing vhost (if domain is already configured):**
Add these lines to your existing Apache vhost configuration:
```apache
# WebSocket support
ProxyPass /ws ws://localhost:8800/ws
ProxyPassReverse /ws ws://localhost:8800/ws

RewriteEngine On
RewriteCond %{HTTP:Upgrade} websocket [NC]
RewriteCond %{HTTP:Connection} upgrade [NC]
RewriteRule /ws(.*) ws://localhost:8800/ws$1 [P,L]
```

### Solution 3: Use Nginx Instead of Apache (If Possible)

Nginx has better WebSocket support. If you can use Nginx:

```nginx
server {
    listen 80;
    server_name chatapp.webspidy.in;

    location /ws {
        proxy_pass http://localhost:8800;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
        proxy_pass http://localhost:8800;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Testing

### Test Direct Port Access:
```bash
# In Postman or WebSocket client:
ws://163.61.38.78:8800/ws?token=YOUR_TOKEN
```

### Test Domain Access (after Apache configuration):
```bash
# HTTP:
ws://chatapp.webspidy.in/ws?token=YOUR_TOKEN

# HTTPS (after SSL):
wss://chatapp.webspidy.in/ws?token=YOUR_TOKEN
```

## Current Status

- ✅ WebSocket route is registered in FastAPI (`/ws`)
- ✅ Application is running on port 8800
- ❌ Apache proxy is not configured for WebSocket upgrades
- ✅ Direct port access works (if firewall allows)

## Quick Test Command

Test WebSocket directly:
```bash
# Install wscat if needed: npm install -g wscat
wscat -c "ws://localhost:8800/ws?token=YOUR_TOKEN"
```

Or use curl to test the endpoint:
```bash
curl -i -N -H "Connection: Upgrade" -H "Upgrade: websocket" -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: test" "http://localhost:8800/ws?token=YOUR_TOKEN"
```

## Recommended Approach

For immediate testing: **Use Solution 1 (Direct Port Access)**

For production: **Use Solution 2 (Configure Apache with mod_proxy_wstunnel)**


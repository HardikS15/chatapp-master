# WebSocket Final Solution

## The Problem

Apache is **converting WebSocket upgrade requests into regular HTTP GET requests**. This is why you're getting 404 errors - FastAPI only has a WebSocket route (`/ws`), not an HTTP GET route.

**Evidence from logs:**
```
"GET /ws?... HTTP/1.1" 404 Not Found
```

The request has WebSocket headers (`Upgrade: websocket`, `Connection: Upgrade`), but Apache is not properly forwarding them as a WebSocket upgrade.

## Why This Happens

Apache's `.htaccess` file **cannot properly handle WebSocket upgrades**. It requires:
1. `mod_proxy_wstunnel` module (must be enabled in Apache)
2. `ProxyPass` directive (cannot be used in `.htaccess`, only in vhost config)
3. Proper WebSocket upgrade handling

## Solutions

### ✅ Solution 1: Use Direct Port Access (WORKS NOW)

**This bypasses Apache completely and works immediately:**

```
ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**Or for HTTPS (if you have SSL on port 8800):**
```
wss://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**In Postman:**
1. Create new WebSocket request
2. URL: `ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN`
3. Click Connect

**This should work immediately!**

---

### Solution 2: Configure Apache vhost (Requires cPanel/WHM Access)

Apache needs to be configured at the vhost level (not `.htaccess`).

#### Step 1: Enable mod_proxy_wstunnel

**Via WHM:**
1. Log into WHM
2. Go to "Service Configuration" → "Apache Configuration" → "Apache Modules"
3. Enable: `proxy_wstunnel`
4. Save and restart Apache

#### Step 2: Add WebSocket Configuration

**Via cPanel Include Editor:**
1. Log into cPanel
2. Go to "Apache Configuration" → "Include Editor"
3. Select "Pre Virtual Host Include" or "Post Virtual Host Include"
4. Add this configuration:

```apache
<If "%{HTTP_HOST} == 'chatapp.webspidy.in'">
    # WebSocket proxy - MUST be before other ProxyPass rules
    ProxyPass /ws ws://localhost:8800/ws
    ProxyPassReverse /ws ws://localhost:8800/ws
    
    # WebSocket upgrade handling
    RewriteEngine On
    RewriteCond %{HTTP:Upgrade} =websocket [NC]
    RewriteCond %{HTTP:Connection} =upgrade [NC]
    RewriteRule ^/ws(.*) ws://localhost:8800/ws$1 [P,L]
</If>
```

5. Save - Apache will reload automatically

**Via SSH (if you have root access):**
```bash
# Edit the vhost include file
sudo nano /usr/local/apache/conf/userdata/std/2/webspidy/chatapp.webspidy.in.conf

# Add the configuration above

# Rebuild and restart Apache
sudo /usr/local/cpanel/scripts/rebuildhttpdconf
sudo /usr/local/cpanel/scripts/restartsrv_httpd
```

#### Step 3: Test

After configuration:
```
wss://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
```

---

## Why Direct Port Works

When you use `ws://163.61.38.78:8800/ws`, you're connecting **directly** to the FastAPI application, bypassing Apache completely. This works because:

1. ✅ Port 8800 is exposed by Docker
2. ✅ FastAPI WebSocket endpoint is properly configured
3. ✅ No Apache proxy interference
4. ✅ WebSocket upgrade happens directly

## Testing Direct Port Access

### In Postman:
```
ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

### In JavaScript:
```javascript
const ws = new WebSocket('ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN');
```

### Using wscat (command line):
```bash
npm install -g wscat
wscat -c "ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN"
```

## Firewall Check

If direct port access doesn't work, check if port 8800 is open:

```bash
# From your local machine
telnet 163.61.38.78 8800

# Or
nc -zv 163.61.38.78 8800
```

If it's blocked, you may need to:
1. Open port 8800 in your server firewall
2. Or configure Apache properly (Solution 2)

## Current Status

- ✅ WebSocket route exists: `/ws`
- ✅ FastAPI application running on port 8800
- ✅ Direct port access should work
- ❌ Apache proxy not configured for WebSocket
- ⚠️ Domain access requires Apache configuration

## Recommendation

**For immediate use:** Use direct port access (`ws://163.61.38.78:8800/ws?token=...`)

**For production:** Configure Apache vhost via cPanel/WHM (Solution 2)

## Troubleshooting

### Still getting 404 on direct port?

1. Check if app is running: `docker compose -p chatapp ps`
2. Check app logs: `docker compose -p chatapp logs app`
3. Test locally: `ws://localhost:8800/ws?token=...` (from server)
4. Check firewall: Port 8800 must be open

### Getting connection refused?

- Firewall is blocking port 8800
- Docker port mapping issue
- Check: `docker compose -p chatapp ps` (should show `0.0.0.0:8800->8800/tcp`)

### Getting authentication errors?

- Token might be expired - get a new one from `/otpVerify`
- Check token format - should be a valid JWT
- Check logs: `docker compose -p chatapp logs app | grep -i websocket`


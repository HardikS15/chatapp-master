# WebSocket Fix for cPanel Server

## Problem
WebSocket connections via `https://chatapp.webspidy.in/ws` return 404 because Apache's `.htaccess` cannot properly handle WebSocket upgrades.

## Root Cause
- `.htaccess` RewriteRule with `[P]` flag doesn't properly upgrade HTTP to WebSocket
- Requires `mod_proxy_wstunnel` with `ProxyPass` directive
- `ProxyPass` cannot be used in `.htaccess` - must be in Apache vhost configuration

## Solution Options

### ✅ Solution 1: Direct Port Access (Works Immediately - Use This Now)

**Use this URL in Postman or your client:**
```
wss://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**Or for HTTP:**
```
ws://163.61.38.78:8800/ws?token=YOUR_JWT_TOKEN
```

**Note:** Make sure port 8800 is open in your firewall.

---

### Solution 2: Configure Apache vhost via cPanel (For Production)

#### Step 1: Enable mod_proxy_wstunnel

**Via WHM (if you have access):**
1. Log into WHM
2. Go to "Service Configuration" → "Apache Configuration" → "Apache Modules"
3. Enable: `proxy_wstunnel`
4. Save and restart Apache

**Via SSH (if you have root access):**
```bash
# Check if module exists
apache2ctl -M | grep proxy_wstunnel

# If not enabled, it needs to be enabled via WHM or cPanel
# cPanel manages modules differently - use WHM interface
```

#### Step 2: Add WebSocket Configuration

**Option A: Via cPanel Include Editor (Recommended)**

1. Log into **cPanel**
2. Go to **"Apache Configuration"** → **"Include Editor"**
3. Select **"Pre Virtual Host Include"** or **"Post Virtual Host Include"**
4. Add this configuration:

```apache
# WebSocket support for chatapp.webspidy.in
<If "%{HTTP_HOST} == 'chatapp.webspidy.in'">
    # WebSocket proxy
    ProxyPass /ws ws://localhost:8800/ws
    ProxyPassReverse /ws ws://localhost:8800/ws
    
    # WebSocket upgrade handling
    RewriteEngine On
    RewriteCond %{HTTP:Upgrade} =websocket [NC]
    RewriteCond %{HTTP:Connection} =upgrade [NC]
    RewriteRule ^/ws(.*) ws://localhost:8800/ws$1 [P,L]
</If>
```

5. Click **"Save"** - Apache will reload automatically

**Option B: Via WHM Apache Configuration**

1. Log into **WHM**
2. Go to **"Service Configuration"** → **"Apache Configuration"** → **"Include Editor"**
3. Add the configuration above
4. Save and restart Apache

**Option C: Via SSH (Advanced)**

1. Create/edit the vhost include file:
```bash
sudo nano /usr/local/apache/conf/userdata/std/2/webspidy/chatapp.webspidy.in.conf
```

2. Add the configuration from `cpanel-websocket-config.txt`

3. Rebuild and restart Apache:
```bash
sudo /usr/local/cpanel/scripts/rebuildhttpdconf
sudo /usr/local/cpanel/scripts/restartsrv_httpd
```

#### Step 3: Test

After configuration, test with:
```
wss://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
```

---

## Quick Reference

### Working URLs (Use These Now)

**Direct Port Access (HTTP):**
```
ws://163.61.38.78:8800/ws?token=YOUR_TOKEN
```

**Direct Port Access (HTTPS - if SSL on port 8800):**
```
wss://163.61.38.78:8800/ws?token=YOUR_TOKEN
```

**Domain Access (After Apache Config):**
```
wss://chatapp.webspidy.in/ws?token=YOUR_TOKEN
```

### Files Created

- `cpanel-websocket-config.txt` - Full Apache configuration
- `setup-websocket-apache.sh` - Helper script to check modules
- `.htaccess.websocket` - Alternative .htaccess (may not work fully)

### Testing Commands

**Test WebSocket directly:**
```bash
# Install wscat: npm install -g wscat
wscat -c "ws://163.61.38.78:8800/ws?token=YOUR_TOKEN"
```

**Check if WebSocket route exists:**
```bash
curl -i -N \
  -H "Connection: Upgrade" \
  -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Version: 13" \
  -H "Sec-WebSocket-Key: test" \
  "http://localhost:8800/ws?token=YOUR_TOKEN"
```

## Troubleshooting

### Still Getting 404?

1. **Use direct port access** - `ws://163.61.38.78:8800/ws?token=...`
2. **Check firewall** - Ensure port 8800 is open
3. **Check Apache modules** - Run `setup-websocket-apache.sh` to check
4. **Check Apache logs:**
   ```bash
   sudo tail -f /usr/local/apache/logs/error_log
   ```

### Module Not Available?

If `mod_proxy_wstunnel` is not available:
- Contact your hosting provider
- Use direct port access as workaround
- Consider using Nginx instead of Apache

### cPanel Access Issues?

If you don't have cPanel/WHM access:
- Contact your hosting provider
- Use direct port access
- Request them to add the WebSocket configuration

## Current Status

- ✅ WebSocket route registered in FastAPI (`/ws`)
- ✅ Application running on port 8800
- ✅ Direct port access works
- ❌ Apache proxy not configured for WebSocket (needs vhost config)
- ⚠️ `.htaccess` cannot fully handle WebSocket upgrades

## Recommendation

**For immediate use:** Use direct port access (`ws://163.61.38.78:8800/ws?token=...`)

**For production:** Configure Apache vhost via cPanel Include Editor (Solution 2)


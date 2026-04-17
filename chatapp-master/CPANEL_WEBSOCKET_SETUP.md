# Complete WebSocket Setup for Domain Level (cPanel)

This guide provides a **complete, reliable solution** for WebSocket at the domain level.

## Prerequisites

- Access to WHM (Web Host Manager) or cPanel with Apache Configuration access
- Root/SSH access (for automated script) OR cPanel Include Editor access

## Method 1: Automated Script (Requires Root/SSH Access)

### Step 1: Run the Setup Script

```bash
cd /home/chatapp/public_html
sudo bash setup-apache-websocket.sh
```

The script will:
1. Check for required Apache modules
2. Create vhost configuration file
3. Rebuild Apache configuration
4. Restart Apache

### Step 2: Enable Missing Modules (if needed)

If the script reports missing modules:

1. **Log into WHM**
2. Go to **"Service Configuration"** → **"Apache Configuration"** → **"Apache Modules"**
3. Enable these modules:
   - `proxy_module`
   - `proxy_http_module`
   - `proxy_wstunnel_module` ⭐ **CRITICAL for WebSocket**
   - `rewrite_module`
   - `headers_module`
4. Click **"Save"** and restart Apache
5. Run the setup script again

---

## Method 2: Manual Configuration via cPanel (No Root Access)

### Step 1: Enable Apache Modules

1. **Log into WHM** (or ask your hosting provider)
2. Go to **"Service Configuration"** → **"Apache Configuration"** → **"Apache Modules"**
3. Enable: `proxy_wstunnel_module` (and other proxy modules if not already enabled)
4. Save and restart Apache

### Step 2: Add Configuration via cPanel Include Editor

1. **Log into cPanel**
2. Go to **"Apache Configuration"** → **"Include Editor"**
3. Select **"Pre Virtual Host Include"** or **"Post Virtual Host Include"**
4. Add this configuration:

```apache
# WebSocket Support for chatapp.webspidy.in
<If "%{HTTP_HOST} == 'chatapp.webspidy.in'">
    # Enable WebSocket proxy
    ProxyPreserveHost On
    
    # WebSocket specific proxy - MUST use ProxyPass (not RewriteRule)
    ProxyPass /ws ws://localhost:8800/ws
    ProxyPassReverse /ws ws://localhost:8800/ws
    
    # WebSocket upgrade handling
    RewriteEngine On
    RewriteCond %{HTTP:Upgrade} =websocket [NC]
    RewriteCond %{HTTP:Connection} =upgrade [NC]
    RewriteRule ^/ws(.*) ws://localhost:8800/ws$1 [P,L]
    
    # Regular HTTP proxy for other requests
    ProxyPass / http://localhost:8800/
    ProxyPassReverse / http://localhost:8800/
</If>
```

5. Click **"Save"** - Apache will automatically rebuild and reload

---

## Method 3: Manual Configuration via SSH (Advanced)

### Step 1: Enable Modules

```bash
# Check if modules are loaded
httpd -M | grep proxy_wstunnel

# If not loaded, enable via WHM (see Method 2, Step 1)
```

### Step 2: Create Vhost Configuration

```bash
# Create directory if it doesn't exist
sudo mkdir -p /usr/local/apache/conf/userdata/std/2/webspidy

# Create configuration file
sudo nano /usr/local/apache/conf/userdata/std/2/webspidy/chatapp.webspidy.in.conf
```

Add the configuration from Method 2, Step 2.

### Step 3: Rebuild and Restart

```bash
# Rebuild Apache configuration
sudo /usr/local/cpanel/scripts/rebuildhttpdconf

# Test configuration
sudo httpd -t

# Restart Apache
sudo /usr/local/cpanel/scripts/restartsrv_httpd
```

---

## Verification

### Test WebSocket Connection

**In Postman or WebSocket client:**
```
wss://chatapp.webspidy.in/ws?token=YOUR_JWT_TOKEN
```

### Check Logs

```bash
# Application logs
docker compose -p chatapp logs app -f | grep -i websocket

# Apache error logs
sudo tail -f /usr/local/apache/logs/error_log
```

### Expected Behavior

- ✅ Connection should succeed (not 404)
- ✅ Should receive connection confirmation message
- ✅ Can send/receive messages in real-time

---

## Troubleshooting

### Still Getting 404?

1. **Verify modules are enabled:**
   ```bash
   httpd -M | grep proxy_wstunnel
   ```
   Should show: `proxy_wstunnel_module (shared)`

2. **Check configuration file exists:**
   ```bash
   ls -la /usr/local/apache/conf/userdata/std/2/webspidy/chatapp.webspidy.in.conf
   ```

3. **Verify configuration syntax:**
   ```bash
   sudo httpd -t
   ```

4. **Check Apache error logs:**
   ```bash
   sudo tail -f /usr/local/apache/logs/error_log
   ```

### Connection Refused?

- Check if app is running: `docker compose -p chatapp ps`
- Verify port 8800 is accessible: `curl http://localhost:8800/health`

### Module Not Available?

If `proxy_wstunnel_module` is not available:
- Contact your hosting provider
- They may need to compile Apache with WebSocket support
- Or use a different web server (Nginx) which has better WebSocket support

### Configuration Not Applied?

1. Ensure you're editing the correct include file
2. Rebuild Apache config: `sudo /usr/local/cpanel/scripts/rebuildhttpdconf`
3. Restart Apache: `sudo /usr/local/cpanel/scripts/restartsrv_httpd`
4. Clear any caches

---

## Why This Works

1. **ProxyPass** (not RewriteRule) properly handles WebSocket upgrades
2. **mod_proxy_wstunnel** enables WebSocket protocol support
3. **Vhost configuration** (not .htaccess) has full Apache capabilities
4. **Proper upgrade headers** are preserved and forwarded

---

## Files Created

- `setup-apache-websocket.sh` - Automated setup script
- `apache-vhost-websocket.conf` - Configuration template
- `CPANEL_WEBSOCKET_SETUP.md` - This guide

---

## Support

If you encounter issues:
1. Check Apache error logs
2. Verify all modules are enabled
3. Ensure configuration syntax is correct
4. Test with direct port access first to verify app works
5. Contact hosting provider if modules are unavailable

---

## Success Criteria

After setup, you should be able to:
- ✅ Connect via `wss://chatapp.webspidy.in/ws?token=...`
- ✅ Receive connection confirmation
- ✅ Send and receive real-time messages
- ✅ No 404 errors
- ✅ Proper WebSocket upgrade (not HTTP GET)


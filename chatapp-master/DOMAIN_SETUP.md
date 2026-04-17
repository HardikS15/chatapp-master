# Domain Setup Guide for chatapp.webspidy.in

## Current Status

✅ FastAPI application is running on port 8800
✅ Application is accessible at `http://localhost:8800`

## Steps to Connect Domain

### 1. DNS Configuration

Ensure your domain `chatapp.webspidy.in` has an A record pointing to this server's IP address.

To find your server IP:
```bash
curl ifconfig.me
```

Then add an A record in your DNS provider:
- **Type**: A
- **Name**: chatapp (or @)
- **Value**: [Your Server IP]
- **TTL**: 3600

### 2. Web Server Configuration

Since port 80 is already in use by the system web server, you have two options:

#### Option A: Configure Apache (if using Apache)

1. Enable required Apache modules:
```bash
sudo a2enmod proxy
sudo a2enmod proxy_http
sudo a2enmod rewrite
sudo a2enmod headers
sudo a2enmod ssl
```

2. Copy the virtual host configuration:
```bash
sudo cp /home/chatapp/public_html/nginx/apache-vhost.conf /etc/apache2/sites-available/chatapp.webspidy.in.conf
sudo a2ensite chatapp.webspidy.in.conf
sudo systemctl reload apache2
```

#### Option B: Configure Nginx (if using Nginx on host)

1. Create Nginx configuration:
```bash
sudo nano /etc/nginx/sites-available/chatapp.webspidy.in
```

2. Add this configuration:
```nginx
server {
    listen 80;
    server_name chatapp.webspidy.in;

    location / {
        proxy_pass http://localhost:8800;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

3. Enable the site:
```bash
sudo ln -s /etc/nginx/sites-available/chatapp.webspidy.in /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

#### Option C: Use cPanel (if available)

1. Log into cPanel
2. Go to "Addon Domains" or "Subdomains"
3. Add `chatapp.webspidy.in`
4. Point the document root to `/home/chatapp/public_html`
5. Configure the domain to proxy to `http://localhost:8800`

### 3. SSL Certificate Setup

After the domain is accessible via HTTP, set up SSL:

```bash
sudo certbot --nginx -d chatapp.webspidy.in
# OR if using Apache:
sudo certbot --apache -d chatapp.webspidy.in
```

Or manually:
```bash
sudo certbot certonly --standalone -d chatapp.webspidy.in
```

Then update your web server configuration to use the SSL certificates.

### 4. Update Nginx Configuration (if using Docker Nginx)

If you want to use the Docker Nginx container instead:

1. Stop any service using port 80 (or use a different port)
2. Update `docker-compose.yml` to remove port conflicts
3. Run: `docker compose up -d`

### 5. Test the Setup

```bash
# Test HTTP
curl http://chatapp.webspidy.in/health

# Test HTTPS (after SSL setup)
curl https://chatapp.webspidy.in/health

# Test in browser
# http://chatapp.webspidy.in/docs
```

## Quick Setup Script

Run the setup script:
```bash
cd /home/chatapp/public_html
./setup-domain.sh
```

## Troubleshooting

### Domain not resolving
- Check DNS propagation: `dig chatapp.webspidy.in`
- Verify A record is correct
- Wait for DNS propagation (can take up to 48 hours)

### 502 Bad Gateway
- Ensure the FastAPI app is running: `docker compose ps`
- Check app logs: `docker compose logs app`
- Verify port 8800 is accessible: `curl http://localhost:8800/health`

### SSL Certificate Issues
- Ensure port 80 is accessible for Let's Encrypt verification
- Check firewall settings
- Verify domain DNS is correct

### Port Conflicts
- Check what's using port 80: `sudo netstat -tuln | grep :80`
- Use a different port or configure the main web server to proxy

## Current Application Endpoints

Once configured, access:
- **API**: `http://chatapp.webspidy.in` (or `https://`)
- **Docs**: `http://chatapp.webspidy.in/docs`
- **Health**: `http://chatapp.webspidy.in/health`


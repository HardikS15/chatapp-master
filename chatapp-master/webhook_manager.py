import httpx
import logging
import asyncio
from typing import Dict, Any, List, Optional
from utils import WEBHOOK_URL

logger = logging.getLogger(__name__)

class WebhookManager:
    """Manages sending webhooks for chat events"""
    
    def __init__(self, url: str = WEBHOOK_URL):
        self.url = url
    
    async def send_webhook(self, payload: Dict[str, Any]):
        """Send a webhook asynchronously"""
        if not self.url or self.url == "https://chatapp.webspidy.in/webhook":
            # If default or empty, maybe don't send or just log it
            logger.info(f"Webhook URL is default or empty. Payload: {payload}")
            # For now, let's just log it if it's default
            # In production, replace with actual call
            pass
            
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(self.url, json=payload, timeout=5.0)
                if response.status_code >= 400:
                    logger.error(f"Webhook failed with status {response.status_code}")
        except Exception as e:
            logger.error(f"Error sending webhook: {e}")

    def trigger_event(self, event_type: str, data: Dict[str, Any]):
        """Helper to fire-and-forget a webhook event"""
        payload = {
            "event": event_type,
            "data": data
        }
        # Fire and forget if running in an event loop
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(self.send_webhook(payload))
            else:
                # If loop is not running (e.g., during tests), skip or use run_until_complete
                pass
        except Exception as e:
            logger.error(f"Failed to trigger webhook task: {e}")

webhook_manager = WebhookManager()

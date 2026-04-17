import json
import asyncio
import os
import logging
from typing import Optional, Callable
import aio_pika
from aio_pika.exchange import ExchangeType

logger = logging.getLogger(__name__)

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://chatapp:rabbitmq123@localhost:5672/")
EXCHANGE_NAME = "chatapp_v1_exchange"

class RabbitMQManager:
    def __init__(self):
        self.connection: Optional[aio_pika.abc.AbstractConnection] = None
        self.channel: Optional[aio_pika.abc.AbstractChannel] = None
        self.exchange: Optional[aio_pika.abc.AbstractExchange] = None
        self.queue_name: Optional[str] = None
        self._is_connected = False
        self._on_message_callback: Optional[Callable] = None

    async def connect(self):
        """Establish connection to RabbitMQ with retries"""
        retries = 5
        while retries > 0:
            try:
                self.connection = await aio_pika.connect_robust(RABBITMQ_URL)
                self.channel = await self.connection.channel()
                
                # Setup fanout exchange for scaling WebSockets
                self.exchange = await self.channel.declare_exchange(
                    EXCHANGE_NAME, 
                    ExchangeType.FANOUT,
                    durable=True
                )
                
                # Declare a unique, exclusive queue for this instance
                queue = await self.channel.declare_queue(exclusive=True)
                self.queue_name = queue.name
                await queue.bind(self.exchange)
                
                self._is_connected = True
                logger.info("Successfully connected to RabbitMQ")
                
                # Start consuming in background if callback is set
                if self._on_message_callback:
                    await queue.consume(self._process_message)
                
                return
            except Exception as e:
                logger.error(f"Failed to connect to RabbitMQ: {e}. Retrying in 5s...")
                await asyncio.sleep(5)
                retries -= 1
        
        logger.critical("Could not connect to RabbitMQ after several attempts")

    def set_callback(self, callback: Callable):
        """Set the function to call when a message arrives from RabbitMQ"""
        self._on_message_callback = callback

    async def _process_message(self, message: aio_pika.abc.AbstractIncomingMessage):
        """Internal callback for RabbitMQ messages"""
        async with message.process():
            try:
                body = json.loads(message.body.decode())
                if self._on_message_callback:
                    await self._on_message_callback(body)
            except Exception as e:
                logger.error(f"Error processing RabbitMQ message: {e}")

    async def publish(self, message: dict):
        """Publish a message to the global exchange"""
        if not self._is_connected or not self.exchange:
            # Fallback if RabbitMQ is not ready yet
            if self._on_message_callback:
                await self._on_message_callback(message)
            return

        try:
            await self.exchange.publish(
                aio_pika.Message(
                    body=json.dumps(message).encode(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT
                ),
                routing_key=""
            )
        except Exception as e:
            logger.error(f"RabbitMQ Publish error: {e}")

rabbitmq_manager = RabbitMQManager()

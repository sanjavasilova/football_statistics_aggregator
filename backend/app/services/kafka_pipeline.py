import json
import logging
import asyncio
from typing import AsyncIterator, Dict, List, Optional
from uuid import uuid4

from ..core.config import settings
from .data_sources.football import FootballDataSource

logger = logging.getLogger(__name__)

try:
    from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
    logger.info("✅ aiokafka imported successfully")
except ImportError:
    logger.warning("⚠️ aiokafka not available - Kafka functionality disabled")
    AIOKafkaProducer = None
    AIOKafkaConsumer = None
except Exception as e:
    logger.error(f"❌ Failed to import aiokafka: {e}")
    AIOKafkaProducer = None
    AIOKafkaConsumer = None


class DistributedKafkaPipeline:

    def __init__(self):
        logger.info(f"🔧 Initializing KafkaPipeline - KAFKA_ENABLED: {settings.KAFKA_ENABLED}, AIOKafkaProducer available: {AIOKafkaProducer is not None}")
        self.enabled = settings.KAFKA_ENABLED and AIOKafkaProducer is not None
        logger.info(f"🔧 KafkaPipeline enabled: {self.enabled}")
        self._producer: Optional[AIOKafkaProducer] = None
        self._league_consumer: Optional[AIOKafkaConsumer] = None
        self._match_consumers: List[AIOKafkaConsumer] = []
        self._ui_consumer: Optional[AIOKafkaConsumer] = None
        self.source = FootballDataSource()
        self.worker_id = str(uuid4())[:8]

    async def start(self):

        if not self.enabled:
            logger.warning("Kafka is disabled")
            return
            

        self._producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            client_id=f"{settings.KAFKA_CLIENT_ID}-producer",
            security_protocol=settings.KAFKA_SECURITY_PROTOCOL,
        )
        await self._producer.start()
        logger.info("✅ Kafka producer started")


        self._ui_consumer = AIOKafkaConsumer(
            settings.KAFKA_TOPIC_PROCESSED_MATCHES,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=f"{settings.KAFKA_CLIENT_ID}-ui",
            security_protocol=settings.KAFKA_SECURITY_PROTOCOL,
            enable_auto_commit=True,
            auto_offset_reset="latest",
        )
        await self._ui_consumer.start()
        logger.info("✅ UI consumer started (latest messages only)")

    async def stop(self):

        logger.info("🛑 Stopping Kafka pipeline...")
        

        consumers_to_stop = [self._league_consumer, self._ui_consumer] + self._match_consumers
        
        for i, consumer in enumerate(consumers_to_stop):
            if consumer:
                try:
                    logger.debug(f"Stopping consumer {i+1}/{len(consumers_to_stop)}")
                    await asyncio.wait_for(consumer.stop(), timeout=5.0)
                except asyncio.TimeoutError:
                    logger.warning(f"Consumer {i+1} stop timed out")
                except Exception as e:
                    logger.error(f"Error stopping consumer {i+1}: {e}")
        

        if self._producer:
            try:
                logger.debug("Stopping Kafka producer...")

                await asyncio.wait_for(self._producer.flush(), timeout=3.0)

                await asyncio.wait_for(self._producer.stop(), timeout=5.0)
                logger.debug("✅ Producer stopped successfully")
            except asyncio.TimeoutError:
                logger.warning("⚠️ Producer stop timed out")
            except Exception as e:
                logger.error(f"⚠️ Error stopping producer: {e}")
            finally:

                self._producer = None
        

        self._match_consumers.clear()
        self._league_consumer = None
        self._ui_consumer = None
        
        logger.info("✅ Kafka pipeline stopped")

    async def publish_league_tasks(self) -> int:
        if not self.enabled or not self._producer:
            logger.warning("Kafka not available for publishing league tasks")
            return 0


        leagues_to_fetch = [
            "bl1", "bl2", "bl3", "cl", "el", "buli", "2buli",
            "premier-league", "serie-a", "ligue-1", "primera",
            "eredivisie", "championship", "em", "wm"
        ]

        published = 0
        for league in leagues_to_fetch:
            task = {
                "task_id": str(uuid4()),
                "league": league,
                "timestamp": str(asyncio.get_event_loop().time()),
                "worker_id": self.worker_id
            }
            
            try:
                await self._producer.send_and_wait(
                    settings.KAFKA_TOPIC_LEAGUE_TASKS,
                    json.dumps(task).encode('utf-8')
                )
                published += 1
                logger.info(f"📋 Published league task: {league}")
            except Exception as e:
                logger.error(f"Failed to publish league task {league}: {e}")

        logger.info(f"✅ Published {published} league tasks to Kafka")
        return published

    async def run_league_worker(self):
        if not self.enabled:
            return

        self._league_consumer = AIOKafkaConsumer(
            settings.KAFKA_TOPIC_LEAGUE_TASKS,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=f"{settings.KAFKA_CLIENT_ID}-league-workers",
            security_protocol=settings.KAFKA_SECURITY_PROTOCOL,
            enable_auto_commit=True,
            auto_offset_reset="earliest",
        )
        await self._league_consumer.start()
        logger.info(f"🏗️ League worker {self.worker_id} started")

        try:
            async for record in self._league_consumer:
                try:
                    task = json.loads(record.value.decode('utf-8'))
                    league = task.get('league')
                    task_id = task.get('task_id', 'unknown')
                    
                    logger.info(f"🔄 League worker processing: {league} (task: {task_id})")
                    

                    raw_matches = self.source.fetch_league_matches_for_task(league)
                    
                    if not raw_matches:
                        logger.warning(f"No matches found for league: {league}")
                        continue
                    

                    published_matches = 0
                    for match in raw_matches:
                        match_task = {
                            "task_id": str(uuid4()),
                            "match_id": match.get('id', str(uuid4())),
                            "league": league,
                            "match_data": match,
                            "parent_task_id": task_id,
                            "timestamp": str(asyncio.get_event_loop().time())
                        }
                        
                        try:
                            await self._producer.send_and_wait(
                                settings.KAFKA_TOPIC_MATCH_TASKS,
                                json.dumps(match_task).encode('utf-8')
                            )
                            published_matches += 1
                        except Exception as e:
                            logger.error(f"Failed to publish match task: {e}")
                    
                    logger.info(f"✅ League {league}: published {published_matches} match tasks")
                    
                except Exception as e:
                    logger.error(f"League worker error: {e}")
                    
        finally:
            await self._league_consumer.stop()

    async def run_match_worker(self, worker_index: int = 0):
        if not self.enabled:
            return

        match_consumer = AIOKafkaConsumer(
            settings.KAFKA_TOPIC_MATCH_TASKS,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=f"{settings.KAFKA_CLIENT_ID}-match-workers",
            security_protocol=settings.KAFKA_SECURITY_PROTOCOL,
            enable_auto_commit=True,
            auto_offset_reset="earliest",
        )
        await match_consumer.start()
        self._match_consumers.append(match_consumer)
        
        worker_name = f"match-worker-{worker_index}-{self.worker_id}"
        logger.info(f"⚡ {worker_name} started")

        try:
            async for record in match_consumer:
                try:
                    match_task = json.loads(record.value.decode('utf-8'))
                    match_data = match_task.get('match_data')
                    task_id = match_task.get('task_id', 'unknown')
                    
                    if not match_data:
                        continue
                    
                    logger.info(f"🏈 {worker_name} processing match: {task_id}")
                    

                    processed_match = self.source._process_match_sync(match_data)
                    
                    if processed_match:

                        await self._producer.send_and_wait(
                            settings.KAFKA_TOPIC_PROCESSED_MATCHES,
                            json.dumps(processed_match).encode('utf-8')
                        )
                        logger.info(f"✅ {worker_name} completed match: {task_id}")
                    else:
                        logger.warning(f"⚠️ {worker_name} failed to process match: {task_id}")
                        
                except Exception as e:
                    logger.error(f"{worker_name} error: {e}")
                    
        finally:
            await match_consumer.stop()
            if match_consumer in self._match_consumers:
                self._match_consumers.remove(match_consumer)

    async def consume_processed_matches(self) -> AsyncIterator[Dict]:
        if not self.enabled or not self._ui_consumer:
            return

        try:
            async for record in self._ui_consumer:
                try:
                    match_data = json.loads(record.value.decode('utf-8'))
                    yield match_data
                except Exception as e:
                    logger.error(f"Failed to decode processed match: {e}")
        except Exception as e:
            logger.error(f"UI consumer error: {e}")

    async def get_processed_matches_with_timeout(self, timeout_seconds: int = 30) -> List[Dict]:
        if not self.enabled:
            logger.warning("Kafka not enabled, returning empty matches")
            return []
        

        temp_consumer = AIOKafkaConsumer(
            settings.KAFKA_TOPIC_PROCESSED_MATCHES,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=f"{settings.KAFKA_CLIENT_ID}-api-{str(uuid4())[:8]}",
            security_protocol=settings.KAFKA_SECURITY_PROTOCOL,
            enable_auto_commit=True,
            auto_offset_reset="latest",
        )
        
        try:
            await temp_consumer.start()
            logger.info(f"🔄 Started temporary consumer for API request")
            
            matches = []
            start_time = asyncio.get_event_loop().time()
            

            while True:
                try:

                    records = await asyncio.wait_for(
                        temp_consumer.getmany(timeout_ms=1000, max_records=10), 
                        timeout=2.0
                    )
                    
                    for topic_partition, messages in records.items():
                        for message in messages:
                            try:
                                match_data = json.loads(message.value.decode('utf-8'))
                                matches.append(match_data)
                                logger.info(f"📊 Received match from Kafka: {match_data.get('id', 'unknown')}")
                            except Exception as e:
                                logger.error(f"Failed to decode match: {e}")
                    

                    current_time = asyncio.get_event_loop().time()
                    if current_time - start_time > timeout_seconds:
                        logger.info(f"⏰ Timeout after {timeout_seconds}s, collected {len(matches)} matches")
                        break
                    

                    if len(matches) >= 20:
                        logger.info(f"✅ Collected sufficient matches ({len(matches)})")
                        break
                        
                except asyncio.TimeoutError:

                    current_time = asyncio.get_event_loop().time()
                    if current_time - start_time > timeout_seconds:
                        logger.info(f"⏰ No more messages, timeout after {timeout_seconds}s, collected {len(matches)} matches")
                        break
                    continue
                
        except Exception as e:
            logger.error(f"Error in temporary consumer: {e}")
        finally:
            try:
                await temp_consumer.stop()
                logger.info("✅ Temporary consumer stopped")
            except Exception as e:
                logger.error(f"Error stopping temporary consumer: {e}")
        
        return matches

    async def start_distributed_workers(self):
        if not self.enabled:
            logger.warning("Kafka disabled, not starting workers")
            return

        logger.info("🚀 Starting distributed Kafka workers...")
        

        tasks = []
        

        tasks.append(asyncio.create_task(self.run_league_worker()))
        

        for i in range(settings.KAFKA_MATCH_WORKERS):
            tasks.append(asyncio.create_task(self.run_match_worker(i)))
        
        logger.info(f"✅ Started 1 league worker + {settings.KAFKA_MATCH_WORKERS} match workers")
        

        return tasks



KafkaPipeline = DistributedKafkaPipeline
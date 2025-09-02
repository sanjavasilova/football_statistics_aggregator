from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
import logging
import sys
import asyncio
from .api.routes import router
from .services.kafka_pipeline import KafkaPipeline
from .core.config import settings

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    debug=settings.DEBUG
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    logger.info("Application starting up...")
    logger.info(f"Debug mode: {settings.DEBUG}")
    logger.info(f"API Version: {settings.VERSION}")
    logger.info(f"CORS Origins: {settings.CORS_ORIGINS}")
    logger.info(f"Kafka enabled: {settings.KAFKA_ENABLED}")
    
    try:
        logger.info("🔧 Creating KafkaPipeline instance...")
        app.state.kafka = KafkaPipeline()
        logger.info(f"Kafka pipeline created, enabled: {app.state.kafka.enabled}")
        
        if app.state.kafka.enabled:
            logger.info("🚀 Starting Kafka pipeline...")
            await app.state.kafka.start()
            logger.info("✅ Kafka pipeline started successfully")
            
            if settings.KAFKA_RUN_WORKER:
                logger.info("🔧 Starting distributed workers...")
    
                app.state.worker_tasks = await app.state.kafka.start_distributed_workers()
                logger.info("✅ Distributed Kafka workers started")
        else:
            logger.warning("⚠️ Kafka is disabled")
            logger.info(f"🔍 Debug - KAFKA_ENABLED: {settings.KAFKA_ENABLED}")

            try:
                from aiokafka import AIOKafkaProducer
                logger.info(f"🔍 Debug - aiokafka import test successful: {AIOKafkaProducer}")
            except Exception as import_err:
                logger.error(f"🔍 Debug - aiokafka import test failed: {import_err}")
            
    except Exception as e:
        logger.error(f"❌ Failed to initialize Kafka: {e}")
        import traceback
        logger.error(traceback.format_exc())

        app.state.kafka = None

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Application shutting down...")
    

    worker_tasks = getattr(app.state, "worker_tasks", [])
    if worker_tasks:
        logger.info(f"Cancelling {len(worker_tasks)} worker tasks...")
        for task in worker_tasks:
            if not task.done():
                task.cancel()
        

        await asyncio.gather(*worker_tasks, return_exceptions=True)
        logger.info("✅ All worker tasks cancelled")
    

    kafka = getattr(app.state, "kafka", None)
    if kafka and hasattr(kafka, 'enabled') and kafka.enabled:
        logger.info("🛑 Stopping Kafka pipeline...")
        try:
            await asyncio.wait_for(kafka.stop(), timeout=10.0)
            logger.info("✅ Kafka pipeline stopped successfully")
        except asyncio.TimeoutError:
            logger.warning("⚠️ Kafka shutdown timed out")
        except Exception as e:
            logger.error(f"⚠️ Error stopping Kafka: {e}")
    

    await asyncio.sleep(0.2)
    logger.info("🎉 Shutdown complete!")

app.include_router(router, prefix=settings.API_V1_STR)

@app.get("/")
async def root():
    logger.info("Root endpoint called")
    return {
        "status": "online",
        "timestamp": datetime.utcnow().isoformat(),
        "version": settings.VERSION
    }
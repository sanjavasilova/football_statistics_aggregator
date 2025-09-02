# Live Football Statistics Aggregator

A comprehensive real-time sports analytics platform that leverages parallel processing and distributed message streaming to deliver live football statistics with exceptional performance and scalability.

## 📋 Overview

This project implements a modern distributed system that combines Python's multiprocessing capabilities with Apache Kafka's distributed messaging infrastructure to provide real-time football statistics aggregation. The system processes data from multiple sports APIs concurrently and presents it through a responsive React frontend.

## 🎨 User Interface Preview

### Live Matches Dashboard
![Live Matches Interface](screenshots/live_matches.png)
*The main dashboard showing live football matches with real-time updates and match details.*

### Past Matches Analysis
![Past Matches UI](screenshots/past_matches.png)
*Historical matches interface displaying completed games with comprehensive statistics.*

### Past Matches Statistics
![Past Matches Stats](screenshots/past_matches_with_stats.png)
*Detailed statistics view showing total matches, home wins, away wins, draws, and average goals per match.*


## 🚀 Key Features

- **Real-time Data Processing**: Live football match updates with sub-second latency
- **Parallel Processing**: Utilizes Python's multiprocessing for optimal performance
- **Distributed Architecture**: Apache Kafka integration for fault tolerance and horizontal scalability
- **Multiple Data Sources**: Aggregates data from OpenLigaDB, Football-Data.org, and RapidAPI
- **Modern Web Interface**: React 18 frontend with Material-UI components
- **RESTful API**: FastAPI backend with comprehensive endpoints
- **Dynamic Scaling**: Auto-scales from 1 to CPU count processes based on workload
- **Performance Monitoring**: Built-in analytics and performance tracking

## 🏗️ Architecture

### System Components

1. **Data Collection Layer**
   - Multiple sports APIs integration
   - Concurrent API request handling
   - Data redundancy and comprehensive coverage

2. **Message Streaming Infrastructure**
   - Apache Kafka as central message broker
   - Three primary topics: league tasks, match tasks, processed matches
   - Fault-tolerant distributed processing

3. **Processing Engine**
   - Parallel data normalization and enrichment
   - Dynamic scaling with ProcessPoolExecutor and ThreadPoolExecutor
   - CPU-bound and I/O-bound task optimization

4. **API & Backend Layer**
   - FastAPI-based REST API
   - Multiple execution modes (sequential, async, parallel)
   - Comprehensive CORS configuration

5. **Visualization Layer**
   - React 18 with Material-UI
   - TanStack Query for real-time updates
   - Responsive design for cross-device compatibility

### Workflow

```
Sports APIs → Data Collection → Kafka Topics → Parallel Processors → FastAPI → React Frontend
```

## 🛠️ Technology Stack

### Backend
- **Python 3.9+**
- **FastAPI** - High-performance web framework
- **Apache Kafka** - Distributed message streaming
- **Multiprocessing** - Parallel processing capabilities

### Frontend
- **React 18** - Modern JavaScript framework
- **Material-UI** - Component library
- **TanStack Query** - Data fetching and caching
- **React Router** - Client-side routing

### Data Sources
- **OpenLigaDB** - German football data
- **Football-Data.org** - European leagues coverage
- **RapidAPI** - Additional sports data providers

## 📊 Performance Results

Our testing demonstrates significant performance improvements:

- **Parallel Processing**: Up to 5x speedup with 5 processes
- **Scalability**: Linear performance scaling with additional workers
- **Real-time Updates**: Sub-second latency for live match data
- **Resource Efficiency**: Optimal CPU utilization with dynamic scaling

### Performance Comparison
- Sequential execution: Baseline performance
- Parallel execution: Consistent speedup without bottlenecks
- Kafka integration: Enhanced fault tolerance and scalability

## 🚀 Installation & Setup

### Prerequisites
- Python 3.9+
- Node.js 16+
- Docker (for Kafka)
- Git

### Backend Setup
```bash
# Clone the repository
git clone https://github.com/sanjavasilova/football_statistics_aggregator.git

cd football-statistics-aggregator/backend

# Install Python dependencies
pip install -r requirements.txt

# Run the backend
python -m uvicorn main:app --reload
```

### Frontend Setup
```bash
cd frontend

# Install Node.js dependencies
npm install

# Start the development server
npm start
```

### Kafka Setup
```bash
# Or using the full stack
docker-compose up -d
```

## 📖 Usage

### API Endpoints

- `GET /api/live-scores` - Get current live matches
- `GET /api/past-matches` - Retrieve historical match data
- `GET /api/leagues/{league_id}/stats` - League statistics
- `GET /api/teams/{team_id}/history` - Team performance history

### Frontend Features

- **Live Scores Dashboard**: Real-time match tracking
- **Historical Analysis**: Past matches with detailed statistics

## 🔧 Configuration

### Environment Variables
```env
# API Keys
OPENLIGADB_API_KEY=your_key_here
FOOTBALL_DATA_API_KEY=your_key_here
RAPIDAPI_KEY=your_key_here

# Kafka Configuration
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
KAFKA_TOPIC_LEAGUES=league-tasks
KAFKA_TOPIC_MATCHES=match-tasks
KAFKA_TOPIC_PROCESSED=processed-matches

# Application Settings
MAX_WORKERS=5
UPDATE_INTERVAL=30
```

## 📈 Performance Optimization

### Parallel Processing Strategy
- **ThreadPoolExecutor**: I/O-bound operations (API calls)
- **ProcessPoolExecutor**: CPU-bound operations (data processing)
- **Dynamic Scaling**: Adapts to system resources and workload

### Kafka Integration Benefits
- **Fault Tolerance**: Automatic failover and data persistence
- **Horizontal Scalability**: Easy addition of processing nodes
- **Load Balancing**: Distributed workload management

## 📚 Research Context

This project was developed as part of research on parallel and distributed processing for real-time sports analytics. The system demonstrates:

- **Hybrid Architecture**: Combining local parallel processing with distributed messaging
- **Scalability Patterns**: Dynamic workload distribution and resource optimization
- **Real-time Challenges**: Handling temporal data streams and performance requirements
- **Production Readiness**: Fault tolerance and horizontal scaling capabilities

## 🙏 Acknowledgments

This work was partially financed by the Faculty of Computer Science and Engineering at the Ss. Cyril and Methodius University in Skopje.

### Authors
- **Sanja Vasilova** - Lead Developer
- **Vladimir Zdraveski** - Research Supervisor
- **Ljube Saragjinov** - Technical Contributor

### Contact
- **Email**: sanja.vasilova@students.finki.ukim.mk
- **Institution**: Ss. Cyril and Methodius University in Skopje
- **Faculty**: Computer Science and Engineering

---
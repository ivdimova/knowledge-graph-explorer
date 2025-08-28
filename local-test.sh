#!/bin/bash

# Knowledge Graph Explorer - Local Testing Script
# Test the application locally before deploying to Cloud Run

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🧪 Knowledge Graph Explorer - Local Testing${NC}"
echo "=============================================="

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Error: Docker is not installed${NC}"
    echo "Please install Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

# Build the Docker image
echo -e "${BLUE}🏗️  Building Docker image...${NC}"
docker build -t knowledge-graph-explorer-test .

# Stop any existing container
echo -e "${BLUE}🛑 Stopping existing containers...${NC}"
docker stop knowledge-graph-explorer-test-container 2>/dev/null || true
docker rm knowledge-graph-explorer-test-container 2>/dev/null || true

# Run the container
echo -e "${BLUE}🚀 Starting container...${NC}"
docker run -d \
  --name knowledge-graph-explorer-test-container \
  -p 8080:8080 \
  -e PORT=8080 \
  -e FLASK_ENV=production \
  knowledge-graph-explorer-test

# Wait for the application to start
echo -e "${BLUE}⏳ Waiting for application to start...${NC}"
sleep 10

# Test if the application is responding
echo -e "${BLUE}🔍 Testing application health...${NC}"
if curl -f -s http://localhost:8080 > /dev/null; then
    echo -e "${GREEN}✅ Application is running successfully!${NC}"
    echo ""
    echo -e "${GREEN}🌐 Your application is available at:${NC}"
    echo -e "${BLUE}http://localhost:8080${NC}"
    echo ""
    echo -e "${YELLOW}📋 Test the following features:${NC}"
    echo "1. Upload a text file"
    echo "2. Process a URL"
    echo "3. View the knowledge graph visualization"
    echo "4. Ask natural language questions"
    echo ""
    echo -e "${YELLOW}🛑 To stop the test:${NC}"
    echo "docker stop knowledge-graph-explorer-test-container"
    echo ""
    echo -e "${YELLOW}📊 To view logs:${NC}"
    echo "docker logs knowledge-graph-explorer-test-container"
else
    echo -e "${RED}❌ Application failed to start${NC}"
    echo ""
    echo -e "${YELLOW}📊 Container logs:${NC}"
    docker logs knowledge-graph-explorer-test-container
    echo ""
    echo -e "${YELLOW}🛑 Stopping failed container...${NC}"
    docker stop knowledge-graph-explorer-test-container
    docker rm knowledge-graph-explorer-test-container
    exit 1
fi


# 🚀 FastAPI Cloud Run Job Proxy + ADK Agent + MCP Toolbox

A production-ready cloud-native platform for secure AI-powered job orchestration using FastAPI, Google Cloud Run, ADK Agents, and MCP Toolbox integration.

---

## ⚡ Overview

This project provides a secure service-to-service architecture for orchestrating AI workflows using Google Cloud technologies.

The platform enables:

- AI agent orchestration with ADK
- Secure inter-service communication using IAM
- MCP Toolbox integration for backend execution
- Vertex AI / Gemini-powered intelligent workflows
- Fully serverless deployment on Cloud Run

---

## 🏗️ Architecture
<img width="1024" height="524" alt="image" src="https://github.com/user-attachments/assets/8306b59e-8900-4090-abf5-cbbcc2c69886" />

```
┌─────────────────────────────┐
│ FastAPI Proxy Service       │
│ (Cloud Run)                 │
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│ Jobs Agent Service          │
│ ADK + Gemini + Vertex AI    │
│ (Cloud Run)                 │
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│ MCP Toolbox Service         │
│ Backend Execution Layer     │
│ (Cloud Run)                 │
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│ Vertex AI / External APIs   │
└─────────────────────────────┘
```
---

## ✨ Features
✔ FastAPI Proxy Layer
- REST API endpoints
- Secure token generation
- Cloud Run integration
- Health check endpoints
- Agent execution APIs
  
✔ Jobs Agent (ADK)
- AI orchestration layer
- Gemini integration
- Toolbox tool invocation
- Vertex AI integration
  
✔ MCP Toolbox
- Backend execution engine
- Tool abstraction layer
- Cloud-native deployment
  
✔ Security
- IAM-based authentication
- OIDC identity tokens
- Service account impersonation
- Cloud Run custom audiences
- Secure service-to-service communication

---

## 📦 Tech Stack

- FastAPI
- Uvicorn
- Python 3.10+
- Docker
- Google Cloud Run
- Google IAM
- Vertex AI (Gemini)
- ADK
- MCP Toolbox

---

## 📁 Project Structure

```text
fastapi-job-proxy/           # API proxy for MCP agent and toolbox
│
├── main.py              # FastAPI entrypoint
├── requirements.txt     # Dependencies
├── Dockerfile           # FastAPI container definition
│
agent/                   # Deployment scripts (Toolbox + Jobs Agent)
│
├── deploy-toolbox
│    │
│    ├── Dockerfile       # Toolbox container definition
│    ├── tools.yaml       # MCP Toolbox container definition
├── jobs_agent
│    │
│    ├── agent.py         # MCP agent script
│    ├── .env             # Environment variables
├── Dockerfile            # Jobs Agent container definition
```

---

## 🚀 FastAPI Features

### ✔ API Layer

- REST APIs for job execution
- Health check endpoint
- Secure service-to-service communication

---

## 🐳 Docker

### Build Image

```bash
cd fastapi-job-proxy/
docker build -t fastapi-job-proxy .
```

### Run Container

```bash
docker run -p 8080:8080 fastapi-job-proxy
```

---

## ☁️ Cloud Architecture

```text
FastAPI Proxy Service (Cloud Run)
      ↓
Jobs Agent Service (Cloud Run)
      ↓
MCP Toolbox Service (Cloud Run)
      ↓
Vertex AI / External APIs
```

---

## 🚀 Deployment Commands

### Deploy MCP Toolbox Service

```bash
cd agent/
gcloud run deploy toolbox-service \
  --source deploy-toolbox/ \
  --region $REGION \
  --project=$GOOGLE_CLOUD_PROJECT \
  --set-env-vars "DB_PASSWORD=$DB_PASSWORD,DB_INSTANCE=$DB_INSTANCE,DB_NAME=$DB_NAME,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,REGION=$REGION,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION" \
  --quiet > logs/deploy_toolbox.log 2>&1 &
```

---

### Retrieve Toolbox URL

```bash
TOOLBOX_URL=$(gcloud run services describe toolbox-service \
  --region=$REGION \
  --project=$GOOGLE_CLOUD_PROJECT \
  --format='value(status.url)')

echo "Toolbox URL: $TOOLBOX_URL"
```

---

### Deploy Jobs Agent

```bash
gcloud run deploy jobs-agent \
  --source jobs_agent \
  --region $REGION \
  --project=$GOOGLE_CLOUD_PROJECT \
  --set-env-vars "TOOLBOX_URL=$TOOLBOX_URL,AGENT_API_URL=$AGENT_URL,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION,GOOGLE_GENAI_USE_VERTEXAI=TRUE"
```

```bash
gcloud run services update jobs-agent \
  --region $REGION \
  --project=$GOOGLE_CLOUD_PROJECT \
  --set-env-vars "TOOLBOX_URL=$TOOLBOX_URL,AGENT_API_URL=$AGENT_URL,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION,GOOGLE_GENAI_USE_VERTEXAI=TRUE"
```

---

### Retrieve Agent URL

```bash
AGENT_URL=$(gcloud run services describe jobs-agent \
  --region=$REGION \
  --project=$GOOGLE_CLOUD_PROJECT \
  --format='value(status.url)')

echo "Agent URL: $AGENT_URL"
```
---

### Deploy FastApi Proxy Service

```bash
cd fastapi-job-proxy/
gcloud run deploy fastapi-job-proxy \
--source . \
--region $REGION \
--project=$GOOGLE_CLOUD_PROJECT \
--allow-unauthenticated \
--set-env-vars "AGENT_API_URL=$AGENT_URL,API_URL=$TOOLBOX_URL,TARGET_SA=498580508531-compute@developer.gserviceaccount.com,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION" \
--service-account 498580508531-compute@developer.gserviceaccount.com
```

```bash
gcloud run services update fastapi-job-proxy \
  --project=$GOOGLE_CLOUD_PROJECT \
  --region=$REGION \
  --set-env-vars "AGENT_API_URL=$AGENT_URL,API_URL=$TOOLBOX_URL,TARGET_SA=498580508531-compute@developer.gserviceaccount.com,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION" \
  --service-account 498580508531-compute@developer.gserviceaccount.com
```
```bash
gcloud iam service-accounts add-iam-policy-binding 498580508531-compute@developer.gserviceaccount.com \
  --member="serviceAccount:498580508531-compute@developer.gserviceaccount.com" \
  --role="roles/iam.serviceAccountTokenCreator" \
  --project=$GOOGLE_CLOUD_PROJECT
```
```bash
gcloud run services add-iam-policy-binding fastapi-job-proxy \
  --region=us-central1 \
  --project=$GOOGLE_CLOUD_PROJECT \
  --member="serviceAccount:498580508531-compute@developer.gserviceaccount.com" \
  --role="roles/run.invoker"
```
```bash
gcloud run services add-iam-policy-binding toolbox-service \
  --project=$GOOGLE_CLOUD_PROJECT \
  --region=$REGION \
  --member="serviceAccount:498580508531-compute@developer.gserviceaccount.com" \
  --role="roles/run.invoker"
```
```bash
gcloud run services add-iam-policy-binding jobs-agent \
  --project=$GOOGLE_CLOUD_PROJECT \
  --region=$REGION \
  --member="serviceAccount:498580508531-compute@developer.gserviceaccount.com" \
  --role="roles/run.invoker"
```
---

### Configure Custom Audiences

```bash
gcloud run services update jobs-agent \
  --add-custom-audiences=jobs-agent \
  --project=$GOOGLE_CLOUD_PROJECT \
  --region=$REGION \
  --service-account 498580508531-compute@developer.gserviceaccount.com
```

```bash
gcloud run services update toolbox-service \
  --add-custom-audiences=jobs-agent \
  --project=$GOOGLE_CLOUD_PROJECT \
  --region=$REGION \
  --service-account 498580508531-compute@developer.gserviceaccount.com
```

---

### Alternatively, Deploy Sidecar Version (Jobs Agent + Toolbox)

```bash
gcloud run services replace service.yaml \
  --project=$GOOGLE_CLOUD_PROJECT \
  --region=$REGION
```

---

### Describe MCP Service

```bash
gcloud run services describe jobs-agent-mcp \
  --region=$REGION \
  --project=$GOOGLE_CLOUD_PROJECT
```

---

### Generate Identity Token

```bash
gcloud auth print-identity-token \
  --impersonate-service-account 498580508531-compute@developer.gserviceaccount.com \
  --audiences='jobs-agent' \
  --project=$GOOGLE_CLOUD_PROJECT
```

---

## 🔐 Security

- IAM-based service-to-service authentication
- Service account impersonation
- Custom audiences for Cloud Run services
- Secure token-based API calls

---

## 🧠 AI Workflow Example
```bash
Client Request
      ↓
FastAPI Proxy
      ↓
Generate Identity Token
      ↓
Invoke Jobs Agent
      ↓
ADK Agent Calls Toolbox
      ↓
Toolbox Executes Task
      ↓
Gemini / Vertex AI Processing
      ↓
Response Returned
```

---

## 🧠 Use Cases

- AI-powered job orchestration
- Workflow automation pipelines
- Microservice communication layer
- Cloud-native backend systems

---

## 🚀 Demo

### 1. API List
<img width="1022" height="636" alt="image" src="https://github.com/user-attachments/assets/f22fd799-b5d4-4fdf-bb0b-645e39fc749a" />

### 2. Generate Identity Token [POST /generate-token Generate Token]
<img width="1744" height="710" alt="image" src="https://github.com/user-attachments/assets/25b78d90-1fa9-4f52-8952-fdb84b4211df" />

### 3. Run AI Agent [POST /run-agent Run Agent]
<img width="1756" height="884" alt="image" src="https://github.com/user-attachments/assets/602e1594-920c-4198-b7bb-011241ef80c0" />

<img width="1757" height="812" alt="image" src="https://github.com/user-attachments/assets/7fa0c842-e457-458c-bc8e-5badce6b968b" />

### 5. Add Job [POST /add-job Add Job]
<img width="1754" height="853" alt="image" src="https://github.com/user-attachments/assets/04d644f5-5845-4c1e-8b53-7f1be178174a" />

## 🚀 Related Medium Article
https://medium.com/@khalid.mtwaly/building-a-secure-ai-job-orchestration-platform-with-fastapi-google-cloud-run-adk-and-mcp-a77f1659fc1a

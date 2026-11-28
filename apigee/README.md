# Internal Cloud Run & Regional Internal Load Balancer Architecture

This repository deploys an internal, VPC-backed Google Cloud Run microservices stack fronted by **Regional Internal Application Load Balancers (`INTERNAL_MANAGED`)**, self-signed TLS certificates, and **Private Service Connect (PSC)** service attachments.

## Services

- **`fastapi-job-proxy-internal`** (`fastapi-job-proxy/`): Internal proxy service that mints custom-audience identity tokens and routes requests.
- **`jobs-agent-internal`** (`agent/jobs_agent/`): Vertex AI-powered agent service secured with IAM and custom audience validation (`jobs-agent`).
- **`toolbox-service-internal`** (`agent/deploy-toolbox/`): Internal database-backed toolbox service.

---

## Architecture Overview

1. **Custom VPC Network (`lb-network`)**:
   - `lb-subnet` (`10.1.2.0/24`): Hosts internal forwarding rules, Cloud Run Direct VPC egress, and the test VM (`vm-client`).
   - `proxy-only-subnet` (`10.129.0.0/23`, `REGIONAL_MANAGED_PROXY`): Required proxy-only subnet for regional `INTERNAL_MANAGED` load balancers.
   - `lb-psc-subnet` (`10.131.0.0/23`) & `lb-psc-subnet-toolbox-service` (`10.132.0.0/23`): `PRIVATE_SERVICE_CONNECT` NAT subnets for PSC service attachments.
2. **Serverless NEGs & Internal HTTPS Load Balancers**:
   - All Cloud Run services use `--ingress=internal` and are exposed via serverless Network Endpoint Groups (NEGs), backend services, URL maps, target HTTPS proxies (`lb-self-cert`), and regional forwarding rules on port `443`.
3. **Private Service Connect (PSC)**:
   - Service attachments expose the proxy and toolbox forwarding rules for private cross-VPC consumption.

---

## Prerequisites

- Google Cloud CLI (`gcloud`) authenticated with permissions for Cloud Run, Compute Engine, IAM, and VPC networking.
- `openssl` available locally to generate the self-signed certificate.
- Set the required environment variables in your terminal before starting:

```bash
export GOOGLE_CLOUD_PROJECT="your-project-id"
export REGION="your-region"           # e.g., us-central1
export ZONE="your-zone"               # e.g., us-central1-a
export GOOGLE_CLOUD_LOCATION="$REGION"

# Service account & database configuration
export TARGET_SA="498580508531-compute@developer.gserviceaccount.com"
export DB_PASSWORD="your-db-password"
export DB_INSTANCE="your-db-instance"
export DB_NAME="your-db-name"

# Populated dynamically after each forwarding rule is created
export AGENT_URL_INTERNAL=""
export TOOLBOX_URL_INTERNAL=""
```

---

## Deployment Guide

### 1. Deploy `fastapi-job-proxy-internal` & Create Base VPC

```bash
cd fastapi-job-proxy/

gcloud run deploy fastapi-job-proxy-internal \
  --source . \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --allow-unauthenticated \
  --ingress=internal \
  --set-env-vars "AGENT_API_URL=$AGENT_URL_INTERNAL,API_URL=$TOOLBOX_URL_INTERNAL,TARGET_SA=$TARGET_SA,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION" \
  --service-account="$TARGET_SA"

gcloud compute networks create lb-network \
  --subnet-mode=custom \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute networks subnets create lb-subnet \
  --network=lb-network \
  --range=10.1.2.0/24 \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute networks subnets create proxy-only-subnet \
  --purpose=REGIONAL_MANAGED_PROXY \
  --role=ACTIVE \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network=lb-network \
  --range=10.129.0.0/23
```

### 2. Configure Load Balancer for `fastapi-job-proxy-internal`

```bash
gcloud compute network-endpoint-groups create fastapi-job-proxy-neg \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network-endpoint-type=serverless \
  --cloud-run-service=fastapi-job-proxy-internal

gcloud compute backend-services create fastapi-job-proxy-backend \
  --load-balancing-scheme=INTERNAL_MANAGED \
  --protocol=HTTPS \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute backend-services add-backend fastapi-job-proxy-backend \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network-endpoint-group=fastapi-job-proxy-neg \
  --network-endpoint-group-region="$REGION"

gcloud compute url-maps create fastapi-job-proxy-url-map \
  --default-service=fastapi-job-proxy-backend \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"
```

### 3. Generate Self-Signed Certificate & Configure HTTPS + Firewall

```bash
mkdir -p certs
openssl ecparam -name prime256v1 -genkey -noout -out certs/cert.key
openssl req -new -key certs/cert.key -out certs/cert.csr
openssl x509 -req \
  -signkey certs/cert.key \
  -in certs/cert.csr \
  -out certs/cert.crt \
  -extensions extension_requirements \
  -days 365

gcloud compute ssl-certificates create lb-self-cert \
  --certificate=certs/cert.crt \
  --private-key=certs/cert.key \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute target-https-proxies create serverless-lb-target-proxy \
  --ssl-certificates=lb-self-cert \
  --url-map=fastapi-job-proxy-url-map \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute forwarding-rules create serverless-lb-forwarding-rule \
  --load-balancing-scheme=INTERNAL_MANAGED \
  --network=lb-network \
  --subnet=lb-subnet \
  --target-https-proxy=serverless-lb-target-proxy \
  --target-https-proxy-region="$REGION" \
  --region="$REGION" \
  --ports=443 \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute firewall-rules create fw-allow-https \
  --network=lb-network \
  --allow=tcp:443 \
  --direction=INGRESS \
  --source-ranges=0.0.0.0/0 \
  --target-tags=allow-https \
  --project="$GOOGLE_CLOUD_PROJECT"
```

### 4. Create Client VM & PSC Attachment for Proxy

```bash
gcloud compute instances create vm-client \
  --image-family=debian-12 \
  --image-project=debian-cloud \
  --tags=allow-ssh \
  --network=lb-network \
  --subnet=lb-subnet \
  --zone="$ZONE" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute firewall-rules create fw-allow-ssh \
  --network=lb-network \
  --action=allow \
  --direction=ingress \
  --target-tags=allow-ssh \
  --rules=tcp:22 \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute networks subnets create lb-psc-subnet \
  --purpose=PRIVATE_SERVICE_CONNECT \
  --region="$REGION" \
  --network=lb-network \
  --range=10.131.0.0/23 \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute service-attachments create lb-psc-sa \
  --region="$REGION" \
  --producer-forwarding-rule=serverless-lb-forwarding-rule \
  --connection-preference=ACCEPT_AUTOMATIC \
  --nat-subnets=lb-psc-subnet \
  --project="$GOOGLE_CLOUD_PROJECT"
```

### 5. Deploy & Expose `jobs-agent-internal`

```bash
cd ../agent/

gcloud run deploy jobs-agent-internal \
  --source=jobs_agent \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --ingress=internal \
  --set-env-vars "TOOLBOX_URL=$TOOLBOX_URL_INTERNAL,AGENT_API_URL=$AGENT_URL_INTERNAL,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION,GOOGLE_GENAI_USE_VERTEXAI=TRUE"

gcloud run services add-iam-policy-binding jobs-agent-internal \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$REGION" \
  --member="serviceAccount:$TARGET_SA" \
  --role="roles/run.invoker"

gcloud run services update jobs-agent-internal \
  --add-custom-audiences=jobs-agent \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$REGION" \
  --service-account="$TARGET_SA" \
  --network=lb-network \
  --subnet=lb-subnet

gcloud compute network-endpoint-groups create jobs-agent-neg \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network-endpoint-type=serverless \
  --cloud-run-service=jobs-agent-internal

gcloud compute backend-services create jobs-agent-backend \
  --load-balancing-scheme=INTERNAL_MANAGED \
  --protocol=HTTPS \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute backend-services add-backend jobs-agent-backend \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network-endpoint-group=jobs-agent-neg \
  --network-endpoint-group-region="$REGION"

gcloud compute url-maps create jobs-agent-url-map \
  --default-service=jobs-agent-backend \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute target-https-proxies create serverless-lb-target-proxy-jobs-agent \
  --ssl-certificates=lb-self-cert \
  --url-map=jobs-agent-url-map \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute forwarding-rules create serverless-lb-forwarding-rule-jobs-agent \
  --load-balancing-scheme=INTERNAL_MANAGED \
  --network=lb-network \
  --subnet=lb-subnet \
  --target-https-proxy=serverless-lb-target-proxy-jobs-agent \
  --target-https-proxy-region="$REGION" \
  --region="$REGION" \
  --ports=443 \
  --project="$GOOGLE_CLOUD_PROJECT"
```

Capture the assigned internal IP of `serverless-lb-forwarding-rule-jobs-agent` (e.g., `10.1.2.5`) and update `fastapi-job-proxy-internal`:

```bash
AGENT_IP=$(gcloud compute forwarding-rules describe serverless-lb-forwarding-rule-jobs-agent \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --format="value(IPAddress)")
export AGENT_URL_INTERNAL="https://${AGENT_IP}"

gcloud run services update fastapi-job-proxy-internal \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$REGION" \
  --set-env-vars "AGENT_API_URL=$AGENT_URL_INTERNAL,API_URL=$TOOLBOX_URL_INTERNAL,TARGET_SA=$TARGET_SA,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION" \
  --service-account="$TARGET_SA" \
  --network=lb-network \
  --subnet=lb-subnet \
  --vpc-egress=private-ranges-only
```

### 6. Deploy & Expose `toolbox-service-internal`

```bash
# Run from agent/
gcloud run deploy toolbox-service-internal \
  --source=deploy-toolbox/ \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --ingress=internal \
  --set-env-vars "DB_PASSWORD=$DB_PASSWORD,DB_INSTANCE=$DB_INSTANCE,DB_NAME=$DB_NAME,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,REGION=$REGION,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION"

gcloud run services add-iam-policy-binding toolbox-service-internal \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$REGION" \
  --member="serviceAccount:$TARGET_SA" \
  --role="roles/run.invoker"

gcloud run services update toolbox-service-internal \
  --add-custom-audiences=jobs-agent \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$REGION" \
  --service-account="$TARGET_SA" \
  --network=lb-network \
  --subnet=lb-subnet

gcloud compute network-endpoint-groups create toolbox-service-neg \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network-endpoint-type=serverless \
  --cloud-run-service=toolbox-service-internal

gcloud compute backend-services create toolbox-service-backend \
  --load-balancing-scheme=INTERNAL_MANAGED \
  --protocol=HTTPS \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute backend-services add-backend toolbox-service-backend \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --network-endpoint-group=toolbox-service-neg \
  --network-endpoint-group-region="$REGION"

gcloud compute url-maps create toolbox-service-url-map \
  --default-service=toolbox-service-backend \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute target-https-proxies create serverless-lb-target-toolbox-service \
  --ssl-certificates=lb-self-cert \
  --url-map=toolbox-service-url-map \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute forwarding-rules create serverless-lb-forwarding-rule-toolbox-service \
  --load-balancing-scheme=INTERNAL_MANAGED \
  --network=lb-network \
  --subnet=lb-subnet \
  --target-https-proxy=serverless-lb-target-toolbox-service \
  --target-https-proxy-region="$REGION" \
  --region="$REGION" \
  --ports=443 \
  --project="$GOOGLE_CLOUD_PROJECT"
```

Capture the assigned internal IP of `serverless-lb-forwarding-rule-toolbox-service` (e.g., `10.1.2.7`), update both upstream Cloud Run services, and create the toolbox PSC attachment:

```bash
TOOLBOX_IP=$(gcloud compute forwarding-rules describe serverless-lb-forwarding-rule-toolbox-service \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --format="value(IPAddress)")
export TOOLBOX_URL_INTERNAL="https://${TOOLBOX_IP}"

gcloud run services update fastapi-job-proxy-internal \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$REGION" \
  --set-env-vars "AGENT_API_URL=$AGENT_URL_INTERNAL,API_URL=$TOOLBOX_URL_INTERNAL,TARGET_SA=$TARGET_SA,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION"

gcloud run services update jobs-agent-internal \
  --region="$REGION" \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --set-env-vars "TOOLBOX_URL=$TOOLBOX_URL_INTERNAL,AGENT_API_URL=$AGENT_URL_INTERNAL,GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_CLOUD_LOCATION=$GOOGLE_CLOUD_LOCATION,GOOGLE_GENAI_USE_VERTEXAI=TRUE"

gcloud compute networks subnets create lb-psc-subnet-toolbox-service \
  --purpose=PRIVATE_SERVICE_CONNECT \
  --region="$REGION" \
  --network=lb-network \
  --range=10.132.0.0/23 \
  --project="$GOOGLE_CLOUD_PROJECT"

gcloud compute service-attachments create lb-psc-sa-toolbox-service \
  --region="$REGION" \
  --producer-forwarding-rule=serverless-lb-forwarding-rule-toolbox-service \
  --connection-preference=ACCEPT_AUTOMATIC \
  --nat-subnets=lb-psc-subnet-toolbox-service \
  --project="$GOOGLE_CLOUD_PROJECT"
```

---

## Verification & Testing

List all internal forwarding rule IPs:

```bash
gcloud compute forwarding-rules list --project="$GOOGLE_CLOUD_PROJECT"
```

SSH into `vm-client` to test the internal HTTPS endpoints (`-k` bypasses self-signed certificate verification):

```bash
gcloud compute ssh vm-client \
  --zone="$ZONE" \
  --project="$GOOGLE_CLOUD_PROJECT"
```

Inside `vm-client`:

```bash
export PROXY_LB_IP="10.1.2.4"        # Replace with serverless-lb-forwarding-rule IP
export JOBS_AGENT_LB_IP="10.1.2.5"   # Replace with serverless-lb-forwarding-rule-jobs-agent IP

# 1. Generate an OIDC token with custom audience "jobs-agent"
curl --request POST \
  --url "https://${PROXY_LB_IP}/generate-token" \
  --header 'Content-Type: application/json' \
  --data '{
    "client_id": "jobs-agent"
  }' -k

export TOKEN="<PASTE_GENERATED_JWT_TOKEN>"

# 2. Query /search-jobs via the proxy
curl --request POST \
  --url "https://${PROXY_LB_IP}/search-jobs" \
  --header "Authorization: Bearer $TOKEN" \
  --header 'Content-Type: application/json' \
  --data '{
    "role": "Backend",
    "tech_stack": "Angular"
  }' -k

# 3. Create an agent session directly via the jobs-agent internal LB
curl --request POST \
  --url "https://${JOBS_AGENT_LB_IP}/apps/workspace/users/user/sessions" \
  --header "Authorization: Bearer $TOKEN" \
  --header 'Content-Type: application/json' \
  --data '{
    "appName": "workspace"
  }' -k
```
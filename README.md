# Secure Distributed System with Observability

This project implements a secure distributed architecture that fulfills the provided assignment requirements.

## Components
- **Nginx**: Gateway. Performs HTTPS termination, load balancing across 3 API instances, and rate limiting (10 req/sec, burst 20).
- **API Services**: 3 instances of a FastAPI application. Validates JWT, generates UUID request ID, logs to PostgreSQL, and queues messages to RabbitMQ.
- **RabbitMQ**: Message broker managing the distributed queue.
- **Worker Service**: Processes messages asynchronously from the queue and updates state/logging in PostgreSQL.
- **PostgreSQL**: Stores Audit Logs and overall Request States.

## How to run

1. Run Docker Compose:
```bash
docker-compose up --build -d
```

2. The services will take a moment to initialize. Since self-signed certificates were used, Nginx will handle HTTPS. 

3. Generate a JWT token to interact with the API:
```bash
curl -k https://localhost/token?user=myuser
```

4. Send tasks:
```bash
curl -k -X POST https://localhost/task \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"data": "Test payload"}'
```

The response will contain the `request_id` and the `handled_by` showing which backend API instance processed the request.

5. MitM Analysis:
You can use tools like Wireshark or `mitmproxy` to observe the traffic. Due to the HTTPS configuration on Nginx, MITM attempts will encounter SSL validation errors or will only show encrypted payloads unless the MITM proxy is specifically trusted securely.

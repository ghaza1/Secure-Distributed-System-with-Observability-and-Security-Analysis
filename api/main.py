from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
import uuid
import os
import pika
import psycopg2
import json
from datetime import datetime
from pydantic import BaseModel

app = FastAPI()
security = HTTPBearer()

INSTANCE_ID = os.getenv("INSTANCE_ID", "api-unknown")
JWT_SECRET = os.getenv("JWT_SECRET", "supersecretjwtkey")
DB_HOST = os.getenv("DB_HOST", "db")
DB_USER = os.getenv("DB_USER", "appuser")
DB_PASS = os.getenv("DB_PASS", "apppass")
DB_NAME = os.getenv("DB_NAME", "appdb")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")

def get_db_connection():
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASS,
            dbname=DB_NAME
        )
        return conn
    except Exception as e:
        print(f"Database connection error: {e}")
        return None

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

class TaskRequest(BaseModel):
    data: str

@app.post("/task")
def create_task(req: TaskRequest, request: Request, payload: dict = Depends(verify_token)):
    req_id = str(uuid.uuid4())
    client_ip = request.client.host
    user = payload.get("sub", "unknown")

    # Log to DB
    conn = get_db_connection()
    if conn:
        with conn.cursor() as cur:
            # 5. API logs RECEIVED and AUTHENTICATED states
            cur.execute(
                "INSERT INTO audit_logs (service_name, request_id, action_performed, status, source) VALUES (%s, %s, %s, %s, %s)",
                (INSTANCE_ID, req_id, "Log RECEIVED state", "success", "client")
            )
            cur.execute(
                "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
                (req_id, "RECEIVED")
            )
            
            cur.execute(
                "INSERT INTO audit_logs (service_name, request_id, action_performed, status, source) VALUES (%s, %s, %s, %s, %s)",
                (INSTANCE_ID, req_id, "Log AUTHENTICATED state", "success", "service")
            )
            cur.execute(
                "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
                (req_id, "AUTHENTICATED")
            )
        conn.commit()
        conn.close()

    # Send to RabbitMQ
    try:
        credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
        connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST, credentials=credentials))
        channel = connection.channel()
        channel.queue_declare(queue='task_queue', durable=True)
        message = {
            "request_id": req_id,
            "data": req.data,
            "source_instance": INSTANCE_ID,
            "user": user
        }
        channel.basic_publish(
            exchange='',
            routing_key='task_queue',
            body=json.dumps(message),
            properties=pika.BasicProperties(
                delivery_mode=2,  # make message persistent
            ))
        connection.close()

        # Update state
        conn = get_db_connection()
        if conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO audit_logs (service_name, request_id, action_performed, status, source) VALUES (%s, %s, %s, %s, %s)",
                    (INSTANCE_ID, req_id, "Log QUEUED state", "success", "service")
                )
                cur.execute(
                    "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
                    (req_id, "QUEUED")
                )
            conn.commit()
            conn.close()

    except Exception as e:
        print(f"RabbitMQ error: {e}")
        raise HTTPException(status_code=500, detail="Failed to queue task")

    return {
        "message": "Task queued successfully",
        "request_id": req_id,
        "handled_by": INSTANCE_ID
    }

@app.get("/token")
def generate_token(user: str = "testuser"):
    token = jwt.encode({"sub": user}, JWT_SECRET, algorithm="HS256")
    return {"access_token": token}

@app.get("/health")
def health():
    return {"status": "ok", "instance": INSTANCE_ID}

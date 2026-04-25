import os
import pika
import psycopg2
import json
import time

DB_HOST = os.getenv("DB_HOST", "db")
DB_USER = os.getenv("DB_USER", "appuser")
DB_PASS = os.getenv("DB_PASS", "apppass")
DB_NAME = os.getenv("DB_NAME", "appdb")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")

def get_db_connection():
    while True:
        try:
            conn = psycopg2.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASS,
                dbname=DB_NAME
            )
            return conn
        except Exception as e:
            print(f"Waiting for database... {e}")
            time.sleep(2)

def callback(ch, method, properties, body):
    data = json.loads(body)
    req_id = data.get("request_id")
    source = data.get("source_instance")
    
    print(f" [x] Received {req_id} from {source}")
    
    conn = get_db_connection()
    with conn.cursor() as cur:
        # Worker logs CONSUMED state
        cur.execute(
            "INSERT INTO audit_logs (service_name, request_id, action_performed, status, source) VALUES (%s, %s, %s, %s, %s)",
            ("worker", req_id, "Log CONSUMED state", "success", "service")
        )
        cur.execute(
            "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
            (req_id, "CONSUMED")
        )
    conn.commit()

    # Process task securely (demo: just sleep)
    time.sleep(1)

    with conn.cursor() as cur:
        # Worker logs PROCESSED state
        cur.execute(
            "INSERT INTO audit_logs (service_name, request_id, action_performed, status, source) VALUES (%s, %s, %s, %s, %s)",
            ("worker", req_id, "Log PROCESSED state", "success", "service")
        )
        # Update State
        cur.execute(
            "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
            (req_id, "PROCESSED")
        )
    conn.commit()
    conn.close()

    print(f" [x] Done {req_id}")
    ch.basic_ack(delivery_tag=method.delivery_tag)

def main():
    # Wait for RabbitMQ
    connection = None
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    while not connection:
        try:
            connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST, credentials=credentials))
        except pika.exceptions.AMQPConnectionError:
            print("Waiting for RabbitMQ...")
            time.sleep(2)

    channel = connection.channel()
    channel.queue_declare(queue='task_queue', durable=True)
    
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue='task_queue', on_message_callback=callback)

    print(' [*] Waiting for messages. To exit press CTRL+C')
    channel.start_consuming()

if __name__ == '__main__':
    main()

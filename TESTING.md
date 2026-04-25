# Comprehensive System Testing Guide

This guide covers all the necessary `curl` commands to fully test and verify the requirements of the Secure Distributed System.

Before running the tests, ensure your system is up and running:
```bash
docker compose -f docker-compose.prod.yml up --build -d
```

*(Note: If using the development compose, simply use `docker compose up --build -d` and ensure your database is named `appdb` with user `appuser` per `.env.example`)*

---

### 0. Setup: Generate Authorization Token
First, we need to generate a JWT token to interact with the protected API. We will store it in an environment variable to easily reuse it in subsequent tests.

```bash
# Generate the token and extract just the string
export TOKEN=$(curl -s -k "https://178.128.154.184/token?user=tester" | grep -o '"access_token":"[^"]*' | grep -o '[^"]*$')

# Verify we got it
echo "Your Token: $TOKEN"
```

---

### 1. Normal Request Must Work
Verify that a valid, authenticated request successfully makes it into the system.

**Command:**
```bash
curl -k -i -X POST https://178.128.154.184/task \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"data": "Test normal request"}'
```

**Expected Result:**
✅ `HTTP/1.1 200 OK` 
✅ JSON response containing `"message":"Task queued successfully"`, a unique `"request_id"`, and `"handled_by"`.

---

### 2. Load Balancing Must Distribute Requests
We have 3 API instances (`api1`, `api2`, `api3`). Let's send 6 requests and prove Nginx distributes them evenly.

**Command:**
```bash
for i in {1..6}; do 
  curl -s -k -X POST https://178.128.154.184/task \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d "{\"data\": \"Task $i\"}" | grep -o '"handled_by":"[^"]*"'
done
```

**Expected Result:**
✅ You will see the handler cycling through the instances, for example:
```text
"handled_by":"api1"
"handled_by":"api2"
"handled_by":"api3"
"handled_by":"api1"
...
```

---

### 3. Unauthorized Requests Must Fail
Let's attempt to access the endpoint without a token, and then with a fake token.

**Command (No Token):**
```bash
curl -k -i -X POST https://178.128.154.184/task \
  -H "Content-Type: application/json" \
  -d '{"data": "Unauthorized request"}'
```

**Command (Invalid Token):**
```bash
curl -k -i -X POST https://178.128.154.184/task \
  -H "Authorization: Bearer INVALID_TOKEN_STRING" \
  -H "Content-Type: application/json" \
  -d '{"data": "Bad token request"}'
```

**Expected Result:**
✅ Both requests must generate an `HTTP/1.1 401 Unauthorized` or `HTTP/1.1 403 Forbidden` response. The system cleanly blocks access at the API layer.

---

### 4. Rate Limiting Must Block Excessive Requests
Nginx is strictly configured to allow `10r/s` with a burst of `20`. Firing 50 requests simultaneously will trigger the rate limiter.

**Command:**
```bash
for i in {1..50}; do 
  curl -k -s -o /dev/null -w "%{http_code}\n" -X POST https://178.128.154.184/task \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"data": "Spam request"}' & 
done; wait
```

**Expected Result:**
✅ The first ~20-30 responses will be `200` (success). 
✅ The remaining requests will return `503` (Service Temporarily Unavailable), proving Nginx drops the traffic to protect backend services.

---

### 5. Messages Must Flow Through RabbitMQ
To verify the worker is actively pulling these messages off the RabbitMQ queue, we check the worker logs.

**Command:**
```bash
docker compose logs --tail=10 worker
```

**Expected Result:**
✅ The logs will show the worker receiving the Request IDs from RabbitMQ:
```text
worker-1  |  [x] Received 8665a27e-... from api1
worker-1  |  [x] Done 8665a27e-...
```

---

### 6. Logs Must Be Stored in Database
The database enforces strict state tracking to observe the flow from end to end.

**Command (View Request States):**
Check if all state transitions (`RECEIVED` → `AUTHENTICATED` → `QUEUED` → `CONSUMED` → `PROCESSED`) successfully recorded.
```bash
# Assumes you are using the prod compose environment. 
# (If using dev, username/db might just be 'appuser'/ 'appdb' instead of referencing .env)
docker compose exec db psql -U prod_user -d proddb -c "SELECT * FROM request_states;"
```

**Command (View Full Audit Trail):**
```bash
docker compose exec db psql -U prod_user -d proddb -c "SELECT * FROM audit_logs;"
```

**Expected Result:**
✅ The database tables will be populated with specific timestamped logs detailing which exact container handled which event, proving total transparency and observability in the distributed flow.
----------------
The `curl` command in your test is sending an HTTP request, and the specific flags used are designed to run a fast, silent load test that only prints out the final HTTP status code. 

Here is what each part of that specific `curl` command means:

* `curl`: The command-line tool used to transfer data over network protocols (like HTTP/HTTPS).
* `-k` (or `--insecure`): Tells `curl` to skip verifying the SSL/TLS certificate. This is necessary because the server is using a self-signed certificate right now.
* `-s` (or `--silent`): Mutes `curl`'s normal progress meter and error messages.
* `-o /dev/null` (or `--output`): Discards the actual response body (the JSON payload) from the server by piping it into the void (null). We don't care about the content of the response for this load test, only the status code.
* `-w "%{http_code}\n"` (or `--write-out`): Tells `curl` to print out custom information after the request is complete. `%{http_code}` extracts just the HTTP response status code (e.g., `200` or `503`) and `\n` adds a new line.
* `-X POST`: Specifies that this is an HTTP POST request.
* `https://.../task`: The target URL of your Nginx endpoint.
* `-H "..."`: Adds an HTTP header. One for your Authorization token, and another telling the server the payload is JSON.
* `-d '{"data": "..."}'`: The actual JSON data payload being sent to the server.
* `&`: The ampersand at the very end of the command tells your bash shell to run this process in the background. Because it's in a `for` loop of 50, bash rapidly spawns 50 parallel background tasks, hitting Nginx with simultaneous traffic.

The `wait` command after the loop tells bash to pause and wait for all those 50 background `curl` jobs to finish before returning control to your terminal.
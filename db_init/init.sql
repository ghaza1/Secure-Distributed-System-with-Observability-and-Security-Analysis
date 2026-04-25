DROP TABLE IF EXISTS audit_logs;
DROP TABLE IF EXISTS request_states;

CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    service_name VARCHAR(50) NOT NULL,
    request_id UUID NOT NULL,
    action_performed VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL,
    source VARCHAR(50) NOT NULL
);

CREATE TABLE request_states (
    id SERIAL PRIMARY KEY,
    request_id UUID NOT NULL,
    state VARCHAR(50) NOT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

# SupportRAG AI — Backend

## Setup and Run

### Prerequisites
- Python 3.11+
- Poetry or pip
- PostgreSQL running locally
- ChromaDB running locally
- Ollama with a model installed (e.g., `llama3.2`)

### 1. Install dependencies
```bash
python -m venv venv
source venv/Scripts/activate  # Windows
# or: source venv/bin/activate  # Linux/macOS
pip install -r requirements.txt
```

### 2. Environment
```bash
cp .env.example .env
# Edit .env with your local settings
```

### 3. Run the backend
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 4. Access the API
- API docs: http://127.0.0.1:8000/docs
- Health endpoint: http://127.0.0.1:8000/health

### 4. Test the health endpoint
```bash
curl http://127.0.0.1:8000/health
```

### 5. Seed demo login credentials (local development only)
```bash
python scripts/seed_demo_users.py
```

| Role | Username | Email | Password |
| :--- | :--- | :--- | :--- |
| Admin | `admin` | `admin@assistiq.local` | `AdminDemo123!` |
| Agent | `agent` | `agent@assistiq.local` | `AgentDemo123!` |
| Customer | `customer` | `customer@assistiq.local` | `CustomerDemo123!` |

> **Warning:** Do not seed or use demo credentials in production.
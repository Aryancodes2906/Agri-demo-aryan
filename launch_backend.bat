@echo off
python -c "from app import app; import uvicorn; uvicorn.run(app, host='127.0.0.1', port=8001, access_log=True)"
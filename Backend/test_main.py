from fastapi import FastAPI
from fastapi.responses import FileResponse
from pathlib import Path

app = FastAPI()

@app.get("/")
async def root():
    return {"message": "Test working"}

@app.get("/test")
async def test():
    return {"message": "Test endpoint working"}

@app.get("/uploads/{file_path:path}")
async def serve_file(file_path: str):
    print(f"DEBUG: Serving file: {file_path}")
    file_location = Path("uploads") / file_path
    print(f"DEBUG: Full path: {file_location}")
    print(f"DEBUG: Exists: {file_location.exists()}")
    
    if file_location.exists() and file_location.is_file():
        return FileResponse(file_location)
    else:
        return {"error": "File not found", "path": str(file_location)}

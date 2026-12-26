from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from api.analyze import app

@app.get("/")
def home():
    return FileResponse("index.html")

app.mount("/static", StaticFiles(directory="static"), name="static")

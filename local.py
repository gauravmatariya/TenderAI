from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from api.analyze import app

@app.get("/")
def home():
    return FileResponse("index.html")

app.mount("/static", StaticFiles(directory="static"), name="static")
from api.workspace import app as workspace_app
app.include_router(workspace_app.router)

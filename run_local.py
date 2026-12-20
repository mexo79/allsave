"""Open the local browser only after Uvicorn has bound its port."""
import sys
import threading
import webbrowser
import uvicorn

def serve(creator=True):
    port = 8766 if creator else 8765
    module = "creator_api:app" if creator else "main:app"
    server = uvicorn.Server(uvicorn.Config(module, host="127.0.0.1", port=port, access_log=False))
    stopped = threading.Event()

    def open_when_ready():
        while not stopped.wait(.15):
            if server.started:
                webbrowser.open(f"http://127.0.0.1:{port}/")
                return

    threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        server.run()
    finally:
        stopped.set()

if __name__ == "__main__":
    serve("--standard" not in sys.argv)

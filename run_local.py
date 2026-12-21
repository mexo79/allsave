"""Open the local browser only after Uvicorn is ready."""
import errno
import socket
import sys
import threading
import webbrowser

import uvicorn


def bind_local(port, fallback=False):
    sock = socket.socket()
    try:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            if not fallback or exc.errno not in {errno.EADDRINUSE, 10048}:
                raise
            # An existing instance keeps its own jobs, tab and prepared files.
            sock.bind(("127.0.0.1", 0))
        return sock
    except BaseException:
        sock.close()
        raise


def serve(creator=True):
    with bind_local(8766 if creator else 8765, fallback=creator) as sock:
        port = sock.getsockname()[1]
        if creator:
            import creator_api
            creator_api.PORT = port
            app = creator_api.app
        else:
            app = "main:app"
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False))
        stopped = threading.Event()

        def open_when_ready():
            while not stopped.wait(.15):
                if server.started:
                    webbrowser.open(f"http://127.0.0.1:{port}/")
                    return

        threading.Thread(target=open_when_ready, daemon=True).start()
        try:
            server.run(sockets=[sock])
        finally:
            stopped.set()


if __name__ == "__main__":
    serve("--standard" not in sys.argv)

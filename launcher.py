"""Windows launcher for Nature Gallery."""
import os
import sys
import threading
import webbrowser
from pathlib import Path

if getattr(sys, "frozen", False):
    data_dir = Path(sys.executable).resolve().parent
    os.environ.setdefault("NG_DATA_DIR", str(data_dir))
    sys.path.insert(0, str(Path(sys._MEIPASS)))

import app as gallery
from werkzeug.serving import make_server


def main():
    server = make_server("127.0.0.1", 0, gallery.app, threaded=True)
    port = server.server_port
    if not os.environ.get("APP_BASE_URL"):
        gallery.REDIRECT = f"http://127.0.0.1:{port}/callback"
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        with gallery.app.test_client() as client:
            response = client.get("/settings")
            Path(sys.argv[2]).write_text(
                f"port={port}\nsettings={response.status_code}\n"
                f"contains_key_form={'YT_KEY' in response.get_data(as_text=True)}\n",
                encoding="utf-8",
            )
        server.server_close()
        return
    page = "/" if os.environ.get("YT_KEY") else "/settings"
    threading.Thread(
        target=webbrowser.open,
        args=(f"http://127.0.0.1:{port}{page}",),
        daemon=True,
    ).start()
    server.serve_forever()


if __name__ == "__main__":
    main()

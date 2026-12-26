"""Run a read-only dashboard on IPv4 loopback. No outbound requests."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from rsi_board_data import config, read, snapshot, require

ASSETS={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),
        "/style.css":("style.css","text/css")}
CSP=("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
     "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send_error(self,code,*args):
        self.reply(code)

    def reply(self,code,raw=b"",mime="text/plain"):
        self.send_response_only(code)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy",CSP)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        host="127.0.0.1:"+str(self.server.server_port)
        origin="http://"+host
        if (self.headers.get_all("Host")!=[host] or
                self.headers.get_all("Origin",[]) not in ([],[origin]) or
                self.headers.get_all("Sec-Fetch-Site",[]) not in ([],["same-origin"],["none"]) or
                any(not r.startswith(origin+"/") for r in self.headers.get_all("Referer",[])) or
                self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Content-Length")):
            return self.reply(403)
        if self.requestline.split()[1]!=self.path:
            return self.reply(404)
        try:
            if self.path=="/api/rsi":
                c=config(self.server.path)
                require(c["port"]==self.server.server_port)
                raw=json.dumps(snapshot(c),ensure_ascii=False,allow_nan=False).encode()
                mime="application/json"
            elif self.path in ASSETS:
                name,mime=ASSETS[self.path]
                raw=read(HERE.parent/"web/rsi"/name,private=False)
            else:
                return self.reply(404)
        except Exception:
            return self.reply(503)
        self.reply(200,raw,mime)


class Board(HTTPServer):
    def server_bind(self):
        # Avoid HTTPServer's host name resolution.
        self.socket.bind(self.server_address)
        self.server_address=self.socket.getsockname()
        self.server_name,self.server_port=self.server_address

    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(3)
        return sock,addr

    def handle_error(self,*args):
        pass


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",required=True,type=Path)
    path=parser.parse_args().config
    port=config(path)["port"]
    with Board(("127.0.0.1",port),Handler) as server:
        server.path=path
        print(f"http://127.0.0.1:{port}/",flush=True)
        server.serve_forever()


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        sys.exit("Board unavailable")

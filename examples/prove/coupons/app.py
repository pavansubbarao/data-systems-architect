"""A tiny shop in Python and Postgres. The coupon SPRING may be used a fixed number of times."""
import os, psycopg2
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROUTES = {}
class App:
    def route(self, path, methods=("GET",)):
        def keep(fn): ROUTES[path] = fn; return fn
        return keep
app = App()

@app.route("/redeem", methods=["POST"])
def redeem():
    db = psycopg2.connect(os.environ["DATABASE_URL"]); cur = db.cursor()
    cur.execute("SELECT left_uses FROM coupon WHERE code = 'SPRING'")
    left = cur.fetchone()[0]
    if left <= 0:
        return "none left"
    cur.execute("UPDATE coupon SET left_uses = %s WHERE code = 'SPRING'", (left - 1,))
    cur.execute("INSERT INTO redemption (code) VALUES ('SPRING')")
    db.commit()
    return "redeemed"

class Web(BaseHTTPRequestHandler):
    def do_POST(self):
        try: code, text = 200, ROUTES[self.path]()
        except Exception as e: code, text = 500, repr(e)
        self.send_response(code); self.end_headers(); self.wfile.write(text.encode())
    def log_message(self, *a): pass

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ["APP_PORT"])), Web).serve_forever()

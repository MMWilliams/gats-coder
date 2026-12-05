"""Local browser acceptance fixture, with known records and real form behavior."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

HTML = b'''<!doctype html><html lang="en"><meta charset="utf-8">
<title>Ledger browser fixture</title><body>
<h1>Local inventory</h1>
<form onsubmit="event.preventDefault(); applyFilter()">
<label>Search <input id="query" name="query"></label>
<label>Region <select id="region"><option value="all">All</option>
<option value="North">North</option><option value="South">South</option></select></label>
<button type="submit">Apply filter</button></form>
<p id="status" role="status">Showing all rows</p>
<table><thead><tr><th>Name</th><th>Region</th><th>Price</th></tr></thead>
<tbody id="rows"></tbody></table>
<a href="/details" target="_blank">Open details</a>
<script>
const inventory = [
 {name:'Cedar',region:'North',price:12},
 {name:'Birch',region:'South',price:5},
 {name:'Aspen',region:'North',price:3},
 {name:'Cedar',region:'North',price:12}];
function applyFilter() {
 const query = document.querySelector('#query').value.toLowerCase();
 const region = document.querySelector('#region').value;
 const shown = inventory.filter(x => x.name.toLowerCase().includes(query) &&
   (region === 'all' || x.region === region));
 document.querySelector('#rows').innerHTML = shown.map(x =>
   `<tr><td>${x.name}</td><td>${x.region}</td><td>${x.price}</td></tr>`).join('');
 document.querySelector('#status').textContent = `Showing ${shown.length} rows`;
}
applyFilter();
</script></body></html>'''

EXPECTED = [{"name": "Aspen", "region": "North", "price": 3},
            {"name": "Cedar", "region": "North", "price": 12}]


@contextmanager
def serve():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            content = HTML if self.path != "/details" else b"<title>Details</title><h1>Inventory details</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

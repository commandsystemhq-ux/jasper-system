import http.server, socketserver, webbrowser, os

PORT = 8055
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
os.chdir(ROOT)

print(f"🖐️🧊 ورشة الهولوجرام شغالة محلياً على: http://localhost:{PORT}/laptop_client/holo_workshop.html")
webbrowser.open(f"http://localhost:{PORT}/laptop_client/holo_workshop.html")

with socketserver.TCPServer(("127.0.0.1", PORT), http.server.SimpleHTTPRequestHandler) as httpd:
    httpd.serve_forever()

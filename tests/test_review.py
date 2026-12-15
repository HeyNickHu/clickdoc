import io
import json
import threading
from http.client import HTTPConnection

from PIL import Image, ImageChops

from clickdoc.reviewer.server import ReviewServer


def test_review_loopback_and_shutdown(tmp_path, captures):
    out = tmp_path / "out"
    with ReviewServer(out, "demo", captures) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()

        def request(path, data=None, **headers):
            conn = HTTPConnection(server.host, timeout=5)
            headers["Content-Type"] = "application/json"
            body = json.dumps(data) if data is not None else None
            conn.request("POST" if body else "GET", path, body, headers)
            response = conn.getresponse()
            result = response.status, response.read()
            conn.close()
            return result

        try:
            url = server.prefix
            assert server.server_address[0] == "127.0.0.1"
            assert request("/data")[0] == 404
            assert request(url, Host="example.org")[0] == 404
            assert request(url)[0] == 200
            assert len(json.loads(request(url + "data")[1])["windows"]) == 3
            Image.new("RGB", (3128, 1964), "white").save(captures[1].raw)
            with Image.open(io.BytesIO(request(url + "preview/1/1")[1])) as thumb:
                assert thumb.width == 1440
            with Image.open(io.BytesIO(request(url + "full/1/1")[1])) as full:
                assert full.size == (3128, 1964)
                assert not ImageChops.difference(full, captures[1].render(1)).getbbox()
            assert request(url + "../README.md")[0] == 404
            step = {"id": 2, "title": "", "description": "test"}
            data = {"title": "changed", "steps": [step]}
            assert request(url + "export", data, Origin="https://example.org")[0] == 403
            assert request(url + "export", dict(data, steps=[step, step]))[0] == 400
            assert request(url + "export", data)[0] == 200
            thread.join(2)
            assert not thread.is_alive()
            assert "# changed" in (out / "README.md").read_text(encoding="utf-8")
            assert len(list((out / "assets").iterdir())) == 1
        finally:
            server.shutdown()

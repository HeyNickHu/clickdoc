import io
import json
import threading
from http.client import HTTPConnection

from PIL import Image, ImageChops

from clickdoc.reviewer.server import ReviewServer


def test_review_loopback_and_shutdown(tmp_path, captures, monkeypatch):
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
            # Upgrading the checkout during recording must not replace the UI
            # with files that require a different version of the renderer.
            monkeypatch.setattr(
                "clickdoc.reviewer.server.__file__", str(tmp_path / "server.py")
            )
            (tmp_path / "editor.js").write_text("incompatible update", encoding="utf-8")
            assert request(url)[0] == 200
            status, script = request(url + "editor.js")
            assert status == 200 and b"incompatible update" not in script
            assert {"brush", "ellipse"} <= set(
                json.loads(request(url + "data")[1])["markKinds"]
            )
            assert request(url + "editor.css")[0] == 200
            assert request(url + "server.py")[0] == 404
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
            assert request(url + "folder", {}, Origin="https://example.org")[0] == 403
            headers = {"Content-Length": str(8 * 1024 * 1024 + 1)}
            assert request(url + "draft", {}, **headers)[0] == 413
            assert request(url + "export", dict(data, output=str(tmp_path / "other")))[0] == 400
            assert not (tmp_path / "other").exists()
            assert request(url + "export", data, Origin="https://example.org")[0] == 403
            assert request(url + "export", dict(data, steps=[step, step]))[0] == 400
            bad_step = dict(step, edits={"marks": [{"kind": "mask", "points": [-1, 0, 1, 2]}]})
            assert request(url + "export", dict(data, steps=[bad_step]))[0] == 400
            assert not out.exists()
            step["edits"] = {
                "crop": [0, 5, 295, 170],
                "marks": [{"kind": "mask", "points": [2, 18, 25, 52]}],
            }
            step["point"] = [152, 87]
            step.update(window="Window", view="full")
            step["edits"].update(ring=100, ringColor="#2563eb")
            step["edits"]["marks"][0]["listNo"] = 1
            draft = {"doc": data, "revision": 2, "active": 2}
            assert request(url + "draft", draft, Origin="https://example.org")[0] == 403
            assert request(url + "draft", draft)[0] == 200
            assert request(url + "draft", dict(draft, revision=1))[0] == 409
            assert request(url + "draft", dict(draft, active=0, revision=3))[0] == 400
            assert json.loads(request(url + "data")[1])["draft"] == draft
            preview = json.loads(request(url + "document", data)[1])
            render = {"step": step, "mode": "full", "number": 1}
            status, body = request(url + "render", render)
            assert status == 200
            with Image.open(io.BytesIO(body)) as image:
                assert image.size == (295, 165)
                assert image.getpixel((15, 20)) == (23, 28, 27)
            assert not out.exists()
            assert request(url + "export", data)[0] == 200
            assert server.draft is None
            thread.join(2)
            assert not thread.is_alive()
            assert preview["markdown"] == (out / "README.md").read_text(encoding="utf-8")
            with (
                Image.open(io.BytesIO(body)) as rendered,
                Image.open(out / "assets" / "step_01.png") as exported,
            ):
                assert not ImageChops.difference(rendered, exported).getbbox()
            assert "# changed" in (out / "README.md").read_text(encoding="utf-8")
            assert len(list((out / "assets").iterdir())) == 1
        finally:
            server.shutdown()

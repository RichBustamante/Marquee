from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def test_spa_served_with_fallback(make_client, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (dist / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("nope")

    client: TestClient = make_client(static_dir=str(dist))
    assert "id=root" in client.get("/").text
    assert "id=root" in client.get("/requests/new").text  # client-side route
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/favicon.svg").text == "<svg/>"
    assert "nope" not in client.get("/../secret.txt").text
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.get("/api/health").json()["status"] == "ok"

"""Общие данные и функции тестов редактора."""
from tests.conftest import png_file

TEXT_LAYER = {"name": "Слой 1", "layer_type": "text", "z_index": 1,
              "content": {"text": "Привет", "x": 10, "y": 20, "width": 200, "height": 50,
                          "font": "Impact", "font_size": 40, "color": "#FFFFFF"}}


def upload(client, h, kind="meme"):
    resp = client.post("/files", headers=h, data={"file": png_file(), "kind": kind},
                       content_type="multipart/form-data")
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["path"]

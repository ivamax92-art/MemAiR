import io

from tests.conftest import auth_header
from tests.editor_helpers import upload


def test_file_validation(client):
    h = auth_header(client)
    bad = client.post("/files", headers=h, data={"file": (io.BytesIO(b"GIF89a...."), "x.gif")},
                      content_type="multipart/form-data")
    assert bad.status_code == 415
    assert client.get("/files/../app.py").status_code == 404
    path = upload(client, h)
    h2 = auth_header(client, email="b@example.com")
    assert client.delete(f"/files/{path}", headers=h2).status_code == 403
    assert client.delete(f"/files/{path}", headers=h).status_code == 204

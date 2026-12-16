from fileflow import create_app


def test_api_requires_authentication(tmp_path):
    app = create_app(
        {"DATABASE": tmp_path / "queue.db", "STORAGE": tmp_path, "API_TOKEN": "fixture"}
    )
    with app.test_client() as client:
        assert client.get("/api/jobs").status_code == 401
        assert client.get("/api/jobs", headers={"Authorization": "Bearer fixture"}).json == []

from app import app


def run_check():
    client = app.test_client()
    resp = client.get("/health")
    print("status_code:", resp.status_code)
    print(resp.get_json())


if __name__ == "__main__":
    run_check()

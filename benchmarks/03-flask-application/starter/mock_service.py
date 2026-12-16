from flask import Flask

app = Flask(__name__)


@app.get("/<scenario>")
def scenario(scenario):
    import time

    if scenario in {"timeout", "slow"}:
        time.sleep(2 if scenario == "timeout" else 0.2)
    if scenario == "redirect":
        return "", 302, {"Location": "/ok"}
    return scenario, 503 if scenario == "error" else 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8120)

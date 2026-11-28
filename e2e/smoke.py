"""Smoke tests of the deployed application (verification after a deploy, Jenkinsfile.verify).

Standard library only: runs in the pinned Python image without installing anything.
APP_URL: address of the application, default http://atmos.lan.
The deployed version is written to deployed-version.txt (name of the Jenkins build).
"""

import json
import os
import sys
import urllib.request

APP_URL = os.getenv("APP_URL", "http://atmos.lan").rstrip("/")
CITY = "Seoul"


def get(path: str) -> tuple[int, str]:
    with urllib.request.urlopen(f"{APP_URL}{path}", timeout=20) as response:
        return response.status, response.read().decode()


def check_frontend() -> None:
    status, body = get("/")
    assert status == 200, f"/ answered {status}"
    assert '<div id="root">' in body, "/ is not the Atmos page"


def check_version() -> None:
    status, body = get("/api/version")
    assert status == 200, f"/api/version answered {status}"
    version = json.loads(body)["version"]
    assert version and version != "dev", f"/api/version returned {version!r}, not an image tag"
    with open("deployed-version.txt", "w") as file:
        file.write(version)
    print(f"deployed version: {version}")


def check_weather() -> None:
    status, body = get(f"/api/weather/{CITY}")
    assert status == 200, f"/api/weather/{CITY} answered {status}"
    weather = json.loads(body)
    assert weather["city"] == CITY, f"weather for {weather['city']!r}, expected {CITY!r}"
    assert isinstance(weather["temperature"], int), "temperature is not a number"


def check_forecast() -> None:
    status, body = get(f"/api/forecast/{CITY}")
    assert status == 200, f"/api/forecast/{CITY} answered {status}"
    assert json.loads(body)["points"], "the forecast has no points"


CHECKS = [check_frontend, check_version, check_weather, check_forecast]


def main() -> int:
    failed = 0
    for check in CHECKS:
        try:
            check()
            print(f"PASS {check.__name__}")
        except Exception as error:  # every failure is reported, then the next check runs
            failed += 1
            print(f"FAIL {check.__name__}: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

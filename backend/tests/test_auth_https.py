"""Exercise the complete release ingress and real datastores in a disposable stack."""

import json
import os
import re
import socket
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx2 as httpx
import pytest

from app.identity.security import ACCESS_COOKIE, REFRESH_COOKIE

ORIGIN = os.getenv("DESK_AUTH_TEST_ORIGIN")
ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not ORIGIN, reason="Run backend/tests/run_m1_auth_https.sh.")
AUTH = "/api/v1/auth"
INCIDENTS = "/api/v1/incidents"
QUEUE = "/api/v1/queues/l1/incidents"
ACCESS_SECONDS = int(os.getenv("DESK_AUTH_TEST_ACCESS_SECONDS", "5"))
IDLE_SECONDS = int(os.getenv("DESK_AUTH_TEST_IDLE_SECONDS", "18"))


def tls() -> ssl.SSLContext:
    return ssl.create_default_context(
        cafile=os.environ.get("DESK_AUTH_TEST_CA", os.environ["DESK_AUTH_TEST_CERT"])
    )


def client() -> httpx.Client:
    return httpx.Client(base_url=ORIGIN, verify=tls(), timeout=12, trust_env=False)


def stack(*args: str, stdin: str | None = None) -> str:
    name = os.environ["DESK_AUTH_TEST_PROJECT"]
    assert re.fullmatch(r"service-desk-auth-test-[0-9]+", name)
    compose_files = ["-f", str(ROOT / "compose.yaml")]
    if os.getenv("DESK_AUTH_TEST_VITE") == "1":
        compose_files.extend(("-f", str(ROOT / "compose.dev.yaml")))
    compose_files.extend(("-f", os.environ["DESK_AUTH_TEST_OVERLAY"]))
    return subprocess.check_output(
        [
            "docker",
            "compose",
            "--project-name",
            name,
            *compose_files,
            *args,
        ],
        text=True,
        cwd=ROOT,
        timeout=180,
        input=stdin,
    ).strip()


def query(command: str) -> str:
    return stack(
        "exec",
        "-T",
        "postgres",
        "psql",
        "-XAt",
        "-U",
        "postgres",
        "-d",
        "service_desk",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        command,
    )


@pytest.fixture(scope="module")
def passwords() -> dict[str, str]:
    class PrivatePasswords(dict[str, str]):
        def __repr__(self) -> str:
            return "<private synthetic passwords>"

    return PrivatePasswords(
        json.loads(Path(os.environ["DESK_AUTH_TEST_PASSWORD_FILE"]).read_text())
    )


def post(
    connection: httpx.Client, path: str, token: str | None = None, **options: Any
) -> httpx.Response:
    headers = {"Origin": str(ORIGIN)}
    if token is not None:
        headers["X-CSRF-Token"] = token
    headers.update(options.pop("headers", {}))
    return connection.post(path, headers=headers, **options)


def login(
    connection: httpx.Client,
    username: str,
    password: str,
    extra_headers: dict[str, str] | None = None,
) -> httpx.Response:
    return post(
        connection,
        AUTH + "/login",
        headers={"X-Desk-Request": "1", **(extra_headers or {})},
        json={
            "identifier": username if "@" in username else f"{username.strip()}@example.invalid",
            "password": password,
        },
    )


def signed_in(connection: httpx.Client, name: str, passwords: dict[str, str]) -> str:
    result = login(connection, name, passwords[name])
    assert result.status_code == 200, result.status_code
    return result.json()["csrf_token"]


def wait_for_auth(passwords: dict[str, str]) -> None:
    deadline = time.monotonic() + 16
    with client() as connection:
        while time.monotonic() < deadline:
            response = login(connection, "priya", passwords["priya"])
            if response.status_code == 200:
                assert (
                    post(connection, AUTH + "/logout", response.json()["csrf_token"]).status_code
                    == 204
                )
                return
            assert response.status_code == 503
            time.sleep(0.5)
    pytest.fail("Authentication did not recover in the expected test window.")


def test_https_and_limiter_initialization(passwords: dict[str, str]) -> None:
    endpoint = urlsplit(str(ORIGIN))
    for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
        context = tls()
        context.minimum_version = context.maximum_version = version
        with (
            socket.create_connection((endpoint.hostname, endpoint.port), timeout=5) as connection,
            context.wrap_socket(connection, server_hostname=endpoint.hostname) as secure,
        ):
            expected = {ssl.TLSVersion.TLSv1_2: "TLSv1.2", ssl.TLSVersion.TLSv1_3: "TLSv1.3"}
            assert secure.version() == expected[version]
    with client() as connection:
        assert connection.get("/api/health/ready").status_code == 200
        assert connection.get("/api/health/redis").status_code == 200
        assert connection.get("/api/health/auth").status_code == 503
        response = login(connection, "maya", passwords["maya"])
        assert response.status_code == 503 and "set-cookie" not in response.headers
    wait_for_auth(passwords)
    with client() as connection:
        assert connection.get("/api/health/auth").status_code == 200
        html = connection.get("/login")
        assert html.headers["x-frame-options"] == "DENY"
        if os.getenv("DESK_AUTH_TEST_VITE") != "1":
            assert "frame-ancestors 'none'" in html.headers["content-security-policy"]


def test_login_cookie_csrf_and_rejected_credentials(passwords: dict[str, str]) -> None:
    with client() as connection:
        assert connection.get(AUTH + "/me").status_code == 401
        assert (
            login(
                connection, "maya", passwords["maya"], {"Origin": "https://example.invalid"}
            ).status_code
            == 403
        )
        assert (
            post(
                connection,
                AUTH + "/login",
                json={
                    "identifier": "maya@example.invalid",
                    "password": passwords["maya"],
                },
            ).status_code
            == 403
        )
        failures = (
            login(connection, "taylor", passwords["taylor"]),
            login(connection, "quinn", passwords["quinn"]),
            login(connection, "unknown-person", "synthetic-wrong-password"),
            login(connection, "maya", "synthetic-wrong-password"),
        )
        for failure in failures:
            assert failure.status_code == 401 and "set-cookie" not in failure.headers
            assert {k: v for k, v in failure.json().items() if k != "request_id"} == {
                "code": "unauthorized",
                "message": "Unauthorized",
            }
        result = login(connection, "  MAYA ", passwords["maya"])
        assert result.status_code == 200
        assert set(result.json()) == {"user", "csrf_token"}
        assert set(result.json()["user"]) == {"id", "display_name", "roles"}
        assert result.headers["cache-control"] == "no-store"
        cookies = result.headers.get_list("set-cookie")
        for name, path in ((ACCESS_COOKIE, "/api/v1"), (REFRESH_COOKIE, "/api/v1/auth")):
            cookie = next(header for header in cookies if header.startswith(name + "="))
            assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
            assert f"Path={path};" in cookie and "Domain=" not in cookie
            assert connection.cookies[name] not in result.text
        assert post(connection, AUTH + "/refresh").status_code == 403
        assert (
            post(
                connection,
                AUTH + "/logout",
                result.json()["csrf_token"],
                headers={
                    "Origin": "https://example.invalid",
                },
            ).status_code
            == 403
        )
        assert connection.get(AUTH + "/me").json()["display_name"] == "Maya Chen"
        legitimate = connection.cookies[ACCESS_COOKIE]
        with client() as rejected:
            assert (
                rejected.get(
                    AUTH + "/me",
                    headers={
                        "Cookie": f"{ACCESS_COOKIE}={legitimate.rsplit('.', 1)[0]}.invalid",
                    },
                ).status_code
                == 401
            )
            assert (
                rejected.get(
                    AUTH + "/csrf",
                    headers={
                        "Origin": "https://example.invalid",
                    },
                ).status_code
                == 401
            )
        assert post(connection, AUTH + "/logout", result.json()["csrf_token"]).status_code == 204
        assert len(connection.cookies) == 0


def test_incident_visibility_current_queue_and_audit(passwords: dict[str, str]) -> None:
    with (
        client() as employee,
        client() as other,
        client() as agent,
        client() as outside,
        client() as admin,
    ):
        csrf = signed_in(employee, "maya", passwords)
        report = {
            "summary": "HTTPS journey " + uuid4().hex,
            "description": "A synthetic disruption",
            "prompt_review": True,
        }
        assert post(employee, INCIDENTS, json=report).status_code == 403
        assert post(employee, INCIDENTS, csrf, json={**report, "priority": 1}).status_code == 422
        saved = post(employee, INCIDENTS, csrf, json=report)
        assert saved.status_code == 201, saved.status_code
        row = saved.json()
        ticket = f"{INCIDENTS}/{row['id']}"
        assert re.fullmatch(r"INC-[0-9]{6,19}", row["reference"])
        assert row["priority"] is None and row["status"] == "new"
        assert {"prompt_review", "queue", "revision"}.isdisjoint(row)
        assert row["id"] in {item["id"] for item in employee.get(INCIDENTS).json()}
        assert employee.get(QUEUE).status_code == 403
        assert (
            post(
                employee, ticket + "/triage", csrf, json={"impact": "low", "urgency": "high"}
            ).status_code
            == 403
        )

        signed_in(other, "jordan", passwords)
        assert other.get(ticket).status_code == 404
        assert other.get(f"{INCIDENTS}/{uuid4()}").status_code == 404
        assert row["id"] not in {item["id"] for item in other.get(INCIDENTS).json()}
        outsider_token = signed_in(outside, "drew", passwords)
        assert outside.get(QUEUE).status_code == 403
        assert outside.get(ticket).status_code == 404
        assert (
            post(
                outside,
                ticket + "/triage",
                outsider_token,
                json={"impact": "high", "urgency": "high"},
            ).status_code
            == 403
        )
        signed_in(admin, "sam", passwords)
        assert admin.get(ticket).status_code == 404 and admin.get(QUEUE).status_code == 403

        agent_csrf = signed_in(agent, "alex", passwords)
        queue = agent.get(QUEUE + "?flagged_only=true")
        assert row["id"] in {item["id"] for item in queue.json()}
        assert all(item["prompt_review"] for item in queue.json())
        staff = agent.get(ticket).json()
        assert staff["queue"] == "l1" and staff["revision"] == 1
        assessment = {"impact": "low", "urgency": "high"}
        assert post(agent, ticket + "/triage", csrf, json=assessment).status_code == 403
        assert (
            post(
                agent, ticket + "/triage", agent_csrf, json={"impact": "unknown", "urgency": "high"}
            ).status_code
            == 422
        )
        stale = post(
            agent,
            ticket + "/triage",
            agent_csrf,
            json={**assessment, "expected_revision": staff["revision"] + 1},
        )
        assert stale.status_code == 409
        assert agent.get(ticket).json() == staff
        triage = post(
            agent,
            ticket + "/triage",
            agent_csrf,
            json={**assessment, "expected_revision": staff["revision"]},
        )
        assert triage.status_code == 200 and triage.json()["priority"] == 3
        assert triage.json()["revision"] == staff["revision"] + 1
        assert post(agent, ticket + "/triage", agent_csrf, json=assessment).status_code == 409
        visible = employee.get(ticket).json()
        assert visible["status"] == "triaged" and "revision" not in visible
        assert row["id"] not in {item["id"] for item in agent.get(QUEUE).json()}
        reviewed = agent.get(QUEUE, params={"status": "triaged", "flagged_only": "true"})
        assert reviewed.status_code == 200
        assert any(item["id"] == row["id"] and item["revision"] == 2 for item in reviewed.json())
        assert agent.get(QUEUE, params={"status": "closed"}).status_code == 422
        assert outside.get(QUEUE, params={"status": "triaged"}).status_code == 403
        assert (
            query(
                "SELECT string_agg(action, ',' ORDER BY occurred_at) "
                f"FROM desk.incident_audit_events WHERE ticket_id = '{row['id']}'"
            )
            == "submitted,triaged"
        )

        # Membership is evaluated on every resource request made with the same access token.
        assert (
            query(
                "DELETE FROM desk.queue_memberships WHERE user_id = "
                "(SELECT id FROM desk.users WHERE username = 'alex')"
            )
            == "DELETE 1"
        )
        try:
            assert agent.get(ticket).status_code == 404
            assert agent.get(QUEUE).status_code == 403
            assert agent.get(QUEUE, params={"status": "triaged"}).status_code == 403
        finally:
            query(
                "INSERT INTO desk.queue_memberships SELECT q.id, u.id "
                "FROM desk.support_queues q, desk.users u "
                "WHERE q.code = 'l1' AND u.username = 'alex'"
            )


def test_refresh_rotation_reuse_logout_and_residual_access(passwords: dict[str, str]) -> None:
    with client() as connection, client() as predecessor:
        csrf = signed_in(connection, "casey", passwords)
        old_refresh = connection.cookies[REFRESH_COOKIE]
        first = post(connection, AUTH + "/refresh", csrf)
        assert first.status_code == 204 and connection.cookies[REFRESH_COOKIE] != old_refresh
        old = {"Cookie": f"{REFRESH_COOKIE}={old_refresh}"}
        assert post(predecessor, AUTH + "/refresh", csrf, headers=old).status_code == 401
        assert post(connection, AUTH + "/refresh", csrf).status_code == 401
        assert connection.get(AUTH + "/me").status_code == 200

    with client() as connection, client() as expired_browser:
        csrf = signed_in(connection, "avery", passwords)
        access = connection.cookies[ACCESS_COOKIE]
        refresh = connection.cookies[REFRESH_COOKIE]
        headers = {"Cookie": f"{REFRESH_COOKIE}={refresh}"}
        assert post(expired_browser, AUTH + "/logout", csrf, headers=headers).status_code == 204
        assert post(expired_browser, AUTH + "/logout", csrf, headers=headers).status_code == 204
        assert post(connection, AUTH + "/refresh", csrf).status_code == 401
        assert (
            connection.get(
                AUTH + "/me", headers={"Cookie": f"{ACCESS_COOKIE}={access}"}
            ).status_code
            == 200
        )
    assert (
        query(
            "SELECT count(*) FROM desk.auth_audit_events "
            "WHERE action = 'reuse' AND outcome = 'success'"
        )
        == "1"
    )
    assert query(
        "SELECT count(*) FROM desk.refresh_families WHERE revocation_reason IN ('reuse', 'logout')"
    ).isdigit()


def test_recognized_reuse_revokes_even_when_family_is_limited(passwords: dict[str, str]) -> None:
    with client() as connection, client() as stale:
        csrf = signed_in(connection, "avery", passwords)
        old = connection.cookies[REFRESH_COOKIE]
        for _ in range(6):
            assert post(connection, AUTH + "/refresh", csrf).status_code == 204
        assert post(connection, AUTH + "/refresh", csrf).status_code == 429
        cookie = {"Cookie": f"{REFRESH_COOKIE}={old}"}
        assert post(stale, AUTH + "/refresh", csrf, headers=cookie).status_code == 401
        assert post(connection, AUTH + "/refresh", csrf).status_code == 401


def test_concurrent_refresh_and_logout(passwords: dict[str, str]) -> None:
    for logout_race in (False, True):
        with client() as initial:
            csrf = signed_in(initial, "riley", passwords)
            token = initial.cookies[REFRESH_COOKIE]
        cookie = {"Cookie": f"{REFRESH_COOKIE}={token}"}

        def run(path: str, csrf: str, cookie: dict[str, str]) -> tuple[int, str | None]:
            with client() as participant:
                result = post(participant, AUTH + path, csrf, headers=cookie)
                return result.status_code, participant.cookies.get(REFRESH_COOKIE)

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(run, "/refresh", csrf, cookie)
            second = pool.submit(run, "/logout" if logout_race else "/refresh", csrf, cookie)
            results = [first.result(), second.result()]
        statuses = sorted(result[0] for result in results)
        assert statuses in ([[204, 204], [204, 401]] if logout_race else [[204, 401]])
        with client() as verifier:
            for _, successor in results:
                if successor:
                    assert (
                        post(
                            verifier,
                            AUTH + "/refresh",
                            csrf,
                            headers={
                                "Cookie": f"{REFRESH_COOKIE}={successor}",
                            },
                        ).status_code
                        == 401
                    )


def test_simultaneous_triage_produces_one_audit(passwords: dict[str, str]) -> None:
    with client() as employee, client() as l1a, client() as l1b:
        token = signed_in(employee, "priya", passwords)
        created = post(
            employee, INCIDENTS, token, json={"summary": "Race review", "description": "Synthetic"}
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]
        path = f"{INCIDENTS}/{ticket_id}/triage"
        token_a = signed_in(l1a, "alex", passwords)
        token_b = signed_in(l1b, "casey", passwords)
        revision = l1a.get(f"{INCIDENTS}/{ticket_id}").json()["revision"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [
                pool.submit(
                    post,
                    conn,
                    path,
                    csrf,
                    json={"impact": "high", "urgency": "medium", "expected_revision": revision},
                )
                for conn, csrf in ((l1a, token_a), (l1b, token_b))
            ]
        assert sorted(future.result().status_code for future in results) == [200, 409]
        assert (
            query(
                "SELECT count(*) FROM desk.incident_audit_events "
                f"WHERE action = 'triaged' AND ticket_id = '{ticket_id}'"
            )
            == "1"
        )


def test_proxy_source_and_atomic_counter_race() -> None:
    name = "unknown-" + uuid4().hex

    def attempt(index: int) -> tuple[int, str | None]:
        with client() as connection:
            response = login(
                connection,
                name,
                "synthetic-password",
                {
                    "X-Desk-Client-Address": f"198.51.100.{index + 1}",
                    "X-Forwarded-For": f"203.0.113.{index + 1}",
                },
            )
            return response.status_code, response.headers.get("Retry-After")

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(attempt, range(12)))
    assert sum(status == 429 for status, _ in results) == 7
    assert all(retry and int(retry) % 5 == 0 for status, retry in results if status == 429)
    assert all(status in (401, 429, 503) for status, _ in results)
    time.sleep(6.1)
    assert attempt(0)[0] == 401

    result = stack(
        "exec",
        "-T",
        "backend",
        "python",
        "-c",
        (
            "import urllib.request, urllib.error, sys; "
            "r=urllib.request.Request('http://127.0.0.1:8000/api/v1/auth/login',data=b'{}',"
            "headers={'Host':sys.argv[2],'Origin':sys.argv[1],'X-Desk-Request':'1',"
            "'X-Desk-Client-Address':'192.0.2.42','Content-Type':'application/json'});\n"
            "try: urllib.request.urlopen(r)\n"
            "except urllib.error.HTTPError as error: print(error.code)"
        ),
        str(ORIGIN),
        urlsplit(str(ORIGIN)).netloc,
    )
    assert result == "503"


def test_audit_failure_rolls_back_login_and_incident(passwords: dict[str, str]) -> None:
    before = query("SELECT count(*) FROM desk.refresh_families")
    query(
        "ALTER TABLE desk.auth_audit_events ADD CONSTRAINT auth_test_deny CHECK (false) NOT VALID"
    )
    try:
        with client() as connection:
            result = login(connection, "jordan", passwords["jordan"])
            assert result.status_code == 500 and "set-cookie" not in result.headers
            assert "auth_test_deny" not in result.text
        assert query("SELECT count(*) FROM desk.refresh_families") == before
    finally:
        query("ALTER TABLE desk.auth_audit_events DROP CONSTRAINT auth_test_deny")
    before = query("SELECT count(*) FROM desk.tickets")
    with client() as employee:
        csrf = signed_in(employee, "jordan", passwords)
        query(
            "ALTER TABLE desk.incident_audit_events "
            "ADD CONSTRAINT incident_test_deny CHECK (false) NOT VALID"
        )
        try:
            failed = post(
                employee,
                INCIDENTS,
                csrf,
                json={"summary": "Audit rollback", "description": "Synthetic"},
            )
            assert failed.status_code == 500 and "incident_test_deny" not in failed.text
            assert query("SELECT count(*) FROM desk.tickets") == before
        finally:
            query("ALTER TABLE desk.incident_audit_events DROP CONSTRAINT incident_test_deny")


def test_redis_loss_recovery_and_postgres_outage(passwords: dict[str, str]) -> None:
    with client() as connection:
        csrf = signed_in(connection, "mina", passwords)
        stack("stop", "--timeout", "0", "redis")
        try:
            assert connection.get(AUTH + "/me").status_code == 200
            assert connection.get("/api/health/redis").status_code == 503
            assert connection.get("/api/health/ready").status_code == 200
            assert post(connection, AUTH + "/refresh", csrf).status_code == 503
            assert login(connection, "maya", passwords["maya"]).status_code == 503
            assert post(connection, AUTH + "/logout", csrf).status_code == 204
        finally:
            stack("up", "-d", "--wait", "redis")
    wait_for_auth(passwords)
    stack("restart", "redis")
    with client() as connection:
        assert connection.get("/api/health/auth").status_code == 503
        assert login(connection, "maya", passwords["maya"]).status_code == 503
        stack("restart", "--timeout", "1", "backend")
        deadline = time.monotonic() + 35
        while connection.get("/api/health/ready").status_code != 200:
            assert time.monotonic() < deadline
            time.sleep(0.5)
        assert connection.get("/api/health/auth").status_code == 503
    wait_for_auth(passwords)

    with client() as connection:
        csrf = signed_in(connection, "mina", passwords)
        stack("stop", "--timeout", "1", "postgres")
        try:
            assert connection.get("/api/health/redis").status_code == 200
            assert connection.get(AUTH + "/me").status_code == 503
            failed = post(connection, AUTH + "/logout", csrf)
            assert failed.status_code == 503 and "set-cookie" not in failed.headers
        finally:
            stack("up", "-d", "--wait", "postgres")


def test_live_cookie_expiration_and_idle_deadline(passwords: dict[str, str]) -> None:
    with client() as connection:
        csrf = signed_in(connection, "riley", passwords)
        old_access = connection.cookies[ACCESS_COOKIE]
        time.sleep(ACCESS_SECONDS + 0.2)
        assert (
            connection.get(
                AUTH + "/me", headers={"Cookie": f"{ACCESS_COOKIE}={old_access}"}
            ).status_code
            == 401
        )
        response = connection.get(AUTH + "/csrf")
        assert response.status_code == 200 and response.json()["csrf_token"] == csrf
        assert post(connection, AUTH + "/refresh", csrf).status_code == 204
        refresh = connection.cookies[REFRESH_COOKIE]
        time.sleep(IDLE_SECONDS + 0.2)
        assert (
            connection.get(
                AUTH + "/csrf", headers={"Cookie": f"{REFRESH_COOKIE}={refresh}"}
            ).status_code
            == 401
        )
        old_cookie = {"Cookie": f"{REFRESH_COOKIE}={refresh}"}
        assert post(connection, AUTH + "/refresh", csrf, headers=old_cookie).status_code == 401
        assert post(connection, AUTH + "/logout", csrf, headers=old_cookie).status_code == 204

    with client() as connection:
        csrf = signed_in(connection, "casey", passwords)
        # Give this isolated fixture a near absolute deadline using PostgreSQL time.
        family_id = query(
            "SELECT f.id FROM desk.refresh_families f JOIN desk.users u ON f.user_id = u.id "
            "WHERE u.username = 'casey' ORDER BY f.authenticated_at DESC LIMIT 1"
        )
        query(
            "UPDATE desk.refresh_families "
            "SET absolute_expires_at = statement_timestamp() + interval '18 seconds', "
            "idle_expires_at = statement_timestamp() + interval '18 seconds' "
            f"WHERE id = '{family_id}'"
        )
        assert post(connection, AUTH + "/refresh", csrf).status_code == 204
        assert (
            query(
                "SELECT f.absolute_expires_at = f.idle_expires_at "
                "AND f.idle_expires_at = c.expires_at FROM desk.refresh_families f "
                "JOIN desk.refresh_credentials c ON f.id = c.family_id AND c.consumed_at IS NULL "
                f"WHERE f.id = '{family_id}'"
            )
            == "t"
        )
        refresh = connection.cookies[REFRESH_COOKIE]
        time.sleep(18.2)
        assert (
            post(
                connection,
                AUTH + "/refresh",
                csrf,
                headers={
                    "Cookie": f"{REFRESH_COOKIE}={refresh}",
                },
            ).status_code
            == 401
        )


def test_redis_memory_full_denies_issuance_and_runtime_acl_is_scoped(
    passwords: dict[str, str],
) -> None:
    result = stack(
        "exec",
        "-T",
        "redis",
        "sh",
        "-ec",
        (
            'export REDISCLI_AUTH="$(cat /run/secrets/desk_redis_password)"; '
            "redis-cli --user desk ACL LIST; redis-cli --user desk SET outside:limiter 1"
        ),
    )
    assert result.count("NOPERM") == 2

    password = Path(os.environ["DESK_AUTH_TEST_REDIS_ADMIN"]).read_text()

    def memory_limit(value: int) -> str:
        return stack(
            "exec",
            "-T",
            "redis",
            "sh",
            "-ec",
            "read -r REDISCLI_AUTH; export REDISCLI_AUTH; "
            'redis-cli --user desk_verification CONFIG SET maxmemory "$1"',
            "set-memory",
            str(value),
            stdin=password,
        )

    assert memory_limit(1) == "OK"
    try:
        with client() as connection:
            response = login(connection, "maya", passwords["maya"])
            assert response.status_code == 503 and "set-cookie" not in response.headers
    finally:
        assert memory_limit(64 * 1024 * 1024) == "OK"
        wait_for_auth(passwords)


def test_credentials_and_payloads_stay_out_of_operational_logs(
    passwords: dict[str, str],
) -> None:
    with client() as connection:
        csrf = signed_in(connection, "priya", passwords)
        access = connection.cookies[ACCESS_COOKIE]
        refresh = connection.cookies[REFRESH_COOKIE]
        description = f"Private synthetic evidence {uuid4()}"
        result = post(
            connection,
            INCIDENTS,
            csrf,
            json={
                "summary": "Log redaction probe",
                "description": description,
            },
        )
        assert result.status_code == 201
        logs = stack("logs", "--no-color", "backend", "frontend")
        assert all(secret not in logs for secret in (csrf, access, refresh, description))
        assert all(password not in logs for password in passwords.values())


def test_registration_limits_and_concurrent_email_claim() -> None:
    email = f"employee-{uuid4().hex}@example.com"
    form = {
        "email": email,
        "display_name": "Synthetic Employee",
        "password": f"A1-{uuid4().hex}",
    }
    path = AUTH + "/register"
    header = {"X-Desk-Request": "1"}
    with client() as connection:
        assert post(connection, path, json=form).status_code == 403
        assert (
            post(
                connection,
                path,
                json=form,
                headers={
                    **header,
                    "Origin": "https://example.invalid",
                },
            ).status_code
            == 403
        )
        assert (
            post(
                connection, path, json={**form, "roles": ["administrator"]}, headers=header
            ).status_code
            == 422
        )

    def register(login_name: str) -> httpx.Response:
        with client() as connection:
            return post(connection, path, json={**form, "email": login_name}, headers=header)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(register, [email, f" {email.upper()} "]))
    assert sorted(response.status_code for response in responses) == [201, 409]
    created = next(response for response in responses if response.status_code == 201)
    assert "set-cookie" not in created.headers
    assert created.json()["roles"] == ["employee"]
    assert register(f"employee-{uuid4().hex}@example.com").status_code == 429
    with client() as connection:
        assert login(connection, email, form["password"]).status_code == 200
        assert connection.get(QUEUE).status_code == 403
    assert (
        query(
            "SELECT count(*) FROM desk.auth_audit_events a JOIN desk.users u ON a.actor_id=u.id "
            f"WHERE a.action='register' AND u.email='{email}'"
        )
        == "1"
    )


def test_legacy_sign_in_is_restricted_to_admins(passwords: dict[str, str]) -> None:
    with client() as employee, client() as admin:
        headers = {"X-Desk-Request": "1"}
        assert (
            post(
                employee,
                AUTH + "/login",
                headers=headers,
                json={"identifier": "maya", "password": passwords["maya"]},
            ).status_code
            == 401
        )
        result = post(
            admin,
            AUTH + "/login",
            headers=headers,
            json={"identifier": "sam", "password": passwords["sam"]},
        )
        assert result.status_code == 200
        assert result.json()["user"]["roles"] == ["administrator"]


def test_knowledge_search_metadata_and_publish_boundary(passwords: dict[str, str]) -> None:
    path = "/api/v1/knowledge"
    with client() as guest, client() as admin, client() as employee:
        assert guest.get(path).status_code == 401
        signed_in(admin, "sam", passwords)
        assert admin.get(path).status_code == 403
        signed_in(employee, "maya", passwords)
        first = employee.get(path).json()
        second = employee.get(path, params={"page": 2}).json()
        assert first["total"] == second["total"] == 18
        assert len(first["articles"]) == 10
        assert len(second["articles"]) == 8
        assert {row["id"] for row in first["articles"]}.isdisjoint(
            row["id"] for row in second["articles"]
        )
        assert all("body" not in row for row in first["articles"])
        search = employee.get(path, params={"q": "restoring", "category": "Connectivity"})
        assert search.status_code == 200
        assert search.json()["total"] == 0
        search = employee.get(
            path, params={"q": "Check the connection", "category": "Connectivity"}
        )
        assert [row["id"] for row in search.json()["articles"]] == ["vpn-reconnect"]
        article = employee.get(f"{path}/vpn-reconnect").json()
        assert article["updated"] == "2026-11-27" and article["category"] == "Connectivity"
        assert "## Check the connection" in article["body"]
        result = employee.get(path, params={"q": "Check the connection"})
        assert "vpn-reconnect" in {row["id"] for row in result.json()["articles"]}
        query("UPDATE desk.knowledge_articles SET published=false WHERE slug='vpn-reconnect'")
        try:
            assert employee.get(f"{path}/vpn-reconnect").status_code == 404
            assert employee.get(f"{path}/unknown").status_code == 404
            result = employee.get(path, params={"q": "Check the connection"})
            assert "vpn-reconnect" not in {row["id"] for row in result.json()["articles"]}
        finally:
            query("UPDATE desk.knowledge_articles SET published=true WHERE slug='vpn-reconnect'")


def test_catalog_delivers_published_metadata_and_conditional_schema(
    passwords: dict[str, str],
) -> None:
    path = "/api/v1/catalog"
    with client() as guest, client() as admin, client() as employee:
        assert guest.get(path).status_code == 401
        signed_in(admin, "sam", passwords)
        assert admin.get(path).status_code == 403
        signed_in(employee, "maya", passwords)
        listed = employee.get(path).json()
        assert len(listed) == 9
        assert all(row["processingEstimate"] and "form_schema" not in row for row in listed)
        response = employee.get(f"{path}/vpn-access")
        assert response.status_code == 200
        detail = response.json()
        assert detail["form_version"] == 1
        assert detail["preparation"]
        schema = detail["form_schema"]
        assert schema["properties"]["endDate"]["format"] == "date"
        assert schema["properties"]["duration"]["enum"] == ["Ongoing", "Temporary"]
        assert schema["allOf"] == [
            {
                "if": {
                    "properties": {"duration": {"const": "Temporary"}},
                    "required": ["duration"],
                },
                "then": {"required": ["endDate"]},
            }
        ]
        assert employee.get(f"{path}/unknown").status_code == 404
        query("UPDATE desk.catalog_services SET published=false WHERE slug='vpn-access'")
        try:
            assert employee.get(f"{path}/vpn-access").status_code == 404
            assert "vpn-access" not in {row["id"] for row in employee.get(path).json()}
        finally:
            query("UPDATE desk.catalog_services SET published=true WHERE slug='vpn-access'")


def test_incident_claim_and_resolution_lifecycle(passwords: dict[str, str]) -> None:
    with (
        client() as employee,
        client() as other,
        client() as l1a,
        client() as l1b,
        client() as outside,
        client() as visitor,
    ):
        employee_csrf = signed_in(employee, "jordan", passwords)
        signed_in(other, "priya", passwords)
        csrf_a = signed_in(l1a, "alex", passwords)
        csrf_b = signed_in(l1b, "casey", passwords)
        outside_csrf = signed_in(outside, "drew", passwords)
        created = post(
            employee,
            INCIDENTS,
            employee_csrf,
            json={"summary": "Lifecycle API check", "description": "Synthetic report"},
        )
        assert created.status_code == 201
        identifier = created.json()["id"]
        ticket = f"{INCIDENTS}/{identifier}"
        claim = ticket + "/claim"
        resolve = ticket + "/resolve"
        assert post(visitor, claim, json={"expected_revision": 1}).status_code == 401
        assert (
            post(employee, claim, employee_csrf, json={"expected_revision": 1}).status_code == 403
        )
        assert post(outside, claim, outside_csrf, json={"expected_revision": 1}).status_code == 403
        assert post(l1a, claim, json={"expected_revision": 1}).status_code == 403
        assert post(l1a, claim, csrf_a, json={"expected_revision": 1}).status_code == 409
        assert (
            post(
                l1a, resolve, csrf_a, json={"expected_revision": 1, "summary": "Fixed"}
            ).status_code
            == 409
        )
        assert (
            post(
                l1a, claim, csrf_a, json={"expected_revision": 1, "assigned_to": identifier}
            ).status_code
            == 422
        )
        triaged = post(l1a, ticket + "/triage", csrf_a, json={"impact": "low", "urgency": "high"})
        assert triaged.status_code == 200
        revision = triaged.json()["revision"]
        assert post(l1a, claim, csrf_a, json={"expected_revision": revision - 1}).status_code == 409

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [
                pool.submit(post, conn, claim, csrf, json={"expected_revision": revision})
                for conn, csrf in ((l1a, csrf_a), (l1b, csrf_b))
            ]
            one, two = (future.result() for future in results)
        assert sorted([one.status_code, two.status_code]) == [200, 409]
        winner, winner_csrf, peer, peer_csrf, assigned = (
            (l1a, csrf_a, l1b, csrf_b, one.json())
            if one.status_code == 200
            else (l1b, csrf_b, l1a, csrf_a, two.json())
        )
        assert assigned["status"] == "assigned" and assigned["priority"] == 3
        assert assigned["revision"] == revision + 1 and assigned["assigned_at"]
        assert other.get(ticket).status_code == outside.get(ticket).status_code == 404
        employee_view = employee.get(ticket).json()
        assert employee_view["assignee_name"] == assigned["assignee_name"]
        assert {"assigned_to", "revision", "queue"}.isdisjoint(employee_view)
        assigned_items = winner.get(QUEUE, params={"status": "assigned"}).json()
        assert any(item["id"] == identifier for item in assigned_items)
        payload = {
            "expected_revision": assigned["revision"],
            "summary": "  Replacement completed.\n",
        }
        assert post(peer, resolve, peer_csrf, json=payload).status_code == 403
        assert (
            post(winner, resolve, winner_csrf, json={**payload, "summary": "  "}).status_code == 422
        )
        assert (
            post(
                winner, resolve, winner_csrf, json={**payload, "expected_revision": revision}
            ).status_code
            == 409
        )

        query(
            "ALTER TABLE desk.incident_audit_events ADD CONSTRAINT incident_test_deny "
            "CHECK (action <> 'resolved') NOT VALID"
        )
        try:
            failed = post(winner, resolve, winner_csrf, json=payload)
            assert failed.status_code == 500 and "incident_test_deny" not in failed.text
            assert winner.get(ticket).json() == assigned
        finally:
            query("ALTER TABLE desk.incident_audit_events DROP CONSTRAINT incident_test_deny")

        query(
            "DELETE FROM desk.queue_memberships WHERE queue_id = "
            "(SELECT id FROM desk.support_queues WHERE code='l1') "
            f"AND user_id = '{assigned['assigned_to']}'"
        )
        try:
            assert post(winner, resolve, winner_csrf, json=payload).status_code == 403
            assert winner.get(ticket).status_code == 404
        finally:
            query(
                "INSERT INTO desk.queue_memberships SELECT q.id, u.id "
                "FROM desk.support_queues q, desk.users u WHERE q.code='l1' "
                f"AND u.id='{assigned['assigned_to']}'"
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [
                pool.submit(post, winner, resolve, winner_csrf, json=payload) for _ in range(2)
            ]
            responses = [future.result() for future in results]
        assert sorted(response.status_code for response in responses) == [200, 409]
        saved = next(response.json() for response in responses if response.status_code == 200)
        assert saved["status"] == "resolved" and saved["priority"] == 3
        assert saved["revision"] == assigned["revision"] + 1 and saved["resolved_at"]
        assert employee.get(ticket).json()["resolution_summary"] == "Replacement completed."
        resolved_items = winner.get(QUEUE, params={"status": "resolved"}).json()
        assert any(item["id"] == identifier for item in resolved_items)
        assert (
            query(
                "SELECT string_agg(action || ':' || resulting_status, ',' ORDER BY occurred_at) "
                f"FROM desk.incident_audit_events WHERE ticket_id = '{identifier}'"
            )
            == "submitted:new,triaged:triaged,claimed:assigned,resolved:resolved"
        )
        assert (
            query(
                "SELECT count(*) FROM desk.incident_audit_events WHERE "
                f"ticket_id='{identifier}' AND action IN ('claimed','resolved') "
                f"AND actor_id='{assigned['assigned_to']}'"
            )
            == "2"
        )


def test_incident_attachment_upload_scope_integrity_and_persistence(
    passwords: dict[str, str],
) -> None:
    stages = "/api/v1/attachments/staged"
    sample = b"Diagnostic line\n" * 4096
    with client() as employee, client() as other, client() as agent, client() as outsider:
        token = signed_in(employee, "maya", passwords)
        other_token = signed_in(other, "jordan", passwords)
        signed_in(agent, "alex", passwords)
        signed_in(outsider, "drew", passwords)
        options = {"filename": "diagnostics.log", "media_type": "text/plain", "size": len(sample)}
        assert post(employee, stages, json=options).status_code == 403
        assert (
            post(
                employee, stages, token, json={**options, "filename": "../diagnostics.log"}
            ).status_code
            == 422
        )
        assert (
            post(employee, stages, token, json={**options, "size": 100_000_000}).status_code == 422
        )
        reserved = post(employee, stages, token, json=options)
        assert reserved.status_code == 201
        key = reserved.json()["id"]
        assert set(reserved.json()) == {"id"}
        stage = f"{stages}/{key}"
        remote = stage + "/content"
        headers = {
            "Origin": str(ORIGIN),
            "Content-Type": "application/octet-stream",
            "X-CSRF-Token": token,
        }
        assert (
            other.put(
                remote, content=sample, headers={**headers, "X-CSRF-Token": other_token}
            ).status_code
            == 404
        )
        assert (
            employee.put(
                remote, content=sample, headers={"Content-Type": "application/octet-stream"}
            ).status_code
            == 403
        )
        assert employee.put(remote, content=sample[:-1], headers=headers).status_code == 422
        assert (
            employee.put(remote, content=b"\x00" + sample[1:], headers=headers).status_code == 422
        )
        assert employee.put(remote, content=sample, headers=headers).status_code == 204
        assert employee.put(remote, content=sample, headers=headers).status_code == 204

        cancelled = post(employee, stages, token, json=options).json()["id"]
        assert employee.delete(f"{stages}/{cancelled}", headers=headers).status_code == 204
        assert (
            employee.put(
                f"{stages}/{cancelled}/content", content=sample, headers=headers
            ).status_code
            == 404
        )
        form = {
            "summary": "Staged attachment test",
            "description": "Synthetic",
            "attachment_ids": [key],
        }
        assert post(other, INCIDENTS, other_token, json=form).status_code == 422
        assert (
            post(
                employee, INCIDENTS, token, json={**form, "attachment_ids": [key, key]}
            ).status_code
            == 422
        )

        query(
            "ALTER TABLE desk.attachment_audit_events ADD CONSTRAINT attachment_test_deny "
            "CHECK (action <> 'linked') NOT VALID"
        )
        try:
            assert post(employee, INCIDENTS, token, json=form).status_code == 500
            assert query(f"SELECT state FROM desk.attachment_objects WHERE id='{key}'") == "staged"
            assert (
                query("SELECT count(*) FROM desk.tickets WHERE summary='Staged attachment test'")
                == "0"
            )
        finally:
            query("ALTER TABLE desk.attachment_audit_events DROP CONSTRAINT attachment_test_deny")

        created = post(employee, INCIDENTS, token, json=form)
        assert created.status_code == 201
        path = f"{INCIDENTS}/{created.json()['id']}/attachments"
        assert employee.get(path).json() == [
            {
                "id": key,
                "filename": options["filename"],
                "media_type": "text/plain",
                "size": len(sample),
            }
        ]
        assert other.get(path).status_code == outsider.get(path).status_code == 404
        assert other.get(f"{path}/{key}").status_code == 404
        assert employee.get(f"{INCIDENTS}/{uuid4()}/attachments/{key}").status_code == 404
        with client() as visitor:
            assert visitor.get(f"{path}/{key}").status_code == 401
        downloaded = agent.get(f"{path}/{key}")
        assert downloaded.status_code == 200 and downloaded.content == sample
        assert downloaded.headers["content-type"] == "application/octet-stream"
        assert "attachment;" in downloaded.headers["content-disposition"]
        assert "diagnostics.log" in downloaded.headers["content-disposition"]
        assert downloaded.headers["cache-control"] == "no-store"
        assert downloaded.headers["x-content-type-options"] == "nosniff"
        assert employee.delete(stage, headers=headers).status_code == 404
        assert post(employee, INCIDENTS, token, json=form).status_code == 422
        assert (
            query(
                "SELECT string_agg(action, ',' ORDER BY occurred_at) "
                f"FROM desk.attachment_audit_events WHERE object_id='{key}'"
            )
            == "reserved,staged,linked"
        )

        stack("up", "-d", "--wait", "--force-recreate", "backend")
        assert employee.get(f"{path}/{key}").content == sample
        storage_key = query(
            "SELECT replace(storage_key::text,'-','') FROM desk.attachment_objects "
            f"WHERE id='{key}'"
        )
        assert re.fullmatch(r"[a-f0-9]{32}", storage_key)
        stack(
            "exec",
            "-T",
            "backend",
            "python",
            "-c",
            "import sys; from pathlib import Path; "
            "p=Path('/var/lib/service-desk/attachments', sys.argv[1]); data=p.read_bytes(); "
            "p.write_bytes(b'X'+data[1:])",
            storage_key,
        )
        corrupt = employee.get(f"{path}/{key}")
        assert corrupt.status_code == 503 and storage_key not in corrupt.text


def test_employee_service_request_validation_tracking_and_audit(passwords: dict[str, str]) -> None:
    path = "/api/v1/service-requests"
    with client() as employee, client() as other, client() as agent, client() as guest:
        token = signed_in(employee, "maya", passwords)
        signed_in(other, "jordan", passwords)
        agent_token = signed_in(agent, "alex", passwords)
        assert guest.get(path).status_code == 401
        answers = {
            "item": "Synthetic test resource",
            "justification": "Verify submitting a catalog request.",
            "device": "Company-managed laptop",
            "duration": "Temporary",
            "endDate": "2030-02-01",
        }
        body = {"service_slug": "vpn-access", "form_version": 1, "answers": answers}
        assert post(employee, path, json=body).status_code == 403
        assert post(agent, path, agent_token, json=body).status_code == 403
        assert post(employee, path, token, json={**body, "form_version": 2}).status_code == 409
        assert (
            post(employee, path, token, json={**body, "service_slug": "missing"}).status_code == 404
        )
        for overrides in (
            {"endDate": ""},
            {"endDate": "2030-02-31"},
            {"device": "other"},
            {"priority": "P1"},
            {"justification": " "},
            {"item": "x" * 121},
        ):
            response = post(
                employee, path, token, json={**body, "answers": {**answers, **overrides}}
            )
            assert response.status_code == 422
        query(
            "ALTER TABLE desk.service_request_submissions ADD CONSTRAINT request_test_deny "
            "CHECK (false) NOT VALID"
        )
        try:
            assert post(employee, path, token, json=body).status_code == 500
            assert employee.get(path).json() == []
        finally:
            query("ALTER TABLE desk.service_request_submissions DROP CONSTRAINT request_test_deny")
        response = post(employee, path, token, json=body)
        assert response.status_code == 201
        saved = response.json()
        assert saved["status"] == "submitted" and saved["form_version"] == 1
        assert re.fullmatch(r"REQ-[0-9]{6,19}", saved["reference"])
        identifier = saved["id"]
        assert employee.get(f"{path}/{identifier}").json() == saved
        assert {field["key"]: field["value"] for field in saved["answers"]} == answers
        assert employee.get(path).json()[0]["id"] == identifier
        dashboard = "/api/v1/portal/ticket-summary"
        recent = employee.get(dashboard).json()["recent"]
        assert any(item["id"] == identifier and item["status"] == "submitted" for item in recent)
        assert all(item["id"] != identifier for item in other.get(dashboard).json()["recent"])

        assert other.get(f"{path}/{identifier}").status_code == 404
        assert other.get(f"{path}/{identifier}/attachments").status_code == 404
        assert agent.get(f"{path}/{identifier}").status_code == 403
        assert all(item["id"] != identifier for item in agent.get(QUEUE).json())
        assert employee.get(f"{INCIDENTS}/{identifier}").status_code == 404
        query(
            "INSERT INTO desk.catalog_forms (service_slug, version, definition) "
            "SELECT service_slug, 2, definition FROM desk.catalog_forms "
            "WHERE service_slug='vpn-access' AND version=1"
        )
        try:
            assert post(employee, path, token, json=body).status_code == 409
            assert employee.get(f"{path}/{identifier}").json() == saved
        finally:
            query("DELETE FROM desk.catalog_forms WHERE service_slug='vpn-access' AND version=2")
        query("UPDATE desk.catalog_services SET published=false WHERE slug='vpn-access'")
        try:
            assert post(employee, path, token, json=body).status_code == 404
            assert employee.get(f"{path}/{identifier}").json() == saved
        finally:
            query("UPDATE desk.catalog_services SET published=true WHERE slug='vpn-access'")
        assert (
            query(
                "SELECT count(*) FROM desk.service_request_submissions "
                f"WHERE ticket_id='{identifier}'"
            )
            == "1"
        )


def test_employee_dashboard_uses_owned_ticket_totals(passwords: dict[str, str]) -> None:
    path = "/api/v1/portal/ticket-summary"
    with client() as guest, client() as employee, client() as agent:
        assert guest.get(path).status_code == 401
        token = signed_in(employee, "maya", passwords)
        agent_token = signed_in(agent, "alex", passwords)
        assert agent.get(path).status_code == 403
        before = employee.get(path).json()
        result = post(
            employee,
            INCIDENTS,
            token,
            json={"summary": "Dashboard test incident", "description": "Synthetic report"},
        )
        assert result.status_code == 201
        row = result.json()
        after = employee.get(path).json()
        assert after["total"] == before["total"] + 1
        assert after["reviewed"] == before["reviewed"]
        assert after["recent"][0]["id"] == row["id"]
        changed = post(
            agent,
            f"{INCIDENTS}/{row['id']}/triage",
            agent_token,
            json={"impact": "low", "urgency": "low"},
        )
        assert changed.status_code == 200
        reviewed = employee.get(path).json()
        assert reviewed["reviewed"] == before["reviewed"] + 1
        assert reviewed["recent"][0]["status"] == "triaged"
        assert len(reviewed["recent"]) <= 5


def test_private_profile_photo_and_ticket_people(passwords: dict[str, str]) -> None:
    from io import BytesIO

    from PIL import Image

    path = "/api/v1/profile/avatar"
    image = BytesIO()
    Image.new("RGB", (450, 300), color="navy").save(image, format="PNG")
    sample = image.getvalue()
    with client() as guest, client() as maya, client() as jordan, client() as alex:
        assert guest.get(path).status_code == 401
        maya_csrf = signed_in(maya, "maya", passwords)
        signed_in(jordan, "jordan", passwords)
        alex_csrf = signed_in(alex, "alex", passwords)
        headers = {"Origin": str(ORIGIN), "Content-Type": "image/png", "X-CSRF-Token": maya_csrf}
        assert maya.get(path).status_code == 404
        assert (
            maya.put(path, content=sample, headers={"Content-Type": "image/png"}).status_code == 403
        )
        assert maya.put(path, content=b"invalid", headers=headers).status_code == 422
        assert (
            maya.put(
                path, content=sample, headers={**headers, "Content-Type": "image/svg+xml"}
            ).status_code
            == 415
        )
        assert maya.put(path, content=sample, headers=headers).status_code == 204
        own = maya.get(path)
        assert own.status_code == 200
        assert own.headers["content-type"] == "image/jpeg"
        assert own.headers["cache-control"] == "private, no-cache"
        assert own.headers["vary"] == "Cookie"
        cached = {"If-None-Match": own.headers["etag"]}
        unchanged = maya.get(path, headers=cached)
        assert unchanged.status_code == 304 and not unchanged.content
        with Image.open(BytesIO(own.content)) as photo:
            assert photo.size == (256, 256) and not photo.getexif()
        assert jordan.get(path).status_code == 404
        created = post(
            maya,
            INCIDENTS,
            maya_csrf,
            json={
                "summary": "Avatar visibility",
                "description": "Synthetic incident",
            },
        ).json()
        ticket = f"{INCIDENTS}/{created['id']}"
        people = f"{ticket}/people"
        avatar = f"{people}/requester/avatar"
        assert alex.get(people).json() == [
            {
                "relation": "requester",
                "display_name": "Maya Chen",
                "photo_url": avatar,
            }
        ]
        assert alex.get(avatar).content == own.content
        assert jordan.get(people).status_code == jordan.get(avatar).status_code == 404
        assert jordan.get(avatar, headers=cached).status_code == 404
        assert alex.get(avatar, headers=cached).status_code == 304
        assert maya.get(f"{people}/assignee/avatar").status_code == 404
        assert (
            alex.put(
                path, content=sample, headers={**headers, "X-CSRF-Token": alex_csrf}
            ).status_code
            == 204
        )
        triaged = post(
            alex, f"{ticket}/triage", alex_csrf, json={"impact": "low", "urgency": "low"}
        )
        assert triaged.status_code == 200
        assert (
            post(
                alex,
                f"{ticket}/claim",
                alex_csrf,
                json={
                    "expected_revision": triaged.json()["revision"],
                },
            ).status_code
            == 200
        )
        assert maya.get(f"{people}/assignee/avatar").status_code == 200
        assert maya.delete(path, headers=headers).status_code == 204
        assert alex.get(avatar, headers=cached).status_code == 404
        assert alex.get(people).json()[0]["photo_url"] is None


def test_workspace_statistics_are_aggregate_and_role_scoped(passwords: dict[str, str]) -> None:
    path = "/api/v1/workspace/ticket-summary"
    with (
        client() as guest,
        client() as employee,
        client() as reviewer,
        client() as unassigned_agent,
        client() as admin,
    ):
        assert guest.get(path).status_code == 401
        signed_in(employee, "maya", passwords)
        signed_in(reviewer, "alex", passwords)
        signed_in(unassigned_agent, "drew", passwords)
        signed_in(admin, "sam", passwords)
        assert employee.get(path).status_code == 403
        missing = unassigned_agent.get(path).json()
        assert missing == {
            "scope": "queue",
            "can_review": False,
            "total": 0,
            "assigned_to_me": 0,
            "counts": [],
        }
        queue = reviewer.get(path).json()
        assert queue["scope"] == "queue" and queue["can_review"] is True
        assert queue["total"] == int(
            query(
                "SELECT count(*) FROM desk.incident_details d "
                "JOIN desk.tickets t ON d.ticket_id=t.id "
                "JOIN desk.support_queues q ON t.queue_id=q.id WHERE q.code='l1'"
            )
        )
        assert all(row["kind"] == "incident" for row in queue["counts"])
        assert queue["assigned_to_me"] == int(
            query(
                "SELECT count(*) FROM desk.incident_details d "
                "JOIN desk.users u ON d.assigned_to=u.id "
                "WHERE u.username='alex' AND d.status='assigned'"
            )
        )

        aggregate = admin.get(path).json()
        assert aggregate["scope"] == "organization" and aggregate["can_review"] is False
        assert aggregate["total"] == int(query("SELECT count(*) FROM desk.tickets"))
        assert aggregate["total"] == sum(row["count"] for row in aggregate["counts"])
        assert set(aggregate) == {"scope", "can_review", "total", "assigned_to_me", "counts"}
        assert all(set(row) == {"kind", "status", "count"} for row in aggregate["counts"])
        assert admin.get(QUEUE).status_code == 403
        ticket = employee.get(INCIDENTS).json()[0]["id"]
        assert admin.get(f"{INCIDENTS}/{ticket}").status_code == 404

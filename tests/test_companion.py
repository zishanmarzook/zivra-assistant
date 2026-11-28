from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from threading import Barrier
import pytest
from zivra.companion.server import Server
from zivra.productivity.tasks import Tasks


@pytest.fixture
def service(tmp_path):
    Tasks(tmp_path).add("Study synthetic graphs")
    server = Server(tmp_path)
    try:
        yield server
    finally:
        server.stop()


def call(s, path, method="GET", payload=None, headers=None):
    base = {"Origin":s.origin, "Content-Type":"application/json"} if method == "POST" else {}
    with closing(HTTPConnection("127.0.0.1", s.server_port, timeout=3)) as c:
        c.request(method, path, json.dumps(payload) if payload is not None else None,
                  dict(base, **(headers or {})))
        response = c.getresponse()
        return response.status, response.read()


def pair(s):
    code = s.access.issue()
    args = {"code":code, "device":"Synthetic browser"}
    status, body = call(s, "/api/v1/pair", "POST", args)
    assert status == 200
    assert call(s,"/api/v1/pair","POST",args)[0] == 401
    return {"Authorization":"Bearer " + json.loads(body)["token"]}


def test_private_routes_require_pair_and_immediate_revocation(service):
    for path in ("/api/v1/tasks","/api/v1/home","/api/v1/history"):
        assert call(service,path)[0] == 401
        assert call(service,path, headers={"Authorization":"Bearer fake"})[0] == 401
    auth = pair(service)
    assert b"Study synthetic graphs" in call(service,"/api/v1/tasks",headers=auth)[1]
    assert call(service,"/api/v1/home",headers=auth)[0] == 200
    service.access.revoke()
    assert call(service,"/api/v1/tasks",headers=auth)[0] == 401


def test_origins_shape_and_bounds(service):
    auth = pair(service)
    assert service.server_address[0] == "127.0.0.1"
    for header in ({"Origin":"https://unrelated.example"},{"Host":"other.example"},{"Sec-Fetch-Site":"cross-site"}):
        assert call(service,"/api/v1/tasks",headers=dict(auth,**header))[0] == 403
    assert call(service,"/api/v1/tasks?all=1",headers=auth)[0] == 400
    assert call(service,"/api/v1/pair","POST",{"code":"x","device":"d","permissions":[]})[0] == 400
    assert call(service,"/api/v1/pair","POST",{"code":"x"*600})[0] == 413
    assert call(service,"/api/v1/disconnect","POST",{},dict(auth, Origin="null"))[0] == 403
    assert call(service,"/api/v1/execute","POST",{},auth)[0] == 404
    assert call(service,"/api/v1/disconnect","POST",{},auth)[0] == 200
    assert call(service,"/api/v1/home",headers=auth)[0] == 401


def test_expiry_throttling_and_concurrent_pair(service):
    now = [0]
    service.access.clock = lambda: now[0]
    old = service.access.issue()
    now[0] += 121
    assert call(service,"/api/v1/pair","POST",{"device":"test","code":old})[0] == 401
    code = service.access.issue()
    barrier = Barrier(2)
    def attempt(i):
        barrier.wait()
        return call(service,"/api/v1/pair","POST",{"device":str(i),"code":code})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(attempt, range(2)))
    assert sorted(s for s,_ in responses) == [200,401]
    success = next(json.loads(body) for s,body in responses if s == 200)
    for _ in range(3):
        assert call(service,"/api/v1/pair","POST",{"code":"bad","device":"b"})[0] == 401
    assert call(service,"/api/v1/pair","POST",{"code":"bad","device":"b"})[0] == 429
    now[0] += 901
    assert call(service,"/api/v1/history",headers={"Authorization":"Bearer "+success["token"]})[0] == 401


def test_offline_shell_assets_and_shutdown(tmp_path):
    s = Server(tmp_path)
    try:
        for path in ("/", "/sw.js", "/style.css","/app.js","/manifest.webmanifest","/icon.png","/icon-512.png"):
            assert call(s,path)[0] == 200
        assert call(s,"/api/v1/health")[0] == 200
    finally:
        s.stop()
    with pytest.raises(OSError):
        call(s,"/api/v1/health")

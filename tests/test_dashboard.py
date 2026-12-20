import json
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from dashboard import build_server, run_report

CSV = "source,timestamp,value\na,2026-01-01T00:00:00Z,1\nb,2026-01-01T00:00:00Z,2\na,2026-01-01T00:00:30Z,3\n"

class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = build_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        with urlopen(cls.url+"/api/session", timeout=3) as r:
            cls.token = json.load(r)["token"]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, path, payload=None, origin=None, token=None, extra=None):
        headers = {}
        if payload is not None:
            headers = {"Content-Type":"application/json", "Origin":origin or self.url,
                       "X-Local-Token":self.token if token is None else token}
        headers.update(extra or {})
        req = Request(self.url+path, data=None if payload is None else json.dumps(payload).encode(),headers=headers)
        try:
            with urlopen(req, timeout=3) as response:
                return response.status,response.read(),response.headers
        except HTTPError as err:
            return err.code,err.read(),err.headers

    def test_assets(self):
        for path in ("/","/style.css","/app.js","/example.csv"):
            status,body,headers = self.request(path)
            self.assertEqual(status,200)
            self.assertTrue(body)
            self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
            self.assertEqual(headers["Cache-Control"],"no-store")

    def test_column_detection(self):
        code,body,_ = self.request("/api/columns",{"csv":CSV})
        self.assertEqual(code,200)
        self.assertEqual(json.loads(body)["columns"],["source","timestamp","value"])

    def test_audit_report(self):
        code,body,_ = self.request("/api/audit",{"csv":CSV,"timestamp":"timestamp",
             "numeric":["value"],"group_by":"source","as_of":"2026-01-01T00:00:30Z","max_age":20})
        self.assertEqual(code,200)
        result = json.loads(body)
        self.assertEqual(result["status"],"WARN")
        self.assertEqual(result["warning_groups"],1)
        self.assertEqual(result["rows"],3)
        self.assertEqual(result["groups"][1]["freshness"],"STALE")

    def test_invalid_header(self):
        code,_,_ = self.request("/api/columns",{"csv":"t,t\n1,2\n"})
        self.assertEqual(code,400)

    def test_missing_column(self):
        code,_,_ = self.request("/api/audit",{"csv":CSV,"timestamp":"missing"})
        self.assertEqual(code,400)

    def test_malformed_csv(self):
        code,_,_ = self.request("/api/audit",{"csv":"t,x\n2026-01-01T00:00:00Z\n","timestamp":"t"})
        self.assertEqual(code,400)

    def test_invalid_config(self):
        for config in [{"max_gap":0},{"max_gap":True},{"expected_groups":["a"]},{"as_of":"2026-01-01T00:00:00Z"},{"numeric":"value"}]:
            with self.subTest(config=config):
                code,_,_=self.request("/api/audit",{"csv":CSV,"timestamp":"timestamp",**config})
                self.assertEqual(code,400)

    def test_host_origin_token(self):
        for kwargs in [{"origin":"https://example.invalid"},{"token":"bad"},{"extra":{"Host":"example.invalid"}}]:
            with self.subTest(kwargs=kwargs):
                code,_,_=self.request("/api/columns",{"csv":CSV},**kwargs)
                self.assertEqual(code,403)

    def test_payload_limit(self):
        code,_,_=self.request("/api/columns",{"csv":"a"* (2*1024*1024+1)})
        self.assertEqual(code,400)

    def test_no_file_path_api(self):
        code,_,_=self.request("/api/audit",{"path":"/tmp/test.csv","timestamp":"t"})
        self.assertEqual(code,400)

    def test_api_newest_first(self):
        r=run_report({"csv":"t\n2026-01-01T00:00:30Z\n2026-01-01T00:00:00Z\n",
                     "timestamp":"t","input_order":"descending"})
        self.assertEqual(r["status"],"PASS")

if __name__ == "__main__":
    unittest.main()

"""Actual local HTTP and owned-process failure/cancellation regressions."""

import copy
import csv
import http.client
import io
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from garden.artifacts import load_study
from garden.contract import DEFAULT, ROOT, canonical, digest, write_json
from garden.server import Handler, Server
from garden.service import Service


class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.service = Service(Path(cls.directory.name))
        cls.server = Server(("127.0.0.1", 0), cls.service)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.service.close()
        cls.thread.join(timeout=5)
        cls.directory.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        if body is not None and not isinstance(body, bytes):
            body = canonical(body)
        connection.request(
            method,
            path,
            body=body,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def test_http_head_static_legacy_and_download_contracts(self):
        for path in [
            "/",
            "/main.js",
            "/legacy/",
            "/legacy/worker.js",
            "/api/meta",
            f"/api/studies/{self.service.baseline_id}/download",
        ]:
            status, headers, body = self.request("GET", path)
            head_status, head_headers, head = self.request("HEAD", path)
            self.assertEqual((status, head_status), (200, 200))
            self.assertEqual(int(headers["Content-Length"]), len(body))
            self.assertEqual(head_headers["Content-Length"], headers["Content-Length"])
            self.assertEqual(head, b"")
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn(
            "charset=utf-8", self.request("GET", "/main.js")[1]["Content-Type"]
        )
        self.assertEqual(self.request("GET", "/legacy")[0], 308)
        self.assertIn(b'src="/legacy/app.js"', self.request("GET", "/legacy/")[2])
        self.assertIn(
            b'new Worker("/legacy/worker.js"', self.request("GET", "/legacy/app.js")[2]
        )
        self.assertEqual(self.request("GET", "/garden/source.py")[0], 404)
        self.assertEqual(self.request("GET", "/.runtime/review")[0], 404)

    def test_http_json_host_origin_and_extreme_number_fail_closed(self):
        for body in [
            b"{} {}",
            b'{"settings":null}',
            b'{"settings":1,"settings":2}',
            b'{"settings":NaN}',
        ]:
            self.assertEqual(self.request("POST", "/api/analyses", body)[0], 400)
        self.assertEqual(
            self.request(
                "POST", "/api/analyses", {"settings": {**DEFAULT, "epsilon": 10**400}}
            )[0],
            400,
        )
        self.assertEqual(
            self.request(
                "POST",
                "/api/analyses",
                {"settings": DEFAULT},
                {"Origin": "https://example.com"},
            )[0],
            403,
        )
        self.assertEqual(
            self.request("GET", "/api/meta", headers={"Host": "example.com"})[0], 400
        )

    def test_absolute_body_deadline_against_drip(self):
        old = Handler.body_budget
        Handler.body_budget = 0.12
        try:
            with socket.create_connection(
                ("127.0.0.1", self.port), timeout=2
            ) as client:
                client.sendall(
                    f"POST /api/analyses HTTP/1.0\r\nHost: 127.0.0.1:{self.port}\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n".encode()
                )
                start = time.monotonic()
                stop = threading.Event()

                def drip():
                    while not stop.wait(0.035):
                        try:
                            client.sendall(b" ")
                        except OSError:
                            return

                writer = threading.Thread(target=drip)
                writer.start()
                response = client.recv(4096)
                stop.set()
                writer.join(timeout=1)
                self.assertIn(b"408", response)
                self.assertLess(time.monotonic() - start, 1)
        finally:
            Handler.body_budget = old

    def test_gene_counts_and_csv_are_bound_to_source_rows(self):
        match = self.service.genes_search("MS4A1")[0]
        data = self.service.gene(self.service.baseline_id, match["index"])
        self.assertEqual(
            data["raw_umis"],
            self.service.counts.getrow(match["index"]).toarray().ravel().tolist(),
        )
        export = self.service.export(self.service.baseline_id, [0, 1], match["index"])
        rows = list(csv.DictReader(io.StringIO(export.decode())))
        self.assertEqual([row["barcode"] for row in rows], self.service.barcodes[:2])
        self.assertEqual([int(row["gene_umis"]) for row in rows], data["raw_umis"][:2])
        self.assertTrue(all(row["run_id"] == self.service.baseline_id for row in rows))
        with self.assertRaises(ValueError):
            self.service.export(self.service.baseline_id, [0, 0], 0)

    def test_idempotent_existing_analysis_and_real_cancel_reap(self):
        initial = set(self.service.studies)
        result = self.service.start(DEFAULT)
        self.assertEqual(result["state"], "complete")
        self.assertTrue(result["reused"])
        config = {**DEFAULT, "epsilon": 6.9}
        job = self.service.start(config)
        self.assertEqual(self.service.start(config)["id"], job["id"])
        with self.assertRaises(RuntimeError):
            self.service.start({**config, "epsilon": 6.8})
        deadline = time.monotonic() + 5
        while self.service.job["process"] is None and time.monotonic() < deadline:
            time.sleep(0.01)
        process = self.service.job["process"]
        self.assertIsNotNone(process)
        self.service.cancel(job["id"])
        self.service.job["thread"].join(timeout=15)
        self.assertEqual(self.service.job["state"], "cancelled")
        self.assertIsNotNone(process.poll())
        self.assertEqual(set(self.service.studies), initial)

    def test_real_quality_failure_keeps_accepted_study(self):
        initial = set(self.service.studies)
        self.service.start({**DEFAULT, "min_genes": 499, "max_genes": 500})
        self.service.job["thread"].join(timeout=30)
        self.assertEqual(self.service.job["state"], "failed")
        self.assertIn("Fewer than 100", self.service.job["error"])
        self.assertEqual(set(self.service.studies), initial)


class ArtifactTests(unittest.TestCase):
    def test_null_and_malformed_nested_file_manifests_are_value_errors(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for files in [
                None,
                [],
                "bad",
                {"study.json": None, "loadings.npz": {}},
                {"study.json": {"sha256": False, "bytes": True}, "loadings.npz": {}},
            ]:
                write_json(folder / "manifest.json", {"schema": 1, "files": files})
                with self.assertRaises(ValueError):
                    load_study(folder, "source")

    def test_manifest_corruption_and_method_binding(self):
        source = ROOT / "studies/baseline"
        study = json.loads((source / "study.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            for name in ["study.json", "manifest.json", "loadings.npz"]:
                (target / name).write_bytes((source / name).read_bytes())
            (target / "study.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "integrity failure"):
                load_study(target, study["source"]["archive_sha256"])
            wrong = copy.deepcopy(study)
            wrong["implementation"] = {"fake": "hash"}
            write_json(target / "study.json", wrong)
            manifest = json.loads(
                (source / "manifest.json").read_text(encoding="utf-8")
            )
            raw = (target / "study.json").read_bytes()
            manifest["files"]["study.json"] = {"sha256": digest(raw), "bytes": len(raw)}
            write_json(target / "manifest.json", manifest)
            with self.assertRaisesRegex(ValueError, "identity"):
                load_study(target, study["source"]["archive_sha256"])


if __name__ == "__main__":
    unittest.main()

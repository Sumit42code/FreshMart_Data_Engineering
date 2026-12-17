"""Actual localhost JSON API and a bounded, paginated HTTP extraction client."""
import json
import threading
import time
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from urllib.request import urlopen

from .contracts import ALL_FIELDS, ContractError, csv_bytes, generate_rows, sha256
from .pipeline import immutable_write


@contextmanager
def local_api(port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            try:
                parsed = urlsplit(self.path)
                if parsed.path != "/sales":
                    self.send_error(404)
                    return
                args = parse_qs(parsed.query)
                day = date.fromisoformat(args["date"][0])
                page, size = int(args.get("page", ["1"])[0]), int(args.get("page_size", ["20"])[0])
                if not (1 <= page <= 1000 and 1 <= size <= 1000):
                    raise ValueError("Invalid pagination")
                rows, _ = generate_rows(day)
                start = (page - 1) * size
                payload = dict(schema_version="1", batch_date=day.isoformat(), currency="NZD",
                               columns=ALL_FIELDS, page=page, total=len(rows),
                               next_page=page + 1 if start + size < len(rows) else None,
                               records=rows[start:start + size])
                body = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, KeyError):
                self.send_error(400, "Expected date, page and page_size")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/sales"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def fetch_api(url, day, workspace, max_pages=1000, archive=None):
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ContractError("API URL must be a plain HTTP(S) endpoint without credentials/query")
    rows, metadata, hashes = [], None, []
    page = 1
    while page <= max_pages:
        query = urlencode(dict(date=str(day), page=page, page_size=20))
        request_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))
        for attempt in range(3):
            try:
                with urlopen(request_url, timeout=15) as response:
                    body = response.read(5_000_001)
                    if len(body) > 5_000_000:
                        raise ContractError("API page exceeds 5MB limit")
                break
            except HTTPError as error:
                if error.code != 429 and error.code < 500:
                    raise ContractError("API returned HTTP " + str(error.code)) from None
                if attempt == 2:
                    raise ContractError("API retries exhausted") from None
                time.sleep(0.25 * (2 ** attempt))
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise ContractError("API connection retries exhausted") from None
                time.sleep(0.25 * (2 ** attempt))
        digest = sha256(body)
        immutable_write(workspace / "raw_api" / (digest + ".json"), body)
        if archive:
            archive(body, "application/json")
        hashes.append(digest)
        try:
            payload = json.loads(body)
            current = {k: payload[k] for k in ("schema_version", "batch_date", "currency", "columns", "total")}
            if current["schema_version"] != "1" or current["batch_date"] != str(day) or current["currency"] != "NZD":
                raise ContractError("API metadata violates source contract")
            if current["columns"] != ALL_FIELDS or type(current["total"]) is not int or current["total"] < 1:
                raise ContractError("API schema/count violates source contract")
            if metadata is not None and metadata != current:
                raise ContractError("API metadata changed between pages")
            metadata = current
            if payload["page"] != page or not isinstance(payload["records"], list) or not payload["records"]:
                raise ContractError("API missing/empty/out-of-order page")
            for record in payload["records"]:
                if not isinstance(record, dict) or set(record) != set(ALL_FIELDS) or any(not isinstance(v, str) for v in record.values()):
                    raise ContractError("API record schema mismatch")
            rows.extend(payload["records"])
            following = payload["next_page"]
            if following is None:
                if len(rows) != metadata["total"]:
                    raise ContractError("API total does not reconcile")
                manifest = json.dumps(dict(metadata=metadata, page_sha256=hashes), indent=2).encode()
                immutable_write(workspace / "api_manifests" / (sha256(''.join(hashes).encode()) + ".json"), manifest)
                if archive:
                    archive(manifest, "application/json")
                return csv_bytes(rows)
            if type(following) is not int or following != page + 1 or len(rows) >= metadata["total"]:
                raise ContractError("API pagination loop/count mismatch")
            page = following
        except (KeyError, TypeError, json.JSONDecodeError):
            raise ContractError("Malformed API response") from None
    raise ContractError("API exceeded page limit")

"""HTTP resilience and Azure SDK behavior without real cloud credentials."""
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from freshmart.contracts import ALL_FIELDS, ContractError, generate_rows
from freshmart.source_api import fetch_api


class HttpTests(unittest.TestCase):
    def payload(self, **changes):
        rows,_=generate_rows(date(2026,12,16),count=2)
        value=dict(schema_version="1",batch_date="2026-12-16",currency="NZD",columns=ALL_FIELDS,
                   page=1,total=2,next_page=None,records=rows)
        value.update(changes)
        return io.BytesIO(json.dumps(value).encode())

    def test_retry_rate_limit_then_success(self):
        with tempfile.TemporaryDirectory() as temp:
            responses=[HTTPError("https://example.invalid/sales",429,"limited",{},None),self.payload()]
            with patch('freshmart.source_api.urlopen',side_effect=responses) as request, patch('freshmart.source_api.time.sleep'):
                data=fetch_api('https://example.invalid/sales',date(2026,12,16),Path(temp))
            self.assertIn(b'transaction_id',data)
            self.assertEqual(request.call_count,2)

    def test_loop_and_count_mismatch_are_not_loaded(self):
        for changes in [dict(next_page=1),dict(total=3),dict(batch_date="2026-12-15"),dict(page=2)]:
            with self.subTest(changes=changes),tempfile.TemporaryDirectory() as temp:
                with patch('freshmart.source_api.urlopen',return_value=self.payload(**changes)):
                    with self.assertRaises(ContractError):
                        fetch_api('https://example.invalid/sales',date(2026,12,16),Path(temp))

    def test_retry_budget_is_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            error=HTTPError("https://example.invalid/sales",503,"unavailable",{},None)
            with patch('freshmart.source_api.urlopen',side_effect=error) as request,patch('freshmart.source_api.time.sleep'):
                with self.assertRaises(ContractError):
                    fetch_api('https://example.invalid/sales',date(2026,12,16),Path(temp))
            self.assertEqual(request.call_count,3)


try:
    from azure.core.exceptions import ResourceExistsError
    AZURE_INSTALLED=True
except ImportError:
    AZURE_INSTALLED=False


@unittest.skipUnless(AZURE_INSTALLED,"Optional Azure SDK not installed")
class AzureContractTests(unittest.TestCase):
    def test_immutable_upload_and_existing_content_verification(self):
        from freshmart.storage import upload_blob
        service=Mock()
        blob=service.get_blob_client.return_value
        result=upload_blob(b"csv-data","digest",date(2026,12,16),service,"freshmart-raw")
        self.assertEqual(result,"UPLOADED")
        self.assertFalse(blob.upload_blob.call_args.kwargs['overwrite'])
        blob.upload_blob.side_effect=ResourceExistsError("exists")
        blob.download_blob.return_value.readall.return_value=b"csv-data"
        self.assertEqual(upload_blob(b"csv-data","digest",date(2026,12,16),service,"freshmart-raw"),"ALREADY_PRESENT")
        blob.download_blob.return_value.readall.return_value=b"different"
        with self.assertRaises(ValueError):
            upload_blob(b"csv-data","digest",date(2026,12,16),service,"freshmart-raw")

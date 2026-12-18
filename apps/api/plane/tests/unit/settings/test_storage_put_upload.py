# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Presigned PUT uploads (STORAGE_UPLOAD_METHOD=put) for Supabase Storage's S3 endpoint."""

import os
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import override_settings

from plane.settings.storage import S3Storage

SUPABASE_ENV = {
    "AWS_ACCESS_KEY_ID": "test-key",
    "AWS_SECRET_ACCESS_KEY": "test-secret",
    "AWS_S3_BUCKET_NAME": "uploads",
    "AWS_REGION": "eu-central-1",
    "AWS_S3_ENDPOINT_URL": "https://abcdefgh.storage.supabase.co/storage/v1/s3",
}


@pytest.mark.unit
class TestPresignedPutUpload:
    @patch.dict(os.environ, SUPABASE_ENV, clear=True)
    @override_settings(STORAGE_UPLOAD_METHOD="put", AWS_S3_ADDRESSING_STYLE="path")
    def test_put_upload_data_shape_and_signature(self):
        upload = S3Storage().generate_presigned_post("abc-photo.png", "image/png", 1234)

        assert upload["method"] == "PUT"
        assert upload["headers"] == {"Content-Type": "image/png"}
        assert upload["fields"] == {}
        parsed = urlparse(upload["url"])
        # Path-style URL on the Supabase S3 endpoint.
        assert parsed.netloc == "abcdefgh.storage.supabase.co"
        assert parsed.path == "/storage/v1/s3/uploads/abc-photo.png"
        query = parse_qs(parsed.query)
        # Size and type are part of the signature, like the POST policy's conditions.
        assert query["X-Amz-SignedHeaders"] == ["content-length;content-type;host"]
        assert query["X-Amz-Credential"][0].endswith("/eu-central-1/s3/aws4_request")
        assert query["X-Amz-Expires"] == ["3600"]

    @patch.dict(os.environ, SUPABASE_ENV, clear=True)
    @override_settings(STORAGE_UPLOAD_METHOD="put", AWS_S3_ADDRESSING_STYLE="path")
    def test_put_signature_changes_with_size(self):
        storage = S3Storage()
        first = parse_qs(urlparse(storage.generate_presigned_post("k", "image/png", 10)["url"]).query)
        second = parse_qs(urlparse(storage.generate_presigned_post("k", "image/png", 11)["url"]).query)
        if first["X-Amz-Date"] == second["X-Amz-Date"]:
            assert first["X-Amz-Signature"] != second["X-Amz-Signature"]

    @patch.dict(os.environ, SUPABASE_ENV, clear=True)
    @override_settings(STORAGE_UPLOAD_METHOD="put")
    def test_put_refuses_filename_placeholder_keys(self):
        with pytest.raises(ValueError):
            S3Storage().generate_presigned_post("${filename}", "image/png", 10)

    @patch.dict(os.environ, SUPABASE_ENV, clear=True)
    @override_settings(STORAGE_UPLOAD_METHOD="post")
    def test_post_remains_the_default_contract(self):
        upload = S3Storage().generate_presigned_post("abc-photo.png", "image/png", 1234)

        assert "method" not in upload
        assert upload["fields"]["key"] == "abc-photo.png"
        assert upload["fields"]["Content-Type"] == "image/png"
        assert "policy" in upload["fields"]

    @patch.dict(os.environ, SUPABASE_ENV, clear=True)
    def test_batch_delete_body_is_labelled_as_xml(self):
        # Supabase Storage rejects an unlabelled DeleteObjects body ("must have required property 'Body'").
        storage = S3Storage()
        captured = {}

        def capture(params, **kwargs):
            captured.update(params["headers"])
            return {}, {}

        storage.s3_client.meta.events.register_last("before-call.s3.DeleteObjects", capture)
        with patch.object(storage.s3_client, "_make_request", side_effect=AssertionError("no network")):
            try:
                storage.s3_client.delete_objects(Bucket="uploads", Delete={"Objects": [{"Key": "a"}]})
            except Exception:  # noqa: BLE001 - the stub response is not a real S3 reply
                pass
        assert captured.get("Content-Type") == "application/xml"

# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
End-to-end check of file storage through Plane's own storage code (plane.settings.storage).

Uploads one small text object the way a browser does (presigned upload from
generate_presigned_post), checks that an upload of the wrong size is refused, reads the
object's metadata, downloads it through a presigned GET URL, then deletes it. The object
lives under plane-storage-selftest/ in the configured bucket (AWS_S3_BUCKET_NAME) and is
removed at the end; no other object or bucket is touched.

Prints no keys, signatures or presigned URLs. Exits 1 if a check fails.
"""

import urllib.error
import urllib.request
import uuid

from django.conf import settings
from django.core.management import BaseCommand, CommandError

from plane.settings.storage import S3Storage

ORIGIN_HEADER = "Origin"


def http(method, url, body=None, headers=None):
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


class Command(BaseCommand):
    help = "Upload, read and delete one test object through Plane's storage code"

    def add_arguments(self, parser):
        parser.add_argument("--origin", help="Send this Origin header (e.g. the app's URL) to check CORS headers")

    def handle(self, *args, **options):
        if not (settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY):
            raise CommandError("AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY are not set; nothing was sent")
        failures = []

        def report(ok, message):
            self.stdout.write(f"  [{'PASS' if ok else 'FAIL'}] {message}")
            if not ok:
                failures.append(message)

        storage = S3Storage(request=None)
        bucket = settings.AWS_STORAGE_BUCKET_NAME
        self.stdout.write(
            f"Bucket {bucket} at {settings.AWS_S3_ENDPOINT_URL or 'AWS S3'}, "
            f"upload method {storage.upload_method}, addressing {settings.AWS_S3_ADDRESSING_STYLE or 'auto'}"
        )
        key = f"plane-storage-selftest/{uuid.uuid4().hex}.txt"
        body = b"Plane storage self-test\n"
        content_type = "text/plain"
        extra = {ORIGIN_HEADER: options["origin"]} if options["origin"] else {}

        upload = storage.generate_presigned_post(key, content_type, len(body))
        report(bool(upload), "presigned upload generated")
        if not upload:
            raise CommandError("could not sign an upload")
        try:
            if upload.get("method") == "PUT":
                headers = {**upload["headers"], "Content-Length": str(len(body) + 1), **extra}
                status, _, _ = http("PUT", upload["url"], body + b"!", headers)
                report(status >= 400, f"upload of a different size is refused (HTTP {status})")
                headers = {**upload["headers"], "Content-Length": str(len(body)), **extra}
                status, response_headers, _ = http("PUT", upload["url"], body, headers)
            else:
                boundary = uuid.uuid4().hex
                parts = []
                for name, value in upload["fields"].items():
                    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n')
                head = "".join(parts) + (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="t.txt"\r\n'
                    f"Content-Type: {content_type}\r\n\r\n"
                )
                payload = head.encode() + body + f"\r\n--{boundary}--\r\n".encode()
                headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", **extra}
                status, response_headers, _ = http("POST", upload["url"], payload, headers)
            report(200 <= status < 300, f"browser-style upload accepted (HTTP {status})")
            if options["origin"]:
                allowed = response_headers.get("Access-Control-Allow-Origin") or response_headers.get(
                    "access-control-allow-origin"
                )
                report(allowed in ("*", options["origin"]), f"upload response allows origin {options['origin']}")

            metadata = storage.get_object_metadata(key)
            report(
                bool(metadata) and metadata["ContentLength"] == len(body),
                f"object metadata readable ({metadata and metadata['ContentLength']} bytes, "
                f"{metadata and metadata['ContentType']})",
            )
            url = storage.generate_presigned_url(key, disposition="inline", content_type=content_type)
            status, _, content = http("GET", url) if url else (0, {}, b"")
            report(status == 200 and content == body, f"presigned download returns the file (HTTP {status})")
        finally:
            deleted = storage.delete_files([key])
            report(deleted and storage.get_object_metadata(key) is None, "test object deleted")

        if failures:
            raise CommandError(f"{len(failures)} storage check(s) failed")
        self.stdout.write(self.style.SUCCESS("Storage works."))

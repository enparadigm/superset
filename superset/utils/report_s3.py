# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
"""
Sharpsell-specific: optionally upload report/alert email attachments (CSV,
PDF, chart screenshot) to S3 and link to them from the email body -- via a
time-limited presigned URL, object stays private -- instead of
attaching/embedding them directly.

Entirely config-key driven, with no entry in superset/config.py -- Flask
does not require a config key to be pre-declared there, so a tenant turns
this on purely in its own superset_config.py/.env
(REPORT_ATTACHMENTS_S3_ENABLED + REPORT_ATTACHMENTS_S3_BUCKET), and every
other tenant is completely unaffected.
"""
import logging
import uuid

from flask import current_app

logger = logging.getLogger(__name__)


def upload_report_attachment(
    data: bytes,
    filename: str,
    content_type: str,
) -> str | None:
    """
    Upload a report email attachment to S3 and return a time-limited
    presigned GET URL -- the object itself stays private (no bucket/object
    ACL changes needed); only someone holding this exact URL, before it
    expires, can read it.

    Returns None whenever the feature isn't usable for this call -- the
    flag is off, the bucket isn't configured, boto3 isn't installed, or the
    upload itself failed -- so callers can uniformly treat None as "keep the
    original attach/embed behavior for this piece of content" rather than
    needing their own enabled-check.
    """
    config = current_app.config
    if not config.get("REPORT_ATTACHMENTS_S3_ENABLED"):
        return None

    bucket = config.get("REPORT_ATTACHMENTS_S3_BUCKET")
    if not bucket:
        logger.warning(
            "REPORT_ATTACHMENTS_S3_ENABLED is set but "
            "REPORT_ATTACHMENTS_S3_BUCKET is empty -- skipping S3 upload "
            "for %s",
            filename,
        )
        return None

    try:
        # Imported lazily so a tenant that never enables this feature never
        # needs boto3 on its import path.
        import boto3  # pylint: disable=import-outside-toplevel
    except ImportError:
        logger.exception(
            "REPORT_ATTACHMENTS_S3_ENABLED is set but boto3 is not "
            "installed -- skipping S3 upload for %s",
            filename,
        )
        return None

    prefix = str(config.get("REPORT_ATTACHMENTS_S3_PREFIX", "superset-reports"))
    expiry_seconds = int(config.get("REPORT_ATTACHMENTS_S3_URL_EXPIRY", 7 * 24 * 3600))
    key = f"{prefix.strip('/')}/{uuid.uuid4()}/{filename}"

    try:
        s3_client = boto3.client("s3")
        # No ACL -- the object stays private; the presigned URL below is
        # what grants temporary, scoped read access to it.
        s3_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expiry_seconds,
        )
    except Exception:  # pylint: disable=broad-except
        logger.exception("Failed to upload report attachment %s to S3", filename)
        return None

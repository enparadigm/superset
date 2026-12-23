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
Upload report/alert email attachments (CSV, PDF, chart screenshot) to S3 and
link to them instead of attaching/embedding. Bucket policy grants public
s3:GetObject (same as ss-dcb-preprod-admin), so no object ACL is needed.

Config-driven only (REPORT_ATTACHMENTS_S3_ENABLED/BUCKET), set per-tenant --
not declared in superset/config.py, so other tenants are unaffected.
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
    """Upload to S3, return the plain public URL. Returns None if the
    feature is off, misconfigured, or the upload failed -- callers treat
    that as "keep the original attach/embed behavior"."""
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
        import boto3  # pylint: disable=import-outside-toplevel
    except ImportError:
        logger.exception(
            "REPORT_ATTACHMENTS_S3_ENABLED is set but boto3 is not "
            "installed -- skipping S3 upload for %s",
            filename,
        )
        return None

    prefix = str(config.get("REPORT_ATTACHMENTS_S3_PREFIX", "superset-reports"))
    key = f"{prefix.strip('/')}/{uuid.uuid4()}/{filename}"

    try:
        s3_client = boto3.client("s3")
        s3_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        region = s3_client.meta.region_name
        host = (
            f"s3.{region}.amazonaws.com"
            if region and region != "us-east-1"
            else "s3.amazonaws.com"
        )
        return f"https://{bucket}.{host}/{key}"
    except Exception:  # pylint: disable=broad-except
        logger.exception("Failed to upload report attachment %s to S3", filename)
        return None

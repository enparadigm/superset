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
import re
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.orm.session import Session

from superset.common.chart_data import ChartDataResultFormat, ChartDataResultType

TABLE = SimpleNamespace(id=7, type="table")


@pytest.fixture
def chart(session: Session) -> None:
    from superset.models.slice import Slice

    Slice.metadata.create_all(session.get_bind())
    session.add(
        Slice(
            id=1,
            slice_name="Plugin & Content Insights",
            viz_type="table",
            datasource_id=7,
            datasource_type="table",
        )
    )
    session.flush()


def export_name(
    form_data: dict[str, Any],
    datasource: Any = TABLE,
    result_format: str = "csv",
    queries: int = 1,
    filename: str | None = None,
    streaming: bool = False,
) -> str:
    """Name of the file that the export endpoint sends."""
    from superset.charts.data import api

    result = {
        "query_context": SimpleNamespace(
            result_type=ChartDataResultType.FULL,
            result_format=ChartDataResultFormat(result_format),
        ),
        "queries": [{"data": b"a\n1\n" if result_format == "xlsx" else "a\n1\n"}]
        * queries,
    }
    rest_api = api.ChartDataRestApi()
    with (
        patch.object(api.security_manager, "can_access", return_value=True),
        patch.object(rest_api, "_should_use_streaming", return_value=streaming),
        patch.object(api, "StreamingCSVExportCommand") as command,
    ):
        command.return_value.run.return_value = lambda: iter(["a\n1\n"])
        response = rest_api._send_chart_response(
            result, form_data, datasource, filename
        )
    header = response.headers["Content-Disposition"]
    return header.split("filename=")[1].strip('"')


@pytest.mark.parametrize(
    "kwargs,extension",
    [
        ({}, "csv"),
        ({"result_format": "xlsx"}, "xlsx"),
        ({"queries": 2}, "zip"),
        ({"streaming": True}, "csv"),
        # the browser sends the viz type when it does not know the chart name
        ({"streaming": True, "filename": "table_2026-12-25_101500.csv"}, "csv"),
    ],
)
def test_export_is_named_after_the_chart(
    chart: None, app_context: None, kwargs: dict[str, Any], extension: str
) -> None:
    name = export_name({"slice_id": 1, "viz_type": "table"}, **kwargs)
    assert re.fullmatch(
        rf"Plugin_Content_Insights_\d{{8}}_\d{{6}}\.{extension}", name
    ), name


@pytest.mark.parametrize(
    "form_data,datasource",
    [
        ({}, TABLE),
        ({"slice_id": 99}, TABLE),
        ({"slice_id": 1}, SimpleNamespace(id=8, type="table")),
        ({"slice_id": 1}, SimpleNamespace(id=7, type="query")),
    ],
)
def test_export_does_not_reveal_a_chart_of_another_datasource(
    chart: None, app_context: None, form_data: dict[str, Any], datasource: Any
) -> None:
    assert re.fullmatch(r"\d{8}_\d{6}\.csv", export_name(form_data, datasource))


def test_browser_name_is_used_for_an_unsaved_chart(app_context: None) -> None:
    name = export_name({"viz_type": "table"}, filename="My_chart_1.csv")
    assert name == "My_chart_1.csv"


def test_unknown_chart_without_viz_type_streams_as_export(app_context: None) -> None:
    assert re.fullmatch(r"export_\d{8}_\d{6}\.csv", export_name({}, streaming=True))

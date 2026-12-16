"""Offline responses at the requests transport boundary, using only synthetic assets."""

from contextlib import contextmanager
from fnmatch import fnmatchcase
import json
import logging
from urllib.parse import parse_qsl, urlencode, urlsplit
from unittest.mock import patch

import requests

URL = "https://api.dandiarchive.org/api/dandisets/000001/versions/draft/assets/"


def asset(path, subject, session, sha):
    return {
        "path": path,
        "metadata": {
            "path": path,
            "wasAttributedTo": [dict(schemaKey="Participant", identifier=subject)],
            "wasGeneratedBy": [dict(schemaKey="Session", identifier=session)],
            "digest": {"dandi:sha2-256": sha},
        },
    }


class Draft(logging.Handler):
    def __init__(self, records, variant):
        super().__init__()
        self.records = records
        self.variant = variant
        self.log = []
        self.warnings = 0

    def emit(self, record):
        if "missing recordings from the public draft" in record.getMessage():
            self.warnings += 1

    def send(self, request, **kwargs):
        query = dict(parse_qsl(urlsplit(request.url).query))
        page = int(query.get("page", 1))
        pattern = query["glob"]
        assert request.method == "GET" and request.url.split("?")[0] == URL
        assert kwargs["allow_redirects"] is False and kwargs["timeout"] == 10
        assert query == dict(
            glob=pattern,
            metadata="true",
            order="path",
            page_size="1000",
            **({"page": str(page)} if page > 1 else {}),
        )
        rows = [r for r in self.records if fnmatchcase(r["path"].lower(), pattern)]
        assert pattern.startswith("sub-") and pattern.endswith("/*.nwb")
        if self.variant in (
            "partial-omission",
            "absent-folder",
            "incomplete",
            "matching-paged",
        ):
            # The wildcard also matches longer labels. These sort first and
            # occupy a full page. Only the second page has relevant spellings.
            assert pattern == "sub-a*b/*.nwb"
            rows += [
                asset(f"sub-A!!B/sub-A!!B_ses-{n:04d}.nwb", "A!!B", str(n), "0" * 64)
                for n in range(1000)
            ]
        rows.sort(key=lambda row: row["path"])
        selected = rows[1000 * (page - 1) : 1000 * page]
        more = len(rows) > 1000 * page
        if self.variant == "incomplete":
            more = False
        link = URL + "?" + urlencode(dict(query, page=str(page + 1))) if more else None
        data = dict(next=link, results=selected)
        if page == 1:
            data["count"] = len(rows)
        self.log.append(
            dict(glob=pattern, page=page, total=len(rows), returned=len(selected))
        )
        if self.variant == "offline":
            raise requests.ConnectionError("Synthetic transport failure")
        response = requests.Response()
        response.status_code = 200
        response.url = request.url
        response._content = json.dumps(data).encode()
        return response

    @contextmanager
    def intercept(self):
        logger = logging.getLogger("dandi")
        logger.addHandler(self)
        try:
            with patch.object(requests.Session, "send", self.send):
                yield
        finally:
            logger.removeHandler(self)

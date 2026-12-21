"""Read arXiv OAI-PMH records by metadata datestamp, following every page."""
import json
import re
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ENDPOINT = "https://oaipmh.arxiv.org/oai?"
AGENT = "Arxiv-tracker/2.0 (+https://github.com/jedilafid/Arxiv-tracker)"


def clean(s):
    return " ".join((s or "").split())


def parse_page(data):
    root = ET.fromstring(data)
    error = root.find("{*}error")
    if error is not None:
        if error.get("code") == "noRecordsMatch":
            return [], ""
        raise ValueError(clean(error.text))
    page = root.find("{*}ListRecords")
    if page is None:
        raise ValueError("Missing ListRecords")
    rows = []
    for record in page.findall("{*}record"):
        header = record.find("{*}header")
        if header.get("status") == "deleted":
            continue
        raw = record.find("{*}metadata/{*}arXivRaw")
        def value(tag):
            return clean(raw.findtext("{*}" + tag))
        versions = raw.findall("{*}version")
        def date(v):
            return parsedate_to_datetime(v.findtext("{*}date")).astimezone(timezone.utc).isoformat()
        key = value("id")
        if not re.fullmatch(r"(?:[\w.-]+/)?\d+(?:\.\d+)?", key):
            raise ValueError("Unexpected arXiv ID")
        rows.append(dict(id=key, version=int(versions[-1].get("version")[1:]),
                         published=date(versions[0]), updated=date(versions[-1]),
                         datestamp=header.findtext("{*}datestamp"), title=value("title"),
                         authors=value("authors"), categories=value("categories").split(),
                         doi=value("doi"), abstract=value("abstract"), comments=value("comments"),
                         url="https://arxiv.org/abs/" + key))
    return rows, clean(page.findtext("{*}resumptionToken"))


def fetch(params):
    url = ENDPOINT + urlencode({"verb": "ListRecords", **params})
    for attempt in range(6):
        try:
            with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=100) as response:
                return parse_page(response.read())
        except (OSError, ET.ParseError) as exc:
            if attempt == 5 or isinstance(exc, HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                raise
            delay = getattr(exc, "headers", {}).get("Retry-After", "")
            time.sleep(max(12 * (attempt + 1), int(delay) if delay.isdigit() else 0))


def harvest(start, end, cache=None):
    params = {"metadataPrefix": "arXivRaw", "from": start, "until": end}
    for number in range(1, 2001):
        path = Path(cache, f"{start}_{end}_{number}.json") if cache else None
        if path and path.exists():
            rows, token = json.loads(path.read_text(encoding="utf8"))
        else:
            if number > 1:
                time.sleep(4)
            rows, token = fetch(params)
            if path:
                path.parent.mkdir(exist_ok=True, parents=True)
                path.with_suffix(".tmp").write_text(json.dumps([rows, token]), encoding="utf8")
                path.with_suffix(".tmp").replace(path)
        print("Fetched page", number, len(rows), rows[-1]["datestamp"] if rows else end, flush=True)
        yield from rows
        if not token:
            return
        if token == params.get("resumptionToken"):
            raise ValueError("Repeated page")
        params = {"resumptionToken": token}
    raise RuntimeError("Incomplete harvest")


if __name__ == "__main__":
    import sys
    print("Total", sum(1 for _ in harvest(*sys.argv[1:])))

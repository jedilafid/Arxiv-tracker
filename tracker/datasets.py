"""Discover dataset DOIs and verify access separately from metadata changes."""
from datetime import date, datetime, timedelta, timezone
from html import escape, unescape
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

from .digest import load, save
from .harvest import AGENT

CATALOG = Path("data/datasets/index.json")
FEED = Path("data/feeds/datasets.json")
PAGE = Path("docs/datasets.html")
QUERY = ('titles.title:(ionospher* OR ionogram* OR ionosonde* OR "HF propagation" OR foF2 OR hmF2 '
         'OR SuperDARN OR skywave OR "maximum usable frequency" OR "total electron content" '
         'OR "HF radar" OR "GNSS TEC" OR "over the horizon radar" OR "HF sounding" '
         'OR "polar cap patch" OR "HF channel" OR "oblique sounding" OR "HF skywave")')
# Reference observations for polar radio propagation and southern high latitudes.
REFERENCES = ("20836333", "13851374", "21323488")


def get(url):
    attempts = 3 if "/dois?" in url else 1
    for attempt in range(attempts):
        try:
            with urlopen(Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"}), timeout=25 if attempts > 1 else 12) as r:
                return json.load(r)
        except (OSError, ValueError):
            if attempt + 1 == attempts:
                raise
            time.sleep(3 * (attempt + 1))


def metadata(start, today):
    page = 1
    while True:
        params = {"query": f"{QUERY} AND updated:[{start} TO {today}]",
                  "resource-type-id": "dataset", "page[size]": 100, "page[number]": page}
        obj = get("https://api.datacite.org/dois?" + urlencode(params))
        for record in obj["data"]:
            yield record["attributes"]
        if page * 100 >= obj["meta"]["total"]:
            return
        if not obj["data"]:
            raise RuntimeError("Incomplete DataCite page")
        page += 1


def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", s or "")).split())


def normalize(a):
    doi = a["doi"].lower()
    title = clean(a["titles"][0]["title"])
    relations = a.get("relatedIdentifiers") or []
    if doi.startswith("10.5281/zenodo.") and any(r["relationType"] == "HasVersion" for r in relations):
        return None
    if re.search(r"icebridge|dinkinesh|jovian|martian|venusian|exoplanet|ocean surface currents|coastal ocean|oceanographic|wave height|ocean currents|surface current velocity", title, re.I):
        return None
    parent = next((r["relatedIdentifier"].lower() for r in relations
                   if r["relationType"] == "IsVersionOf" and r.get("relatedIdentifierType") == "DOI"), doi)
    issued = next((d["date"] for d in a.get("dates") or [] if d["dateType"] == "Issued"), "")
    license_name = next((r.get("rightsIdentifier") or r.get("rights") for r in a.get("rightsList") or []
                         if r.get("rightsIdentifier") or r.get("rights")), "")
    desc = next((clean(d["description"]) for d in a.get("descriptions") or [] if d["descriptionType"] == "Abstract"), "")
    tags = [label for label, pattern in (
        ("短波传播与雷达", r"skywave|\bHF\b|SuperDARN|oblique sounding|over.the.horizon|maximum usable frequency"),
        ("测高仪与特征参数", r"ionosonde|ionogram|foF2|hmF2|digisonde|\bMUF\b"),
        ("极区与空间天气", r"polar cap|auroral|high.latitude|arctic|antarctic|SuperDARN|geomagnetic storm|magnetosphere"),
        ("TEC 与预测", r"\b(?:v?TEC|ROTI)\b|total electron content|forecast|prediction"))
        if re.search(pattern, title + " " + desc[:450], re.I)]
    return dict(doi=doi, family=parent, title=title, tags=tags or ["电离层观测与建模"],
                issued=issued, registered=a.get("registered") or "", updated=a["updated"],
                version=a.get("version") or "", source=a.get("publisher") or "", license=license_name,
                url="https://doi.org/" + quote(doi, safe="/"), description=desc[:750], access="unknown", files=[])


def science_access(doi, html):
    for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        obj = json.loads(block)
        if not isinstance(obj, dict) or str(obj.get("identifier", "")).lower() != "https://doi.org/" + doi:
            continue
        status = {"PUBLIC": "public", "EMBARGO": "embargoed", "REQUEST": "restricted"}.get(obj.get("conditionsOfAccess"))
        if status:
            return status
    raise ValueError("ScienceDB access status unavailable")


def verify(row, today):
    if row["doi"].startswith("10.57760/sciencedb."):
        target = get("https://api.datacite.org/dois/" + quote(row["doi"], safe="/"))["data"]["attributes"]["url"]
        if not re.fullmatch(r"https://www\.scidb\.cn/detail\?dataSetId=[A-Za-z0-9-]+", target):
            raise ValueError("Unrecognized ScienceDB record URL")
        with urlopen(Request(target, headers={"User-Agent": AGENT}), timeout=15) as response:
            status = science_access(row["doi"], response.read().decode("utf8"))
        row.update(access=status, checked=today)
        return
    match = re.fullmatch(r"10\.5281/zenodo\.(\d+)", row["doi"])
    if not match:
        return
    result = get("https://zenodo.org/api/records/" + match[1])
    if result["doi"].lower() != row["doi"]:
        raise ValueError("Unexpected Zenodo DOI")
    meta = result["metadata"]
    files = result.get("files") or []
    status = meta.get("access_right", "unknown")
    row.update(access=status if status != "open" or files else "unknown",
               checked=today, files=[f["key"] for f in files[:8]], file_count=len(files),
               issued=meta.get("publication_date") or row["issued"],
               license=(meta.get("license") or {}).get("id") or row["license"])


def changes(old, row, first):
    if first:
        return "历史收录"
    if not old:
        return "首次收录"
    if old["doi"] != row["doi"] or (row["version"] and row["version"] != old["version"]):
        return "版本更新"
    if row["access"] in ("public", "open") and old["access"] in ("embargoed", "restricted", "closed"):
        return "转为开放"
    if row["access"] in ("public", "open") and old["access"] == "unknown":
        return "确认开放"
    if old["access"] in ("public", "open") and row["access"] in ("restricted", "closed", "embargoed"):
        return "访问受限"
    return ""


def refresh(previous, records, today, checker=verify):
    old = {r["family"]: r for r in previous.get("items", [])}
    items = {k: dict(v) for k, v in old.items()}
    for a in records:
        row = normalize(a)
        if not row:
            continue
        key = row["family"]
        prior = items.get(key)
        if prior and (row["registered"], row["updated"]) < (prior["registered"], prior["updated"]):
            continue
        if prior and row["doi"] == prior["doi"]:
            for field in ("access", "checked", "files", "file_count"):
                if field in prior:
                    row[field] = prior[field]
        items[key] = row
    candidates = [r for r in items.values() if r["doi"].startswith("10.5281/zenodo.")]
    candidates.sort(key=lambda r: r["registered"], reverse=True)
    candidates.sort(key=lambda r: (r.get("checked", ""), r["doi"].split(".")[-1] not in REFERENCES))
    science = [r for r in items.values() if r["doi"].startswith("10.57760/sciencedb.")]
    science.sort(key=lambda r: (r["access"] != "embargoed", r.get("checked", "")))
    errors = 0
    failed = {"science": 0, "zenodo": 0}
    for row in science[:8] + candidates[:16]:
        source = "science" if row["doi"].startswith("10.57760/") else "zenodo"
        if failed[source] >= 3:
            continue
        if row.get("checked") == today:
            continue
        try:
            checker(row, today)
        except (OSError, ValueError, KeyError) as exc:
            print("::warning::Access check deferred", row["doi"], type(exc).__name__, flush=True)
            errors += 1
            failed[source] += 1
        if checker is verify:
            time.sleep(1.2)
    for key, row in items.items():
        before = old.get(key)
        event = changes(before, row, not previous)
        row["event"] = event or before["event"]
        row["observed"] = today if event else before["observed"]
    rows = sorted(items.values(), key=lambda r: (r["observed"], r["issued"], r["registered"]), reverse=True)
    return dict(through=today, items=rows, verification_errors=errors)


def publish(catalog):
    today = catalog["through"]
    since = (date.fromisoformat(today) - timedelta(days=30)).isoformat()
    rows = catalog["items"]
    feed = [r for r in rows if r["observed"] >= since and (r["event"] != "历史收录" or r["issued"] >= since)]
    cards = []
    for r in rows:
        status = {"public": "原站标为公开", "open": "已核实开放", "restricted": "限制访问", "closed": "未开放",
                  "embargoed": "有延迟开放期"}.get(r["access"], "开放状态待核实")
        info = " · ".join([r["issued"] or "发布日期待核实", status, *r["tags"]])
        details = " · ".join(filter(None, [r["source"], r["version"], r["license"], r["doi"]]))
        cards.append(f'<article data-open="{int(r["access"] in ("open", "public"))}"><small>{escape(info)}</small>'
                     f'<h2><a href="{escape(r["url"])}">{escape(r["title"])}</a></h2>'
                     f'<p>{escape(details)}</p><small>{escape(r["observed"] + " " + r["event"])}'
                     f' · 访问核查日期 {escape(r.get("checked", "待核实"))}</small>'
                     f'<details><summary>内容与文件示例</summary><p>{escape(r["description"])}</p>'
                     f'<p>{escape(" · ".join(r["files"]))}</p></details></article>')
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>短波与电离层数据目录</title><style>body{max-width:960px;margin:32px auto;padding:0 5%;font:16px/1.65 system-ui;color:#17364a;background:#f6f8fb}
article{padding:18px 0;border-top:1px solid #c4d5df;overflow-wrap:anywhere}h2{font-size:1.1em;margin:4px 0}a{color:#00647a}small{color:#496480}
input{padding:8px;font:inherit}summary{cursor:pointer}</style><a href="index.html">论文速递</a><h1>短波与电离层数据目录</h1>
<p>DataCite 检索至 DATE。日期以数据发布为准，收录时间另列。Zenodo 核对开放标记与文件清单，ScienceDB 读取原站访问条件。使用前请核查原始许可。</p>
<input type="search" aria-label="搜索数据" placeholder="关键词、专题或 DOI"> <label><input type="checkbox">仅看开放记录</label><p id="count"></p>
CARDS<script>
const [q,only]=document.querySelectorAll('input');
function filter(){let n=0;for(const a of document.querySelectorAll('article')){
a.hidden=(only.checked&&a.dataset.open!=='1')||!a.textContent.toLowerCase().includes(q.value.toLowerCase());if(!a.hidden)n++}
document.querySelector('#count').textContent=n+' 项数据资源'}
q.oninput=only.onchange=filter;filter()</script></html>"""
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(page.replace("DATE", today).replace("CARDS", "".join(cards)), encoding="utf8")
    save(CATALOG, catalog)
    save(FEED, {"through": today, "items": feed})
    print("Datasets", len(rows), "open", sum(r["access"] == "open" for r in rows), "recent", len(feed))


def main():
    today = datetime.now(timezone.utc).date()
    prior = load(CATALOG, {})
    start = date.fromisoformat(prior["through"]) - timedelta(days=3) if prior else today - timedelta(days=90)
    records = list(metadata(start.isoformat(), today.isoformat()))
    if not prior:
        if not records:
            raise RuntimeError("No initial DataCite records")
        for ref in REFERENCES:
            records.append(get("https://api.datacite.org/dois/10.5281/zenodo." + ref)["data"]["attributes"])
    publish(refresh(prior, records, today.isoformat()))


if __name__ == "__main__":
    main()

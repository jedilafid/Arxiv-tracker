"""Topic selection, record normalization and version-aware merging."""
from datetime import datetime, timedelta
import re

TOPICS = {
    "hf_propagation": "短波传播与超视距雷达",
    "mimo_channel": "天波 MIMO 信道",
    "polar_ionosphere": "极区电离层与空间物理",
    "ionosphere_prediction": "电离层参数与预测",
    "scientific_ml": "科学机器学习",
    "forecasting": "预测与数据融合",
}


def classify(title, abstract, categories=()):
    t = title.lower()
    s = t + " " + abstract.lower()
    def has(pattern):
        return bool(re.search(pattern, s))
    ion = has(r"\bionosph|\bfof2\b|\bhmf2\b|total electron content|ionosonde|ionogram|equatorial plasma bubble")
    hf = has(r"\bsky[ -]?waves?\b|over[ -]the[ -]horizon radar|\bothr\b|maximum usable frequenc|\bhf (?:radio|propagation|communication|radar|channel|link)|shortwave radio|high.frequency radio (?:communication|propagation|link|channel)")
    hf |= ion and has(r"\bhf\b|\bmuf\b|ray.tracing|magnetoionic|radio propagation|appleton.hartree")
    mimo = hf and has(r"\bmimo\b|multiple.input multiple.output|antenna array|spatial correlation|multipath|delay.doppler|polarimetric")
    polar = has(r"auroral |polar cap (?:potential|patch|absorption)|magnetosphere.ionosphere|magnetospheric convection|energetic particle precipitation|field.aligned current")
    if not ion and has(r"exoplanet|jupiter|jovian|martian|saturn|brown dwarf|pulsar|solar corona"):
        polar = False
    polar |= ion and has(r"polar|arctic|antarctic|high.latitude|substorm|geomagnetic")
    sci = has(r"physics.informed neural|deep.?onet|neural operator|differentiable ray tracing|\bpinns?\b")
    pred = has(r"time.series forecast|spatio.temporal (?:predict|forecast)|personalized federated learning|multi.source data fusion")
    if has(r"martian|venusian|jovian|saturnian|exoplanet") and not has(r"earth.s ionosphere"):
        ion = hf = mimo = polar = False
    earth = has(r"\bearth.s ionosphere|geomagnetic storm|\bgnss\b|ionogram|ionosonde|ionospheric (?:irregularit|disturbance|response|forecast|prediction)|space weather")
    if any(c.startswith("astro-ph") for c in categories) and not earth and "physics.space-ph" not in categories:
        ion = hf = mimo = polar = False
    if has(r"auroral (?:line|transition)|ultracool dwarf|planetary exploration|early career profession|jupiter icy|radio telescope|moon radio interferometer|black hole|ionosphere (?:data ?set|benchmark)|optical digits") and not earth:
        ion = hf = mimo = polar = False
    if ion and not (earth or has(r"ionospheric|ionosphere.electrodynamics|total electron content|fof2|hmf2|ionosonde|magnetosphere|ionosphere model|\btec\b") or "ionosph" in t):
        ion = False
    flags = (hf, mimo, polar, ion, sci, pred)
    topics = [k for k, flag in zip(TOPICS, flags) if flag]
    if hf or (ion and (polar or has(r"predict|forecast|assimilati|fof2|hmf2"))):
        grade = "S"
    elif ion or polar or (sci and has(r"wave propagation|inverse problem|electromagnet|operator learning")):
        grade = "A"
    elif pred and re.search(r"spatio.temporal|personalized federated|multi.source|probabilistic|zero.shot|few.shot|non.stationary|irregular|uncertainty|sparse observation", t):
        grade = "A"
    else:
        grade = "B"
    return topics, grade


def instant(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def merge(existing, incoming):
    best = {}
    for batch in (existing, incoming):
        for row in batch:
            key = row["id"]
            if key not in best or row["version"] > best[key]["version"]:
                best[key] = row
            elif row["version"] == best[key]["version"]:
                best[key] = {**best[key], **row}
    return sorted(best.values(), key=lambda r: (r.get("published", ""), r["id"]), reverse=True)


def window(records, now, days):
    return [r for r in records if now - timedelta(days=days) <= instant(r["published"]) <= now]


def select_mail(records):
    result = []
    limits = {"forecasting": 2, "scientific_ml": 2}
    ranked = sorted(merge([], records), key=lambda r: (
        r["grade"] != "S", "mimo_channel" not in r["topics"], "hf_propagation" not in r["topics"],
        not any(k in r["topics"] for k in list(TOPICS)[:4])))
    for r in ranked:
        if r["grade"] not in ("S", "A"):
            continue
        first = r["topics"][0]
        if first in limits:
            if not limits[first]:
                continue
            limits[first] -= 1
        result.append(r)
        if len(result) == 10:
            break
    return result

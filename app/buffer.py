"""Buffer: channel list, media upload, post creation."""
import base64, json, os, time
import requests
from . import db

API = os.environ.get("BUFFER_BASE", "https://api.buffer.com")
UP = os.environ.get("BUFFER_UPLOAD", "https://uploads.buffer.com")


class BufferError(Exception):
    def __init__(self, msg, unsure=False):
        super().__init__(msg)
        self.unsure = unsure  # True = Buffer may have accepted it; never retry by itself


def _auth():
    return {"Authorization": "Bearer " + db.get("buffer_key")}


def gql(q, variables=None, write=False):
    try:
        r = requests.post(API, json={"query": q, "variables": variables or {}}, headers=_auth(), timeout=60)
    except requests.ConnectTimeout:
        raise BufferError("Hindi maabot ang Buffer.")
    except requests.RequestException as e:
        raise BufferError(f"Naputol ang koneksyon sa Buffer ({type(e).__name__}).", unsure=write)
    if r.status_code in (401, 403):
        raise BufferError("Mali ang Buffer API key o kulang ang permission.")
    if r.status_code == 429:
        raise BufferError("Naabot ang limit ng Buffer API.")
    try:
        j = r.json()
    except ValueError:
        raise BufferError(f"Buffer {r.status_code}", unsure=write and r.status_code >= 500)
    if j.get("errors"):
        raise BufferError("Buffer: " + str(j["errors"][0].get("message"))[:300])
    if not r.ok:
        raise BufferError(f"Buffer {r.status_code}", unsure=write and r.status_code >= 500)
    return j["data"]


def connect():
    """Loads organizations and channels, stores them, returns the channels."""
    out = []
    for o in gql("query { account { organizations { id } } }")["account"]["organizations"]:
        d = gql("query { channels(input: {organizationId: %s}) { id name displayName service } }" % json.dumps(o["id"]))
        out += [dict(id=c["id"], org=o["id"], service=c["service"], name=c.get("displayName") or c["name"]) for c in d["channels"]]
    db.put("buffer_all", json.dumps(out))
    ids = {c["id"] for c in out}
    db.put("buffer_channels", json.dumps([i for i in db.jget("buffer_channels") if i in ids]))
    return out


def upload(path, org):
    b = lambda s: base64.b64encode(s.encode()).decode()
    with open(path, "rb") as f:
        try:
            r = requests.post(UP + "/uploads", data=f, timeout=600, headers={
                **_auth(), "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                "Upload-Length": str(os.path.getsize(path)),
                "Upload-Metadata": f"filename {b(os.path.basename(path))},organizationId {b(org)}"})
        except requests.RequestException as e:
            raise BufferError(f"Hindi natapos ang upload sa Buffer ({type(e).__name__}).")
    if not r.ok:
        raise BufferError(f"Buffer upload {r.status_code}: {r.text[:200]}")
    a, wait = r.json(), 5
    while a.get("status") != "ready":
        if a.get("status") == "failed" or wait > 60:
            raise BufferError("Hindi naproseso ng Buffer ang video.")
        time.sleep(float(os.environ.get("POLL_SECONDS", wait)))
        wait *= 2
        e = gql("query { assets(input: {organizationId: %s, ids: [%s]}) { edges { node { id status } } } }"
                % (json.dumps(org), json.dumps(a["id"])))["assets"]["edges"]
        a = e[0]["node"] if e else a
    return a["id"]


def metadata(service, title):
    return {"instagram": {"instagram": {"type": "reel", "shouldShareToFeed": True}},
            "facebook": {"facebook": {"type": "reel"}},
            "youtube": {"youtube": {"title": title[:95], "categoryId": "22"}}}.get(service)


def post(ch, asset, text, title, due):
    """due=None publishes now; otherwise an ISO UTC time."""
    i = {"text": text, "channelId": ch["id"], "schedulingType": "automatic",
         "mode": "customScheduled" if due else "shareNow", "assets": [{"video": {"id": asset}}]}
    if due:
        i["dueAt"] = due
    m = metadata(ch["service"], title)
    if m:
        i["metadata"] = m
    d = gql("mutation P($i: CreatePostInput!) { createPost(input: $i) { ... on PostActionSuccess { post { id } } ... on MutationError { message } } }",
            {"i": i}, write=True)["createPost"]
    if not d.get("post"):
        raise BufferError("Buffer: " + str(d.get("message", "hindi tinanggap ang post"))[:300])
    return d["post"]["id"]

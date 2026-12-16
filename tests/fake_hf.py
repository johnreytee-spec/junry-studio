#!/usr/bin/env python3
import json, os, sys
a = [x for x in sys.argv[1:] if x not in ("--json", "--no-color")]; L = os.environ["FAKE_LOG"]
open(L, "a").write(json.dumps(a) + "\n")
if a[:2] == ["generate", "cost"]: print(json.dumps({"credits": float(os.environ.get("FAKE_COST", "25"))}))
elif a[:2] == ["generate", "create"]:
    for k, x in enumerate(a):
        if x in ("--image", "--video", "--start-image"): assert os.path.exists(a[k + 1]), a[k + 1]
    print(json.dumps([{"id": "job-1", "status": "queued"}]))
elif a[:2] == ["generate", "get"]: print(json.dumps({"id": "job-1", "status": "completed", "result_url": os.environ["FAKE_URL"]}))
elif a[:2] == ["workspace", "list"]: print(json.dumps([{"id": "ws1", "name": "W"}]))
elif a[:2] == ["model", "list"]: print(json.dumps([{"job_set_type": "cameo", "name": "Higgsfield Isekai"}, {"job_set_type": "nb_x", "name": "Nano Banana Pro"}]))

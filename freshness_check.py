#!/usr/bin/env python3
"""Freshness guard for the published feeds.

Every run publishes a small status.json next to the feeds. This script reads
the one published last time and compares it with the feed.xml just built:

- if the Meta feed changed, the clock restarts now;
- if it is identical, the clock keeps running from when it last changed;
- if it has been identical for more than STALE_DAYS, it reports stale=true and
  the workflow adds a yellow note to the run AFTER publishing. Since 21 Dec
  2026 that is a note only, never a failure email: the catalogue often goes a
  week or more without a photo or label change.

It only helps when the workflow actually runs: if GitHub switches the
schedule off, nothing runs at all. The weekly heartbeat job in the workflow is
what stops GitHub switching it off.

Usage (from the workflow, after generate_feed.py):
    PAGES_URL=https://<owner>.github.io/<repo> python freshness_check.py _site
"""

import datetime as dt
import hashlib
import json
import os
import sys
import urllib.request

STALE_DAYS = 7


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def main(site_dir):
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    feed = open("feed.xml", "rb").read()
    digest = hashlib.sha256(feed).hexdigest()

    previous = None
    url = f"{os.environ['PAGES_URL'].rstrip('/')}/status.json?t={int(now.timestamp())}"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            previous = json.load(resp)
    except Exception as exc:  # first run, or a network blip
        print(f"No previous status.json ({exc.__class__.__name__}); "
              "starting the unchanged clock now.")

    if previous and previous.get("feed_sha256") == digest:
        changed_at = dt.datetime.fromisoformat(
            previous["changed_at"].replace("Z", "+00:00"))
    else:
        changed_at = now
    unchanged = now - changed_at

    status = {
        "built_at": iso(now),
        "changed_at": iso(changed_at),
        "feed_sha256": digest,
        "meta_items": feed.count(b"<item>"),
    }
    with open(os.path.join(site_dir, "status.json"), "w") as fh:
        json.dump(status, fh, indent=2)
        fh.write("\n")

    stale = unchanged > dt.timedelta(days=STALE_DAYS)
    print(f"Meta feed last changed {iso(changed_at)} "
          f"({unchanged.days} days ago); stale={stale}")
    with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
        fh.write(f"stale={'true' if stale else 'false'}\n")
        fh.write(f"unchanged_days={unchanged.days}\n")


if __name__ == "__main__":
    main(sys.argv[1])

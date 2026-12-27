"""Manual, preview-only check. No campaign, mailing list or scheduling access."""
import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, urlsplit, urlencode
from urllib.request import Request, urlopen

STREAMS = Path("bizjetpilot-homepage/bizjetpilot-homepage/content/streams")
SITE = "https://bizjetpilot.me"
PREFIX = "bizjetpilot-stream-preview-"
ID = re.compile(r"[A-Za-z0-9_-]{11}")
UTC = timezone.utc


def youtube_id(url):
    if not isinstance(url, str):
        return None
    url = urlsplit(url.strip())
    if url.scheme != "https":
        return None
    video = ""
    if url.netloc in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        if url.path == "/watch":
            values = parse_qs(url.query, keep_blank_values=True).get("v", [])
            if len(values) == 1:
                video = values[0]
        elif url.path.startswith("/live/"):
            video = url.path[6:]
    elif url.netloc == "youtu.be":
        video = url.path[1:]
    return video if ID.fullmatch(video) else None


def candidates(records, now):
    items = {}
    for stream in records:
        if stream.get("status") != "published":
            continue
        date, time = stream.get("date"), stream.get("time_utc")
        if not isinstance(date, str) or not isinstance(time, str):
            continue
        stamp = date + "T" + time
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", stamp):
            continue
        try:
            start = datetime.fromisoformat(stamp).replace(tzinfo=UTC)
        except ValueError:
            continue
        if start <= now:
            continue
        video = youtube_id(stream.get("youtube_url"))
        if not video:
            print("Skipped: missing or invalid YouTube link.")
            continue
        if not all(isinstance(stream.get(field), str) and stream[field].strip()
                   for field in ("title", "from", "to", "aircraft")):
            print("Skipped: incomplete flight details.")
            continue
        if video in items:
            raise ValueError("Two announcements refer to the same video. Check the links.")
        items[video] = (start, stream)
    return sorted(items.items(), key=lambda item: item[1][0])


def eligible(video, start, stream, broadcast, channel):
    status = broadcast.get("status", {})
    info = broadcast.get("snippet", {})
    if broadcast.get("id") != video or info.get("channelId") != channel:
        return False
    if status.get("privacyStatus") != "public" or status.get("lifeCycleStatus") != "ready":
        return False
    if info.get("actualStartTime") or info.get("actualEndTime"):
        return False
    if info.get("title") != stream["title"]:
        return False
    try:
        scheduled = datetime.fromisoformat(info["scheduledStartTime"].replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False
    return scheduled == start


def previous_preview(video):
    # A successfully uploaded preview is also the record for that broadcast.
    name = PREFIX + video
    endpoint = os.environ["GITHUB_API_URL"] + "/repos/" + os.environ["GITHUB_REPOSITORY"]
    request = Request(endpoint + "/actions/artifacts?" + urlencode({"name": name}),
                      headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                               "Accept": "application/vnd.github+json"})
    with urlopen(request, timeout=20) as response:
        artifacts = json.load(response)["artifacts"]
    return any(item["name"] == name and not item["expired"] for item in artifacts)


def find_next(records, now, channel, broadcasts, seen):
    for video, (start, stream) in candidates(records, now):
        if not eligible(video, start, stream, broadcasts.get(video, {}), channel):
            print("Skipped: not a matching public, ready broadcast on this channel.")
            continue
        if seen(video):
            print("Skipped: already previewed this broadcast.")
            continue
        return video, start, stream
    return None


def render(video, start, stream, sample=False):
    title = stream["title"].strip()
    aircraft = stream["aircraft"].strip()
    route = stream["from"].strip() + " → " + stream["to"].strip()
    summary = stream.get("summary") or f"Join me for a flight in the {aircraft}."
    image = stream.get("thumbnail") or ""
    if not isinstance(image, str) or not re.fullmatch(r"/assets/[A-Za-z0-9_./ -]+", image) or ".." in image:
        image = "/assets/aircraft/Global-Jet.jpg" if aircraft == "iniBuilds Global Jet" else ""
    hero = ""
    if image:
        hero = (f'<tr><td bgcolor="#ffffff"><img src="{SITE}{escape(image)}" '
                f'alt="{escape(aircraft)}" width="600" style="display:block;width:100%;'
                'max-width:600px;height:auto;border:0"></td></tr>')
    return LAYOUT.substitute(
        subject=escape("BizJet Pilot Live Streams | " + title),
        notice="REHEARSAL ONLY · No flight scheduled" if sample else "Preview only · Not sent",
        date=start.strftime("%A, %d %B %Y"), time=start.strftime("%H:%M"),
        title=escape(title), route=escape(route), hero=hero,
        description=escape(summary).replace("\n", "<br>"),
        button='aria-disabled="true"' if sample else f'href="https://www.youtube.com/watch?v={video}"',
    )


def rehearse(now):
    start = (now + timedelta(days=7)).replace(hour=17, minute=0, second=0, microsecond=0)
    video = "TESTJET0001"
    flight = dict(status="published", title="Our first Global Jet livestream",
                  aircraft="iniBuilds Global Jet", date=start.date().isoformat(),
                  time_utc="17:00", youtube_url=f"https://www.youtube.com/watch?v={video}",
                  summary="Join me in the iniBuilds Global Jet in Microsoft Flight Simulator 2024. "
                          "We'll start at the FBO with a look at the route, then head out to the aircraft "
                          "and get ready for departure.")
    flight.update({"from": "Bristol (EGGD)", "to": "Edinburgh (EGPH)"})
    status = dict(privacyStatus="private", lifeCycleStatus="ready")
    info = dict(title=flight["title"], scheduledStartTime=start.isoformat(), channelId="sample")
    broadcast = dict(id=video, status=status, snippet=info)
    seen = set()

    def check(record, expect, label):
        result = find_next([record], now, "sample", {video: broadcast}, seen.__contains__)
        if bool(result) != expect:
            raise RuntimeError("Rehearsal failed: " + label)
        print("PASS:", label)
        return result

    check(flight, False, "Private flight skipped")
    status["privacyStatus"] = "unlisted"
    check(flight, False, "Unlisted flight skipped")
    status.update(privacyStatus="public", lifeCycleStatus="created")
    check(flight, False, "Incomplete YouTube setup skipped")
    status["lifeCycleStatus"] = "ready"
    check(dict(flight, status="draft"), False, "Draft skipped")
    check(dict(flight, youtube_url=""), False, "Missing link skipped")
    check(dict(flight, time_utc="18:00"), False, "Wrong start time skipped")
    check(dict(flight, date="2020-01-01"), False, "Past flight skipped")
    info["channelId"] = "other"
    check(flight, False, "Other channel skipped")
    info["channelId"] = "sample"
    result = check(flight, True, "One public, ready flight matched")
    seen.add(video)
    check(dict(flight, summary="Description edited"), False, "Repeat skipped after edit")
    return "bizjetpilot-stream-rehearsal", render(*result, sample=True)


def check_site(now):
    if not STREAMS.is_dir():
        raise RuntimeError("Streams folder is missing.")
    records = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(STREAMS.glob("*.json"))]
    pending = candidates(records, now)
    if not pending:
        print("No future published flights with a valid YouTube link.")
        return None
    # Reuse the existing connection, not the scheduler. Only list requests are made.
    from schedule_youtube import connect_to_youtube
    youtube = connect_to_youtube()
    channels = youtube.channels().list(part="id", mine=True).execute()["items"]
    if len(channels) != 1:
        raise RuntimeError("Cannot identify a single authorised channel.")
    channel = channels[0]["id"]
    broadcasts = {}
    request = youtube.liveBroadcasts().list(
        part="snippet,status", broadcastStatus="upcoming", maxResults=50)
    while request is not None:
        response = request.execute()
        for item in response["items"]:
            broadcasts[item["id"]] = item
        request = youtube.liveBroadcasts().list_next(request, response)
    result = find_next(records, datetime.now(UTC), channel, broadcasts, previous_preview)
    if not result:
        print("No new eligible broadcasts.")
        return None
    video, start, stream = result
    print("Previewing the next eligible flight:", start.isoformat())
    return PREFIX + video, render(video, start, stream)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["rehearsal", "check"])
    args = parser.parse_args()
    now = datetime.now(UTC)
    result = rehearse(now) if args.mode == "rehearsal" else check_site(now)
    if result:
        name, page = result
        Path("stream-preview.html").write_text(page, encoding="utf-8")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"artifact={name}\n")
    print("PREVIEW ONLY. No email sent. No subscribers or broadcasts changed.")


LAYOUT = Template(r"""
<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>BizJet Pilot | Livestream preview</title>
  <style>@media (max-width:480px){.inset{padding-left:18px!important;padding-right:18px!important} .headline{font-size:25px!important}}</style>
</head>
<body style="background:#f0f3f3;margin:0;padding:0;font-family:Arial,Helvetica,sans-serif;color:#103e43">
<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0"><tr>
<td align="center" style="padding:16px 10px 32px">
  <table role="presentation" width="600" border="0" cellspacing="0" cellpadding="0" style="width:100%;max-width:600px;table-layout:fixed">
    
    <tr><td style="font-size:14px;padding:0 0 14px"><strong>Subject:</strong> $subject</td></tr>
    <tr><td align="center" bgcolor="#103e43" style="padding:20px 14px 17px">
      <img src="https://bizjetpilot.me/assets/bizjetpilot-logo.png" alt="BizJet Pilot" width="118" style="display:block;width:118px;max-width:100%;height:auto;color:#ffffff;border:0">
      <p style="font-size:12px;line-height:17px;color:#b5d744;margin:11px 0 0">BUSINESS AVIATION IN THE VIRTUAL WORLD</p>
    </td></tr>
    <tr><td align="center" bgcolor="#b5d744" style="padding:10px 16px;color:#103e43;font-weight:bold;font-size:15px;line-height:20px">LIVE STREAMS &middot; PREVIEW ONLY</td></tr>
    <tr><td bgcolor="#ffffff" class="inset" style="padding:24px 28px 18px;text-align:left">
      <p style="font-size:14px;line-height:20px;margin:0 0 8px;font-weight:bold;color:#527a10">$notice</p>
      <p style="font-size:16px;margin:0 0 10px;font-weight:bold;color:#103e43">$date &middot; $time UTC</p>
      <h1 class="headline" style="font-size:29px;line-height:1.22;margin:0;color:#103e43">$title</h1>
      <p style="font-size:17px;line-height:24px;margin:10px 0 0;color:#364d50">$route</p>
    </td></tr>
$hero
    <tr><td class="inset" bgcolor="#ffffff" style="padding:22px 28px 24px;text-align:left;color:#25393a;font-size:17px;line-height:26px">
      <p style="margin:0 0 12px">$description</p>
      <p style="margin:0 0 21px">Come along for the flight and say hello in the chat. I&rsquo;d love to hear from you.</p>
      <table role="presentation" border="0" cellspacing="0" cellpadding="0" align="center">
        <tr><td align="center" bgcolor="#103e43" style="border-radius:5px">
          <a $button style="display:inline-block;font-size:16px;line-height:20px;padding:15px 22px; font-weight:bold;color:#ffffff;text-decoration:none">Watch on YouTube</a>
        </td></tr>
      </table>
      <p style="margin:19px 0 0">See you there,<br><strong>Simon</strong><br>BizJet Pilot</p>
    </td></tr>
    <tr><td align="center" bgcolor="#ffffff" class="inset" style="padding:19px 28px; border-top:1px solid #dde4e4;color:#506567; font-size:13px;line-height:20px">
      You&rsquo;re receiving this email because you subscribed to BizJet Pilot Live Streams.
      <p style="margin:11px 0 0"><a href="https://bizjetpilot.me/" style="text-decoration:underline;color:#103e43">Visit website</a> &nbsp;|&nbsp; <a aria-disabled="true" style="text-decoration:underline;color:#103e43">Unsubscribe (inactive in preview)</a></p>
    </td></tr>
    <tr><td align="center" bgcolor="#103e43" style="padding:14px 20px; font-size:12px; color:#ffffff">&copy; BizJet Pilot</td></tr>
  </table>
</td></tr></table>
</body></html>
""")


if __name__ == "__main__":
    main()

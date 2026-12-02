#!/usr/bin/env -S uv run
# /// script
# dependencies = ["requests"]
# ///

import datetime
import json
import re
import sys

import requests

TRACKING_URL = "https://global.cainiao.com/global/detail.json"
# The endpoint serves the tracking page and rejects clients without a
# browser-like user agent.
HEADERS = {"User-Agent": "Mozilla/5.0"}
# The plugin runner kills tools at 30 seconds, so leave room to format and
# report an error before that.
REQUEST_TIMEOUT_SECONDS = 15
TIME_ZONE_PATTERN = re.compile(r"^(?:GMT|UTC)([+-])(\d{1,2})(?::?(\d{2}))?$")


class ToolError(Exception):
    """A failure reported to the caller as a message on stderr."""


def parse_time_zone_offset(time_zone: str) -> datetime.timedelta:
    """Turn Cainiao's 'GMT+8' style zone into a real offset."""
    match = TIME_ZONE_PATTERN.match(time_zone.strip())
    if match is None:
        raise ToolError(f"Cainiao returned an unrecognised time zone: {time_zone!r}")
    sign, hours, minutes = match.groups()
    offset = datetime.timedelta(hours=int(hours), minutes=int(minutes or "0"))
    return -offset if sign == "-" else offset


def format_event_time(timestamp_ms: int, time_zone: str | None) -> str:
    """Render an epoch-millisecond instant in the event's own zone.

    The epoch value is absolute, so a missing zone is read as UTC rather
    than dropping the time: the date is still right, only the displayed
    wall clock shifts.
    """
    offset = (
        parse_time_zone_offset(time_zone)
        if time_zone
        else datetime.timedelta(0)
    )
    moment = datetime.datetime.fromtimestamp(
        timestamp_ms / 1000, datetime.timezone(offset)
    )
    # Cainiao shows events to the second, and sub-second digits only add
    # noise to the assistant's context.
    return moment.replace(microsecond=0).isoformat()


def format_event(event: dict) -> dict:
    return {
        "time": format_event_time(int(event["time"]), event.get("timeZone")),
        # 'standerdDesc' is Cainiao's spelling. Only some carriers send it,
        # so the shorter 'desc' is the fallback.
        "description": event.get("standerdDesc") or event.get("desc") or "",
    }


def fetch_detail(tracking_number: str) -> dict:
    try:
        response = requests.get(
            TRACKING_URL,
            params={"mailNos": tracking_number, "lang": "en-US"},
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise ToolError(f"Could not reach Cainiao: {error}") from error

    try:
        body = response.json()
    except json.JSONDecodeError as error:
        # When Cainiao decides a caller is a bot it answers with an HTML
        # captcha page and a 200, so the JSON parse is the only signal.
        raise ToolError(
            "Cainiao returned a web page instead of JSON, most likely its "
            "anti-bot check. Try again later."
        ) from error

    if not isinstance(body, dict) or body.get("success") is not True:
        raise ToolError("Cainiao reported that the lookup failed.")

    module = body.get("module")
    if not isinstance(module, list) or not module:
        raise ToolError(f"Cainiao returned no result for {tracking_number}.")

    return module[0]


def format_result(detail: dict, tracking_number: str) -> dict:
    # This is the shape Cainiao uses for a number it does not know: success
    # is true, the source is EXTERNAL, and every detail field is absent.
    if not detail.get("status"):
        raise ToolError(
            f"Cainiao does not recognise tracking number {tracking_number}."
        )

    process_info = detail.get("processInfo") or {}
    events = [format_event(event) for event in detail.get("detailList") or []]

    # copyRealMailNo is the number Cainiao itself tracks the parcel under,
    # often a CNG number. It can be present even before dispatch, so it does
    # not mean the parcel changed carrier.
    copy_real_mail_no = detail.get("copyRealMailNo")
    latest_tracking_number = (
        copy_real_mail_no
        if copy_real_mail_no and copy_real_mail_no != detail.get("mailNo")
        else None
    )
    note = detail.get("noTrackingDataDesc") if not events else None

    return {
        "tracking_number": detail.get("mailNo") or tracking_number,
        **(
            {"latest_tracking_number": latest_tracking_number}
            if latest_tracking_number
            else {}
        ),
        "origin_country": detail.get("originCountry"),
        "destination_country": detail.get("destCountry"),
        "status": detail.get("status"),
        "status_description": detail.get("statusDesc"),
        "source": detail.get("mailNoSource"),
        **({"note": note} if note else {}),
        "progress_rate": process_info.get("progressRate"),
        "progress_status": process_info.get("progressStatus"),
        "journey": [
            point["pointName"]
            for point in process_info.get("progressPointList") or []
        ],
        "events": events,
    }


def main() -> None:
    params = json.load(sys.stdin)

    tracking_number = str(params.get("tracking_number") or "").strip()
    if not tracking_number:
        raise ToolError("Missing required parameter: tracking_number")

    detail = fetch_detail(tracking_number)
    json.dump(format_result(detail, tracking_number), sys.stdout)


if __name__ == "__main__":
    try:
        main()
    except ToolError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)

# plugin-cainiao

Track AliExpress packages via [Cainiao](https://global.cainiao.com/). Give it a tracking number and it returns the delivery status, route and event history. It uses the undocumented Cainiao endpoint that the global.cainiao.com tracking page calls, not a supported API, so it can break without notice. If Cainiao's bot protection blocks a lookup, the tool reports it, and you need to try again later. This plugin does not try to get around the block.

## What you need

Nothing. There is no account, API key or configuration.

## Installation

Tell Stavrobot to install `https://github.com/stavrobot/plugin-cainiao`.

## Configuration

None.

## Tools

- `track_package`: looks up one tracking number and returns its status, status description, origin and destination countries, the journey's legs, the progress rate and the full event history, newest first. If Cainiao tracks the parcel under a different number, the result also includes that number. A number Cainiao knows but has no updates for yet comes back with a note saying there is no data; a number it does not know at all fails with an error.

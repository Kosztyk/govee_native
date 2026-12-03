# Testing and validation

## Release 0.5.5

The full suite ran on Linux with CPython 3.14.10, aiomqtt 2.5.1 and Home
Assistant's entity, coordinator, config entry and selector classes.

| Home Assistant Core | Passed | Failed |
|---|---:|---:|
| 2026.11.0 | 316 | 0 |
| 2026.12.0 | 316 | 0 |

Both runs reported five dependency deprecation warnings. Runtime lint and
compilation passed. The [PR #4 contributor](https://github.com/Kosztyk/govee_native/pull/4)
tested the original Display commands on two H7124 units with firmware 1.00.30.
Tests for discovery, reconnects and shutdown simulate the relevant conditions.

## What the tests cover

| Area | Checks |
|---|---|
| H7124 Display | Exact on/off packets, independent fan power, app-only reports, Developer API discovery, cached topics, restored settings and Home Assistant availability across MQTT reconnects. |
| Shutdown | Skip app polling during shutdown and final writes. Handle the shared HTTP session closing before the fallback inventory request. |
| Account/API parsing | Device normalization, authentication errors, capability validation and scene/shortcut parsing. |
| MQTT | Account reply routing, command/query envelopes, genuine status decoding, echo rejection, pacing and concurrent write ordering. |
| Confirmation | Nonblocking send, matching-field feedback, superseded retries, silence cooldown, bounded reconnect, query quarantine and no false confirmation from broker acceptance. |
| State | Missing report timestamps never imply a fresh connection, even at zero uptime; the first MQTT status query is never throttled. Fresh push data survives stale/empty cloud reads; real device reports reconcile assumptions. |
| Bluetooth | H6199 original/updated frames, connection reuse, encrypted-frame round trips, address validation, stale discovery and unload cleanup. |
| LAN | Device identification, color mode, fresh status and UDP handling. |
| Entities | Platform construction, stable unique IDs, setup/unload and action cleanup. |
| Controls | Real HA state serialization through startup, unconfirmed on/off commands and later device feedback for slider controls. |
| Selection retention | Actual HA Store save/load and coordinator recreation; zero-valued choices, video/music parameters, numerical controls, toggles, structured work modes, scenes, invalid readbacks and HA restore fallback. No commands are resent by restoration. |
| Scene catalogs | Activates the same DIY before and after advancing the test clock past the 15-minute rediscovery interval. Covers empty, missing and stale discovery entries, partial catalog failures, and removal of deleted choices on refresh. |
| Options | Existing device settings and explicit entity disables are retained; Bluetooth and segment forms submit correctly. |
| HACS review fixes | Setup rejects access to another integration's entries, uses only its own key, and discards the retired option. Official MQTT events use the cached verified SSL context with certificate loading forbidden in the test. Reauth handles rejected email-code requests and completes after a successful retry. |
| RGBIC | Generic discovery, model overrides, batch limits, grouping, real brightness writes, invalid-value rejection and restored colours. |
| Extra models | Outlet bitmasks, independent light-zone masks/status/temperature, energy reset/reboot accounting, dehumidifier/AQI/probe decoding and missing-reading sentinels. |
| Request policy | Daily counter persistence/reset, quota pacing, rate-limit headers, backoff recovery, local-state reconciliation and push/poll independence. |
| Diagnostics | Identity redaction and distinction between broker availability and device feedback. |

## Run the suite

From the repository root, create a Python 3.14 environment for the minimum supported Core version.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m pytest -q
```

To repeat the second run, create another environment and use a copy of
`requirements-test.txt` with these four pins replaced. Keep the remaining
versions unchanged and run the same pytest command.

| Package | Core 2026.12 test environment |
|---|---|
| homeassistant | 2026.12.0 |
| dbus-fast | 5.2.0 |
| habluetooth | 7.2.1 |
| aiohasupervisor | 0.11.0 |

### Static checks

```bash
python -m pip install ruff
python -m ruff check --select F,E9 custom_components/govee_native
python -m compileall -q custom_components/govee_native
```

`requirements-test.txt` is for development. Home Assistant manages the runtime
dependencies listed in the integration manifest.

## What these results do not establish

HTTP, MQTT broker and Bluetooth/GATT boundaries are simulated. Packet tests
use recorded/reference protocol behavior; they are not physical acceptance
tests of every device, firmware, Bluetooth adapter or network. Read-only
inspection of a configured Home Assistant installation informed development,
but it does not prove every write control works on hardware.

The reported options-dialog Submit issue has not been reproduced. A successful
ordinary save-path check does not certify every browser interaction or input.

## Practical hardware check after installation

1. Use the main light to turn on/off, change brightness and set RGB; check the
   physical light as well as its displayed state.
2. Inspect the connection sensor, transport/result attributes and confirmation
   counters. A broker acknowledgment alone should not be treated as device feedback.
3. If configured, check LAN and direct Bluetooth separately on supported hardware.
4. For an H6199, check video mode, Gradient, music and one enabled segment;
   select the compatible firmware profile.
5. Change one integration option, submit it and reopen Configure to confirm it
   was retained. Include this step when reporting an options-form issue.
6. Test existing automations with the intended Native entities before retiring
   another integration.
7. For the DIY regression, select a **DIY:** option shortly after restarting,
   then select it again after 15–20 minutes without using **Refresh scenes**
   in between. Verify that the light plays it both times. The reporter verified
   their original patch on Curtain Lights. The release regression tests simulate
   the Govee responses. [Issue #1](https://github.com/Kosztyk/govee_native/issues/1)
8. On an H7124, leave fan power unchanged and toggle **Display** both ways.
   Check the panel LEDs directly. After an MQTT reconnect, an MQTT-only
   switch should become available once a fresh purifier report arrives.

## H60A1 color regression results

Versions 0.5.4b3 and 0.5.4 passed 300 tests each, including the 273 from 0.5.4b2 and 27 H60A1 cases. Network calls were simulated against Home Assistant 2026.11.0 with Python 3.14.10. The five dependency deprecation warnings also occurred in 0.5.4b2.

On 0.5.3 a simulated device reply containing RGB `[255, 103, 15]` after a 4000 K white report serialized in Home Assistant as `[255, 206, 166]`. The same test on 0.5.4b3 yields the reported orange. An independent reproduction on 0.5.3 showed a group brightness change writing white and a remembered color before sending brightness. Version 0.5.4b3 sends one brightness command in that case.

The tests also exercise both cloud capability orders, unambiguous cloud-only updates, MQTT replies arriving during a write, invalid and empty fields, individual and grouped segments, previous segment levels after restart, and cloud route selection. The published H60A1 capture supplies the ambiguous OpenAPI values and empty segment fields. Explicit per-segment reports are synthetic test inputs. A physical comparison requires the reporter's fixture. [Device capture](https://github.com/lasswellt/govee-homeassistant/blob/main/docs/device-catalog.md#h60a1)

## Temperature regression results

| Version | Passing tests |
|---|---:|
| 0.5.3 | 189 |
| 0.5.4b1 | 254 |
| 0.5.4b2 | 273 |

These runs used Python 3.14.10 and Home Assistant 2026.11.0. All three produced five deprecation warnings in Home Assistant HTTP and the backoff dependency. Runtime lint and compilation also passed. Run `python -m pytest -q` for the full suite and `python temperature_beta_smoke.py` for the standalone parser check.

The H5106 entity tests exercise Home Assistant’s own Celsius and Fahrenheit state serialization as OpenAPI polling and MQTT alternate. A late poll also has to preserve a newer sensor report. Two published H5106 frames decode to 19.0 °C, 54.2% humidity and 1 µg/m³ PM2.5, and 25.1 °C, 54.8% humidity and 0 µg/m³ PM2.5. [Device captures](https://github.com/lasswellt/govee-homeassistant/issues/200#issuecomment-5679269346)

Further cases cover legacy cloud representations, missing fields, app fallbacks, heater unit precedence and options on light-only installations. The independent physical comparison in issue #3 was performed with 0.5.4b1. Version 0.5.4b2 was tested locally. [Reporter confirmation](https://github.com/Kosztyk/govee_native/issues/3#issuecomment-7306646218)

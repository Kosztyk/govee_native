# Troubleshooting

## Govee Native is missing from Add integration

Check the installed path. The manifest must be directly inside
`custom_components/govee_native`, not inside an extra extracted repository
folder. Restart Home Assistant after copying or updating Python files. Check
the logs for dependency-install or integration-import errors.

## Options Submit does not appear to work

Check that the polling interval is between **30 and 600 seconds** and that a
firmware profile is selected. Selecting **Set a Bluetooth address** opens a
second form; select a backlight and enter a valid six-byte Bluetooth MAC to
finish it. An eight-byte cloud device ID is rejected. The segment-control
choice also opens a second form; select devices and a display mode to finish.
The daily read budget must be between 500 and 10000.

The ordinary options-save path was exercised successfully during investigation,
but the reported UI Submit failure was not reproduced. If it persists, report
which field changed, the error shown, and whether the dialog stays open, spins,
or closes with the old value. Include a screenshot of the options form and the
relevant Home Assistant log entry. Do not delete/re-add the integration just to
change options.

## H7124 Display is missing or unavailable

The **Display** switch controls the purifier's panel LEDs. Sign in with the
Govee Home account that owns the purifier and enable private MQTT. A Developer
API key alone can control Display only if Govee advertises that capability.

After MQTT reconnects, the switch waits for a fresh report from the purifier.
Check `mqtt_device_responsive` on the App connection sensor. A power report
shows that the purifier is reachable. It does not tell Home Assistant whether
the LEDs are on. The slider remembers the last requested setting, so a change
in Govee Home or on the purifier can leave it out of sync.

Upgrading keeps the switch's unique ID. Existing entity IDs and custom names
can still contain `display_toggle` or “Display Toggle”.

## Session is closed during restart

If a traceback ends in `RuntimeError: Session is closed` during a Govee
private inventory refresh while Home Assistant is stopping, update to 0.5.5
or later. The integration skips new polls during shutdown and handles the
shared HTTP session closing between requests. If the error occurs during
normal operation, include its timestamp and the surrounding traceback in
your report. Remove account details before sharing logs.

## A command was sent but the device did not change

Look at the device's **App connection** sensor and the entity attributes.

| Detail | Meaning |
|---|---|
| `mqtt_broker_connected` | Connection to the cloud broker; it does not prove that the device received a command. |
| `mqtt_messages_received` | Messages received during this connection. |
| `mqtt_device_responsive` | This device has actually replied in the current MQTT session. |
| `mqtt_silent_session` | The connected broker session delivered no usable traffic despite queries. |
| `commands_confirmed` | Matching device reports confirmed commands. |
| `commands_unconfirmed` | Commands lacked the expected device confirmation. |
| `last_command_transport` | Connection used for the latest command. |
| `last_command_result` | Pending, confirmed, failed or transport-specific unconfirmed result. |
| `state_assumed` | The displayed value includes an assumption or no device value is known yet. |

If MQTT receives no matching device reports, check that the device is online
in Govee Home. If Bluetooth is configured and available, try it on a compatible
light. The Developer API can serve as a fallback for capabilities it advertises.
Repeated MQTT confirmation failures temporarily skip that transport so another
configured connection can be tried.

## LAN is enabled but not used

LAN support depends on the device and firmware. Enabling the option alone
does not make a model support it. The device must answer discovery and provide
fresh status on the local network. Check any LAN error in diagnostics, UDP
4001–4003 reachability, network isolation and port 4002 conflicts with other
Govee software. No response does not establish a specific network fault.

## Bluetooth cannot connect

Check that Home Assistant or its connectable proxy hears the backlight, that
the entered Bluetooth address is correct, and that the controller is in range.
Check both the adapter/proxy and integration logs. Try the appropriate H6199
protocol profile if a connection succeeds but a supported command has no effect.

## The slider initially shows off

Before a device value is available, the on/off slider uses an off-position
fallback and exposes `state_assumed: true`. This is a presentation choice,
not confirmation that the hardware is off. A later command-derived value or
device report updates it. Segment colors remain assumed because independent
region status is not returned by this protocol.

## Scenes or additional controls are missing

Controls are created from device capabilities and supported model-specific
features. Refresh scenes/catalogs where available. Use Configure → Configure
segment controls to choose individual or grouped lights. Check the device's
entity list for explicitly user-disabled segments. A feature in Govee Home
does not automatically imply a corresponding entity here.

## DIY scenes fail about 15 minutes after startup

In 0.5.2, inventory rediscovery could replace the DIY capability used for
validation while the **Scene and DIY** selector still listed the scenes. The
resulting error was `diyScene: invalid value for advertised schema`.

Update to 0.5.3 and restart Home Assistant. Press **Refresh scenes** on the
device page after changing its DIY catalog in Govee Home. If the error persists,
report the integration version and device model in
[issue #1](https://github.com/Kosztyk/govee_native/issues/1).

## Collect information for an issue

Include Home Assistant and integration versions, device SKU/firmware, enabled
connections, exact steps, relevant logs and downloaded integration diagnostics.
Review files before posting. Remove account credentials, tokens and unrelated
personal details. Report problems at [GitHub Issues](https://github.com/Kosztyk/govee_native/issues).

## Temperature differs from the Govee app

Compare the same device at the same time and check the unit next to its Home Assistant value. A room at 71.6 °F is 22 °C. Issue #3 affected H5106 cloud readings that Home Assistant converted to Fahrenheit a second time. The reporter confirmed that v0.5.4b1 matched the app. A fix to new readings leaves older recorder history intact. [Reporter confirmation](https://github.com/Kosztyk/govee_native/issues/3#issuecomment-7306646218)

If an OpenAPI device still reports the wrong temperature, select its input unit under **Configure → Configure OpenAPI temperature units by device**. Check `temperature_sources` in the integration diagnostics to see which transport supplied the last accepted reading. For OpenAPI it includes the input unit and how the integration selected it. For app and MQTT reports it identifies the transport and the normalized Celsius value’s unit. [Configuration](CONFIGURATION.md#openapi-temperature-units)

A faulty or missing channel can show an empty value while other sensors continue reporting. In 0.5.4b2 a missing compact app field also falls back to its plain counterpart when available. Hardware reports document the same temperature-unit problem on the H5074 and on heaters. [H5074](https://github.com/lasswellt/govee-homeassistant/issues/317) · [H713B](https://github.com/lasswellt/govee-homeassistant/issues/129)

## H60A1 ceiling light colors

The H60A1 has a front light and an RGBIC backlight. The main Home Assistant entity addresses the fixture's whole-light color capability. Each of the 13 numbered entities addresses a segment. Firmware and the active effect can affect which part of the fixture visibly responds to a whole-light command. [Govee product description](https://us.govee.com/products/govee-rgbww-rgbic-smart-ceiling-light) · [govee2mqtt H60A1 report](https://github.com/wez/govee2mqtt/issues/533)

1. Select a static color in Govee Home. In Home Assistant, open **Developer Tools → Actions** and run the example below. Look at the front and backlight separately. Compare the same physical part with the same RGB and about 30% brightness in Govee Home. Red, green and blue make a channel or zone difference easier to identify.
2. Change the front color in Govee Home, first to white and then back to orange. Check the main entity under **Developer Tools → States** after the app change and again after the next cloud poll. The tester's orange corresponds to about 22° hue and 94.1% saturation.
3. Set a single segment to blue, then change only that segment's brightness. Its hue should stay blue. Other segments can show an unknown or last-known color when the fixture returns empty per-segment state. The segment attribute `segment_color_source` says whether an explicit report supplied the color.
4. If the front still shows a different hue, open **Settings → Devices & services → Govee Native → Configure**. Select the ceiling light under **Use Developer API for cloud color on these H60A1 lights**, then repeat step 1 with the same brightness. This tests the advertised OpenAPI color command while MQTT continues receiving state. An error from the selected API route appears as a failed action. Clear the selection to resume the default route.
5. Immediately after each comparison, download the Govee Native integration diagnostics. The H60A1's `whole_light_color` section contains the last requested RGB or Kelvin and its transport, the most recent color fields from each reporting source, UTC timestamps, and how the integration interpreted them. Share this section, the firmware version and which physical part changed for each command. A screenshot or side-by-side photo taken with the same exposure can help.

```yaml
action: light.turn_on
target:
  entity_id: light.wohnzimmer_ceiling_light
data:
  rgb_color: [255, 103, 15]
  brightness: 76
```

A published H60A1 snapshot lists a red RGB preset alongside a positive white temperature and empty segment fields. When both presets arrive together, the integration preserves the last identifiable whole-light color. On a fresh startup it can show an unknown color until a usable report or a new command arrives. [H60A1 device capture](https://github.com/lasswellt/govee-homeassistant/blob/main/docs/device-catalog.md#h60a1)

# Changelog

## 0.5.5

- Control the H7124 air purifier's panel LEDs independently of fan power with the new **Display** switch. Thanks to [@Sharpienero](https://github.com/Sharpienero) for [PR #4](https://github.com/Kosztyk/govee_native/pull/4) and testing both commands on two purifiers.
- Show Display only when a control route is configured. A Developer API key alone works only if Govee advertises the capability. With private MQTT, a valid power report makes Display available even on an app-only installation.
- After MQTT reconnects, wait for fresh device feedback before making MQTT-only controls available. Display remembers the last requested setting across restarts. Changes made in Govee Home or on the purifier can leave it out of sync. [Display troubleshooting](docs/TROUBLESHOOTING.md#h7124-display-is-missing-or-unavailable)
- Stop private app polling during Home Assistant shutdown and handle the shared HTTP session closing between requests. This prevents an unhandled `RuntimeError: Session is closed` during restart.
- All 316 regression tests passed on Home Assistant 2026.11.0 and 2026.12.0. Existing entries and entity unique IDs are preserved.

## 0.5.4

- Fix H60A1 whole-light color readback when the lamp switches from white to RGB. An ambiguous cloud snapshot preserves the most recent identifiable color. Add source and timestamp details to diagnostics. [Issue #2](https://github.com/Kosztyk/govee_native/issues/2)
- Adjusting brightness on an H60A1 segment preserves the selected hue. On devices advertising zero segment brightness, switching a segment back on can restore its previous brightness.
- Add an option for H60A1 owners to send whole-light cloud color commands through Govee's Developer API while continuing to receive MQTT state. [Configuration](docs/CONFIGURATION.md)
- Fix temperature conversion on the H5106 and improve unit handling across cloud, MQTT and app readings. Keep separate channels on dual-sensor devices and support a per-device OpenAPI input unit. The H5106 reporter verified the temperature against Govee Home. [Reporter confirmation](https://github.com/Kosztyk/govee_native/issues/3#issuecomment-7306646218)
- The 300 automated tests include the H60A1 color and segment cases. The reporter's physical H60A1 color comparison is tracked in [issue #2](https://github.com/Kosztyk/govee_native/issues/2).

## 0.5.4b3 (local beta)

- Use the H60A1's latest identifiable whole-light color. An RGB report can follow white mode without repeating the Kelvin field. A cloud snapshot containing both a saved RGB color and a positive white temperature leaves the active color alone. At startup, Home Assistant can show an unknown color with the reported brightness.
- Dim H60A1 segments using the advertised segment brightness control. On firmware advertising zero brightness, switching a segment off and back on preserves its hue and remembers its previous brightness. A bare turn-on can restore a black segment saved by an earlier release.
- Add a per-H60A1 option to use the Developer API for cloud RGB and white-temperature writes. Private MQTT continues to receive device reports. Diagnostics show the last requested color, the reported colors by source, and their times.
- Include all H5106 changes from 0.5.4b2. All 300 tests passed on Home Assistant 2026.11.0 and Python 3.14.10. Physical color matching still needs the reporter's H60A1 comparison. [Issue #2](https://github.com/Kosztyk/govee_native/issues/2)

## 0.5.4b2 (local beta)

- Preserve the H5106 fix confirmed on the reporter's hardware in 0.5.4b1. Exercise the Home Assistant sensor in both Celsius and Fahrenheit across a cloud poll, a binary MQTT report and the next poll. [Issue #3](https://github.com/Kosztyk/govee_native/issues/3#issuecomment-7306646218)
- Restore finite numeric OpenAPI text readings accepted in 0.5.3. Accept the older structured temperature fields and select the correct channel on dual-sensor devices. Ignore individual incomplete capabilities so valid sibling readings update.
- Use a heater or kettle's current target unit for an unlabelled ambient reading before consulting cached discovery metadata. Add the H5074 Fahrenheit fallback for API-only setups. [H713B report](https://github.com/lasswellt/govee-homeassistant/issues/129) · [H5074 report](https://github.com/lasswellt/govee-homeassistant/issues/317)
- Try the alternate app reading when the compact field is missing or invalid. A plain temperature of −1 is a valid measurement.
- Show the temperature options step for discovered OpenAPI temperature devices. Save other pending changes when the last eligible device disappears during configuration.
- All 273 tests passed on Home Assistant 2026.11.0 with Python 3.14.10, including playback of two published H5106 device reports.

## 0.5.4b1 (local beta)

- Normalize physical temperature readings to Celsius at the source boundary; fix H5106 issue #3 and avoid switching units across transports.
- Resolve unitless OpenAPI readings from device preferences and known SKU fallbacks; support explicit metadata and per-device OpenAPI overrides.
- Keep known binary MQTT and BFF hundredths in Celsius; preserve entity IDs and non-temperature properties.
- Add safe temperature source diagnostics and regression tests.
- Beta only: full HA suite and hardware validation required before release.

## 0.5.3

- Keep loaded Developer API scene and DIY selections usable through the 15-minute device rediscovery. Keep their IDs, validation schema and control route together when inventory is stale or omits a catalog capability.
- Replace the choices for each refreshed scene capability and remove options the returned catalog has dropped. Retain the last loaded catalog when its refresh fails.
- Add five regression cases for [issue #1](https://github.com/Kosztyk/govee_native/issues/1). Thanks to UPEngineer for the report, initial patch and Curtain Lights test.
- Update installation instructions following acceptance into the default catalog.

## 0.5.2

- Remove the option to read another integration's Developer API credentials. Only a key entered directly in Govee Native is used; the retired flag is removed from Native's saved options, forms and translations.
- Reuse Home Assistant's cached, certificate-verifying SSL context for official MQTT events instead of loading CA files on the event loop.
- Catch verification-email request errors during reauthentication and show `cannot_send_code`; the user can retry without an unknown-error crash.
- Add six regression cases for the review fixes. All 184 tests, runtime lint and compilation pass. Retain the selection-restoration fixes from 0.5.1.

## 0.5.1

- Save validated selections, numerical settings and toggles across integration reloads and Home Assistant restarts; retain zero-valued options such as Video Area: Partial.
- Restore H6199 video/music parameters into the command builder, so changing saturation after a reload preserves the selected video area and style.
- Ignore empty and invalid setting readbacks while accepting valid device feedback. Restored values remain assumed and do not imply reachability or resend commands.
- Show the last successfully chosen Scene and DIY action instead of always returning unknown. Use valid Home Assistant restored select/number state when available on upgrade.
- Add persistence, reload, state serialization, invalid readback and structured work-mode regressions; 178 tests pass.

## 0.5.0

- Send light commands without waiting for a device report; confirm each property in background tasks. Supersede stale confirmations and queued slider values.
- Require actual device responses before selecting MQTT control. Add a bounded silent-session reconnect, status-query quarantine, credential refresh and transport diagnostics.
- Shorten LAN readback and temporarily skip repeatedly failing writes while keeping LAN read health independent.
- Discover RGBIC segments from capability metadata; keep per-command batch limits separate from physical indices. Add individual/grouped/both/hidden modes and persist colours and supported independent brightness.
- Reuse direct Bluetooth connections; support the known H1270 encrypted protocol alongside H6199 profiles.
- Add H1232/H1252 ceiling-light zone paths, H1270 main-panel/ring preservation, H5160/H5161 individual outlets, H5086 energy/power, H7152 ambient/pump data, H5106 air quality and supported thermometer/probe readings.
- Persist energy reset/reboot tracking; reserve a daily Developer API read budget and honor rate-limit backoff.
- Keep private app polling independent and prevent push traffic from postponing cloud polls. Cache concurrent scene requests.
- Preserve domain, existing entity IDs, account options and consistent toggles. Include upstream MIT attribution.
- Validate with 158 simulated-network regression tests; no new physical-device compatibility claim.

## 0.4.2

- Require a real MQTT/LAN device report before declaring the connection fresh,
  including immediately after host startup; always send the first status query.
- Add deterministic freshness tests for new and long-running hosts.
- Add HACS, hassfest and regression-test GitHub Actions without ignored checks.
- Add the Govee brand icon inside the integration folder.
- Add Marketplace categories and normalize manifest ordering.
- Keep the HACS manifest minimal and document catalog submission requirements.
- Preserve the `govee_native` domain and existing entity IDs.

## 0.4.1

- Keep one slider style for lights, switches, fans, humidifiers and H6199 segments.
- Keep confirmation/assumption diagnostics independent of the slider appearance.
- Use an explicit visual off fallback before a binary device value is known.
- Add real Home Assistant state-serialization regressions; 90 tests pass.
- Prepare the public `Kosztyk/govee_native` repository: correct documentation
  and issue links, document Marketplace/manual setup and publish synthetic test fixtures.

## 0.4.0

- Add H6199 direct Bluetooth, firmware profiles and native video/music controls.
- Add optional H6199 region lights and diagnostic refresh buttons.
- Improve account MQTT envelopes, status queries, confirmation and fallback behavior.
- Protect fresh push state from stale cloud reads and retain device identity on rediscovery.
- Improve LAN freshness checks, optional-key handling and cached local inventory.
- Update climate properties for Home Assistant 2026.11.

## Earlier versions

The initial integration provided account/API discovery, advertised capability
platforms and private route access. This repository publishes the current
source; earlier working archives are not presented as GitHub releases.

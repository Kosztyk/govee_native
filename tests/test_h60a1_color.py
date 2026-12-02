"""H60A1 regressions using HA entities, the account MQTT decoder and captured cloud values."""
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.light import ColorMode

from custom_components.govee_native.capabilities import segment_indices
from custom_components.govee_native.const import COLOR, DOMAIN, ON_OFF, RANGE, SEGMENT
from custom_components.govee_native.diagnostics import async_get_config_entry_diagnostics
from custom_components.govee_native.light import GoveeLight, GoveeSegmentGroup, GoveeSegmentLight
from test_responsive_controls import cloud_api, segmented
from test_runtime import FakeMqtt

RGB = (COLOR, "colorRgb")
CT = (COLOR, "colorTemperatureK")
POWER = (ON_OFF, "powerSwitch")
DIM = (RANGE, "brightness")
SEG_RGB = (SEGMENT, "segmentedColorRgb")
SEG_DIM = (SEGMENT, "segmentedBrightness")
ORANGE = 0xFF670F


@pytest.fixture
def ceiling(coordinator):
    device = segmented(sku="H60A1", count=13, batch=13, brightness=True)
    for key, low, high in ((RGB, 0, 0xFFFFFF), (CT, 2200, 6500), (DIM, 1, 100), (POWER, 0, 1)):
        device.capabilities[key] = {"type": key[0], "instance": key[1],
                                    "parameters": {"dataType": "INTEGER", "range": {"min": low, "max": high}}}
    # The captured brightness declaration includes indices 13 and 14; the RGB one ends at 12.
    device.capability(*SEG_DIM)["parameters"]["fields"][0] = {
        **device.capability(*SEG_DIM)["parameters"]["fields"][0], "elementRange": {"min": 0, "max": 14}}
    device.cloud_capabilities = set(device.capabilities)
    device.app_source = True
    device.app_data["topic"] = "GD/test-ceiling"
    coordinator.devices = {device.device_id: device}
    coordinator.data = dict(coordinator.devices)
    coordinator.api = cloud_api()
    coordinator.mqtt = FakeMqtt(coordinator, confirm=False)
    coordinator.mqtt_update({"device": device.device_id, "state": {"onOff": 1}})
    return device


def poll(device, items, started=None):
    device.update_state({"capabilities": [
        {"type": kind, "instance": instance, "state": {"value": value}}
        for (kind, instance), value in items]}, requested_at=monotonic() if started is None else started)


def mqtt(coordinator, device, **state):
    coordinator.mqtt_update({"device": device.device_id, "state": state})


def rgb(value):
    return dict(zip(("r", "g", "b"), value.to_bytes(3, "big"), strict=True))


@pytest.mark.parametrize("value", [ORANGE, 0xFF0000, 0x00FF00, 0x0000FF, 0x800080])
async def test_whole_light_sends_exact_channels_and_separate_brightness(coordinator, ceiling, value):
    entity = GoveeLight(coordinator, ceiling)
    channels = tuple(value.to_bytes(3, "big"))
    await entity.async_turn_on(rgb_color=channels, brightness=76)
    wire = [(cmd, data) for _, cmd, data, _ in coordinator.mqtt.calls if cmd != "status"]
    assert wire == [("brightness", {"val": 30}), ("colorwc", {"color": rgb(value), "colorTemInKelvin": 0})]
    mqtt(coordinator, ceiling, color=rgb(value), colorTemInKelvin=0, brightness=30)
    assert entity.state_attributes["rgb_color"] == channels
    if value == ORANGE:
        assert entity.state_attributes["hs_color"] == (22.0, 94.118)
    assert entity.state_attributes["brightness"] == 76
    assert coordinator.confirmed_commands == 2


@pytest.mark.parametrize("reverse", [False, True])
async def test_cached_cloud_pair_cannot_replace_mqtt_or_identify_mode_at_startup(coordinator, ceiling, reverse):
    light = GoveeLight(coordinator, ceiling)
    pair = [(RGB, 0xFF0000), (CT, 6000)]
    if reverse:
        pair.reverse()
    poll(ceiling, pair + [(SEG_RGB, ""), (SEG_DIM, ""), (DIM, 50)])
    assert light.state_attributes["color_mode"] == ColorMode.UNKNOWN
    assert light.state_attributes["rgb_color"] is None
    assert light.state_attributes["brightness"] == 128
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    poll(ceiling, pair + [(DIM, 80)])
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    assert light.color_mode == ColorMode.RGB
    assert light.brightness == 204
    assert not ceiling.segment_colors


async def test_partial_mqtt_switches_from_white_and_back(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    mqtt(coordinator, ceiling, colorTemInKelvin=4000, color=rgb(0))
    assert light.color_mode == ColorMode.COLOR_TEMP
    mqtt(coordinator, ceiling, color=rgb(ORANGE))
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    assert light.color_mode == ColorMode.RGB
    mqtt(coordinator, ceiling, colorTemInKelvin=3000)
    poll(ceiling, [(CT, 6000), (RGB, 0xFF0000)])
    assert light.color_mode == ColorMode.COLOR_TEMP
    assert light.color_temp_kelvin == 3000


async def test_cloud_only_unambiguous_and_earlier_poll_cannot_revert_push(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    poll(ceiling, [(CT, 0), (RGB, ORANGE)])
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    started = monotonic()
    mqtt(coordinator, ceiling, colorTemInKelvin=4000)
    poll(ceiling, [(RGB, 0x0000FF)], started=started)
    assert ceiling.state(*RGB) != 0x0000FF
    assert light.color_temp_kelvin == 4000
    poll(ceiling, [(RGB, 0), (CT, 3500)])
    assert light.color_temp_kelvin == 3500
    poll(ceiling, [(RGB, ORANGE), (CT, 0)])
    assert light.state_attributes["rgb_color"] == (255, 103, 15)


async def test_white_cached_rgb_cannot_confirm_a_new_rgb_request(coordinator, ceiling):
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    mqtt(coordinator, ceiling, colorTemInKelvin=3000, color=rgb(0))
    await coordinator.async_control(ceiling, *RGB, ORANGE, refresh=False)
    assert coordinator.has_pending(ceiling)
    mqtt(coordinator, ceiling, colorTemInKelvin=3000, color=rgb(ORANGE))
    assert coordinator.confirmed_commands == 0 and coordinator.has_pending(ceiling)
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    assert coordinator.confirmed_commands == 1 and not coordinator.has_pending(ceiling)


async def test_report_during_publish_is_authoritative_even_for_repeated_color(coordinator, ceiling):
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    async def report_before_return(topic, cmd, data=None, **kwargs):
        if cmd == "colorwc":
            mqtt(coordinator, ceiling, color=rgb(0x0000FF), colorTemInKelvin=0)
    coordinator.mqtt.publish = AsyncMock(side_effect=report_before_return)
    await GoveeLight(coordinator, ceiling).async_turn_on(rgb_color=(255, 103, 15))
    assert ceiling.state(*RGB) == 0x0000FF
    assert RGB not in ceiling.assumed_keys


async def test_segment_brightness_only_leaves_externally_chosen_hues_alone(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    segments = segment_indices(ceiling)
    assert segments == tuple(range(13))
    ceiling.local_settings["segment_last_colors"] = {"12": 0x00FFFF}
    await GoveeSegmentGroup(coordinator, ceiling).async_turn_on(brightness=128)
    assert [call.args[2:] for call in coordinator.api.control.await_args_list] == [
        (*SEG_DIM, {"segment": list(segments), "brightness": 50})]
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    assert not ceiling.segment_colors


async def test_explicit_off_and_turn_on_restore_known_segment_color(coordinator, ceiling):
    segment = GoveeSegmentLight(coordinator, ceiling, 12)
    await segment.async_turn_on(rgb_color=(0, 0, 255))
    await segment.async_turn_off()
    assert not segment.is_on
    coordinator.api.control.reset_mock()
    await segment.async_turn_on(brightness=128)
    assert [call.args[2:] for call in coordinator.api.control.await_args_list] == [
        (*SEG_DIM, {"segment": [12], "brightness": 50})]
    assert segment.is_on and segment.rgb_color == (0, 0, 255)


async def test_segment_and_whole_color_are_independent(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    segment = GoveeSegmentLight(coordinator, ceiling, 0)
    await segment.async_turn_on(rgb_color=(0, 255, 0))
    poll(ceiling, [(SEG_RGB, ""), (SEG_DIM, "")])
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    assert segment.rgb_color == (0, 255, 0)
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    assert GoveeSegmentLight(coordinator, ceiling, 12).rgb_color is None
    assert segment.extra_state_attributes["state_assumed"] is True


async def test_safe_color_diagnostics_separate_request_mqtt_and_cloud(coordinator, ceiling):
    await coordinator.async_control(ceiling, *RGB, ORANGE)
    mqtt(coordinator, ceiling, color=rgb(ORANGE))
    poll(ceiling, [(RGB, 0xFF0000), (CT, 2200)])
    coordinator.hass.data[DOMAIN] = {"test": coordinator}
    diagnostics = await async_get_config_entry_diagnostics(coordinator.hass, SimpleNamespace(entry_id="test"))
    info = diagnostics["devices"][0]["whole_light_color"]
    assert info["last_request"] == {"transport": "mqtt", "rgb": [255, 103, 15]}
    assert info["last_mqtt"]["rgb"] == [255, 103, 15]
    assert info["last_openapi"] == {"rgb": [255, 0, 0], "kelvin": 2200, "result": "ambiguous"}
    assert info["mode"] == "rgb" and info["source"] == "mqtt"
    assert ceiling.app_data["topic"] not in str(info) and ceiling.device_id not in str(info)


async def test_segment_levels_survive_restart_and_legacy_black_can_be_restored(coordinator, ceiling):
    from custom_components.govee_native.runtime_store import restore_segments, segment_snapshot
    segment = GoveeSegmentLight(coordinator, ceiling, 12)
    await segment.async_turn_on(rgb_color=(255, 103, 15), brightness=76)
    await segment.async_turn_off()
    assert not segment.is_on and segment.rgb_color == (255, 103, 15)
    saved = segment_snapshot(ceiling)
    ceiling.local_settings.clear()
    restore_segments(ceiling, saved)
    coordinator.api.control.reset_mock()
    await segment.async_turn_on()
    coordinator.api.control.assert_awaited_once_with(
        ceiling.sku, ceiling.device_id, *SEG_DIM, {"segment": [12], "brightness": 30})
    restore_segments(ceiling, {"colors": {"12": 0}, "remembered": {"12": ORANGE}})
    await segment.async_turn_on()
    assert segment.rgb_color == (255, 103, 15) and segment.is_on


async def test_group_dim_never_repaints_even_with_a_stale_black_cache(coordinator, ceiling):
    ceiling.segment_colors[0] = 0
    ceiling.local_settings["segment_last_colors"] = {"0": ORANGE}
    await GoveeSegmentGroup(coordinator, ceiling).async_turn_on(brightness=76)
    coordinator.api.control.assert_awaited_once_with(
        ceiling.sku, ceiling.device_id, *SEG_DIM, {"segment": list(range(13)), "brightness": 30})


async def test_explicit_segment_report_updates_only_named_sections(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    segment = GoveeSegmentLight(coordinator, ceiling, 12)
    assert segment.is_on is None
    mqtt(coordinator, ceiling, color=rgb(ORANGE))
    poll(ceiling, [(SEG_RGB, {"segment": [0, 12], "rgb": 255}), (SEG_DIM, {"segment": [12], "brightness": 75})])
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    assert segment.is_on and segment.rgb_color == (0, 0, 255) and segment.brightness == 191
    assert segment.extra_state_attributes["segment_color_source"] == "device_report"
    mqtt(coordinator, ceiling, segmentedColorRgb={"segment": [12], "rgb": 0x00FF00})
    assert segment.rgb_color == (0, 255, 0)
    assert ceiling.segment_colors == {0: 255, 12: 0x00FF00}
    mqtt(coordinator, ceiling, segmentedColorRgb={"segment": [12, 14], "rgb": 3})
    poll(ceiling, [(SEG_RGB, ""), (SEG_DIM, {"segment": [14], "brightness": 5})])
    assert ceiling.segment_colors == {0: 255, 12: 0x00FF00}
    assert "14" not in ceiling.local_settings["segment_brightness"]
    assert light.state_attributes["rgb_color"] == (255, 103, 15)


async def test_preferred_openapi_for_whole_color_only_and_mqtt_still_reports(coordinator, ceiling):
    from custom_components.govee_native.h60a1 import OPENAPI_COLOR_DEVICES
    coordinator.config_entry = SimpleNamespace(options={OPENAPI_COLOR_DEVICES: [ceiling.device_id]})
    light = GoveeLight(coordinator, ceiling)
    await light.async_turn_on(rgb_color=(255, 103, 15), brightness=76)
    coordinator.api.control.assert_awaited_once_with(ceiling.sku, ceiling.device_id, *RGB, ORANGE)
    assert [cmd for _, cmd, _, _ in coordinator.mqtt.calls] == ["brightness"]
    assert ceiling.last_command_transport == "openapi"
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    assert light.state_attributes["rgb_color"] == (255, 103, 15) and RGB not in ceiling.assumed_keys
    await light.async_turn_on(color_temp_kelvin=4000)
    assert coordinator.api.control.await_args.args[2:] == (*CT, 4000)
    mqtt(coordinator, ceiling, colorTemInKelvin=4000)
    assert light.color_mode == ColorMode.COLOR_TEMP
    # Loss of the advertised route allows the normal MQTT path again.
    ceiling.cloud_capabilities.remove(RGB)
    await light.async_turn_on(rgb_color=(0, 0, 255))
    assert ceiling.last_command_transport == "mqtt" and coordinator.api.control.await_count == 2


async def test_color_transport_preference_persists_and_can_be_cleared_per_device(coordinator, ceiling):
    from custom_components.govee_native.config_flow import GoveeNativeOptionsFlow
    from custom_components.govee_native.h60a1 import OPENAPI_COLOR_DEVICES
    from conftest import make_device
    other = make_device()
    coordinator.devices[other.device_id] = other
    entry = SimpleNamespace(options={OPENAPI_COLOR_DEVICES: ["temporarily-absent"]}, entry_id="test", data={})
    coordinator.hass.data[DOMAIN] = {"test": coordinator}
    flow = GoveeNativeOptionsFlow()
    flow.hass = coordinator.hass
    with patch.object(GoveeNativeOptionsFlow, "config_entry", property(lambda self: entry)):
        form = await flow.async_step_init()
        schema = form["data_schema"]
        key = next(key for key in schema.schema if key.schema == OPENAPI_COLOR_DEVICES)
        assert [x["value"] for x in schema.schema[key].config["options"]] == [ceiling.device_id]
        checked = await flow.async_step_init(schema({OPENAPI_COLOR_DEVICES: [ceiling.device_id]}))
        entry.options = checked["data"]
        assert entry.options[OPENAPI_COLOR_DEVICES] == sorted(["temporarily-absent", ceiling.device_id])
        form = await flow.async_step_init()
        schema = form["data_schema"]
        key = next(key for key in schema.schema if key.schema == OPENAPI_COLOR_DEVICES)
        assert key.default() == [ceiling.device_id]
        cleared = await flow.async_step_init(schema({OPENAPI_COLOR_DEVICES: []}))
        assert cleared["data"][OPENAPI_COLOR_DEVICES] == ["temporarily-absent"]
        coordinator.devices.pop(ceiling.device_id)
        form = await flow.async_step_init()
        assert OPENAPI_COLOR_DEVICES not in {key.schema for key in form["data_schema"].schema}


async def test_ambiguous_mqtt_status_does_not_confirm_or_quarantine_the_device(coordinator, ceiling, monkeypatch):
    from custom_components.govee_native import confirmation
    monkeypatch.setattr(confirmation, "QUERY_DELAY", 0.01)
    monkeypatch.setattr(confirmation, "CONFIRM_WINDOW", 0.025)
    coordinator.async_query_status = AsyncMock()
    await coordinator.async_control(ceiling, *RGB, ORANGE)
    pending = next(iter(coordinator.pending_commands.values()))
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=3500)
    await pending.task
    assert coordinator.confirmed_commands == 0 and coordinator.unconfirmed_commands == 1
    assert coordinator.mqtt_healthy(ceiling)
    coordinator.async_query_status.assert_awaited_once()
    coordinator.api.control.assert_not_awaited()


async def test_cloud_read_after_command_handles_stale_and_matching_values(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    await light.async_turn_on(rgb_color=(255, 103, 15))
    poll(ceiling, [(CT, 4500), (RGB, 0)])
    assert light.state_attributes["rgb_color"] == (255, 103, 15)
    assert RGB in ceiling.assumed_keys
    poll(ceiling, [(CT, 2200), (RGB, 0xFF0000)])
    assert RGB in ceiling.assumed_keys
    poll(ceiling, [(CT, 0), (RGB, ORANGE)])
    assert RGB not in ceiling.assumed_keys and ceiling.ceiling_color.source == "openapi"


async def test_malformed_and_off_placeholders_cannot_manufacture_a_color(coordinator, ceiling):
    light = GoveeLight(coordinator, ceiling)
    mqtt(coordinator, ceiling, colorTemInKelvin=False, color={"r": True, "g": 0, "b": 0})
    mqtt(coordinator, ceiling, onOff=0, color=rgb(0), colorTemInKelvin=0)
    poll(ceiling, [(CT, -1), (RGB, 0x1000000)])
    assert light.rgb_color is None and light.color_mode == ColorMode.UNKNOWN
    mqtt(coordinator, ceiling, onOff=1, color=rgb(ORANGE))
    assert light.state_attributes["rgb_color"] == (255, 103, 15)


async def test_real_segment_feedback_during_api_write_wins_for_that_segment(coordinator, ceiling):
    async def report_during_control(sku, device_id, kind, instance, value):
        mqtt(coordinator, ceiling, segmentedColorRgb={"segment": [0], "rgb": 255})
    coordinator.api.control.side_effect = report_during_control
    await GoveeSegmentGroup(coordinator, ceiling).async_turn_on(rgb_color=(255, 0, 0))
    assert ceiling.segment_colors == {0: 255, **dict.fromkeys(range(1, 13), 0xFF0000)}
    assert ceiling.ceiling_color.reported_segments == {0}
    assert GoveeSegmentLight(coordinator, ceiling, 0).extra_state_attributes["segment_color_source"] == "device_report"


@pytest.mark.parametrize("kelvin,confirmed", [(3000, False), (0, True)])
async def test_lan_requires_unambiguous_color_before_confirmation(coordinator, ceiling, kelvin, confirmed):
    import asyncio
    import json
    from custom_components.govee_native.lan import GoveeLan, normalize_id

    lan = GoveeLan({ceiling.device_id: ceiling}, lambda: None)
    destination = "192.168.1.10"
    device_id = normalize_id(ceiling.device_id)
    lan.routes[device_id] = destination
    lan.last_seen[device_id] = monotonic()
    def send(data, address):
        if json.loads(data)["msg"]["cmd"] == "devStatus":
            reply = {"msg": {"cmd": "devStatus", "data": {"color": rgb(ORANGE), "colorTemInKelvin": kelvin}}}
            asyncio.get_running_loop().call_soon(lan._packet, json.dumps(reply).encode(), address)
    lan.transport = SimpleNamespace(sendto=send)
    assert await lan.async_control(ceiling, *RGB, ORANGE) is confirmed


async def test_repeated_color_after_pending_publish_is_still_confirmable(coordinator, ceiling):
    await coordinator.async_control(ceiling, *RGB, ORANGE)
    await coordinator.async_control(ceiling, *RGB, ORANGE)
    assert coordinator.has_pending(ceiling)
    mqtt(coordinator, ceiling, color=rgb(ORANGE), colorTemInKelvin=0)
    assert not coordinator.has_pending(ceiling) and coordinator.confirmed_commands == 1

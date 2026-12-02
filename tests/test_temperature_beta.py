"""Permanent regression tests for issue #3 and temperature normalization."""
import base64
import math
from types import SimpleNamespace
from unittest.mock import patch
import pytest

from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from custom_components.govee_native.config_flow import GoveeNativeOptionsFlow
from custom_components.govee_native.const import PROPERTY
from custom_components.govee_native.models import Device
from custom_components.govee_native.capabilities import add_model_capabilities
from custom_components.govee_native.reports import extra_report, app_thermometer_report
from custom_components.govee_native.sensor import GoveeSensor
from custom_components.govee_native.temperature import FAHRENHEIT_SKUS, display_preference, normalize

KEY = (PROPERTY, "sensorTemperature")
HUM = (PROPERTY, "sensorHumidity")


def device(sku="H5106", **app):
    d = Device(sku, "test", "Test", "sensor", app_data=app)
    d.capabilities[KEY] = {"type": PROPERTY, "instance": KEY[1]}
    add_model_capabilities(d)
    return d


def poll(d, value, **state):
    d.update_state({"capabilities": [{"type": PROPERTY, "instance": KEY[1],
        "state": {"value": value, **state}}]}, requested_at=math.inf)


@pytest.mark.parametrize("sku", sorted(FAHRENHEIT_SKUS))
def test_all_fahrenheit_models(sku):
    d = device(sku)
    poll(d, 71.6)
    assert d.state(*KEY) == pytest.approx(22)


@pytest.mark.parametrize("sku", ["H5106", "H7152", "H5140", "H5179", "H9999"])
@pytest.mark.parametrize("preference,raw", [(True,71.6),(False,22)])
def test_preference(sku, preference, raw):
    d = device(sku, fahrenheit=preference)
    poll(d, raw)
    assert d.state(*KEY) == pytest.approx(22)


def test_h5106_cross_transport():
    d = device()
    poll(d, 71.6)
    raw = bytearray(20)
    raw[:2] = (2200).to_bytes(2, "big", signed=True)
    raw[9:11] = (5480).to_bytes(2, "big")
    raw[18:20] = (3).to_bytes(2, "big")
    packet = {"op": {"command": [base64.b64encode(raw).decode()]}}
    d.report(extra_report(d, packet), "mqtt")
    assert d.state(*KEY) == pytest.approx(22)
    assert d.state(*HUM) == 54.8
    assert d.state(PROPERTY, "pm25") == 3
    poll(d, 71.6)
    assert d.state(*KEY) == pytest.approx(22)


def test_h7152_cross_transport():
    d = device("H7152", fahrenheit=True)
    poll(d, 71.6)
    raw = b"\xaa\x10\x81" + (220*1000+532).to_bytes(3,"big")
    d.report(extra_report(d, {"op":{"command":[base64.b64encode(raw).decode()]}}), "mqtt")
    assert d.state(*KEY) == 22
    poll(d, 71.6)
    assert d.state(*KEY) == 22


def test_explicit_metadata_override_and_stable_state():
    d = device(fahrenheit=True)
    poll(d, {"temperature":22,"unit":"Celsius"})
    assert d.state(*KEY) == 22
    d.app_data["fahrenheit"] = False
    assert d.state(*KEY) == 22
    poll(d, 71.6, unit="Fahrenheit")
    assert d.state(*KEY) == 22
    d.temperature_unit_override = "celsius"
    poll(d, 22)
    assert d.state(*KEY) == 22
    d.temperature_unit_override = "fahrenheit"
    poll(d, 71.6)
    assert d.state(*KEY) == 22
    # Override is OpenAPI-only; never reinterpret a known binary report.
    d.report({KEY:22}, "mqtt")
    assert d.state(*KEY) == 22


def test_related_unit_order_independent():
    d = device("H713B", fahrenheit=False)
    d.update_state({"capabilities":[
        {"type":PROPERTY,"instance":KEY[1],"state":{"value":80}},
        {"type":"devices.capabilities.temperature_setting","instance":"targetTemperature",
         "state":{"value":{"unit":"Fahrenheit","targetTemperature":41}}},
    ]}, requested_at=math.inf)
    assert d.state(*KEY) == pytest.approx(26.6667)


def test_private_hundredths_and_secondary_probe():
    d = device("H5112", fahrenheit=True, last={"tem":2200,"tem2":-500,"hum":5480})
    d.report(app_thermometer_report(d), "app")
    assert d.state(*KEY) == 22
    assert d.state(PROPERTY,"sensorTemperature2") == -5
    assert d.state(*HUM) == 54.8


@pytest.mark.parametrize("bad", [None,"",True,float("nan"),float("inf"),65535,32767,-32768,{},"72 °F"])
def test_invalid_preserves_last(bad):
    d = device()
    poll(d, 71.6)
    poll(d,bad)
    assert d.state(*KEY) == 22


def test_unknown_and_negative_and_mqtt_scalar():
    d = device("H9999")
    poll(d, -5)
    assert d.state(*KEY) == -5
    assert normalize(-40,"fahrenheit") == -40
    d = device()
    assert extra_report(d,{"state":{"sensorTemperature":{"value":71.6,"unit":"F"}}})[KEY] == 22
    assert extra_report(d,{"state":{"sensorTemperature":71.6}})[KEY] == 22


@pytest.mark.parametrize("settings,expected", [({"fahOpen":True},True),({"fahOpen":0},False),
    ({"fahOpen":"false"},False),({"thermometerUnit":0},True),({"thermometerUnit":1},False),
    ({"fahOpen":"unknown"},None)])
def test_preferences(settings,expected):
    assert display_preference(settings) is expected


@pytest.mark.parametrize(("system", "unit", "display"), [
    (METRIC_SYSTEM, "°C", 22.0), (US_CUSTOMARY_SYSTEM, "°F", 71.6),
])
async def test_h5106_published_home_assistant_state(coordinator, system, unit, display):
    d = device()
    coordinator.devices[d.device_id] = d
    coordinator.hass.config.units = system
    entity = GoveeSensor(coordinator, d, *KEY)
    entity.hass = coordinator.hass
    entity.entity_id = "sensor.air_quality_monitor_sensor_temperature"
    entity._no_platform_reported = True
    assert entity.unique_id == "test_sensor_sensortemperature"

    def check_published():
        entity.async_write_ha_state()
        state = entity.hass.states.get(entity.entity_id)
        assert float(state.state) == pytest.approx(display)
        assert state.attributes["unit_of_measurement"] == unit
        assert entity.native_unit_of_measurement == "°C"
        assert entity.native_value == pytest.approx(22)

    poll(d, 71.6)
    check_published()
    frame = bytearray(20)
    frame[:2] = (2200).to_bytes(2, "big")
    frame[9:11] = (5480).to_bytes(2, "big")
    frame[18:20] = (3).to_bytes(2, "big")
    coordinator.mqtt_update({"device": d.device_id, "op": {"command": [base64.b64encode(frame).decode()]}})
    check_published()
    assert d.last_transport == "mqtt"
    assert d.state(*HUM) == 54.8
    assert d.state(PROPERTY, "pm25") == 3
    poll(d, 71.6)
    check_published()


def test_h5074_api_only_temperature():
    d = device("H5074")
    poll(d, 63.5)
    assert d.state(*KEY) == pytest.approx(17.5)
    poll(d, 17.5, unit="Celsius")
    assert d.state(*KEY) == pytest.approx(17.5)


@pytest.mark.parametrize(("instance", "value"), [
    ("sensorTemperature", {"currentTemperature": 71.6}),
    ("sensorTemperature", {"tem": 71.6}),
    ("sensorTemperature2", {"sensorTemperature2": 71.6, "sensorTemperature": 50}),
])
def test_structured_temperature_readbacks(instance, value):
    d = device("H5112")
    d.update_state({"capabilities": [{"type": PROPERTY, "instance": instance,
                                      "state": {"value": value, "unit": "F"}}]})
    assert d.state(PROPERTY, instance) == pytest.approx(22)
    assert extra_report(d, {"state": {instance: {**value, "unit": "F"}}})[(PROPERTY, instance)] == pytest.approx(22)


def test_partial_state_keeps_valid_sibling_readings():
    d = device()
    poll(d, 68)
    d.update_state({"capabilities": [
        {"type": PROPERTY, "instance": "sensorTemperature", "state": None},
        None,
        {"type": "devices.capabilities.online", "instance": "online", "state": None},
        {"type": PROPERTY, "instance": "sensorHumidity", "state": {"value": 55}},
    ]})
    d.update_state({"capabilities": None})
    assert d.state(*KEY) == 20
    assert d.state(*HUM) == 55


def test_live_temperature_unit_outranks_cached_discovery_unit():
    d = device("H713B")
    d.capabilities[KEY]["parameters"] = {"unit": "Celsius"}
    ambient = {"type": PROPERTY, "instance": "sensorTemperature", "state": {"value": 80}}
    target = {"type": "devices.capabilities.temperature_setting", "instance": "targetTemperature",
              "state": {"value": {"unit": "Fahrenheit", "targetTemperature": 41}}}
    d.update_state({"capabilities": [ambient, target]})
    assert d.state(*KEY) == pytest.approx(26.6667)
    ambient["state"] = {"value": 25, "unit": "Celsius"}
    d.update_state({"capabilities": [target, ambient]})
    assert d.state(*KEY) == 25
    assert d.state(target["type"], target["instance"]) == target["state"]["value"]


def test_bff_uses_next_valid_reading_and_keeps_real_minus_one():
    d = device("H5112", last={"tem": 65535, "temperature": -1,
                              "tem2": None, "temperature2": 50,
                              "temperatureUnit": "F", "hum": None, "humidity": 48})
    states = app_thermometer_report(d)
    assert states[KEY] == -18.33
    assert states[(PROPERTY, "sensorTemperature2")] == 10
    assert states[HUM] == 48
    d.app_data["last"] = {"tem": -1}
    assert KEY not in app_thermometer_report(d)


async def test_light_only_temperature_option_preserves_pending_changes(coordinator):
    entry = SimpleNamespace(entry_id="test", options={"app_mqtt": True}, data={})
    coordinator.hass.data["govee_native"] = {"test": coordinator}
    flow = GoveeNativeOptionsFlow()
    flow.hass = coordinator.hass
    with patch.object(GoveeNativeOptionsFlow, "config_entry", property(lambda self: entry)):
        form = await flow.async_step_init()
        assert "configure_temperature" not in {key.schema for key in form["data_schema"].schema}
        result = await flow.async_step_init({"configure_temperature": True, "poll_seconds": 90})
    assert result["type"] == "create_entry"
    assert result["data"] == {"app_mqtt": True, "poll_seconds": 90}


async def test_temperature_override_round_trip(coordinator):
    d = device()
    d.cloud_source = True
    coordinator.devices[d.device_id] = d
    coordinator.hass.data["govee_native"] = {"test": coordinator}
    existing = {"other": "fahrenheit"}
    entry = SimpleNamespace(entry_id="test", options={"temperature_unit_by_device": existing}, data={})
    flow = GoveeNativeOptionsFlow()
    flow.hass = coordinator.hass
    with patch.object(GoveeNativeOptionsFlow, "config_entry", property(lambda self: entry)):
        form = await flow.async_step_init({"configure_temperature": True})
        assert form["step_id"] == "temperature"
        updated = await flow.async_step_temperature({"device_ids": [d.device_id], "unit": "celsius"})
        entry.options = updated["data"]
        coordinator.config_entry = entry
        coordinator._merge_device(d)
        poll(d, 22)
        assert d.state(*KEY) == 22
        assert d.temperature_sources[KEY[1]]["resolution"] == "override"
        await flow.async_step_init({"configure_temperature": True})
        reset = await flow.async_step_temperature({"device_ids": [d.device_id], "unit": "auto"})
        entry.options = reset["data"]
        coordinator._merge_device(d)
        poll(d, 71.6)
        assert d.state(*KEY) == 22
        assert entry.options["temperature_unit_by_device"] == existing


@pytest.mark.parametrize(("sku", "raw", "expected"), [
    ("H9999", "22.25", 22.25), ("H5106", "71.6", 22), ("H5106", " 32 ", 0),
])
def test_finite_openapi_numeric_text(sku, raw, expected):
    d = device(sku)
    poll(d, raw)
    assert d.state(*KEY) == expected
    for bad in ("unavailable", "NaN", "inf", "65535"):
        poll(d, bad)
        assert d.state(*KEY) == expected
    assert KEY not in extra_report(d, {"state": {"sensorTemperature": raw}})


@pytest.mark.parametrize(("frame", "celsius", "humidity", "pm25"), [
    ("076c0000011770f830152c000001271000000001", 19, 54.2, 1),
    ("09ce0000001388fc18156800000026ac00000000", 25.1, 54.8, 0),
])
def test_h5106_recorded_device_frames(frame, celsius, humidity, pm25):
    # Public H5106 captures: lasswellt/govee-homeassistant#200, comment 5679269346.
    d = device(fahrenheit=True)
    sample = base64.b64encode(bytes.fromhex(frame)).decode()
    d.report(extra_report(d, {"op": {"command": [sample]}}), "mqtt")
    assert d.state(*KEY) == celsius
    assert d.state(*HUM) == humidity
    assert d.state(PROPERTY, "pm25") == pm25


def test_late_poll_keeps_newer_temperature_and_its_source():
    d = device()
    d.report({KEY: 22}, "mqtt")
    d.update_state({"capabilities": [{"type": PROPERTY, "instance": KEY[1],
                                      "state": {"value": 86, "unit": "F"}}]},
                   requested_at=d.last_report_at - 1)
    assert d.state(*KEY) == 22
    assert d.temperature_sources[KEY[1]]["source"] == "mqtt"


async def test_last_temperature_device_disappears_during_options_flow(coordinator):
    entry = SimpleNamespace(entry_id="test", options={}, data={})
    d = device()
    d.cloud_source = True
    coordinator.devices[d.device_id] = d
    coordinator.hass.data["govee_native"] = {"test": coordinator}
    flow = GoveeNativeOptionsFlow()
    flow.hass = coordinator.hass
    with patch.object(GoveeNativeOptionsFlow, "config_entry", property(lambda self: entry)):
        form = await flow.async_step_init({"configure_temperature": True, "poll_seconds": 90})
        assert form["step_id"] == "temperature"
        del coordinator.devices[d.device_id]
        result = await flow.async_step_temperature({"device_ids": [d.device_id], "unit": "fahrenheit"})
    assert result["type"] == "create_entry"
    assert result["data"] == {"poll_seconds": 90}

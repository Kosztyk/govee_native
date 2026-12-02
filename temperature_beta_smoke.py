"""Dependency-free checks of actual built modules, without importing HA setup."""
from pathlib import Path
import sys
import types
import importlib
import math
import base64

root=Path(__file__).resolve().parent
for name,path in [("custom_components",root/"custom_components"),("custom_components.govee_native",root/"custom_components/govee_native")]:
    pkg=types.ModuleType(name)
    pkg.__path__=[str(path)]
    sys.modules[name]=pkg
prefix="custom_components.govee_native."
t=importlib.import_module(prefix+"temperature")
m=importlib.import_module(prefix+"models")
r=importlib.import_module(prefix+"reports")
c=importlib.import_module(prefix+"capabilities")
key=(t.PROPERTY,"sensorTemperature")

def device(sku, **app):
    d=m.Device(sku,"test","Test","sensor",app_data=app)
    d.capabilities[key]={"type":key[0],"instance":key[1]}
    c.add_model_capabilities(d)
    return d

def poll(d,v,**meta):
    d.update_state({"capabilities":[{"type":key[0],"instance":key[1],"state":{"value":v,**meta}}]},requested_at=math.inf)

for sku in t.FAHRENHEIT_SKUS:
    d=device(sku);poll(d,71.6);assert d.state(*key)==22,sku
    d.app_data["fahrenheit"]=False;poll(d,22);assert d.state(*key)==22,sku
    d.app_data["fahrenheit"]=True;poll(d,22,unit="Celsius");assert d.state(*key)==22,sku
for sku in ("H5106","H7152"):
    d=device(sku, fahrenheit=True);poll(d,71.6)
    if sku=="H5106":
        raw=bytearray(20);raw[:2]=(2200).to_bytes(2,"big");raw[9:11]=(5480).to_bytes(2,"big");raw[18:20]=(3).to_bytes(2,"big")
    else:
        raw=b"\xaa\x10\x81"+(220*1000+532).to_bytes(3,"big")
    d.report(r.extra_report(d,{"op":{"command":[base64.b64encode(raw).decode()]}}),"mqtt")
    assert d.state(*key)==22,sku
    poll(d,71.6);assert d.state(*key)==22,sku
    for bad in (None,True,"",float("nan"),float("inf"),65535,32767,-32768):
        poll(d,bad);assert d.state(*key)==22,(sku,bad)
    d.temperature_unit_override="celsius";poll(d,22);assert d.state(*key)==22
    d.temperature_unit_override="fahrenheit";poll(d,71.6);assert d.state(*key)==22
    d.report({key:22},"mqtt");assert d.state(*key)==22
    assert r.extra_report(d,{"state":{"sensorTemperature":{"value":71.6,"unit":"F"}}})[key]==22

d=device("H5112",fahrenheit=True,last={"tem":2200,"tem2":-500,"hum":5480})
d.report(r.app_thermometer_report(d),"app");assert d.state(*key)==22;assert d.state(t.PROPERTY,"sensorTemperature2")==-5
assert t.display_preference({"fahOpen":"false"}) is False
assert t.display_preference({"thermometerUnit":0}) is True
assert t.normalize(-40,"fahrenheit")==-40
print(f"Temperature smoke checks passed ({len(t.FAHRENHEIT_SKUS)} SKU fallbacks + source transitions and invalid readings)")

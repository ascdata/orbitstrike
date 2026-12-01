"""Serialisierung der Welle-1-Objekte für run.json: Angebote, Shop, Ereignisse.

Rückwege werfen bei kaputten Daten KeyError, TypeError oder ValueError; der Controller
behandelt einen Run mit solchen Daten als "kein Run".
"""
from __future__ import annotations

from dataclasses import fields
from typing import Any, Dict

from .events import EVENTS, EventDef
from .rewards import OFFER_KINDS, Offer
from .shop import Shop

_OFFER_FIELDS = tuple(f.name for f in fields(Offer))


def offer_to_dict(offer: Offer) -> Dict[str, Any]:
    data = {name: getattr(offer, name) for name in _OFFER_FIELDS}
    if offer.stat is not None:
        data["stat"] = [offer.stat[0], offer.stat[1]]
    return data


def _opt_str(value: Any) -> Any:
    if value is not None and not isinstance(value, str):
        raise TypeError(f"erwartet Text oder None, nicht {value!r}")
    return value


def offer_from_dict(data: Any) -> Offer:
    if not isinstance(data, dict):
        raise TypeError("Angebot ist kein Dict")
    kind = data["kind"]
    if kind not in OFFER_KINDS:
        raise ValueError(f"unbekannte Angebotsart {kind!r}")
    stat = data.get("stat")
    if stat is not None:
        key, value = stat   # ValueError bei falscher Länge
        if not isinstance(key, str):
            raise TypeError("stat-Schlüssel ist kein Text")
        stat = (key, float(value) if isinstance(value, float) else int(value))
    return Offer(
        kind=kind,
        label=str(data["label"]),
        desc=str(data["desc"]),
        rarity=str(data.get("rarity", "common")),
        item_id=_opt_str(data.get("item_id")),
        weapon_kind=_opt_str(data.get("weapon_kind")),
        stat=stat,
        price=int(data.get("price", 0)),
    )


def shop_to_dict(shop: Shop) -> Dict[str, Any]:
    return {
        "offers": [offer_to_dict(o) for o in shop.offers],
        "sold": [bool(s) for s in shop.sold],
        "rerolls": shop.rerolls,
        "threat_mult": shop.threat_mult,
    }


def shop_from_dict(data: Any) -> Shop:
    if not isinstance(data, dict):
        raise TypeError("Shop ist kein Dict")
    offers = [offer_from_dict(o) for o in data["offers"]]
    sold = [bool(s) for s in data["sold"]]
    if len(sold) != len(offers):
        raise ValueError("Shop: sold passt nicht zu offers")
    return Shop(offers=offers, sold=sold, rerolls=int(data.get("rerolls", 0)),
                threat_mult=float(data.get("threat_mult", 1.0)))


_EVENTS_BY_ID: Dict[str, EventDef] = {e.id: e for e in EVENTS}


def get_event(event_id: str) -> EventDef:
    """Ereignis zur ID; KeyError bei unbekannter ID."""
    return _EVENTS_BY_ID[event_id]

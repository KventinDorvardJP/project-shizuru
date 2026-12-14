"""Adapt the local CS3 reader to the overlay's official translation output."""

from dataclasses import asdict

from .sen3_localization import OfficialEnglishReader, Unavailable, UnavailablePage
from shizuru.translation import ProviderUnavailable


def open_official_english(image, index):
    try:
        reader = OfficialEnglishReader(image.parents[2], index)
    except Unavailable as error:
        raise ProviderUnavailable(str(error)) from error

    def lookup(identity):
        result = reader.lookup(identity)
        if isinstance(result, UnavailablePage):
            return {"state": "unavailable", "reason": result.reason}
        return {"state": "available", **asdict(result)}

    return lookup

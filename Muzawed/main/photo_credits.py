"""Real product photos used by the demo data, all from Wikimedia Commons.

The seed command downloads each one on the server (the files are not stored in
the repository) and the credits page lists them, as their licences require.
"""

COMMONS_FILE_URL = "https://commons.wikimedia.org/wiki/Special:FilePath/{name}?width=1000"
COMMONS_PAGE_URL = "https://commons.wikimedia.org/wiki/File:{name}"

PHOTOS = {
    "tomato": {"file": "Tomatoes at a market in Maracaibo.jpg", "author": "Wilfredo Rodríguez (Wilfredor)", "license": "CC0 1.0"},
    "lettuce": {"file": "Romaine lettuce.jpg", "author": "Rainer Zenz", "license": "CC BY-SA 3.0"},
    "onion": {"file": "Pile of Onions at Barkin Dogo Market, Kaduna North 02.jpg", "author": "Samsule2", "license": "CC BY-SA 4.0"},
    "cucumber": {"file": "Cucumbers (Unsplash).jpg", "author": "Harshal Hirve", "license": "CC0 1.0"},
    "sweet_potato": {"file": "Raw sweet potato.jpg", "author": "Fumikas Sagisavas", "license": "CC0 1.0"},
    "lemon": {"file": "Lemon.jpg", "author": "André Karwath (Aka)", "license": "CC BY-SA 2.5"},
    "mint": {"file": "Fresh Mint leaves.jpg", "author": "Mangosapiens", "license": "CC BY-SA 4.0"},
    "dates": {"file": "Świeży daktyl MEDJOOL.jpg", "author": "ORGANIChouse", "license": "CC BY-SA 4.0"},
    "laban": {"file": "Buttermilk-(right)-and-Milk-(left).jpg", "author": "Ukko-wc", "license": "CC BY-SA 3.0"},
    "chicken": {"file": "Raw chicken for sale.jpg", "author": "ProjectManhattan", "license": "CC BY-SA 3.0"},
}

LICENSE_URLS = {
    "CC0 1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC BY-SA 2.5": "https://creativecommons.org/licenses/by-sa/2.5/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
}


def credits():
    rows = []
    for key, photo in PHOTOS.items():
        rows.append({
            "key": key,
            "title": photo["file"].rsplit(".", 1)[0],
            "author": photo["author"],
            "license": photo["license"],
            "license_url": LICENSE_URLS[photo["license"]],
            "source_url": COMMONS_PAGE_URL.format(name=photo["file"].replace(" ", "_")),
        })
    return rows

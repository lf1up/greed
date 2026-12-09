from typing import NamedTuple


class Area(NamedTuple):
    city: str
    district: str


DISTRICTS = {
    "Yerevan": (
        "Kentron", "Arabkir", "Ajapnyak", "Avan", "Davtashen", "Erebuni", "Malatia-Sebastia",
        "Nor Nork", "Nork-Marash", "Nubarashen", "Shengavit", "Kanaker-Zeytun", "Barekamutyun",
        "Komitas", "Cascade", "Kond", "Nor Arabkir", "Jrvezh", "Vahagni", "Silikyan",
    ),
    "Gyumri": ("Centre", "Ani District", "Mush District", "Slabodka", "Kumayri", "Avtokayan", "Shirakatsi area"),
    "Vanadzor": ("Centre", "Taron", "Mashtots District", "Bazum", "Gugark area"),
    "Vagharshapat (Etchmiadzin)": ("Centre", "Zvartnots area", "Northern District", "Eastern District"),
    "Abovyan": ("Centre", "1st District", "2nd District", "3rd District", "Elar"),
    "Hrazdan": ("Centre", "Mikro District", "Jrarat", "Vanatur", "Kakavadzor"),
    "Armavir": ("Centre", "Old Armavir", "New District"),
    "Artashat": ("Centre", "Northern District", "Southern District"),
    "Kapan": ("Centre", "Shahumyan District", "Halidzor area"),
    "Goris": ("Centre", "Old Goris", "New District"),
    "Dilijan": ("Centre", "Old Dilijan", "New District", "Haghartsin area"),
    "Sevan": ("Centre", "Northern District", "Southern District", "Lake Sevan area"),
    "Charentsavan": ("Centre", "1st District", "2nd District", "3rd District"),
    "Ashtarak": ("Centre", "Old Ashtarak", "New District"),
    "Ijevan": ("Centre", "Old Ijevan", "New District"),
    "Gavar": ("Centre", "Old Gavar", "New District"),
    "Artik": ("Centre", "Old Artik", "New District"),
}

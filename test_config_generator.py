import copy
import json
import unittest
from pathlib import Path

from config_generator import check_site, generate

SITE = json.loads((Path(__file__).parent / "samples" / "site.json").read_text())


def errors(change):
    site = copy.deepcopy(SITE)
    change(site)
    return " | ".join(check_site(site))


class Tests(unittest.TestCase):
    def test_sample_is_valid(self):
        self.assertEqual(check_site(SITE), [])

    def test_mistakes_are_caught(self):
        cases = {
            "listed twice": lambda s: s["vlans"][1].update(id=10),
            "overlaps VLAN 10": lambda s: s["vlans"][1].update(subnet="192.168.10.128/25"),
            "host bits": lambda s: s["vlans"][1].update(subnet="192.168.20.5/24"),
            "not allowed": lambda s: s["vlans"][1].update(id=999),
            "/27 or larger": lambda s: s["vlans"][1].update(subnet="192.168.20.0/30"),
            "Management VLAN 77": lambda s: s.update(management_vlan=77),
            "same hostname": lambda s: s["switches"][1].update(hostname="SW1"),
            "fa0/99 does not exist": lambda s: s["switches"][0]["access"].update({"fa0/99": 10}),
            "used twice": lambda s: s["switches"][0]["access"].update({"fa0/1": 10}),
            "uses VLAN 44": lambda s: s["switches"][0]["access"].update({"fa0/9": 44}),
        }
        for expected, change in cases.items():
            with self.subTest(expected):
                self.assertIn(expected, errors(change))

    def test_router(self):
        text = generate(SITE)["R1"]
        self.assertIn("interface g0/1.10\n description SALES\n encapsulation dot1Q 10\n"
                      " ip address 192.168.10.1 255.255.255.0\n", text)
        self.assertEqual(text.count("ip dhcp pool"), 2)

    def test_switches(self):
        configs = generate(SITE)
        self.assertIn("ip address 192.168.20.2 255.255.255.0", configs["SW1"])
        self.assertIn("ip address 192.168.20.3 255.255.255.0", configs["SW2"])
        self.assertEqual(configs["SW1"].count("\ninterface fa0/"), 24)
        self.assertEqual(configs["SW1"].count(" shutdown\n") - configs["SW1"].count("no shutdown\n"), 19)
        self.assertIn("interface fa0/3\n switchport mode access\n switchport access vlan 30\n", configs["SW2"])

    def test_no_password_is_written(self):
        for text in generate(SITE).values():
            live = [line for line in text.splitlines() if not line.startswith("!")]
            self.assertFalse([line for line in live if "secret" in line or line.startswith("username")])


if __name__ == "__main__":
    unittest.main()

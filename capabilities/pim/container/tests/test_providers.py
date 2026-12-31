"""Where a person's mailbox is: what follows from their settings.

One case per provider the skill knows: which servers, which ports, how the
connection is encrypted and where the calendar is.  The expectations are
written out here by hand from each provider's own help pages, not read back
from the presets, so that a slip in a preset is a failing test.
"""

import os
import re
import unittest

import yaml

import net
import providers
from tests import server

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
TLS, STARTTLS = net.TLS, net.STARTTLS


def read(*path: str) -> str:
    with open(os.path.join(ROOT, *path), encoding="utf-8") as handle:
        return handle.read()


def account(email: str, **settings):
    return providers.resolve({"EMAIL_ADDRESS": email, "PASSWORD": "secret", **settings})


# (address, what is entered under "Provider") ->
#   (preset, incoming, outgoing, calendar with nothing more entered,
#    calendar once it is switched on)
EXPECTED = [
    (("me@gmx.de", ""), ("gmx", ("imap.gmx.net", 993, TLS), ("mail.gmx.net", 587, STARTTLS),
                         "", "https://caldav.gmx.net/")),
    (("me@gmx.net", ""), ("gmx", ("imap.gmx.net", 993, TLS), ("mail.gmx.net", 587, STARTTLS),
                          "", "https://caldav.gmx.net/")),
    (("me@gmx.at", ""), ("gmx", ("imap.gmx.net", 993, TLS), ("mail.gmx.net", 587, STARTTLS),
                         "", "https://caldav.gmx.net/")),
    (("me@gmx.ch", ""), ("gmx", ("imap.gmx.net", 993, TLS), ("mail.gmx.net", 587, STARTTLS),
                         "", "https://caldav.gmx.net/")),
    (("me@mein.gmx", ""), ("gmx", ("imap.gmx.net", 993, TLS), ("mail.gmx.net", 587, STARTTLS),
                           "", "https://caldav.gmx.net/")),
    (("me@gmx.com", ""), ("gmx-com", ("imap.gmx.com", 993, TLS), ("mail.gmx.com", 587, STARTTLS),
                          "", "https://caldav.gmx.com/")),
    (("me@gmx.co.uk", ""), ("gmx-com", ("imap.gmx.com", 993, TLS), ("mail.gmx.com", 587, STARTTLS),
                            "", "https://caldav.gmx.com/")),
    # An address that ends in gmx.com at the German GMX: the person says so.
    (("me@gmx.com", "GMX"), ("gmx", ("imap.gmx.net", 993, TLS), ("mail.gmx.net", 587, STARTTLS),
                             "", "https://caldav.gmx.net/")),
    (("me@web.de", ""), ("web-de", ("imap.web.de", 993, TLS), ("smtp.web.de", 587, STARTTLS),
                         "", "https://caldav.web.de/")),
    (("me@posteo.de", ""), ("posteo", ("posteo.de", 993, TLS), ("posteo.de", 465, TLS),
                            "https://posteo.de:8443/", "https://posteo.de:8443/")),
    (("me@posteo.net", ""), ("posteo", ("posteo.de", 993, TLS), ("posteo.de", 465, TLS),
                             "https://posteo.de:8443/", "https://posteo.de:8443/")),
    (("me@mailbox.org", ""), ("mailbox-org", ("imap.mailbox.org", 993, TLS), ("smtp.mailbox.org", 465, TLS),
                              "https://dav.mailbox.org/", "https://dav.mailbox.org/")),
    (("me@own-domain.example", "mailbox.org"),
     ("mailbox-org", ("imap.mailbox.org", 993, TLS), ("smtp.mailbox.org", 465, TLS),
      "https://dav.mailbox.org/", "https://dav.mailbox.org/")),
    (("me@fastmail.com", ""), ("fastmail", ("imap.fastmail.com", 993, TLS), ("smtp.fastmail.com", 465, TLS),
                               "https://caldav.fastmail.com/", "https://caldav.fastmail.com/")),
    (("me@fastmail.de", ""), ("fastmail", ("imap.fastmail.com", 993, TLS), ("smtp.fastmail.com", 465, TLS),
                              "https://caldav.fastmail.com/", "https://caldav.fastmail.com/")),
    (("me@pobox.com", ""), ("fastmail", ("imap.fastmail.com", 993, TLS), ("smtp.fastmail.com", 465, TLS),
                            "https://caldav.fastmail.com/", "https://caldav.fastmail.com/")),
    (("me@t-online.de", ""), ("t-online", ("secureimap.t-online.de", 993, TLS), ("securesmtp.t-online.de", 465, TLS),
                              "", "https://spica.t-online.de/")),
    (("me@magenta.de", ""), ("t-online", ("secureimap.t-online.de", 993, TLS), ("securesmtp.t-online.de", 465, TLS),
                             "", "https://spica.t-online.de/")),
    (("me@freenet.de", ""), ("freenet", ("mx.freenet.de", 993, TLS), ("mx.freenet.de", 587, STARTTLS),
                             "https://dav.freenet.de/caldav/", "https://dav.freenet.de/caldav/")),
    (("me@mail.de", ""), ("mail-de", ("imap.mail.de", 993, TLS), ("smtp.mail.de", 465, TLS),
                          "https://kalender.mail.de/", "https://kalender.mail.de/")),
    # Mailboxes on the customer's own domain: the provider is named.
    (("me@own-domain.example", "IONOS"), ("ionos", ("imap.ionos.de", 993, TLS), ("smtp.ionos.de", 465, TLS), "", "")),
    (("me@own-domain.example", "1&1"), ("ionos", ("imap.ionos.de", 993, TLS), ("smtp.ionos.de", 465, TLS), "", "")),
    (("me@own-domain.example", "IONOS.com"),
     ("ionos-com", ("imap.ionos.com", 993, TLS), ("smtp.ionos.com", 465, TLS), "", "")),
    (("me@own-domain.example", "IONOS UK"),
     ("ionos-uk", ("imap.ionos.co.uk", 993, TLS), ("smtp.ionos.co.uk", 465, TLS), "", "")),
    (("me@own-domain.example", "Strato"),
     ("strato", ("imap.strato.de", 993, TLS), ("smtp.strato.de", 465, TLS), "", "https://dav.webmail.strato.de/")),
]


class Presets(unittest.TestCase):
    def test_each_provider_leads_to_its_own_servers_ports_and_encryption(self):
        for (email, named), (key, incoming, outgoing, calendar, switched_on) in EXPECTED:
            with self.subTest(email=email, provider=named):
                found = account(email, PROVIDER=named)
                self.assertEqual(found.provider_key, key)
                self.assertEqual((found.imap_host, found.imap_port, found.imap_security), incoming)
                self.assertEqual((found.smtp_host, found.smtp_port, found.smtp_security), outgoing)
                self.assertEqual(found.caldav_url, calendar)
                self.assertEqual(account(email, PROVIDER=named, CALENDAR="on").caldav_url, switched_on)
                # Signed in with the address, unless the person says otherwise.
                self.assertEqual(found.login, email)
                self.assertFalse(found.custom)

    def test_every_preset_has_a_case_above(self):
        tried = {expected[0] for _, expected in EXPECTED}
        self.assertEqual(tried, {preset.key for preset in providers.PRESETS})

    def test_the_brief_s_providers_are_there(self):
        names = {preset.name for preset in providers.PRESETS}
        for wanted in ("GMX", "WEB.DE", "Posteo", "mailbox.org", "Fastmail", "IONOS", "STRATO", "T-Online"):
            self.assertIn(wanted, names)

    def test_a_provider_is_found_however_its_name_is_typed(self):
        for typed, key in (
            ("gmx", "gmx"), ("GMX", "gmx"), (" Gmx.de ", "gmx"), ("gmx.net", "gmx"), ("GMX.com", "gmx-com"),
            ("web.de", "web-de"), ("WEB.DE", "web-de"), ("webde", "web-de"), ("Web De", "web-de"),
            ("posteo", "posteo"), ("Posteo.de", "posteo"),
            ("mailbox.org", "mailbox-org"), ("Mailbox", "mailbox-org"),
            ("fastmail", "fastmail"), ("FastMail.fm", "fastmail"),
            ("T-Online", "t-online"), ("t online", "t-online"), ("Telekom", "t-online"), ("magenta.de", "t-online"),
            ("freenet", "freenet"), ("freenet Mail", "freenet"),
            ("mail.de", "mail-de"),
            ("ionos", "ionos"), ("1und1", "ionos"), ("1&1 IONOS", "ionos"), ("ionos.co.uk", "ionos-uk"),
            ("strato", "strato"), ("STRATO", "strato"),
        ):
            with self.subTest(typed=typed):
                self.assertEqual(account("me@own-domain.example", PROVIDER=typed).provider_key, key)

    def test_no_name_or_domain_means_two_providers(self):
        seen: dict[str, str] = {}
        for preset in providers.PRESETS:
            for name in {providers._key(n) for n in (preset.key, preset.name, *preset.aliases, *preset.domains)}:
                self.assertNotIn(name, seen, f"{name!r} is both {seen.get(name)} and {preset.key}")
                seen[name] = preset.key
            for domain in preset.domains:
                self.assertEqual(domain, domain.lower())
                self.assertIs(providers.by_domain(domain), preset)

    def test_every_preset_says_what_the_provider_wants_in_both_languages(self):
        for preset in providers.PRESETS:
            with self.subTest(preset=preset.key):
                self.assertGreater(len(preset.setup_en), 80)
                self.assertGreater(len(preset.setup_de), 80)
                self.assertTrue(preset.source, "where the details are from")
                # German quotation marks in German only.
                self.assertNotIn("„", preset.setup_en)
                self.assertNotIn("'", preset.setup_de.replace("one's", ""))
                if preset.caldav:
                    self.assertTrue(preset.caldav.startswith("https://"))
                if not preset.caldav or not preset.calendar_by_default:
                    # Why there is no calendar, and what would connect one.
                    self.assertGreater(len(preset.no_calendar_en), 80)
                for server_and_port in (preset.imap, preset.smtp):
                    self.assertRegex(server_and_port, r"^[a-z0-9.-]+:\d+$")

    def test_gmx_and_web_de_say_where_imap_is_switched_on_and_where_an_app_password_is_made(self):
        for email, site in (("me@gmx.de", "www.gmx.net"), ("me@web.de", "www.web.de")):
            found = account(email)
            for text in (found.setup_en, found.setup_de):
                self.assertIn(site, text)
                self.assertIn("E-Mail-Einstellungen", text)
                self.assertIn("POP3/IMAP", text)
                self.assertIn("POP3- und IMAP-Zugriff erlauben", text)
                self.assertIn("App-Passwörter (für externe Apps)", text)
                self.assertIn("Neues App-Passwort erstellen", text)


class TheCalendarIsOptional(unittest.TestCase):
    def test_a_provider_without_a_calendar_has_none_and_says_why(self):
        found = account("me@own-domain.example", PROVIDER="IONOS")
        self.assertEqual(found.caldav_url, "")
        self.assertIn("'Calendar address'", found.no_calendar)
        # Not even when the person asks for it: there is no address to ask.
        self.assertEqual(account("me@own-domain.example", PROVIDER="IONOS", CALENDAR="on").caldav_url, "")

    def test_an_address_of_its_own_connects_a_calendar_at_such_a_provider(self):
        found = account("me@own-domain.example", PROVIDER="IONOS", CALDAV_URL="https://dav.example.org/cal/")
        self.assertEqual(found.caldav_url, "https://dav.example.org/cal/")
        self.assertTrue(found.own_calendar)

    def test_the_calendar_can_be_switched_off(self):
        for word in ("off", "Off", "aus", "AUS", "no", "nein", "false", "0"):
            with self.subTest(word=word):
                found = account("me@posteo.de", CALENDAR=word)
                self.assertEqual(found.caldav_url, "")
                self.assertIn("switched off", found.no_calendar)
        # Also for a calendar address the person entered.
        self.assertEqual(account("me@posteo.de", CALENDAR="off", CALDAV_URL="https://dav.example.org/").caldav_url, "")

    def test_the_calendar_is_switched_on_with_a_word_or_by_giving_it_a_password(self):
        for word in ("on", "On", "an", "ein", "yes", "ja", "true", "1"):
            with self.subTest(word=word):
                self.assertEqual(account("me@gmx.de", CALENDAR=word).caldav_url, "https://caldav.gmx.net/")
        found = account("me@gmx.de", CALENDAR_PASSWORD="calendar-secret")
        self.assertEqual(found.caldav_url, "https://caldav.gmx.net/")
        self.assertEqual(found.calendar_password, "calendar-secret")
        self.assertEqual(found.password, "secret")

    def test_without_a_calendar_password_the_calendar_takes_the_mailbox_s(self):
        self.assertEqual(account("me@posteo.de").calendar_password, "secret")

    def test_a_word_that_is_neither_on_nor_off_is_said(self):
        with self.assertRaises(providers.SettingsError) as raised:
            account("me@gmx.de", CALENDAR="maybe")
        self.assertEqual(raised.exception.code, "invalid_settings")
        self.assertIn("'Calendar'", raised.exception.message)

    def test_gmx_documents_the_address_of_the_first_calendar_too(self):
        self.assertEqual(
            account("Me.Too@gmx.de", CALENDAR="on").calendar_at,
            "https://caldav.gmx.net/begenda/dav/Me.Too@gmx.de/calendar/",
        )
        self.assertEqual(account("me@gmx.de").calendar_at, "")
        self.assertEqual(account("me@posteo.de").calendar_at, "")


class OwnServers(unittest.TestCase):
    def own(self, **settings):
        return account("me@example.org", **{"IMAP_SERVER": "mail.example.org", "SMTP_SERVER": "mail.example.org", **settings})

    def test_servers_of_one_s_own_are_taken_as_entered(self):
        found = self.own()
        self.assertTrue(found.custom)
        self.assertEqual((found.imap_host, found.imap_port, found.imap_security), ("mail.example.org", 993, TLS))
        self.assertEqual((found.smtp_host, found.smtp_port, found.smtp_security), ("mail.example.org", 587, STARTTLS))
        self.assertEqual(found.caldav_url, "")
        self.assertIn("'Calendar address'", found.no_calendar)

    def test_the_port_says_how_the_connection_is_encrypted(self):
        for entered, expected in (
            ("mail.example.org:993", ("mail.example.org", 993, TLS)),
            ("mail.example.org:143", ("mail.example.org", 143, STARTTLS)),
            ("MAIL.Example.org.", ("mail.example.org", 993, TLS)),
            ("imaps://mail.example.org:993/", ("mail.example.org", 993, TLS)),
            ("  mail.example.org : 993 ", ("mail.example.org", 993, TLS)),
        ):
            with self.subTest(entered=entered):
                found = self.own(IMAP_SERVER=entered)
                self.assertEqual((found.imap_host, found.imap_port, found.imap_security), expected)
        for entered, expected in (
            ("smtp.example.org:465", ("smtp.example.org", 465, TLS)),
            ("smtp.example.org:587", ("smtp.example.org", 587, STARTTLS)),
            ("smtp.example.org:25", ("smtp.example.org", 25, STARTTLS)),
            ("smtp.example.org", ("smtp.example.org", 587, STARTTLS)),
        ):
            with self.subTest(entered=entered):
                found = self.own(SMTP_SERVER=entered)
                self.assertEqual((found.smtp_host, found.smtp_port, found.smtp_security), expected)

    def test_own_servers_win_over_what_the_address_says(self):
        found = account("me@gmx.de", IMAP_SERVER="mail.example.org", SMTP_SERVER="out.example.org:465")
        self.assertEqual(found.imap_host, "mail.example.org")
        self.assertEqual(found.smtp_host, "out.example.org")

    def test_custom_without_servers_says_which_field_is_empty(self):
        for settings, code, field in (
            ({"PROVIDER": "custom"}, "servers_missing", "'Own server: incoming mail'"),
            ({"PROVIDER": "eigener Server"}, "servers_missing", "'Own server: incoming mail'"),
            ({"IMAP_SERVER": "mail.example.org"}, "servers_missing", "'Own server: outgoing mail'"),
        ):
            with self.subTest(settings=settings):
                with self.assertRaises(providers.SettingsError) as raised:
                    account("me@example.org", **settings)
                self.assertEqual(raised.exception.code, code)
                self.assertIn(field, raised.exception.message)

    def test_what_is_not_a_server_name_is_said(self):
        for entered in ("mail example org", "mail.example.org:imap", "mail.example.org:99999", "://", "-bad-.org"):
            with self.subTest(entered=entered):
                with self.assertRaises(providers.SettingsError) as raised:
                    self.own(IMAP_SERVER=entered)
                self.assertEqual(raised.exception.code, "invalid_settings")
                self.assertIn("'Own server: incoming mail'", raised.exception.message)

    def test_a_calendar_address_is_encrypted_or_refused(self):
        self.assertEqual(self.own(CALDAV_URL="dav.example.org/cal").caldav_url, "https://dav.example.org/cal")
        self.assertEqual(self.own(CALDAV_URL="https://dav.example.org:8443/").caldav_url, "https://dav.example.org:8443/")
        for entered in ("http://dav.example.org/", "ftp://dav.example.org/", "https://"):
            with self.subTest(entered=entered):
                with self.assertRaises(providers.SettingsError) as raised:
                    self.own(CALDAV_URL=entered)
                self.assertEqual(raised.exception.code, "invalid_settings")
                self.assertIn("'Calendar address'", raised.exception.message)

    def test_a_login_name_that_differs_from_the_address(self):
        found = account("me@mail.de", LOGIN_NAME="my-login")
        self.assertEqual(found.login, "my-login")
        self.assertEqual(found.email, "me@mail.de")
        self.assertEqual(account("me@mail.de", LOGIN_NAME="  ").login, "me@mail.de")


class WhatIsMissing(unittest.TestCase):
    def failure(self, config: dict) -> providers.SettingsError:
        with self.assertRaises(providers.SettingsError) as raised:
            providers.resolve(config)
        return raised.exception

    def test_missing_address_or_password(self):
        self.assertEqual(self.failure({}).code, "missing_credentials")
        self.assertIn("address", self.failure({"PASSWORD": "x"}).message)
        self.assertIn("password", self.failure({"EMAIL_ADDRESS": "me@gmx.de"}).message)
        self.assertIn("password", self.failure({"EMAIL_ADDRESS": "me@gmx.de", "PASSWORD": "  "}).message)
        self.assertEqual(self.failure({"EMAIL_ADDRESS": None, "PASSWORD": ["x"]}).code, "missing_credentials")

    def test_what_is_not_an_address(self):
        for entered in ("me", "me@", "@gmx.de", "me@gmx", "me @gmx.de"):
            with self.subTest(entered=entered):
                failure = self.failure({"EMAIL_ADDRESS": entered, "PASSWORD": "x"})
                self.assertEqual(failure.code, "invalid_settings")

    def test_an_address_whose_provider_cannot_be_told_asks_for_the_provider(self):
        failure = self.failure({"EMAIL_ADDRESS": "me@own-domain.example", "PASSWORD": "x"})
        self.assertEqual(failure.code, "provider_required")
        self.assertIn("'Provider'", failure.message)
        for preset in providers.PRESETS:
            self.assertIn(preset.name, failure.message)
        self.assertIn("custom", failure.message)

    def test_a_provider_that_is_not_known_is_answered_with_the_ones_that_are(self):
        failure = self.failure({"EMAIL_ADDRESS": "me@own-domain.example", "PASSWORD": "x", "PROVIDER": "Hooli Mail"})
        self.assertEqual(failure.code, "unknown_provider")
        self.assertIn("Hooli Mail", failure.message)
        self.assertIn("GMX", failure.message)
        self.assertIn("custom", failure.message)

    def test_providers_that_want_a_sign_in_on_their_own_pages_are_named_as_not_possible(self):
        for email, name in (
            ("me@gmail.com", "Gmail"), ("me@googlemail.com", "Gmail"),
            ("me@outlook.com", "Outlook.com"), ("me@hotmail.com", "Outlook.com"), ("me@live.de", "Outlook.com"),
        ):
            with self.subTest(email=email):
                failure = self.failure({"EMAIL_ADDRESS": email, "PASSWORD": "x"})
                self.assertEqual(failure.code, "provider_not_possible")
                self.assertIn(name, failure.message)
        # Nothing is guessed for them, and no preset is for them.
        for preset in providers.PRESETS:
            for host in (preset.imap, preset.smtp, preset.caldav):
                self.assertNotRegex(host, r"google|gmail|outlook|office365|microsoft|live\.com")

    def test_the_tools_answer_it_as_a_sentence(self):
        with self.assertRaises(server.ToolFailure) as raised:
            server.account_of({"EMAIL_ADDRESS": "me@own-domain.example", "PASSWORD": "x"})
        self.assertEqual(raised.exception.code, "provider_required")


class WhatTheSkillMayReach(unittest.TestCase):
    """The manifest allows the servers of the presets, each with its port,
    and nothing else."""

    MANIFEST = yaml.safe_load(read("capabilities", "pim", "manifest.yaml"))

    def test_the_manifest_allows_exactly_the_servers_of_the_presets(self):
        self.assertEqual(self.MANIFEST["network"]["mode"], "allowlist")
        self.assertEqual(self.MANIFEST["network"]["hosts"], providers.manifest_hosts())

    def test_every_server_of_every_preset_is_allowed_with_its_port(self):
        allowed = set(self.MANIFEST["network"]["hosts"])
        for (email, named), _ in EXPECTED:
            found = account(email, PROVIDER=named, CALENDAR="on")
            self.assertIn(f"{found.imap_host}:{found.imap_port}", allowed)
            self.assertIn(f"{found.smtp_host}:{found.smtp_port}", allowed)
            if found.caldav_url:
                parts = server.urllib.parse.urlsplit(found.caldav_url)
                self.assertIn(f"{parts.hostname}:{parts.port or 443}", allowed)

    def test_nothing_is_allowed_by_a_pattern_or_without_a_port(self):
        for host in self.MANIFEST["network"]["hosts"]:
            self.assertRegex(host, r"^[a-z0-9.-]+:\d+$")

    def test_every_setting_is_the_person_s_own(self):
        credentials = {entry["name"]: entry for entry in self.MANIFEST["credentials"]}
        self.assertEqual(
            list(credentials),
            ["EMAIL_ADDRESS", "PASSWORD", "PROVIDER", "CALENDAR", "CALENDAR_PASSWORD", "DEFAULT_CALENDAR",
             "LOGIN_NAME", "IMAP_SERVER", "SMTP_SERVER", "CALDAV_URL"],
        )
        for name, entry in credentials.items():
            self.assertEqual(entry["scope"], "user", name)
            self.assertEqual(entry["required"], name in ("EMAIL_ADDRESS", "PASSWORD"), name)
        # The two passwords are kept as secrets; everything else is shown.
        for name, entry in credentials.items():
            secret = entry.get("credential_type", "secret") == "secret"
            self.assertEqual(secret, name in ("PASSWORD", "CALENDAR_PASSWORD"), name)

    def test_the_settings_read_the_same_in_the_manifest_and_in_both_languages(self):
        english = yaml.safe_load(read("i18n", "en.yaml"))["capabilities"]["pim-mail"]["credentials"]
        german = yaml.safe_load(read("i18n", "de.yaml"))["capabilities"]["pim-mail"]["credentials"]
        for entry in self.MANIFEST["credentials"]:
            name = entry["name"]
            self.assertEqual(english[name]["label"], entry["label"], name)
            self.assertEqual(english[name]["description"], entry["description"], name)
            self.assertTrue(german[name]["label"], name)
            self.assertTrue(german[name]["description"], name)
        self.assertEqual(set(english), set(german))
        # The field names the tools' sentences use are the labels a person sees.
        labels = {entry["label"] for entry in self.MANIFEST["credentials"]}
        source = read("capabilities", "pim", "container", "server.py") + read("capabilities", "pim", "container", "providers.py")
        for label in ("Provider", "Calendar", "Calendar password", "Default calendar", "Login name",
                      "Own server: incoming mail", "Own server: outgoing mail", "Calendar address"):
            self.assertIn(label, labels)
            self.assertIn(f"'{label}'", source, label)

    def test_the_provider_field_names_every_provider(self):
        for path in (("i18n", "en.yaml"), ("i18n", "de.yaml")):
            described = yaml.safe_load(read(*path))["capabilities"]["pim-mail"]["credentials"]["PROVIDER"]["description"]
            for preset in providers.PRESETS:
                self.assertIn(preset.name, described, path)


class Wording(unittest.TestCase):
    """The skill is for any provider: nothing a person or the model reads
    names the provider the code was first written for."""

    def test_no_file_names_another_provider_s_product(self):
        # caltext.py and its tests write reminders in a form of the calendar
        # file format that carries a vendor's name; no one is shown it.
        skipped = {"caltext.py", "test_calendar_reminders.py", "test_providers.py"}
        found = []
        for folder, _, files in os.walk(ROOT):
            if ".git" in folder.split(os.sep) or "__pycache__" in folder:
                continue
            for name in files:
                if name in skipped or not name.endswith((".py", ".md", ".yaml", ".yml", ".sh", ".txt", ".proto")) \
                        and name != "Dockerfile":
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    for number, line in enumerate(handle, start=1):
                        if re.search(r"icloud|apple|me\.com", line, re.IGNORECASE):
                            found.append(f"{os.path.relpath(os.path.join(folder, name), ROOT)}:{number}")
        self.assertEqual(found, [])

    def test_the_readme_lists_every_provider_with_its_servers(self):
        readme = read("README.md")
        for preset in providers.PRESETS:
            with self.subTest(preset=preset.key):
                self.assertIn(preset.name, readme)
                self.assertIn(preset.imap, readme)
                self.assertIn(preset.smtp, readme)
                if preset.caldav:
                    self.assertIn(preset.caldav, readme)

    def test_the_skill_is_called_what_it_is_called(self):
        agent = yaml.safe_load(read("agent.yaml"))
        self.assertEqual(agent["id"], "pim-mail")
        self.assertEqual(agent["name"], "Mail & Calendar")
        self.assertEqual(yaml.safe_load(read("i18n", "en.yaml"))["agent"]["name"], "Mail & Calendar")
        self.assertEqual(yaml.safe_load(read("i18n", "de.yaml"))["agent"]["name"], "E-Mail & Kalender")


if __name__ == "__main__":
    unittest.main()

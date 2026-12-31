"""The first connection, provider by provider: what a person who has just
entered their address and password meets.

Each case runs the tools as Selu calls them (over the capability's own
`Invoke`), with the capability's own connection code, against stand-ins
that sit where the provider's servers would: reached through the proxy
under the provider's server names, encrypted as that provider wants it,
with the folder names that provider uses.  No provider is contacted.
"""

import email
import json
import unittest

import capability_pb2
import providers
from tests import LEFT_THE_MACHINE, server
from tests.standins import HAS_OPENSSL, NEEDS_OPENSSL, World

# What a person at each provider enters, and the folders their mailbox has
# as the server lists them (LIST), with the folder a sent mail belongs in.
# GMX and WEB.DE name their folders in their help pages; where a provider
# documents no IMAP name, both the marked and the unmarked way are tried.
PEOPLE = [
    # GMX: "Gesendet", "Entwürfe", "Gelöscht", "Spamverdacht"; nothing marked.
    ({"EMAIL_ADDRESS": "me@gmx.de"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" Gesendet', '(\\HasNoChildren) "/" "Entw&APw-rfe"',
      '(\\HasNoChildren) "/" "Gel&APY-scht"', '(\\HasNoChildren) "/" Spamverdacht'], "Gesendet"),
    ({"EMAIL_ADDRESS": "me@gmx.net"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren \\Sent) "/" Gesendet'], "Gesendet"),
    # GMX.com: its help names "Sent" in one place and "Sent Items" in another.
    ({"EMAIL_ADDRESS": "me@gmx.com"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" "Sent Items"', '(\\HasNoChildren) "/" Drafts'],
     "Sent Items"),
    ({"EMAIL_ADDRESS": "me@gmx.co.uk"}, ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" Sent'], "Sent"),
    # WEB.DE: its help names "SENT" in one place and "Gesendet" in another.
    ({"EMAIL_ADDRESS": "me@web.de"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" SENT', '(\\HasNoChildren) "/" DRAFTS',
      '(\\HasNoChildren) "/" TRASH', '(\\HasNoChildren) "/" Spam'], "SENT"),
    ({"EMAIL_ADDRESS": "me@posteo.de"},
     ['(\\HasNoChildren) "." INBOX', '(\\HasNoChildren \\Sent) "." Sent', '(\\HasNoChildren \\Drafts) "." Drafts'],
     "Sent"),
    ({"EMAIL_ADDRESS": "me@mailbox.org"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren \\Sent) "/" Sent', '(\\HasNoChildren \\Trash) "/" Trash'],
     "Sent"),
    # The folder is marked, whatever it is called.
    ({"EMAIL_ADDRESS": "me@fastmail.com"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" Sent', '(\\HasNoChildren \\Sent) "/" "Outbox copies"'],
     "Outbox copies"),
    ({"EMAIL_ADDRESS": "me@t-online.de"},
     ['(\\HasNoChildren) "." INBOX', '(\\HasNoChildren) "." "INBOX.Sent"', '(\\HasNoChildren) "." "INBOX.Drafts"'],
     "INBOX.Sent"),
    # freenet: "sent", below INBOX.
    ({"EMAIL_ADDRESS": "me@freenet.de"},
     ['(\\HasChildren) "/" INBOX', '(\\HasNoChildren) "/" "INBOX/sent"', '(\\HasNoChildren) "/" "INBOX/drafts"',
      '(\\HasNoChildren) "/" "INBOX/spamverdacht"', '(\\HasNoChildren) "/" "INBOX/Trash"'], "INBOX/sent"),
    ({"EMAIL_ADDRESS": "me@mail.de"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" "Gesendete Objekte"'], "Gesendete Objekte"),
    ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "IONOS"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" "Gesendete Objekte"',
      '(\\HasNoChildren) "/" "Entw&APw-rfe"'], "Gesendete Objekte"),
    ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "IONOS.com"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" "Sent Items"'], "Sent Items"),
    ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "IONOS UK"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren \\Sent) "/" "Sent Items"'], "Sent Items"),
    # STRATO: "Sent Items", by its own help.
    ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "STRATO"},
     ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" "Sent Items"', '(\\HasNoChildren) "/" Drafts'],
     "Sent Items"),
    # A server of one's own, on the ports for STARTTLS.
    ({"EMAIL_ADDRESS": "me@example.org", "IMAP_SERVER": "mail.example.org:143", "SMTP_SERVER": "mail.example.org:587"},
     ['(\\HasNoChildren) "." INBOX', '(\\HasNoChildren) "." "Gesendete Elemente"'], "Gesendete Elemente"),
    # A server of one's own, encrypted from the first byte.
    ({"EMAIL_ADDRESS": "me@example.org", "IMAP_SERVER": "mail.example.org", "SMTP_SERVER": "mail.example.org:465"},
     ['(\\HasNoChildren \\Sent) "/" "Sent Messages"', '(\\HasNoChildren) "/" INBOX'], "Sent Messages"),
]


def call(tool: str, config: dict, **args):
    """A tool as Selu calls it: (result, error)."""
    response = server.PimCapabilityServicer().Invoke(
        capability_pb2.InvokeRequest(
            tool_name=tool,
            capability_id="pim-mail",
            args_json=json.dumps(args).encode(),
            config_json=json.dumps(config).encode(),
        ),
        None,
    )
    return (json.loads(response.result_json) if response.result_json else None), response.error


class FirstConnection(unittest.TestCase):
    def setUp(self):
        self.left_before = len(LEFT_THE_MACHINE)
        self.addCleanup(server._CALENDAR_REFUSED.clear)

    def tearDown(self):
        self.assertEqual(LEFT_THE_MACHINE[self.left_before:], [])

    def world(self, settings: dict, listing=None) -> World:
        config = {"PASSWORD": "mailbox-password", **settings}
        world = World(self, config)
        world.imap.password = world.smtp.password = "mailbox-password"
        world.imap.listing = listing
        world.mailbox.add("Offer for the roof")
        return world


@unittest.skipUnless(HAS_OPENSSL, NEEDS_OPENSSL)
class EveryProvider(FirstConnection):
    def test_every_preset_is_tried_here(self):
        tried = {providers.resolve({"PASSWORD": "x", **settings}).provider_key for settings, _, _ in PEOPLE}
        self.assertEqual(tried, {preset.key for preset in providers.PRESETS} | {providers.CUSTOM})

    def test_mail_is_read_at_the_provider_s_server_encrypted_and_signed_in_once(self):
        for settings, listing, _ in PEOPLE:
            with self.subTest(settings=settings):
                world = self.world(settings, listing)
                result, error = call("check_email", world.config)
                self.assertEqual(error, "")
                self.assertEqual([item["subject"] for item in result["emails"]], ["Offer for the roof"])
                account = world.account
                # Asked for by the provider's own server name and port.
                self.assertEqual(world.proxy.asked, [(account.imap_host, account.imap_port)])
                # The password went over an encrypted connection only.
                self.assertEqual(world.imap.signed_in_encrypted, [True])
                self.assertEqual(world.imap.sign_ins[0][1:], (settings["EMAIL_ADDRESS"], "mailbox-password"))
                if account.imap_port == 143:
                    self.assertIn("STARTTLS", world.imap.commands)
                else:
                    self.assertNotIn("STARTTLS", world.imap.commands)

    def test_a_mail_is_sent_through_the_provider_s_server_and_its_copy_is_kept_where_sent_mail_goes(self):
        for settings, listing, sent_folder in PEOPLE:
            with self.subTest(settings=settings):
                world = self.world(settings, listing)
                result, error = call(
                    "send_email", world.config, to="anna@roofer.example", subject="Grüße", body="Bis Dienstag."
                )
                self.assertEqual(error, "")
                self.assertEqual(result["delivery_status"], "accepted")
                account = world.account
                self.assertIn((account.smtp_host, account.smtp_port), world.proxy.asked)
                # Signed in after the connection was encrypted, in the
                # provider's way: at once on 465, by STARTTLS elsewhere.
                self.assertEqual(world.smtp.sign_ins, [(settings["EMAIL_ADDRESS"], "mailbox-password", True)])
                self.assertEqual(world.smtp.implicit, account.smtp_port == 465)
                sender, recipients, raw = world.smtp.messages[0]
                self.assertEqual((sender, recipients), (settings["EMAIL_ADDRESS"], ["anna@roofer.example"]))
                # The copy is in the provider's folder for sent mail.
                self.assertEqual(result["sent_copy_status"], "saved")
                self.assertEqual([folder for folder, _ in world.imap.appended], [sent_folder])
                self.assertEqual(result["sent_mailbox"], sent_folder)
                copy = email.message_from_bytes(world.imap.appended[0][1])
                self.assertEqual(copy["Message-ID"], result["message_id"])
                self.assertEqual(copy["Message-ID"], email.message_from_bytes(raw)["Message-ID"])

    def test_check_connection_tries_each_part_and_says_that_it_works(self):
        for settings, listing, sent_folder in PEOPLE:
            with self.subTest(settings=settings):
                world = self.world({**settings, "CALENDAR": "off"}, listing)
                result, error = call("check_connection", world.config)
                self.assertEqual(error, "")
                account = world.account
                self.assertTrue(result["works"])
                self.assertEqual(result["incoming_mail"]["ok"], True)
                self.assertEqual(result["incoming_mail"]["server"], f"{account.imap_host}:{account.imap_port}")
                self.assertEqual(result["incoming_mail"]["encryption"], "STARTTLS" if account.imap_port == 143 else "TLS")
                self.assertEqual(result["incoming_mail"]["sent_folder"], sent_folder)
                self.assertEqual(result["outgoing_mail"]["ok"], True)
                self.assertEqual(result["outgoing_mail"]["server"], f"{account.smtp_host}:{account.smtp_port}")
                self.assertEqual(result["outgoing_mail"]["encryption"], "TLS" if account.smtp_port == 465 else "STARTTLS")
                self.assertEqual(result["calendar"], {"connected": False, "note": account.no_calendar})
                self.assertEqual(result["what_the_provider_needs"], account.setup_en)
                # Nothing was read, sent or stored.
                self.assertEqual(world.smtp.messages, [])
                self.assertEqual(world.imap.appended, [])
                self.assertNotIn("FETCH", " ".join(world.imap.commands))
                german, _ = call("check_connection", world.config, language="de")
                self.assertEqual(german["what_the_provider_needs"], account.setup_de)

    def test_folders_with_umlauts_are_named_as_a_person_reads_them(self):
        world = self.world(*PEOPLE[0][:2])
        result, _ = call("check_connection", world.config)
        self.assertEqual(
            result["incoming_mail"]["folders"], ["INBOX", "Gesendet", "Entwürfe", "Gelöscht", "Spamverdacht"]
        )

    def test_a_mailbox_with_no_folder_for_sent_mail_is_said_before_anything_is_sent(self):
        world = self.world({"EMAIL_ADDRESS": "me@gmx.de"}, ['(\\HasNoChildren) "/" INBOX', '(\\HasNoChildren) "/" Archiv'])
        result, _ = call("check_connection", world.config)
        self.assertTrue(result["works"])
        self.assertIsNone(result["incoming_mail"]["sent_folder"])
        self.assertIn("no copy", result["note"])


@unittest.skipUnless(HAS_OPENSSL, NEEDS_OPENSSL)
class WhatUsuallyGoesWrong(FirstConnection):
    """IMAP not switched on, a wrong password, an app password that is
    needed, a server that cannot be reached: each is answered with a
    sentence a person can act on, never with what the server said."""

    # One person per provider that wants something done first.
    WANTS = [
        ({"EMAIL_ADDRESS": "me@gmx.de"}, "GMX", ["POP3- und IMAP-Zugriff erlauben", "www.gmx.net"]),
        ({"EMAIL_ADDRESS": "me@web.de"}, "WEB.DE", ["POP3- und IMAP-Zugriff erlauben", "www.web.de"]),
        ({"EMAIL_ADDRESS": "me@gmx.com"}, "GMX.com", ["Enable access to this account via POP3 and IMAP"]),
        ({"EMAIL_ADDRESS": "me@posteo.de"}, "Posteo", ["access for mail programs (IMAP)"]),
        ({"EMAIL_ADDRESS": "me@mailbox.org"}, "mailbox.org", ["Email app-passwords"]),
        ({"EMAIL_ADDRESS": "me@fastmail.com"}, "Fastmail", ["New app password", "Mail, Contacts & Calendars"]),
        ({"EMAIL_ADDRESS": "me@t-online.de"}, "T-Online", ["Passwort für E-Mail-Programme", "telekom.de/kennwort-setzen"]),
        ({"EMAIL_ADDRESS": "me@freenet.de"}, "freenet", ["POP3, IMAP und SMTP aktivieren"]),
        ({"EMAIL_ADDRESS": "me@mail.de"}, "mail.de", ["Protokoll-Status"]),
        ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "IONOS"}, "IONOS", ["App-Passwort erstellen"]),
        ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "STRATO"}, "STRATO", ["STRATO customer login"]),
    ]

    def never_raw(self, error: str, world: World) -> None:
        """Nothing of what the server said, and no secret, is in the answer."""
        for part in (world.imap.refusal, "AUTHENTICATIONFAILED", "535", "5.7.8", "Traceback",
                     "mailbox-password", "wrong-password", world.config["EMAIL_ADDRESS"]):
            self.assertNotIn(part, error)
        self.assertRegex(error, r"^[a-z_]+: \S")

    def test_a_refused_sign_in_names_what_this_provider_wants_done_first(self):
        # Most providers do not say why: a switched-off IMAP access and a
        # wrong password look the same.  The answer names both.
        for settings, name, steps in self.WANTS:
            with self.subTest(provider=name):
                world = self.world(settings)
                world.imap.password = "another"
                _, error = call("check_email", world.config)
                self.assertTrue(error.startswith(f"authentication_failed: {name} refused the sign-in. "), error)
                for step in steps:
                    self.assertIn(step, error)
                self.assertIn("Your Selu → What I can do", error)
                self.never_raw(error, world)
                # Tried once: a wrong password is not repeated at the provider.
                self.assertEqual(len(world.imap.sign_ins), 1)

    def test_a_server_that_says_imap_is_switched_off_is_answered_as_that(self):
        for said in (
            "[AUTHENTICATIONFAILED] IMAP access is disabled for this account",
            "IMAP is not enabled. Please activate it in your settings",
            "Der IMAP-Zugriff ist deaktiviert",
            "Please enable IMAP access in the web interface first",
            "[UNAVAILABLE-NOT] imap access not allowed",
        ):
            with self.subTest(said=said):
                world = self.world({"EMAIL_ADDRESS": "me@gmx.de"})
                world.imap.refuse_login, world.imap.refusal = True, said
                _, error = call("check_email", world.config)
                self.assertTrue(error.startswith(
                    "imap_not_enabled: GMX says that access by IMAP is not switched on for this mailbox. "
                ), error)
                self.assertIn("POP3- und IMAP-Zugriff erlauben", error)
                self.never_raw(error, world)

    def test_a_server_that_asks_for_an_app_password_is_answered_as_that(self):
        for said in (
            "[ALERT] Application-specific password required",
            "Please log in with an app password",
            "Bitte ein anwendungsspezifisches Passwort verwenden",
            "[AUTHENTICATIONFAILED] App-Passwort erforderlich",
        ):
            with self.subTest(said=said):
                world = self.world({"EMAIL_ADDRESS": "me@fastmail.com"})
                world.imap.refuse_login, world.imap.refusal = True, said
                _, error = call("check_email", world.config)
                self.assertTrue(error.startswith(
                    "app_password_required: Fastmail wants an app-specific password here"
                ), error)
                self.assertIn("New app password", error)
                self.never_raw(error, world)

    def test_a_mailbox_that_is_locked_for_a_while_is_not_tried_again(self):
        for said in ("[UNAVAILABLE] Too many login attempts", "Zu viele Anmeldeversuche", "[LIMIT] rate limit exceeded"):
            with self.subTest(said=said):
                world = self.world({"EMAIL_ADDRESS": "me@freenet.de"})
                world.imap.refuse_login, world.imap.refusal = True, said
                _, error = call("check_email", world.config)
                self.assertTrue(error.startswith("sign_in_blocked: freenet is not taking sign-ins"), error)
                self.assertIn("Wait", error)
                self.never_raw(error, world)

    def test_every_mail_tool_answers_a_refusal_the_same_way(self):
        world = self.world({"EMAIL_ADDRESS": "me@gmx.de"})
        world.imap.password = "another"
        errors = {
            tool: call(tool, world.config, email_id="INBOX:77:1", attachment_id="1", query="roof")[1]
            for tool in ("check_email", "get_email", "get_attachment", "search_emails", "watch_inbox")
        }
        self.assertEqual(len(set(errors.values())), 1, errors)
        self.assertTrue(errors["check_email"].startswith("authentication_failed: GMX refused the sign-in."))

    def test_a_refusal_when_sending_names_the_same_steps_and_sends_nothing(self):
        world = self.world({"EMAIL_ADDRESS": "me@web.de"})
        world.smtp.password = "another"
        _, error = call("send_email", world.config, to="anna@roofer.example", subject="Hello", body="Hello")
        self.assertTrue(error.startswith("authentication_failed: WEB.DE refused the sign-in. "), error)
        self.assertIn("POP3- und IMAP-Zugriff erlauben", error)
        self.assertEqual(world.smtp.messages, [])
        self.assertEqual(world.imap.appended, [])
        self.never_raw(error, world)

    def test_a_server_that_cannot_be_reached_is_said_by_the_provider_s_name(self):
        for settings, name, _ in self.WANTS:
            with self.subTest(provider=name):
                world = self.world(settings)
                # Allowed, and nobody answers there.
                world.proxy.allowed = set(world.proxy.routes)
                world.proxy.routes.clear()
                _, error = call("check_email", world.config)
                self.assertEqual(error, f"imap_unavailable: The {name} mailbox could not be reached. Try again later.")
                _, error = call("send_email", world.config, to="anna@roofer.example", subject="Hello", body="Hello")
                self.assertEqual(
                    error, f"smtp_unavailable: The {name} server for outgoing mail could not be reached. Nothing was sent."
                )

    def test_a_proxy_that_cannot_be_used_is_not_worked_around(self):
        world = self.world({"EMAIL_ADDRESS": "me@gmx.de"})
        world.proxy.close()
        _, error = call("check_email", world.config)
        self.assertEqual(error, "imap_unavailable: The GMX mailbox could not be reached. Try again later.")
        self.assertEqual(world.imap.sign_ins, [])

    def test_a_certificate_that_does_not_hold_ends_it_without_a_password_being_sent(self):
        import ssl
        from tests.standins import trusting

        world = self.world({"EMAIL_ADDRESS": "me@gmx.de"})
        with trusting(ssl.create_default_context()):
            _, error = call("check_email", world.config)
            self.assertTrue(error.startswith(
                "certificate_not_trusted: The certificate of imap.gmx.net could not be verified"
            ), error)
            _, error = call("send_email", world.config, to="anna@roofer.example", subject="Hello", body="Hello")
            self.assertTrue(error.startswith(
                "certificate_not_trusted: The certificate of mail.gmx.net could not be verified"
            ), error)
        self.assertEqual(world.imap.sign_ins, [])
        self.assertEqual(world.smtp.sign_ins, [])

    def test_check_connection_says_which_part_does_not_work_and_what_to_do(self):
        world = self.world({"EMAIL_ADDRESS": "me@gmx.de"})
        world.imap.password = "another"
        result, error = call("check_connection", world.config)
        self.assertEqual(error, "")
        self.assertFalse(result["works"])
        self.assertEqual(result["incoming_mail"]["ok"], False)
        self.assertEqual(result["incoming_mail"]["code"], "authentication_failed")
        self.assertIn("POP3- und IMAP-Zugriff erlauben", result["incoming_mail"]["message"])
        # Sending is tried on its own and works.
        self.assertEqual(result["outgoing_mail"]["ok"], True)
        self.assertIn("POP3- und IMAP-Zugriff erlauben", result["what_the_provider_needs"])
        self.assertNotIn("mailbox-password", json.dumps(result))

    def test_settings_that_do_not_say_where_the_mailbox_is_are_answered_by_every_tool(self):
        for tool in ("check_email", "send_email", "list_calendars", "check_calendar", "check_connection", "watch_inbox"):
            with self.subTest(tool=tool):
                _, error = call(tool, {"EMAIL_ADDRESS": "me@own-domain.example", "PASSWORD": "x"})
                self.assertTrue(error.startswith("provider_required: "), error)
                _, error = call(tool, {"EMAIL_ADDRESS": "me@gmail.com", "PASSWORD": "x"})
                self.assertTrue(error.startswith("provider_not_possible: Gmail is not possible"), error)
                _, error = call(tool, {})
                self.assertTrue(error.startswith("missing_credentials: "), error)


@unittest.skipUnless(HAS_OPENSSL, NEEDS_OPENSSL)
class ServersOfOnesOwn(FirstConnection):
    OWN = {"EMAIL_ADDRESS": "me@example.org", "IMAP_SERVER": "mail.example.org", "SMTP_SERVER": "mail.example.org:465"}

    def test_a_server_selu_does_not_let_the_skill_reach_is_said_with_where_to_allow_it(self):
        world = self.world(self.OWN)
        # As long as no administrator added it: the proxy says no.
        world.proxy.allowed = set()
        _, error = call("check_email", world.config)
        self.assertEqual(
            error,
            "host_not_allowed: Selu does not let this skill reach mail.example.org:993. A server of one's "
            "own has to be allowed first: an administrator opens System → Skills → Mail & Calendar → "
            "'Advanced: addresses this skill may reach' and adds mail.example.org. If it is listed there, "
            "'May use the internet' is switched off for the skill.",
        )
        _, error = call("send_email", world.config, to="anna@roofer.example", subject="Hello", body="Hello")
        self.assertTrue(error.startswith("host_not_allowed: Selu does not let this skill reach mail.example.org:465."))
        self.assertEqual(world.imap.sign_ins, [])
        result, _ = call("check_connection", world.config)
        self.assertEqual(result["incoming_mail"]["code"], "host_not_allowed")
        self.assertEqual(result["outgoing_mail"]["code"], "host_not_allowed")
        self.assertFalse(result["works"])

    def test_once_it_is_allowed_it_works_like_a_provider(self):
        world = self.world(self.OWN)
        result, error = call("check_connection", world.config)
        self.assertEqual(error, "")
        self.assertTrue(result["works"])
        self.assertEqual(result["provider"], "own servers")

    def test_a_refusal_names_no_provider_and_the_usual_reasons(self):
        world = self.world(self.OWN)
        world.imap.password = "another"
        _, error = call("check_email", world.config)
        self.assertTrue(error.startswith("authentication_failed: The mail server refused the sign-in. "), error)
        self.assertIn("app-specific password", error)

    def test_a_server_that_does_not_answer_names_the_field_to_check(self):
        world = self.world(self.OWN)
        world.proxy.allowed = set(world.proxy.routes)
        world.proxy.routes.clear()
        _, error = call("check_email", world.config)
        self.assertEqual(
            error,
            "imap_unavailable: The mail server mail.example.org:993 could not be reached. Check 'Own server: "
            "incoming mail' in this skill's settings (Your Selu → What I can do), or try again later.",
        )

    def test_a_server_without_encryption_is_not_given_the_password(self):
        world = self.world({**self.OWN, "IMAP_SERVER": "mail.example.org:143", "SMTP_SERVER": "mail.example.org:587"})
        world.imap.starttls = None
        world.smtp.offer_starttls = False
        _, error = call("check_email", world.config)
        self.assertTrue(error.startswith("no_encryption: mail.example.org does not offer an encrypted connection"), error)
        _, error = call("send_email", world.config, to="anna@roofer.example", subject="Hello", body="Hello")
        self.assertTrue(error.startswith("no_encryption: "), error)
        self.assertEqual(world.imap.sign_ins, [])
        self.assertEqual(world.smtp.sign_ins, [])

    def test_a_login_name_that_is_not_the_address_is_what_the_servers_are_told(self):
        world = self.world({**self.OWN, "LOGIN_NAME": "m-login"})
        result, error = call("send_email", world.config, to="anna@roofer.example", subject="Hello", body="Hello")
        self.assertEqual(error, "")
        self.assertEqual(world.smtp.sign_ins[0][0], "m-login")
        self.assertEqual(world.imap.sign_ins[0][1], "m-login")
        # The mail still comes from the address.
        self.assertEqual(world.smtp.messages[0][0], "me@example.org")


@unittest.skipUnless(HAS_OPENSSL, NEEDS_OPENSSL)
class MailOnly(FirstConnection):
    """A provider without a calendar, a calendar that needs a step first,
    or a person who only wants mail: mail works, and the calendar tools say
    plainly that no calendar is connected."""

    WITHOUT = [
        ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "IONOS"}, "'Calendar address'"),
        ({"EMAIL_ADDRESS": "me@posteo.de", "CALENDAR": "off"}, "switched off"),
        ({"EMAIL_ADDRESS": "me@gmx.de"}, "'Calendar password'"),
        ({"EMAIL_ADDRESS": "me@web.de"}, "'Calendar password'"),
        ({"EMAIL_ADDRESS": "me@t-online.de"}, "CalDAV-/CardDAV-Zugang"),
        ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "STRATO"}, "enter on under 'Calendar'"),
        ({"EMAIL_ADDRESS": "me@example.org", "IMAP_SERVER": "mail.example.org", "SMTP_SERVER": "mail.example.org"},
         "'Calendar address'"),
    ]

    def test_reading_the_calendar_gives_nothing_and_the_reason_not_an_error(self):
        for settings, reason in self.WITHOUT:
            with self.subTest(settings=settings):
                world = self.world(settings)
                result, error = call("check_calendar", world.config, days_ahead=14)
                self.assertEqual(error, "")
                self.assertEqual((result["events"], result["total"], result["calendar_connected"]), ([], 0, False))
                self.assertTrue(result["note"].startswith("No calendar is connected. "))
                self.assertIn(reason, result["note"])
                self.assertTrue(result["note"].endswith("Mail works without it."))
                result, error = call("list_calendars", world.config)
                self.assertEqual(error, "")
                self.assertEqual((result["calendars"], result["calendar_connected"]), ([], False))
                # No calendar server was asked for anything.
                self.assertEqual(world.proxy.asked, [])

    def test_writing_to_the_calendar_says_that_none_is_connected(self):
        for settings, reason in self.WITHOUT:
            with self.subTest(settings=settings):
                world = self.world(settings)
                _, error = call("create_calendar_event", world.config, summary="Review", start="2026-12-18T14:00:00Z")
                self.assertTrue(error.startswith("calendar_not_connected: No calendar is connected. "), error)
                self.assertIn(reason, error)
                _, error = call("update_calendar_event", world.config, event_id="abc", summary="Review")
                self.assertTrue(error.startswith("calendar_not_connected: "), error)

    def test_mail_works_all_the_same(self):
        for settings, _ in self.WITHOUT:
            with self.subTest(settings=settings):
                world = self.world(settings)
                result, error = call("check_email", world.config)
                self.assertEqual(error, "")
                self.assertEqual(result["total"], 1)
                result, error = call("check_connection", world.config)
                self.assertTrue(result["works"])
                self.assertEqual(result["calendar"]["connected"], False)


if __name__ == "__main__":
    unittest.main()

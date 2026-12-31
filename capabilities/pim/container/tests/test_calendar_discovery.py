"""Finding a person's calendars: calendar servers differ in where they say
which calendars there are, and a provider's calendar is reached through
Selu's proxy like everything else.

The real calendar library talks to a small calendar server inside the test
process.  For a provider it sits where the provider's calendar would: the
proxy hands `caldav.gmx.net:443` to it, and it shows a certificate made
out to that name.
"""

import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import capability_pb2
from tests import LEFT_THE_MACHINE, server
from tests.fake_caldav import Calendar, FakeCalDavServer
from tests.standins import (
    HAS_OPENSSL, NEEDS_OPENSSL, FakeProxy, certificate, certificate_file, proxy_in_environment,
)

# An event the day after tomorrow.
SOON = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y%m%d")
EVENT = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//test//EN", "BEGIN:VEVENT", "UID:dentist-1",
    "SUMMARY:Dentist", f"DTSTART:{SOON}T140000Z", f"DTEND:{SOON}T150000Z", "END:VEVENT", "END:VCALENDAR", "",
])


def call(tool: str, config: dict, **args):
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


class Discovery(unittest.TestCase):
    def setUp(self):
        self.left_before = len(LEFT_THE_MACHINE)
        server._CALENDAR_REFUSED.clear()
        self.addCleanup(server._CALENDAR_REFUSED.clear)
        # No proxy: the stand-in is on this machine.
        entered = proxy_in_environment(None)
        entered.__enter__()
        self.addCleanup(entered.__exit__, None, None, None)

    def tearDown(self):
        self.assertEqual(LEFT_THE_MACHINE[self.left_before:], [])

    def calendar_server(self, **options) -> FakeCalDavServer:
        fake = FakeCalDavServer(Calendar("home", "Privat"), Calendar("work", "Arbeit"), **options)
        self.addCleanup(fake.stop)
        return fake

    def config(self, address: str, **settings) -> dict:
        # A calendar with an address of its own, next to a provider's mailbox.
        return {"EMAIL_ADDRESS": "me@posteo.de", "PASSWORD": "mailbox-password", "CALDAV_URL": address, **settings}

    def names(self, config: dict) -> list:
        result, error = call("list_calendars", config)
        self.assertEqual(error, "")
        return sorted(entry["name"] for entry in result["calendars"])


class WhereTheCalendarsAre(Discovery):
    def test_a_server_that_says_at_its_address_who_the_user_is(self):
        fake = self.calendar_server()
        self.assertEqual(self.names(self.config(fake.url)), ["Arbeit", "Privat"])

    def test_a_server_that_only_says_it_where_well_known_leads(self):
        fake = self.calendar_server(discovery="well-known")
        self.assertEqual(self.names(self.config(fake.url)), ["Arbeit", "Privat"])
        self.assertIn(("GET", "/.well-known/caldav"), [request[:2] for request in fake.requests])

    def test_an_address_that_is_the_folder_the_calendars_are_in(self):
        fake = self.calendar_server(discovery="folder")
        self.assertEqual(self.names(self.config(fake.url + "cal/")), ["Arbeit", "Privat"])

    def test_an_address_that_is_one_calendar(self):
        fake = self.calendar_server(discovery="calendar")
        fake.calendars["home"].put("dentist.ics", EVENT)
        config = self.config(fake.url + "cal/home/")
        self.assertEqual(self.names(config), ["Privat"])
        # And it can be read like any calendar.
        result, error = call("check_calendar", config, days_ahead=7)
        self.assertEqual(error, "")
        self.assertEqual([event["summary"] for event in result["events"]], ["Dentist"])

    def test_an_address_where_no_calendar_is_found_is_said_with_the_field_to_change(self):
        for discovery in ("folder", "calendar"):
            with self.subTest(discovery=discovery):
                fake = self.calendar_server(discovery=discovery)
                _, error = call("list_calendars", self.config(fake.url))
                self.assertEqual(
                    error,
                    "calendar_not_found: 127.0.0.1 answered, but no calendar was found at the address under "
                    "'Calendar address' in this skill's settings (Your Selu → What I can do). Enter the address "
                    "the calendar's provider names for CalDAV. Mail works without it.",
                )

    def test_a_server_that_points_to_another_server_is_not_followed_there(self):
        # The password is for the server the person named, and no other.
        fake = self.calendar_server(discovery="well-known")
        other = self.calendar_server()
        fake.well_known_target = other.url + "dav/"
        _, error = call("list_calendars", self.config(fake.url, CALENDAR_PASSWORD="calendar-secret"))
        self.assertTrue(error.startswith("calendar_not_found: "), error)
        self.assertEqual(other.requests, [])
        self.assertEqual(other.sign_ins, [])

    def test_check_connection_names_the_calendars(self):
        fake = self.calendar_server()
        account = server.account_of(self.config(fake.url))
        with mock.patch.object(server, "open_imap", side_effect=OSError("not in this test")), \
                mock.patch.object(server, "open_outgoing", side_effect=OSError("not in this test")):
            result = json.loads(server.handle_check_connection({}, self.config(fake.url)))
        self.assertEqual(
            result["calendar"],
            {"connected": True, "server": "127.0.0.1", "ok": True, "calendars": ["Privat", "Arbeit"]},
        )
        self.assertTrue(account.own_calendar)
        # Mail was not reachable in this test, so not everything works.
        self.assertFalse(result["works"])


class TheCalendarSignIn(Discovery):
    def test_a_calendar_password_of_its_own_is_what_the_calendar_is_told(self):
        fake = self.calendar_server()
        fake.password = "calendar-secret"
        config = self.config(fake.url, CALENDAR_PASSWORD="calendar-secret")
        self.assertEqual(self.names(config), ["Arbeit", "Privat"])
        self.assertEqual(set(fake.sign_ins), {("me@posteo.de", "calendar-secret")})

    def test_without_one_the_mailbox_s_password_is_used(self):
        fake = self.calendar_server()
        fake.password = "mailbox-password"
        self.assertEqual(self.names(self.config(fake.url)), ["Arbeit", "Privat"])

    def test_a_login_name_of_its_own_is_used_for_the_calendar_too(self):
        fake = self.calendar_server()
        fake.password = "mailbox-password"
        self.names(self.config(fake.url, LOGIN_NAME="m-login"))
        self.assertEqual({user for user, _ in fake.sign_ins}, {"m-login"})

    def test_a_refused_sign_in_says_what_to_do_and_names_no_detail(self):
        for status in (401, 403):
            with self.subTest(status=status):
                server._CALENDAR_REFUSED.clear()
                fake = self.calendar_server()
                fake.password, fake.refusal_status = "calendar-secret", status
                _, error = call("list_calendars", self.config(fake.url))
                self.assertTrue(error.startswith(
                    "authentication_failed: Posteo's calendar refused the sign-in. Check the password; a calendar "
                    "that wants a password of its own gets it under 'Calendar password' in this skill's settings."
                ), error)
                self.assertIn("enter off under 'Calendar'", error)
                self.assertNotIn("mailbox-password", error)
                self.assertNotIn("who are you", error)

    def test_a_refused_sign_in_is_not_repeated_at_the_provider_by_the_next_call(self):
        # Selu looks at the calendar every few minutes; a provider that
        # sees the same wrong password again and again locks the mailbox.
        fake = self.calendar_server()
        fake.password = "calendar-secret"
        config = self.config(fake.url)
        _, first = call("check_calendar", config)
        asked = len(fake.requests)
        for tool in ("check_calendar", "list_calendars", "create_calendar_event"):
            _, error = call(tool, config, summary="Review", start="2026-12-18T14:00:00Z")
            self.assertTrue(error.startswith("authentication_failed: Posteo's calendar refused the sign-in."), error)
            self.assertIn("was not tried again now", error)
        self.assertEqual(len(fake.requests), asked)

        # Asked for on purpose, it is tried at once.
        with mock.patch.object(server, "open_imap", side_effect=OSError("x")), \
                mock.patch.object(server, "open_outgoing", side_effect=OSError("x")):
            result = json.loads(server.handle_check_connection({}, config))
        self.assertEqual(result["calendar"]["code"], "authentication_failed")
        self.assertGreater(len(fake.requests), asked)

        # New settings are a new sign-in, and one that works clears it.
        fixed = self.config(fake.url, CALENDAR_PASSWORD="calendar-secret")
        self.assertEqual(self.names(fixed), ["Arbeit", "Privat"])

    def test_a_calendar_server_that_does_not_answer(self):
        fake = self.calendar_server()
        address = fake.url
        fake.stop()
        _, error = call("list_calendars", self.config(address))
        self.assertEqual(error, "calendar_unavailable: The Posteo calendar server could not be reached. Try again later.")
        result, error = call("check_calendar", self.config(address, CALENDAR="off"))
        self.assertEqual((error, result["calendar_connected"]), ("", False))


@unittest.skipUnless(HAS_OPENSSL, NEEDS_OPENSSL)
class AtAProvider(unittest.TestCase):
    """The calendar of a provider: asked for under the provider's name,
    through the proxy, with its certificate checked."""

    def setUp(self):
        self.left_before = len(LEFT_THE_MACHINE)
        server._CALENDAR_REFUSED.clear()
        self.addCleanup(server._CALENDAR_REFUSED.clear)
        self.shown, _ = certificate()
        self.proxy = FakeProxy()
        self.addCleanup(self.proxy.close)
        for entered in (
            proxy_in_environment(self.proxy),
            # The calendar library reads its authorities from a file.
            mock.patch.dict(os.environ, {"REQUESTS_CA_BUNDLE": certificate_file()}),
        ):
            entered.__enter__()
            self.addCleanup(entered.__exit__, None, None, None)

    def tearDown(self):
        self.assertEqual(LEFT_THE_MACHINE[self.left_before:], [])

    def calendar_server(self, host: str, port: int = 443, **options) -> FakeCalDavServer:
        fake = FakeCalDavServer(Calendar("calendar", "Mein Kalender"), Calendar("family", "Familie"),
                                tls=self.shown, **options)
        self.addCleanup(fake.stop)
        self.proxy.route(host, port, fake.port)
        return fake

    def test_each_provider_s_calendar_is_asked_for_at_its_own_address(self):
        for settings, host, port in (
            ({"EMAIL_ADDRESS": "me@gmx.de", "CALENDAR": "on"}, "caldav.gmx.net", 443),
            ({"EMAIL_ADDRESS": "me@gmx.com", "CALENDAR": "on"}, "caldav.gmx.com", 443),
            ({"EMAIL_ADDRESS": "me@web.de", "CALENDAR_PASSWORD": "app-password"}, "caldav.web.de", 443),
            ({"EMAIL_ADDRESS": "me@posteo.de"}, "posteo.de", 8443),
            ({"EMAIL_ADDRESS": "me@mailbox.org"}, "dav.mailbox.org", 443),
            ({"EMAIL_ADDRESS": "me@fastmail.com"}, "caldav.fastmail.com", 443),
            ({"EMAIL_ADDRESS": "me@t-online.de", "CALENDAR": "on"}, "spica.t-online.de", 443),
            ({"EMAIL_ADDRESS": "me@freenet.de"}, "dav.freenet.de", 443),
            ({"EMAIL_ADDRESS": "me@mail.de"}, "kalender.mail.de", 443),
            ({"EMAIL_ADDRESS": "me@own-domain.example", "PROVIDER": "STRATO", "CALENDAR": "on"},
             "dav.webmail.strato.de", 443),
        ):
            with self.subTest(host=host):
                self.proxy.asked.clear()
                fake = self.calendar_server(host, port)
                fake.password = settings.get("CALENDAR_PASSWORD", "mailbox-password")
                result, error = call("list_calendars", {"PASSWORD": "mailbox-password", **settings})
                self.assertEqual(error, "")
                self.assertEqual(sorted(entry["name"] for entry in result["calendars"]), ["Familie", "Mein Kalender"])
                self.assertEqual(set(self.proxy.asked), {(host, port)})
                self.assertEqual(
                    {user for user, _ in fake.sign_ins}, {settings["EMAIL_ADDRESS"]},
                )

    def test_gmx_is_found_at_the_address_gmx_documents_when_it_does_not_say_where_the_calendars_are(self):
        # GMX documents https://caldav.gmx.net/begenda/dav/<address>/calendar/
        # for the first calendar; what its server answers elsewhere is not
        # documented.  Both ways lead to the calendars.
        config = {"EMAIL_ADDRESS": "me@gmx.de", "PASSWORD": "mailbox-password", "CALENDAR_PASSWORD": "app-password"}
        fake = self.calendar_server("caldav.gmx.net", discovery="folder", home="/begenda/dav/me@gmx.de/")
        fake.password = "app-password"
        result, error = call("list_calendars", config)
        self.assertEqual(error, "")
        self.assertEqual(sorted(entry["name"] for entry in result["calendars"]), ["Familie", "Mein Kalender"])

        only_the_calendar = self.calendar_server("caldav.gmx.net", discovery="calendar", home="/begenda/dav/me@gmx.de/")
        result, error = call("list_calendars", config)
        self.assertEqual(error, "")
        self.assertEqual([entry["name"] for entry in result["calendars"]], ["Mein Kalender"])
        self.assertTrue(only_the_calendar.requests)

    def test_a_calendar_selu_does_not_let_the_skill_reach_is_said_with_where_to_allow_it(self):
        config = {
            "EMAIL_ADDRESS": "me@own-domain.example", "PASSWORD": "x", "PROVIDER": "IONOS",
            "CALDAV_URL": "https://dav.example.org/caldav/",
        }
        _, error = call("list_calendars", config)
        self.assertTrue(error.startswith(
            "host_not_allowed: Selu does not let this skill reach dav.example.org:443. A server of one's own "
            "has to be allowed first: an administrator opens System → Skills → Mail & Calendar → "
            "'Advanced: addresses this skill may reach' and adds dav.example.org."
        ), error)

    def test_a_provider_s_calendar_that_does_not_answer(self):
        self.proxy.allowed = {("caldav.gmx.net", 443)}
        _, error = call("list_calendars", {"EMAIL_ADDRESS": "me@gmx.de", "PASSWORD": "x", "CALENDAR": "on"})
        self.assertEqual(error, "calendar_unavailable: The GMX calendar server could not be reached. Try again later.")

    def test_a_certificate_that_does_not_hold_ends_it_without_the_password(self):
        fake = self.calendar_server("caldav.gmx.net")
        with mock.patch.dict(os.environ, {"REQUESTS_CA_BUNDLE": ""}):
            _, error = call("list_calendars", {"EMAIL_ADDRESS": "me@gmx.de", "PASSWORD": "x", "CALENDAR": "on"})
        self.assertTrue(error.startswith(
            "certificate_not_trusted: The certificate of caldav.gmx.net could not be verified"
        ), error)
        self.assertEqual(fake.sign_ins, [])


if __name__ == "__main__":
    unittest.main()

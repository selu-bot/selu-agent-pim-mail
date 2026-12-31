"""Which servers a person's mailbox and calendar are at.

A person enters their address and password; the provider follows from the
address (`name@gmx.de`) or from what they typed under "Provider", and with
it the servers, the ports, how the connection is encrypted, where the
calendar is, and what has to be done at the provider before a program is
let in.  Someone with a server of their own enters it instead.

Everything here comes from the settings of one person (`config_json`):
two people on one Selu can be at two providers.

The presets were taken from each provider's own help pages on 31 Dec 2026;
`source` names the page.  None of them was tried against a real mailbox.
"""

import re
import urllib.parse
from dataclasses import dataclass
from typing import Optional

import net

CUSTOM = "custom"


class SettingsError(Exception):
    """What a person entered does not say where their mailbox is."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Provider:
    key: str
    # As the provider writes its own name.
    name: str
    # Addresses that end in one of these are at this provider.
    domains: tuple[str, ...]
    # What else a person may type under "Provider".
    aliases: tuple[str, ...]
    # host:port.  IMAP is TLS from the first byte unless the port is 143;
    # SMTP is TLS from the first byte on 465 and STARTTLS on any other port.
    imap: str
    smtp: str
    # Where the calendar is (CalDAV); "" when the provider has none that a
    # program can reach.  {email}, {local} and {domain} stand for the
    # person's address and its two halves.
    caldav: str
    # What the person has to do at the provider before a program is let
    # in: where access is switched on, where an app password is made.
    setup_en: str
    setup_de: str
    # What the calendar wants when it refuses the sign-in.
    calendar_setup_en: str = ""
    calendar_setup_de: str = ""
    # False: the calendar needs something from the person first (a password
    # of its own, a switch at the provider), or only some mailboxes have
    # one.  It is then used only when the person switches it on or enters a
    # calendar password.
    calendar_by_default: bool = True
    # Why there is no calendar, when there is none.
    no_calendar_en: str = ""
    # The address the provider documents for the person's first calendar,
    # where it documents one: asked when the address above does not say
    # where the calendars are.
    calendar_at: str = ""
    # The provider's own pages these details are from.
    source: tuple[str, ...] = ()


FASTMAIL_DOMAINS = (
    # https://www.fastmail.com/help/articles/6239365719055/what-domains-can-i-use-with-fastmail/
    "123mail.org", "150mail.com", "150ml.com", "16mail.com", "2-mail.com", "4email.net",
    "50mail.com", "airpost.net", "aliencamel.com", "allmail.net", "cluemail.com",
    "elitemail.org", "emailcorner.net", "emailengine.net", "emailengine.org",
    "emailgroups.net", "emailplus.org", "emailuser.net", "eml.cc", "f-m.fm",
    "fast-email.com", "fast-mail.org", "fastem.com", "fastemailer.com", "fastest.cc",
    "fastimap.com", "fastmail.ca", "fastmail.cn", "fastmail.com", "fastmail.com.au",
    "fastmail.fm", "fastmail.im", "fastmail.in", "fastmail.jp", "fastmail.mx",
    "fastmail.net", "fastmail.org", "fastmail.to", "fastmail.tw", "fastmailbox.net",
    "fastmessaging.com", "fea.st", "fmailbox.com", "fmgirl.com", "fmguy.com", "foobox.com",
    "foobox.net", "ftml.net", "hailmail.net", "imap-mail.com", "imap.cc", "imapmail.org",
    "immerbox.com", "immermail.com", "inoutbox.com", "internet-e-mail.com",
    "internet-mail.org", "internetemails.net", "internetmailing.net", "jetemail.net",
    "justemail.net", "letterboxes.org", "lifetimeaddress.com", "mail-central.com",
    "mail-page.com", "mailas.com", "mailbolt.com", "mailc.net", "mailcan.com",
    "mailforce.net", "mailhaven.com", "mailingaddress.org", "mailite.com", "mailmight.com",
    "mailnew.com", "mailsent.net", "mailservice.ms", "mailup.net", "mailworks.org",
    "mailzone.com", "ml1.net", "mm.st", "myfastmail.com", "mymacmail.com",
    "nospammail.net", "onepost.net", "ownmail.net", "penguinmail.com", "permanentmail.com",
    "petml.com", "pobox.com", "postinbox.com", "postpro.net", "proinbox.com",
    "promessage.com", "realemail.net", "reallyfast.biz", "reallyfast.info", "rushpost.com",
    "sent.as", "sent.at", "sent.com", "siemprebox.com", "siempremail.com", "speedpost.net",
    "speedymail.org", "ssl-mail.com", "swift-mail.com", "the-fastest.net",
    "the-quickest.com", "theinternetemail.com", "veribox.net", "veryfast.biz",
    "veryspeedy.net", "warpmail.net", "xsmail.com", "yepmail.net", "your-mail.com",
    "fastmail.co.uk", "fastmail.de", "fastmail.es", "fastmail.fr", "fastmail.nl",
    "fastmail.se", "fastmail.uk", "fmail.co.uk",
    "bestmail.us", "fastemail.us", "fastmail.us", "h-mail.us",
)


def _united_internet(name: str, site: str) -> dict:
    """GMX and WEB.DE are run by one company: the same settings pages, the
    same words, under two names."""
    return dict(
        setup_en=(
            f"At {name}, access by IMAP is switched off until the person switches it on, and "
            f"{name} switches it off again when it was not used for a longer time. In a browser "
            f"at {site} (it cannot be done in the {name} app): click the icon with your initials "
            "at the top → 'E-Mail-Einstellungen' → under 'E-Mail empfangen' choose 'POP3/IMAP' → "
            "set the switch under 'POP3-/IMAP-Abruf' to 'POP3- und IMAP-Zugriff erlauben'. "
            f"When two-step sign-in is on at {name}, or the Selu runs outside Europe, the USA "
            f"and Canada, {name} takes only an app password from a program: icon with your "
            "initials → 'Account verwalten' → 'Login & Sicherheit' → 'App-Passwörter (für "
            "externe Apps)' → 'Neues App-Passwort erstellen'; enter it as the password in this "
            f"skill's settings instead of the {name} password."
        ),
        setup_de=(
            f"Bei {name} ist der Zugriff per IMAP ausgeschaltet, bis man ihn einschaltet, und "
            f"{name} schaltet ihn wieder aus, wenn er längere Zeit nicht benutzt wurde. Im "
            f"Browser auf {site} (in der {name} App geht es nicht): oben auf das Symbol mit den "
            "eigenen Initialen klicken → „E-Mail-Einstellungen“ → unter „E-Mail empfangen“ den "
            "Punkt „POP3/IMAP“ wählen → den Schieberegler unter „POP3-/IMAP-Abruf“ auf „POP3- "
            f"und IMAP-Zugriff erlauben“ stellen. Ist bei {name} die Zwei-Faktor-Anmeldung "
            "eingeschaltet oder läuft das Selu außerhalb von Europa, den USA und Kanada, nimmt "
            f"{name} von einem Programm nur ein App-Passwort: Symbol mit den Initialen → "
            "„Account verwalten“ → „Login & Sicherheit“ → „App-Passwörter (für externe Apps)“ → "
            "„Neues App-Passwort erstellen“; dieses in den Einstellungen dieses Skills als "
            f"Passwort eintragen, nicht das {name} Passwort."
        ),
        # The calendar wants a step of its own first, so it is not tried
        # with the mailbox's password behind the person's back.
        calendar_by_default=False,
        no_calendar_en=(
            f"{name}'s own instructions have a program sign in to the calendar with an app "
            f"password: in a browser at {site} click the icon with your initials → 'Account "
            "verwalten' → 'Login & Sicherheit' → 'App-Passwörter (für externe Apps)' → 'Neues "
            "App-Passwort erstellen'. Enter it under 'Calendar password' in this skill's "
            f"settings and the calendar is connected. {name} says that mail then needs an app "
            "password of its own, entered as the password. To try the calendar with the "
            "mailbox's password instead, enter on under 'Calendar'."
        ),
        calendar_setup_en=(
            f"{name}'s own instructions have a program sign in to the calendar with an app "
            f"password: in a browser at {site} click the icon with your initials → 'Account "
            "verwalten' → 'Login & Sicherheit' → 'App-Passwörter (für externe Apps)' → 'Neues "
            "App-Passwort erstellen', and enter it under 'Calendar password' in this skill's "
            f"settings. {name} says that mail then needs an app password of its own, entered "
            "as the password."
        ),
        calendar_setup_de=(
            f"Nach der Anleitung von {name} meldet sich ein Programm am Kalender mit einem "
            f"App-Passwort an: im Browser auf {site} auf das Symbol mit den Initialen klicken → "
            "„Account verwalten“ → „Login & Sicherheit“ → „App-Passwörter (für externe Apps)“ → "
            "„Neues App-Passwort erstellen“, und es in den Einstellungen dieses Skills unter "
            f"„Kalender-Passwort“ eintragen. Laut {name} brauchen die E-Mails danach ein eigenes "
            "App-Passwort, das als Passwort eingetragen wird."
        ),
    )


PRESETS: tuple[Provider, ...] = (
    Provider(
        key="gmx",
        name="GMX",
        # gmx.de, gmx.net and mein.gmx are named by GMX.  For gmx.at and
        # gmx.ch GMX names no servers of their own: their help is the
        # German help, which knows one set of servers.
        domains=("gmx.de", "gmx.net", "gmx.at", "gmx.ch", "mein.gmx"),
        aliases=("GMX.de", "GMX.net", "GMX FreeMail", "GMX Mail"),
        imap="imap.gmx.net:993",
        smtp="mail.gmx.net:587",
        caldav="https://caldav.gmx.net/",
        calendar_at="https://caldav.gmx.net/begenda/dav/{email}/calendar/",
        source=(
            "https://hilfe.gmx.net/pop-imap/imap/imap-serverdaten.html",
            "https://hilfe.gmx.net/pop-imap/einschalten.html",
            "https://hilfe.gmx.net/sicherheit/2fa/anwendungsspezifisches-passwort.html",
            "https://hilfe.gmx.net/kalender/synchronisieren/thunderbird.html",
        ),
        **_united_internet("GMX", "www.gmx.net"),
    ),
    Provider(
        key="gmx-com",
        name="GMX.com",
        # The international GMX has servers of its own.
        domains=("gmx.com", "gmx.us", "gmx.co.uk", "gmx.ca"),
        aliases=("GMX international", "GMX US", "GMX UK", "gmx.com mail"),
        imap="imap.gmx.com:993",
        smtp="mail.gmx.com:587",
        caldav="https://caldav.gmx.com/",
        calendar_at="https://caldav.gmx.com/begenda/dav/{email}/calendar/",
        setup_en=(
            "At GMX.com, access by IMAP is switched off until the person switches it on, and "
            "GMX switches it off again when it was not used for a longer time. In a browser at "
            "gmx.com: in the Email tab click 'Settings' → 'POP3 & IMAP' → tick 'Enable access "
            "to this account via POP3 and IMAP' → 'Save'. With two-step sign-in on, use an "
            "application-specific password: profile icon at the top right → 'Security Options' "
            "→ 'Manage application-specific passwords' → 'Create new application-specific "
            "password', and enter it as the password in this skill's settings. An address that "
            "ends in gmx.com but belongs to a mailbox opened at the German GMX (gmx.net) is "
            "reached by entering GMX under 'Provider'."
        ),
        setup_de=(
            "Bei GMX.com ist der Zugriff per IMAP ausgeschaltet, bis man ihn einschaltet, und "
            "GMX schaltet ihn wieder aus, wenn er längere Zeit nicht benutzt wurde. Im Browser "
            "auf gmx.com: im Reiter „Email“ auf „Settings“ klicken → „POP3 & IMAP“ → „Enable "
            "access to this account via POP3 and IMAP“ ankreuzen → „Save“. Mit eingeschalteter "
            "Zwei-Faktor-Anmeldung ein anwendungsspezifisches Passwort verwenden: Profilsymbol "
            "oben rechts → „Security Options“ → „Manage application-specific passwords“ → "
            "„Create new application-specific password“, und es in den Einstellungen dieses "
            "Skills als Passwort eintragen. Eine Adresse, die auf gmx.com endet, aber zu einem "
            "Postfach beim deutschen GMX (gmx.net) gehört, erreicht man, indem man unter "
            "„Anbieter“ GMX einträgt."
        ),
        calendar_by_default=False,
        no_calendar_en=(
            "GMX.com's own instructions have a program sign in to the calendar with an "
            "application-specific password: profile icon at the top right → 'Security Options' "
            "→ 'Manage application-specific passwords' → 'Create new application-specific "
            "password'. Enter it under 'Calendar password' in this skill's settings and the "
            "calendar is connected. GMX says that mail then needs an application-specific "
            "password of its own, entered as the password. To try the calendar with the "
            "mailbox's password instead, enter on under 'Calendar'."
        ),
        calendar_setup_en=(
            "GMX.com's own instructions have a program sign in to the calendar with an "
            "application-specific password: profile icon at the top right → 'Security Options' "
            "→ 'Manage application-specific passwords' → 'Create new application-specific "
            "password'; enter it under 'Calendar password' in this skill's settings. GMX says "
            "that mail then needs an application-specific password of its own."
        ),
        calendar_setup_de=(
            "Nach der Anleitung von GMX.com meldet sich ein Programm am Kalender mit einem "
            "anwendungsspezifischen Passwort an: Profilsymbol oben rechts → „Security Options“ "
            "→ „Manage application-specific passwords“ → „Create new application-specific "
            "password“; es in den Einstellungen dieses Skills unter „Kalender-Passwort“ "
            "eintragen. Laut GMX brauchen die E-Mails danach ein eigenes."
        ),
        source=(
            "https://support.gmx.com/pop-imap/imap/server.html",
            "https://support.gmx.com/pop-imap/toggle.html",
            "https://support.gmx.com/security/2fa/application-specific-passwords.html",
            "https://support.gmx.com/organizer/synchronizing/synchronizing-thunderbird.html",
        ),
    ),
    Provider(
        key="web-de",
        name="WEB.DE",
        domains=("web.de",),
        aliases=("WEB.DE FreeMail", "WEB.DE Mail", "webde"),
        imap="imap.web.de:993",
        smtp="smtp.web.de:587",
        caldav="https://caldav.web.de/",
        calendar_at="https://caldav.web.de/begenda/dav/{email}/calendar/",
        source=(
            "https://hilfe.web.de/pop-imap/imap/imap-serverdaten.html",
            "https://hilfe.web.de/pop-imap/einschalten.html",
            "https://hilfe.web.de/sicherheit/2fa/anwendungsspezifisches-passwort.html",
            "https://hilfe.web.de/kalender/synchronisieren/thunderbird.html",
        ),
        **_united_internet("WEB.DE", "www.web.de"),
    ),
    Provider(
        key="posteo",
        name="Posteo",
        # Posteo's own DNS: each of these has its mail at posteo.de.
        domains=("posteo.de", "posteo.net", "posteo.org", "posteo.eu", "posteo.at", "posteo.ch"),
        aliases=("Posteo.de",),
        # From the records Posteo publishes for mail programs (DNS SRV):
        # _imaps, _submissions and _caldavs of posteo.de.
        imap="posteo.de:993",
        smtp="posteo.de:465",
        caldav="https://posteo.de:8443/",
        setup_en=(
            "Posteo takes the whole Posteo address and the Posteo password. If the sign-in is "
            "refused although both are right, look in Posteo's settings in a browser whether "
            "access for mail programs (IMAP) is blocked for the mailbox, and allow it there."
        ),
        setup_de=(
            "Posteo nimmt die ganze Posteo-Adresse und das Posteo-Passwort. Wird die Anmeldung "
            "abgelehnt, obwohl beides stimmt, in den Einstellungen von Posteo im Browser "
            "nachsehen, ob der Zugriff für E-Mail-Programme (IMAP) für das Postfach gesperrt "
            "ist, und ihn dort erlauben."
        ),
        source=(
            "DNS: _imaps._tcp.posteo.de, _submissions._tcp.posteo.de, _caldavs._tcp.posteo.de",
        ),
    ),
    Provider(
        key="mailbox-org",
        name="mailbox.org",
        domains=("mailbox.org",),
        aliases=("mailbox", "mailbox org"),
        imap="imap.mailbox.org:993",
        smtp="smtp.mailbox.org:465",
        caldav="https://dav.mailbox.org/",
        setup_en=(
            "mailbox.org takes the main address of the mailbox (not an alias) and the password. "
            "Once two-step sign-in is on at mailbox.org, the normal password no longer works in "
            "a program: in a browser open 'All settings' → 'Security' → 'Email app-passwords', "
            "tick IMAP and SMTP, click 'Generate password', and enter that as the password in "
            "this skill's settings. A mailbox whose address is on a domain of one's own is "
            "reached by entering mailbox.org under 'Provider'."
        ),
        setup_de=(
            "mailbox.org nimmt die Hauptadresse des Postfachs (keinen Alias) und das Passwort. "
            "Sobald bei mailbox.org die Zwei-Faktor-Anmeldung eingeschaltet ist, gilt das "
            "normale Passwort in einem Programm nicht mehr: im Browser „Alle Einstellungen“ → "
            "„Sicherheit“ → „E-Mail-App-Passwörter“ öffnen, IMAP und SMTP ankreuzen, auf "
            "„Passwort generieren“ klicken und dieses in den Einstellungen dieses Skills als "
            "Passwort eintragen. Ein Postfach, dessen Adresse auf einer eigenen Domain liegt, "
            "erreicht man, indem man unter „Anbieter“ mailbox.org einträgt."
        ),
        calendar_setup_en=(
            "With two-step sign-in on, the mailbox.org calendar wants a password of its own: "
            "in a browser open 'All settings' → 'Security' → 'Application passwords', choose "
            "'Calendar and address book client (CalDAV/CardDAV)', click 'Add new password', "
            "and enter it under 'Calendar password' in this skill's settings."
        ),
        calendar_setup_de=(
            "Mit eingeschalteter Zwei-Faktor-Anmeldung will der Kalender von mailbox.org ein "
            "eigenes Passwort: im Browser „Alle Einstellungen“ → „Sicherheit“ → "
            "„Applikationspasswörter“ öffnen, „Kalender- und Adressbuch-Client "
            "(CalDAV/CardDAV)“ wählen, auf „Neues Passwort hinzufügen“ klicken und es in den "
            "Einstellungen dieses Skills unter „Kalender-Passwort“ eintragen."
        ),
        source=("https://kb.mailbox.org/",),
    ),
    Provider(
        key="fastmail",
        name="Fastmail",
        domains=FASTMAIL_DOMAINS,
        aliases=("Fastmail.com", "FastMail.fm"),
        imap="imap.fastmail.com:993",
        smtp="smtp.fastmail.com:465",
        caldav="https://caldav.fastmail.com/",
        setup_en=(
            "Fastmail never takes the normal password from a program, only an app password: in "
            "a browser open Settings → 'Privacy & Security' → 'Connected apps & API tokens' → "
            "'Manage app passwords and access' → 'New app password', leave the access at "
            "'Mail, Contacts & Calendars', click 'Generate password', and enter that as the "
            "password in this skill's settings. The address has to be the one the account was "
            "opened with, not an alias. Basic plans cannot be reached by a program at all. A "
            "mailbox whose address is on a domain of one's own is reached by entering Fastmail "
            "under 'Provider'."
        ),
        setup_de=(
            "Fastmail nimmt von einem Programm nie das normale Passwort, nur ein App-Passwort: "
            "im Browser Settings → „Privacy & Security“ → „Connected apps & API tokens“ → "
            "„Manage app passwords and access“ → „New app password“ öffnen, den Zugriff auf "
            "„Mail, Contacts & Calendars“ lassen, auf „Generate password“ klicken und dieses in "
            "den Einstellungen dieses Skills als Passwort eintragen. Die Adresse muss die sein, "
            "mit der das Konto eröffnet wurde, kein Alias. Basic-Tarife sind für ein Programm "
            "gar nicht erreichbar. Ein Postfach, dessen Adresse auf einer eigenen Domain liegt, "
            "erreicht man, indem man unter „Anbieter“ Fastmail einträgt."
        ),
        calendar_setup_en=(
            "The Fastmail calendar takes the same app password as mail, as long as its access "
            "is 'Mail, Contacts & Calendars'; one made for mail only does not open the calendar."
        ),
        calendar_setup_de=(
            "Der Kalender von Fastmail nimmt dasselbe App-Passwort wie die E-Mails, solange "
            "dessen Zugriff „Mail, Contacts & Calendars“ ist; eines nur für Mail öffnet den "
            "Kalender nicht."
        ),
        source=(
            "https://www.fastmail.com/help/articles/360058752854/app-passwords/",
            "https://www.fastmail.com/help/articles/6239365719055/what-domains-can-i-use-with-fastmail/",
        ),
    ),
    Provider(
        key="t-online",
        name="T-Online",
        domains=("t-online.de", "magenta.de"),
        aliases=("Telekom", "Telekom Mail", "Telekom E-Mail", "Magenta", "tonline"),
        imap="secureimap.t-online.de:993",
        smtp="securesmtp.t-online.de:465",
        caldav="https://spica.t-online.de/",
        # The calendar only answers a program after it was switched on at
        # Telekom, so it is not tried before the person says so.
        calendar_by_default=False,
        no_calendar_en=(
            "At Telekom the calendar only lets a program in after it was switched on there: in "
            "the E-Mail Center in a browser open the settings → 'Verknüpfung mit anderen "
            "Diensten' → 'Sync-Plus' and switch on 'CalDAV-/CardDAV-Zugang'. After that, enter "
            "on under 'Calendar' in this skill's settings."
        ),
        setup_en=(
            "Telekom does not take the Telekom Login password from a program: it wants a "
            "separate 'Passwort für E-Mail-Programme'. In a browser open "
            "telekom.de/kennwort-setzen, sign in with the Telekom Login, click 'Passwort "
            "anlegen' (or 'Ändern') and save a password of 12 to 64 characters; in the E-Mail "
            "Center it is under the gear wheel → 'Alle Einstellungen anzeigen' → 'Passwörter' → "
            "'Passwort für E-Mail-Programme'. Enter that as the password in this skill's "
            "settings. If reading works and sending is refused, Telekom is blocking sending "
            "from an internet connection it does not know; its help page 'Versand blockiert' "
            "has the link to release it ('IP-Adresse freischalten')."
        ),
        setup_de=(
            "Die Telekom nimmt von einem Programm nicht das Passwort des Telekom Logins: sie "
            "will ein eigenes „Passwort für E-Mail-Programme“. Im Browser "
            "telekom.de/kennwort-setzen öffnen, mit dem Telekom Login anmelden, auf „Passwort "
            "anlegen“ (oder „Ändern“) klicken und ein Passwort mit 12 bis 64 Zeichen speichern; "
            "im E-Mail Center steht es unter dem Zahnrad → „Alle Einstellungen anzeigen“ → "
            "„Passwörter“ → „Passwort für E-Mail-Programme“. Dieses in den Einstellungen dieses "
            "Skills als Passwort eintragen. Klappt das Lesen und wird das Senden abgelehnt, "
            "sperrt die Telekom den Versand von einem Internetanschluss, den sie nicht kennt; "
            "auf ihrer Hilfeseite „Versand blockiert“ steht der Link zum Freischalten "
            "(„IP-Adresse freischalten“)."
        ),
        calendar_setup_en=(
            "The Telekom calendar takes the address and the 'Passwort für E-Mail-Programme', "
            "and only after 'CalDAV-/CardDAV-Zugang' was switched on in the E-Mail Center "
            "(settings → 'Verknüpfung mit anderen Diensten' → 'Sync-Plus')."
        ),
        calendar_setup_de=(
            "Der Kalender der Telekom nimmt die Adresse und das „Passwort für "
            "E-Mail-Programme“, und erst, nachdem im E-Mail Center der „CalDAV-/CardDAV-Zugang“ "
            "eingeschaltet wurde (Einstellungen → „Verknüpfung mit anderen Diensten“ → "
            "„Sync-Plus“)."
        ),
        source=(
            "https://www.telekom.de/hilfe/apps-dienste/e-mail/posteingang-postausgang-server",
            "https://www.telekom.de/hilfe/apps-dienste/e-mail/app-programm-passwort",
            "https://www.telekom.de/hilfe/sync-plus",
        ),
    ),
    Provider(
        key="freenet",
        name="freenet",
        domains=("freenet.de",),
        aliases=("freenet Mail", "freenetmail", "freenet.de Mail"),
        imap="mx.freenet.de:993",
        smtp="mx.freenet.de:587",
        caldav="https://dav.freenet.de/caldav/",
        setup_en=(
            "freenet lets a program in only after access was switched on in the mailbox: in a "
            "browser at mail.freenet.de click the gear wheel at the top right → under "
            "'POP3/IMAP/SMTP' choose 'Einrichtung POP3/IMAP' → tick 'POP3, IMAP und SMTP "
            "aktivieren' → 'Speichern'. The login is the whole address with the freenet Mail "
            "password. After three wrong sign-ins freenet locks the mailbox for 10 minutes."
        ),
        setup_de=(
            "freenet lässt ein Programm erst hinein, wenn der Zugriff im Postfach eingeschaltet "
            "wurde: im Browser auf mail.freenet.de oben rechts auf das Zahnrad klicken → unter "
            "„POP3/IMAP/SMTP“ den Punkt „Einrichtung POP3/IMAP“ wählen → „POP3, IMAP und SMTP "
            "aktivieren“ ankreuzen → „Speichern“. Angemeldet wird mit der ganzen Adresse und "
            "dem freenet Mail Passwort. Nach drei falschen Anmeldungen sperrt freenet das "
            "Postfach für 10 Minuten."
        ),
        source=(
            "https://kundenservice.freenet.de/faq/e-mail-client-mail/einstellungen-serverdaten-fuer-alle-e-mail-programme/",
            "https://kundenservice.freenet.de/faq/e-mail-client-mail/pop3-imap-und-smtp-aktivieren/",
            "https://kundenservice.freenet.de/faq/einstellungen-mail/freenet-kalender/",
        ),
    ),
    Provider(
        key="mail-de",
        name="mail.de",
        domains=("mail.de",),
        aliases=("mailde", "mail.de FreeMail"),
        imap="imap.mail.de:993",
        smtp="smtp.mail.de:465",
        caldav="https://kalender.mail.de/",
        setup_en=(
            "mail.de takes the address and the normal password. Each way in can be switched "
            "off per mailbox: in a browser click the gear wheel → 'Einstellungen' → 'Konto' → "
            "'Protokoll-Status' and see that IMAP and SMTP (and CalDAV for the calendar) are "
            "ticked. Whoever has set an individual login name ('individueller Loginname') at "
            "mail.de enters it under 'Login name' in this skill's settings."
        ),
        setup_de=(
            "mail.de nimmt die Adresse und das normale Passwort. Jeder Zugang lässt sich je "
            "Postfach abschalten: im Browser auf das Zahnrad klicken → „Einstellungen“ → "
            "„Konto“ → „Protokoll-Status“ und nachsehen, dass IMAP und SMTP (und CalDAV für "
            "den Kalender) angekreuzt sind. Wer bei mail.de einen individuellen Loginnamen "
            "eingerichtet hat, trägt ihn in den Einstellungen dieses Skills unter "
            "„Anmeldename“ ein."
        ),
        calendar_setup_en=(
            "The mail.de calendar takes the same login and password as mail, as long as CalDAV "
            "is ticked under gear wheel → 'Einstellungen' → 'Konto' → 'Protokoll-Status'."
        ),
        calendar_setup_de=(
            "Der Kalender von mail.de nimmt dieselbe Anmeldung wie die E-Mails, solange unter "
            "Zahnrad → „Einstellungen“ → „Konto“ → „Protokoll-Status“ CalDAV angekreuzt ist."
        ),
        source=(
            "https://mail.de/de/hilfe/nachrichten/externe_e-mail_clients/pop3-imap-smtp_einstellungen",
            "https://mail.de/de/hilfe/einstellungen/konto/protokoll-status",
            "https://mail.de/de/hilfe/kalender/externer_zugriff/mozilla_thunderbird",
        ),
    ),
    Provider(
        key="ionos",
        name="IONOS",
        # Mailboxes at IONOS are on the customer's own domain: the provider
        # has to be named.
        domains=(),
        aliases=("IONOS.de", "IONOS Deutschland", "IONOS Germany", "1&1", "1und1", "1&1 IONOS"),
        imap="imap.ionos.de:993",
        smtp="smtp.ionos.de:465",
        caldav="",
        no_calendar_en=(
            "IONOS has no calendar address that is the same for everyone. A Mail Business "
            "mailbox shows its own in Webmail (calendar → the three dots next to a calendar → "
            "'Eigenschaften'): enter that under 'Calendar address' in this skill's settings."
        ),
        setup_en=(
            "IONOS takes the whole address of the mailbox and its password. With two-step "
            "verification on at IONOS, a program needs an app password: in Webmail click your "
            "initials → 'Mein Konto' → 'Login & Sicherheit' → 'App-Passwort erstellen', and "
            "enter it as the password in this skill's settings. Contracts made at ionos.com or "
            "ionos.co.uk are reached by entering IONOS.com or IONOS UK under 'Provider'."
        ),
        setup_de=(
            "IONOS nimmt die ganze Adresse des Postfachs und sein Passwort. Ist bei IONOS die "
            "Zwei-Faktor-Anmeldung eingeschaltet, braucht ein Programm ein App-Passwort: im "
            "Webmail auf die eigenen Initialen klicken → „Mein Konto“ → „Login & Sicherheit“ → "
            "„App-Passwort erstellen“, und es in den Einstellungen dieses Skills als Passwort "
            "eintragen. Verträge von ionos.com oder ionos.co.uk erreicht man, indem man unter "
            "„Anbieter“ IONOS.com oder IONOS UK einträgt."
        ),
        source=(
            "https://www.ionos.de/hilfe/e-mail/allgemeine-themen/serverinformationen-fuer-imap-pop3-und-smtp/",
        ),
    ),
    Provider(
        key="ionos-com",
        name="IONOS.com",
        domains=(),
        aliases=("IONOS US", "IONOS USA", "ionos com"),
        imap="imap.ionos.com:993",
        smtp="smtp.ionos.com:465",
        caldav="",
        no_calendar_en=(
            "IONOS has no calendar address that is the same for everyone. A Mail Business "
            "mailbox shows its own in Webmail (calendar → the three dots next to a calendar → "
            "'Properties'): enter that under 'Calendar address' in this skill's settings."
        ),
        setup_en=(
            "IONOS takes the whole address of the mailbox and its password. With two-step "
            "verification on at IONOS, a program needs an app password: in Webmail click your "
            "initials → 'My Account' → 'Login & Security' → 'Create app password', and enter "
            "it as the password in this skill's settings."
        ),
        setup_de=(
            "IONOS nimmt die ganze Adresse des Postfachs und sein Passwort. Ist bei IONOS die "
            "Zwei-Faktor-Anmeldung eingeschaltet, braucht ein Programm ein App-Passwort: im "
            "Webmail auf die eigenen Initialen klicken → „My Account“ → „Login & Security“ → "
            "„Create app password“, und es in den Einstellungen dieses Skills als Passwort "
            "eintragen."
        ),
        source=(
            "https://www.ionos.com/help/email/general-topics/ionos-mail-server-details-for-imap-pop3-and-smtp/",
        ),
    ),
    Provider(
        key="ionos-uk",
        name="IONOS UK",
        domains=(),
        aliases=("IONOS.co.uk", "ionos co uk", "IONOS United Kingdom"),
        imap="imap.ionos.co.uk:993",
        smtp="smtp.ionos.co.uk:465",
        caldav="",
        no_calendar_en=(
            "IONOS has no calendar address that is the same for everyone. A Mail Business "
            "mailbox shows its own in Webmail (calendar → the three dots next to a calendar → "
            "'Properties'): enter that under 'Calendar address' in this skill's settings."
        ),
        setup_en=(
            "IONOS takes the whole address of the mailbox and its password. With two-step "
            "verification on at IONOS, a program needs an app password: in Webmail click your "
            "initials → 'My Account' → 'Login & Security' → 'Create app password', and enter "
            "it as the password in this skill's settings."
        ),
        setup_de=(
            "IONOS nimmt die ganze Adresse des Postfachs und sein Passwort. Ist bei IONOS die "
            "Zwei-Faktor-Anmeldung eingeschaltet, braucht ein Programm ein App-Passwort: im "
            "Webmail auf die eigenen Initialen klicken → „My Account“ → „Login & Security“ → "
            "„Create app password“, und es in den Einstellungen dieses Skills als Passwort "
            "eintragen."
        ),
        source=(
            "https://www.ionos.co.uk/help/email/general-topics/ionos-mail-server-details-for-imap-pop3-and-smtp/",
        ),
    ),
    Provider(
        key="strato",
        name="STRATO",
        # Mailboxes at STRATO are on the customer's own domain.
        domains=(),
        aliases=("Strato.de", "STRATO Mail"),
        imap="imap.strato.de:993",
        smtp="smtp.strato.de:465",
        caldav="https://dav.webmail.strato.de/",
        # Only some mailboxes (Business, Premium) have a calendar.
        calendar_by_default=False,
        no_calendar_en=(
            "At STRATO only some mailboxes have a calendar a program can reach. If this one "
            "has, enter on under 'Calendar' in this skill's settings; a calendar address that "
            "STRATO's Webmail shows for the mailbox can be entered under 'Calendar address'."
        ),
        setup_en=(
            "STRATO takes the whole address of the mailbox and the password that was set for "
            "the mailbox in the STRATO customer login. STRATO documents no app passwords and "
            "no switch for IMAP."
        ),
        setup_de=(
            "STRATO nimmt die ganze Adresse des Postfachs und das Passwort, das im STRATO "
            "Kunden-Login für das Postfach vergeben wurde. STRATO beschreibt weder "
            "App-Passwörter noch einen Schalter für IMAP."
        ),
        source=("https://www.strato.de/faq/",),
    ),
)


# Providers that let a program in only through a sign-in on their own pages
# (OAuth), which this skill does not do: said by name instead of guessed at.
NOT_POSSIBLE = {
    **dict.fromkeys(
        ("gmail.com", "googlemail.com"),
        "Gmail is not possible with this skill: Google wants a sign-in at Google instead of "
        "the mailbox's password. Selu has a skill of its own for Gmail.",
    ),
    **dict.fromkeys(
        ("outlook.com", "outlook.de", "hotmail.com", "hotmail.de", "live.com", "live.de", "msn.com"),
        "Outlook.com is not possible with this skill: Microsoft lets a program in only "
        "through a sign-in at Microsoft, not with the mailbox's password.",
    ),
}


@dataclass(frozen=True)
class Account:
    """One person's mailbox as the tools use it."""

    email: str
    # What the servers are told as the user name.
    login: str
    password: str
    # "gmx", …, or "custom".
    provider_key: str
    # How the provider is called in a sentence: "GMX", "The mail server".
    provider: str
    imap_host: str
    imap_port: int
    imap_security: str
    smtp_host: str
    smtp_port: int
    smtp_security: str
    # "" when no calendar is connected; `no_calendar` then says why.
    caldav_url: str
    no_calendar: str
    # The provider's documented address of the first calendar, or "".
    calendar_at: str
    # The calendar's own password where it has one, else the mailbox's.
    calendar_password: str
    # The calendar address is one the person entered.
    own_calendar: bool
    calendar_setup_en: str
    calendar_setup_de: str
    default_calendar: str
    # What has to be done at the provider before it works.
    setup_en: str
    setup_de: str

    @property
    def custom(self) -> bool:
        return self.provider_key == CUSTOM


GENERIC_SETUP_EN = (
    "Many providers let a program in only after access by IMAP was switched on in the "
    "mailbox's settings in a browser, and take only an app-specific password once "
    "two-step sign-in is on."
)
GENERIC_SETUP_DE = (
    "Viele Anbieter lassen ein Programm erst hinein, wenn der Zugriff per IMAP in den "
    "Einstellungen des Postfachs im Browser eingeschaltet wurde, und nehmen nur ein "
    "anwendungsspezifisches Passwort, sobald die Anmeldung in zwei Schritten aktiv ist."
)
SWITCHED_OFF = "The calendar is switched off in this skill's settings ('Calendar' is set to off)."
NO_OWN_CALENDAR = (
    "No calendar address is entered in this skill's settings ('Calendar address')."
)
GENERIC_CALENDAR_SETUP_EN = (
    "Check the password; a calendar that wants a password of its own gets it under "
    "'Calendar password' in this skill's settings."
)
GENERIC_CALENDAR_SETUP_DE = (
    "Prüfe das Passwort; ein Kalender, der ein eigenes Passwort verlangt, bekommt es unter "
    "„Kalender-Passwort“ in den Einstellungen dieses Skills."
)

_OFF = ("off", "aus", "no", "nein", "false", "0", "none", "kein", "keiner", "ohne")
_ON = ("on", "an", "ein", "yes", "ja", "true", "1")
_CUSTOM_WORDS = (
    "custom", "own", "own server", "own servers", "other", "eigener", "eigene",
    "eigener server", "eigene server", "andere", "anderer", "sonstige", "sonstiger",
)


def _key(value: str) -> str:
    """A provider's name as it may be typed: case, spaces and the little
    signs in "WEB.DE", "T-Online" or "1&1" do not matter."""
    return re.sub(r"[^a-z0-9]", "", value.lower())


def by_name(name: str) -> Optional[Provider]:
    wanted = _key(name)
    if not wanted:
        return None
    for preset in PRESETS:
        names = (preset.key, preset.name, *preset.aliases, *preset.domains)
        if wanted in {_key(candidate) for candidate in names}:
            return preset
    return None


def by_domain(domain: str) -> Optional[Provider]:
    domain = domain.lower().strip(".")
    for preset in PRESETS:
        if domain in preset.domains:
            return preset
    return None


def known_names() -> str:
    return ", ".join(preset.name for preset in PRESETS)


def text(config: dict, name: str) -> str:
    """A setting as text; one that was left empty is no setting."""
    value = config.get(name)
    if value is None or isinstance(value, (dict, list)):
        return ""
    return str(value).strip()


def parse_server(field: str, value: str, default_port: int) -> tuple[str, int]:
    """`host` or `host:port` as a person types it."""
    raw = value.strip()
    # Someone pasted an address with a scheme: only the server is meant.
    raw = re.sub(r"^[a-z][a-z0-9+.-]*://", "", raw, flags=re.IGNORECASE).split("/")[0]
    host, _, port = raw.partition(":")
    host = host.strip().lower().rstrip(".")
    if not host or not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", host):
        raise SettingsError(
            "invalid_settings",
            f"'{field}' in this skill's settings is not a server name. "
            "Enter it like mail.example.org or mail.example.org:993.",
        )
    if not port.strip():
        return host, default_port
    if not port.strip().isdigit() or not 0 < int(port) < 65536:
        raise SettingsError(
            "invalid_settings",
            f"The port in '{field}' in this skill's settings is not a number between 1 and 65535.",
        )
    return host, int(port)


def parse_caldav(value: str) -> str:
    """A calendar address as a person types it."""
    raw = value.strip()
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urllib.parse.urlsplit(raw)
    local = parsed.hostname in ("127.0.0.1", "localhost", "::1")
    if not parsed.hostname or parsed.scheme not in ("https", "http") or (parsed.scheme == "http" and not local):
        raise SettingsError(
            "invalid_settings",
            "'Calendar address' in this skill's settings must be an address that starts with "
            "https://, like https://dav.example.org/. The password is never sent unencrypted.",
        )
    return raw


def imap_security(port: int) -> str:
    return net.STARTTLS if port == 143 else net.TLS


def smtp_security(port: int) -> str:
    return net.TLS if port == 465 else net.STARTTLS


def calendar_switch(config: dict) -> Optional[bool]:
    """What the person set for the calendar: on, off, or nothing (None)."""
    value = text(config, "CALENDAR").lower()
    if not value:
        return None
    if value in _OFF:
        return False
    if value in _ON:
        return True
    raise SettingsError(
        "invalid_settings",
        "'Calendar' in this skill's settings takes on or off.",
    )


def resolve(config: dict) -> Account:
    """The account a person's settings describe, or what is wrong with them."""
    email = text(config, "EMAIL_ADDRESS")
    password = text(config, "PASSWORD")
    if not email and not password:
        raise SettingsError(
            "missing_credentials",
            "The email address and the password are missing in this skill's settings.",
        )
    if not email:
        raise SettingsError(
            "missing_credentials", "The email address is missing in this skill's settings."
        )
    if not password:
        raise SettingsError(
            "missing_credentials", "The password is missing in this skill's settings."
        )
    local, at, domain = email.rpartition("@")
    if not at or not local or "." not in domain or any(char.isspace() for char in email):
        raise SettingsError(
            "invalid_settings",
            "The email address in this skill's settings is not a whole address like name@example.org.",
        )
    domain = domain.lower()

    own_imap = text(config, "IMAP_SERVER")
    own_smtp = text(config, "SMTP_SERVER")
    own_caldav = text(config, "CALDAV_URL")
    named = text(config, "PROVIDER")

    preset: Optional[Provider] = None
    if named and _key(named) in {_key(word) for word in _CUSTOM_WORDS}:
        preset = None
    elif named:
        preset = by_name(named)
        if preset is None:
            raise SettingsError(
                "unknown_provider",
                f"The provider '{' '.join(named.split())[:60]}' in this skill's settings is not one "
                f"it knows. It knows: {known_names()}. Enter one of these names, leave the field "
                "empty when the address ends in the provider's own name (like name@gmx.de), or "
                "enter custom and the servers of the mailbox under 'Own server'.",
            )
    else:
        preset = by_domain(domain)

    if preset is None and not own_imap:
        if named:
            raise SettingsError(
                "servers_missing",
                "The provider is set to custom, but 'Own server: incoming mail' is empty in this "
                "skill's settings. Enter the IMAP server of the mailbox there, like "
                "mail.example.org, and the server for outgoing mail below it.",
            )
        if domain in NOT_POSSIBLE:
            raise SettingsError("provider_not_possible", NOT_POSSIBLE[domain])
        raise SettingsError(
            "provider_required",
            f"Where the mailbox of an address at {domain} is, is not something this skill can "
            f"tell from the address. If it is at one of {known_names()}, enter that name under "
            "'Provider' in this skill's settings. If it is somewhere else, enter custom there "
            "and the servers under 'Own server'. Gmail and Outlook.com are not possible with "
            "this skill: they want a sign-in at Google or Microsoft instead of a password.",
        )

    imap = own_imap or (preset.imap if preset else "")
    smtp = own_smtp or (preset.smtp if preset else "")
    if not smtp:
        raise SettingsError(
            "servers_missing",
            "'Own server: outgoing mail' is empty in this skill's settings. Enter the SMTP "
            "server of the mailbox there, like mail.example.org or mail.example.org:465.",
        )
    imap_host, imap_port = parse_server("Own server: incoming mail", imap, 993)
    smtp_host, smtp_port = parse_server("Own server: outgoing mail", smtp, 587)

    caldav_url, no_calendar, calendar_at = "", "", ""
    switch = calendar_switch(config)
    if switch is False:
        no_calendar = SWITCHED_OFF
    elif own_caldav:
        caldav_url = parse_caldav(own_caldav)
    elif preset is not None and preset.caldav and (
        preset.calendar_by_default or switch or text(config, "CALENDAR_PASSWORD")
    ):
        caldav_url = _filled(preset.caldav, email)
        calendar_at = _filled(preset.calendar_at, email)
    elif preset is not None:
        no_calendar = preset.no_calendar_en or (
            f"{preset.name} has no calendar that a program like this one can reach."
        )
    else:
        no_calendar = NO_OWN_CALENDAR

    return Account(
        email=email,
        login=text(config, "LOGIN_NAME") or email,
        password=password,
        provider_key=preset.key if preset else CUSTOM,
        provider=preset.name if preset else "The mail server",
        imap_host=imap_host,
        imap_port=imap_port,
        imap_security=imap_security(imap_port),
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        smtp_security=smtp_security(smtp_port),
        caldav_url=caldav_url,
        no_calendar=no_calendar,
        calendar_at=calendar_at,
        calendar_password=text(config, "CALENDAR_PASSWORD") or password,
        own_calendar=bool(caldav_url and own_caldav),
        calendar_setup_en=(preset.calendar_setup_en if preset and not own_caldav else "") or GENERIC_CALENDAR_SETUP_EN,
        calendar_setup_de=(preset.calendar_setup_de if preset and not own_caldav else "") or GENERIC_CALENDAR_SETUP_DE,
        default_calendar=text(config, "DEFAULT_CALENDAR"),
        setup_en=preset.setup_en if preset else GENERIC_SETUP_EN,
        setup_de=preset.setup_de if preset else GENERIC_SETUP_DE,
    )


def _filled(address: str, email: str) -> str:
    """A preset's calendar address for one person."""
    local, _, domain = email.rpartition("@")
    return address.format(
        email=urllib.parse.quote(email, safe="@"),
        local=urllib.parse.quote(local, safe=""),
        domain=domain.lower(),
    )


def manifest_hosts() -> list[str]:
    """Every host:port a preset leads to: what the manifest has to allow."""
    hosts: list[str] = []
    for preset in PRESETS:
        entries = [preset.imap, preset.smtp]
        if preset.caldav:
            parsed = urllib.parse.urlsplit(preset.caldav.format(email="x", local="x", domain="x"))
            entries.append(f"{parsed.hostname}:{parsed.port or 443}")
        for entry in entries:
            if entry not in hosts:
                hosts.append(entry)
    return hosts

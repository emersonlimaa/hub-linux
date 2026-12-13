from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from http.cookies import SimpleCookie

log = logging.getLogger("mylinux")

APP_NAME = "MyLinux"
APP_VERSION = "2.2.651540.0"
LOGIN_SITE = "amazon.com"
DEFAULT_DOMAIN = "amazon.com.br"
API_USER_AGENT = f"AmazonWebView/Amazon Alexa/{APP_VERSION}/iOS/18.3.1/iPhone"
BROWSER_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
ALEXA_USER_AGENT = "AppleWebKit PitanguiBridge/2.2.595606.0-[HARDWARE=iPhone14_7][SOFTWARE=17.4.1][DEVICE=iPhone]"
DEVICE_TYPE = "A2IVLV5VM2W81"
DEVICE_SUFFIX = ("#" + DEVICE_TYPE).encode().hex()
COOKIES_MAX_AGE_S = 3 * 24 * 3600
CSRF_PAGES = ("/api/language", "/spa/index.html", "/templates/oobe/d-device-pick.handlebars", "/api/strings",
              "/api/devices-v2/device?cached=false")
TIMEOUT_S = 20
SIGN_IN_AGAIN = "A Amazon pediu para entrar de novo: abra Casa no MyLinux do PC e clique em Entrar de novo."


class AccountError(Exception):
    pass


@dataclass
class Response:
    status: int
    headers: list[tuple[str, str]]
    body: bytes

    def json(self):
        try:
            return json.loads(self.body.decode("utf-8") or "null")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def cookies(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for name, value in self.headers:
            if name.lower() == "set-cookie":
                found.update(parse_set_cookie(value))
        return found


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return None


_opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


def _where(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return parsed.netloc + parsed.path


def _timed_out(exc: BaseException) -> bool:
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    return isinstance(reason, TimeoutError)


def http(method: str, url: str, headers: dict[str, str], body: bytes | None = None) -> Response:
    attempts = 2 if method == "GET" else 1
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with _opener.open(request, timeout=TIMEOUT_S) as response:
                return Response(response.status, list(response.headers.items()), response.read())
        except urllib.error.HTTPError as exc:
            return Response(exc.code, list(exc.headers.items()) if exc.headers else [], exc.read() or b"")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            log.warning("alexa: %s %s got no answer (attempt %s): %r", method, _where(url), attempt, cause)
            if attempt < attempts:
                continue
            if _timed_out(exc):
                raise AccountError("A Amazon demorou para responder. Tente de novo.") from exc
            raise AccountError("Sem conexão com a Amazon. O PC está na internet?") from exc
    raise AssertionError("unreachable")


def parse_set_cookie(header: str) -> dict[str, str]:
    jar = SimpleCookie()
    try:
        jar.load(header)
    except Exception:  # noqa: BLE001
        name, _, rest = header.partition("=")
        return {name.strip(): rest.split(";", 1)[0].strip()} if name.strip() else {}
    return {name: morsel.value for name, morsel in jar.items()}


def cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{name}={value}" for name, value in cookies.items())


def unquote(value: str) -> str:
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value


def account_domain(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if "://" in text:
        text = urllib.parse.urlparse(text).netloc
    text = text.split("/", 1)[0].split(":", 1)[0]
    if text.startswith("www."):
        text = text[4:]
    parts = text.split(".")
    if parts[0] != "amazon" or not 2 <= len(parts) <= 3 or not all(p.isalpha() and 2 <= len(p) <= 3 for p in parts[1:]):
        return None
    return text


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


@dataclass(frozen=True)
class SignInStart:
    url: str
    device_id: str
    verifier: str


def new_device_id() -> str:
    return secrets.token_hex(16).upper().encode().hex() + DEVICE_SUFFIX


def start_sign_in(device_id: str | None = None, verifier: str | None = None) -> SignInStart:
    device_id = device_id or new_device_id()
    verifier = verifier or _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    query = {
        "openid.return_to": f"https://www.{LOGIN_SITE}/ap/maplanding",
        "openid.assoc_handle": "amzn_dp_project_dee_ios",
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "pageId": "amzn_dp_project_dee_ios",
        "accountStatusPolicy": "P1",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.mode": "checkid_setup",
        "openid.ns.oa2": f"http://www.{LOGIN_SITE}/ap/ext/oauth/2",
        "openid.oa2.client_id": f"device:{device_id}",
        "openid.ns.pape": "http://specs.openid.net/extensions/pape/1.0",
        "openid.oa2.response_type": "code",
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.pape.max_auth_age": "0",
        "openid.oa2.scope": "device_auth_access",
        "openid.oa2.code_challenge_method": "S256",
        "openid.oa2.code_challenge": challenge,
        "language": "pt_BR",
    }
    url = f"https://www.{LOGIN_SITE}/ap/signin?" + urllib.parse.urlencode(query)
    return SignInStart(url, device_id, verifier)


def code_from_url(url: str) -> str | None:
    parsed = urllib.parse.urlparse(url.strip())
    if "/ap/maplanding" not in parsed.path:
        return None
    code = urllib.parse.parse_qs(parsed.query).get("openid.oa2.authorization_code", [""])[0]
    return code or None


@dataclass
class Account:
    device_id: str = ""
    device_serial: str = ""
    refresh_token: str = ""
    domain: str = DEFAULT_DOMAIN
    host: str = ""
    cookies: dict[str, str] = field(default_factory=dict)
    csrf: str = ""
    cookies_at: float = 0.0
    name: str = ""
    linked_at: float = 0.0
    needs_sign_in: bool = False

    @property
    def is_linked(self) -> bool:
        return bool(self.refresh_token) and not self.needs_sign_in

    @property
    def api_host(self) -> str:
        return self.host or f"alexa.{self.domain}"

    @classmethod
    def from_dict(cls, data: object) -> Account:
        if not isinstance(data, dict):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        try:
            return cls(**known)
        except TypeError:
            return cls()

    def to_dict(self) -> dict:
        return asdict(self)


class Amazon:
    def __init__(self, send=http, clock=time.time) -> None:
        self._send = send
        self.clock = clock
        self._lock = threading.Lock()

    def send(self, method: str, url: str, headers: dict[str, str], body: bytes | None = None) -> Response:
        return self._send(method, url, headers, body)

    def register(self, start: SignInStart, code: str, sign_in_cookies: dict[str, str] | None = None) -> Account:
        sign_in_cookies = dict(sign_in_cookies or {})
        serial = secrets.token_hex(16)
        answer = self._send("POST", f"https://api.{LOGIN_SITE}/auth/register",
                            self._register_headers(sign_in_cookies),
                            json.dumps(self._register_body(start, code, sign_in_cookies, serial)).encode())
        data = answer.json() or {}
        success = (data.get("response") or {}).get("success") if isinstance(data, dict) else None
        tokens = (success or {}).get("tokens") or {}
        refresh = (tokens.get("bearer") or {}).get("refresh_token")
        if answer.status != 200 or not refresh:
            log.warning("alexa: registration refused (HTTP %s): %s", answer.status, answer.body[:300])
            raise AccountError("A Amazon não aceitou o login. Tente entrar de novo.")
        info = (success.get("extensions") or {}).get("customer_info") or {}
        site_cookies = {c["Name"]: unquote(c["Value"]) for c in tokens.get("website_cookies") or []
                        if isinstance(c, dict) and "Name" in c and "Value" in c}
        account = Account(device_id=start.device_id, device_serial=serial, refresh_token=refresh,
                          name=str(info.get("given_name") or info.get("name") or ""), linked_at=self.clock())
        account.domain = self._marketplace(site_cookies) or DEFAULT_DOMAIN
        try:
            self.renew(account)
        except AccountError as exc:
            if account.needs_sign_in:
                raise
            log.warning("alexa: signed in, but the cookie exchange failed now (%s); the device list retries it", exc)
        return account

    @staticmethod
    def _register_headers(sign_in_cookies: dict[str, str]) -> dict[str, str]:
        headers = {
            "User-Agent": API_USER_AGENT,
            "Accept-Language": "pt-BR",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-amzn-identity-auth-domain": f"api.{LOGIN_SITE}",
        }
        if sign_in_cookies:
            headers["Cookie"] = cookie_header(sign_in_cookies)
        return headers

    @staticmethod
    def _register_body(start: SignInStart, code: str, sign_in_cookies: dict[str, str], serial: str) -> dict:
        return {
            "requested_extensions": ["device_info", "customer_info"],
            "cookies": {
                "website_cookies": [{"Name": k, "Value": v} for k, v in sign_in_cookies.items()],
                "domain": f".{LOGIN_SITE}",
            },
            "registration_data": {
                "domain": "Device",
                "app_version": APP_VERSION,
                "device_type": DEVICE_TYPE,
                "device_name": f"%FIRST_NAME%'s%DUPE_STRATEGY_1ST%{APP_NAME}",
                "os_version": "18.3.1",
                "device_serial": serial,
                "device_model": "iPhone",
                "app_name": APP_NAME,
                "software_version": "1",
            },
            "auth_data": {
                "client_id": start.device_id,
                "authorization_code": code,
                "code_verifier": start.verifier,
                "code_algorithm": "SHA-256",
                "client_domain": "DeviceLegacy",
            },
            "user_context_map": {"frc": sign_in_cookies.get("frc") or _b64url(secrets.token_bytes(313))},
            "requested_token_type": ["bearer", "mac_dms", "website_cookies"],
        }

    def _marketplace(self, cookies: dict[str, str]) -> str | None:
        headers = {"User-Agent": API_USER_AGENT, "Accept": "application/json", "Accept-Language": "pt-BR",
                   "Cookie": cookie_header(cookies)}
        try:
            answer = self._send("GET", f"https://alexa.{LOGIN_SITE}/api/users/me?platform=ios&version={APP_VERSION}",
                                headers)
        except AccountError:
            return None
        data = answer.json() if answer.status == 200 else None
        value = data.get("marketPlaceDomainName") if isinstance(data, dict) else None
        domain = account_domain(value)
        if value and domain is None:
            log.warning("alexa: account country in an unknown format (%r); using %s", value, DEFAULT_DOMAIN)
        return domain

    def renew(self, account: Account) -> Account:
        with self._lock:
            answer = self._send("POST", f"https://www.{account.domain}/ap/exchangetoken/cookies",
                                self._exchange_headers(account),
                                urllib.parse.urlencode(self._exchange_params(account)).encode())
            data = answer.json() or {}
            groups = (((data.get("response") or {}).get("tokens") or {}).get("cookies") or {}) if isinstance(data, dict) else {}
            fresh = groups.get(f".{account.domain}") if isinstance(groups, dict) else None
            if answer.status != 200 or not fresh:
                log.warning("alexa: cookie exchange refused (HTTP %s): %s", answer.status, answer.body[:300])
                if answer.status in (400, 401, 403):
                    account.needs_sign_in = True
                    raise AccountError(SIGN_IN_AGAIN)
                raise AccountError("A Amazon não respondeu como esperado. Tente de novo daqui a pouco.")
            cookies = dict(answer.cookies())
            for item in fresh:
                if isinstance(item, dict) and "Name" in item and "Value" in item:
                    cookies[item["Name"]] = unquote(str(item["Value"]))
            cookies.pop("csrf", None)
            account.cookies = cookies
            account.csrf = self._csrf(account)
            account.host = self._host(account) or account.host
            account.cookies_at = self.clock()
            account.needs_sign_in = False
            return account

    @staticmethod
    def _exchange_params(account: Account) -> dict[str, str]:
        return {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "di.sdk.version": "6.12.4",
            "domain": f".{account.domain}",
            "source_token": account.refresh_token,
            "package_name": "com.amazon.echo",
            "di.hw.version": "iPhone",
            "platform": "iOS",
            "requested_token_type": "auth_cookies",
            "source_token_type": "refresh_token",
            "di.os.name": "iOS",
            "di.os.version": "16.6",
            "current_version": "6.12.4",
            "previous_version": "6.12.4",
        }

    @staticmethod
    def _exchange_headers(account: Account) -> dict[str, str]:
        return {
            "User-Agent": API_USER_AGENT,
            "Accept-Language": "pt-BR",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "*/*",
            "x-amzn-identity-auth-domain": f"api.{account.domain}",
        }

    def _csrf(self, account: Account) -> str:
        failure: AccountError | None = None
        for path in CSRF_PAGES:
            headers = {
                "User-Agent": BROWSER_USER_AGENT,
                "Referer": f"https://alexa.{account.domain}/spa/index.html",
                "Origin": f"https://alexa.{account.domain}",
                "Accept": "*/*",
                "Cookie": cookie_header(account.cookies),
            }
            try:
                answer = self._send("GET", f"https://alexa.{account.domain}{path}", headers)
            except AccountError as exc:
                failure = exc
                continue
            got = answer.cookies()
            account.cookies.update({k: v for k, v in got.items() if k != "csrf"})
            if got.get("csrf"):
                account.cookies["csrf"] = got["csrf"]
                return got["csrf"]
        if failure is not None:
            raise failure
        raise AccountError("A Alexa não deu acesso a esta conta. A conta tem a Alexa configurada?")

    def _host(self, account: Account) -> str | None:
        try:
            answer = self._send("GET", f"https://alexa.{account.domain}/api/endpoints", alexa_headers(account))
        except AccountError:
            return None
        data = answer.json() if answer.status == 200 else None
        url = data.get("websiteApiUrl") if isinstance(data, dict) else None
        if isinstance(url, str) and url.startswith("https://"):
            return urllib.parse.urlparse(url).netloc or None
        return None

    def needs_renewal(self, account: Account) -> bool:
        return not account.csrf or self.clock() - account.cookies_at > COOKIES_MAX_AGE_S


def alexa_headers(account: Account) -> dict[str, str]:
    return {
        "User-Agent": ALEXA_USER_AGENT,
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json; charset=utf-8",
        "Accept-Language": "pt-BR",
        "Referer": f"https://alexa.{account.domain}/spa/index.html",
        "Origin": f"https://alexa.{account.domain}",
        "csrf": account.csrf,
        "Cookie": cookie_header(account.cookies),
    }

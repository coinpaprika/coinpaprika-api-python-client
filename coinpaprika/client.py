import re
import warnings
from urllib.parse import quote, unquote, urlsplit

import requests

from coinpaprika.exceptions import (
    CoinpaprikaAPIBadRequestException,
    CoinpaprikaAPIException,
    CoinpaprikaAPIForbiddenException,
    CoinpaprikaAPIInternalServerErrorException,
    CoinpaprikaAPINotFoundException,
    CoinpaprikaAPIPaymentRequiredException,
    CoinpaprikaAPITooManyRequestsException,
    CoinpaprikaRequestException,
)

# Matches a path separator, '\', '?', '#', '%' or whitespace/control characters
# once the candidate id has been percent-decoded a single time.
_UNSAFE_SEGMENT_CHARS = re.compile(r"[/\\?#%\s\x00-\x1f]")


def _seg(value):
    """Validate and quote a caller-supplied id as exactly one URL path segment.

    Rejects empty ids, '.' / '..', and ids that decode (one percent-decode
    pass) to a separator, '?', '#', '%', whitespace or a control character, so
    a value like '../key/info' or 'x#y' can never add, remove or replace path
    segments.
    """
    s = str(value)
    if s == "":
        raise ValueError("id must not be empty")
    try:
        decoded = unquote(s)
    except Exception:
        raise ValueError("invalid id")
    if decoded in (".", "..") or _UNSAFE_SEGMENT_CHARS.search(decoded):
        raise ValueError("invalid id")
    return quote(s, safe="")


class Client(object):
    _API_FREE_URL = "https://api.coinpaprika.com/v1"
    _API_PRO_URL = "https://api-pro.coinpaprika.com/v1"
    _HEADERS: dict = {"Accept": "application/json", "User-Agent": "coinpaprika/python"}

    def __init__(self, requests_params=None, api_key=None):
        self.session = self._init_session(api_key=api_key)
        self._base_url = self._get_base_url(api_key=api_key)
        self._requests_params = requests_params

    def _init_session(self, api_key=None):
        session = requests.session()
        session.headers.update(
            {**self._HEADERS, "Authorization": api_key} if api_key else self._HEADERS
        )
        return session

    def _get_base_url(self, api_key=None):
        return self._API_PRO_URL if api_key else self._API_FREE_URL

    def _request(self, method, uri, force_params=False, **kwargs):
        kwargs["timeout"] = 10

        data = kwargs.get("data", None)
        if data and isinstance(data, dict):
            kwargs["data"] = data

        # if get request assign data array to params value for requests lib
        if data and (method == "get" or force_params):
            kwargs["params"] = kwargs["data"]
            del kwargs["data"]

        response = getattr(self.session, method)(uri, **kwargs)

        return self._handle_response(response)

    def _create_api_uri(self, path):
        uri = "{}/{}".format(self._base_url, path)
        self._assert_path_integrity(path, uri)
        return uri

    def _assert_path_integrity(self, path, uri):
        """Defence in depth for _seg(): confirm that joining the base URL and
        path did not change which path the final URI resolves to."""
        expected_path = urlsplit(self._base_url).path + "/" + path
        actual_path = urlsplit(uri).path
        if actual_path != expected_path:
            raise ValueError("invalid request path")

    def _request_api(self, method, path, **kwargs):
        uri = self._create_api_uri(path)
        return self._request(method, uri, **kwargs)

    def _handle_response(self, response):
        if response.status_code == 400:
            raise CoinpaprikaAPIBadRequestException(response)
        if response.status_code == 402:
            raise CoinpaprikaAPIPaymentRequiredException(response)
        if response.status_code == 403:
            raise CoinpaprikaAPIForbiddenException(response)
        if response.status_code == 404:
            raise CoinpaprikaAPINotFoundException(response)
        if response.status_code == 429:
            raise CoinpaprikaAPITooManyRequestsException(response)
        if response.status_code == 500:
            raise CoinpaprikaAPIInternalServerErrorException(response)
        if not str(response.status_code).startswith("2"):
            raise CoinpaprikaAPIException(response)
        try:
            return response.json()
        except ValueError:
            raise CoinpaprikaRequestException(
                "Invalid Response: {}".format(response.text)
            )

    def _get(self, path, **kwargs):
        return self._request_api("get", path, **kwargs)

    def global_market(self):
        return self._get("global")

    def coins(self):
        return self._get("coins")

    def coin(self, coin_id):
        return self._get("coins/{}".format(_seg(coin_id)))

    def twitter(self, coin_id):
        return self._get("coins/{}/twitter".format(_seg(coin_id)))

    def events(self, coin_id):
        return self._get("coins/{}/events".format(_seg(coin_id)))

    def exchanges(self, coin_id):
        return self._get("coins/{}/exchanges".format(_seg(coin_id)))

    def markets(self, coin_id, **params):
        return self._get("coins/{}/markets".format(_seg(coin_id)), data=params)

    def candle(self, coin_id, **params):
        return self._get("coins/{}/ohlcv/latest".format(_seg(coin_id)), data=params)

    # Deprecated use ohlcv instead
    def candles(self, coin_id, **params):
        return self._get("coins/{}/ohlcv/historical".format(_seg(coin_id)), data=params)

    def ohlcv(self, coin_id, **params):
        return self._get("coins/{}/ohlcv/historical".format(_seg(coin_id)), data=params)

    # Deprecated use ohlcv instead
    def today(self, coin_id, **params):
        return self._get("coins/{}/ohlcv/today".format(_seg(coin_id)), data=params)

    def people(self, person_id):
        """Deprecated: the API no longer serves GET /v1/people/{id}.

        Calls fail with 404. This method will be removed in the next major
        version. Person data is no longer available from this endpoint;
        search() still returns a people array and coin() still returns a
        team array.
        """
        warnings.warn(
            "people() is deprecated: the CoinPaprika API no longer serves "
            "/v1/people/{id}, so calls fail with 404. The method will be "
            "removed in the next major version.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self._get("people/{}".format(_seg(person_id)))

    def tags(self, **params):
        return self._get("tags", data=params)

    def tag(self, tag_id, **params):
        return self._get("tags/{}".format(_seg(tag_id)), data=params)

    def tickers(self, **params):
        return self._get("tickers", data=params)

    def ticker(self, coin_id, **params):
        return self._get("tickers/{}".format(_seg(coin_id)), data=params)

    def historical(self, coin_id, **params):
        return self._get("tickers/{}/historical".format(_seg(coin_id)), data=params)

    def exchange_list(self, **params):
        return self._get("exchanges", data=params)

    def exchange(self, exchange_id, **params):
        return self._get("exchanges/{}".format(_seg(exchange_id)), data=params)

    def exchange_markets(self, exchange_id, **params):
        return self._get("exchanges/{}/markets".format(_seg(exchange_id)), data=params)

    def search(self, **params):
        return self._get("search", data=params)

    def price_converter(self, **params):
        return self._get("price-converter", data=params)

    def coin_mappings(self, **params):
        """Get ID mappings to other data providers (CoinGecko, CoinMarketCap, etc.)."""
        return self._get("coins/mappings", data=params)

    def platforms(self):
        """Get list of contract platforms (blockchains that support smart contracts)."""
        return self._get("contracts")

    def contracts(self, platform_id):
        """Get all contracts/tokens on a given platform."""
        return self._get("contracts/{}".format(_seg(platform_id)))

    def ticker_by_contract(self, platform_id, contract_address):
        """Get ticker data for a token by its contract address on a given platform."""
        return self._get(
            "contracts/{}/{}".format(_seg(platform_id), _seg(contract_address))
        )

    def historical_by_contract(self, platform_id, contract_address, **params):
        """Get historical ticker data for a token by contract address."""
        return self._get(
            "contracts/{}/{}/historical".format(
                _seg(platform_id), _seg(contract_address)
            ),
            data=params,
        )

    def key_info(self):
        """Get API key usage information (requires API key)."""
        return self._get("key/info")

    def changelog_ids(self):
        """Get recent changelog IDs for coins that changed recently."""
        return self._get("changelog/ids")

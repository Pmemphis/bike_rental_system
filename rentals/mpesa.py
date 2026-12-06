"""Minimal Safaricom Daraja STK Push client. Credentials are environment-only."""
import base64
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class MpesaError(Exception):
    pass


def _post_json(url, payload, headers):
    request = Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise MpesaError('Safaricom could not be reached. Check the network and Daraja configuration.') from exc
    if not isinstance(result, dict):
        raise MpesaError('Safaricom returned an invalid response.')
    return result


def _get_json(url, headers):
    request = Request(url, headers=headers, method='GET')
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise MpesaError('Safaricom could not be reached. Check the network and Daraja configuration.') from exc
    if not isinstance(result, dict):
        raise MpesaError('Safaricom returned an invalid response.')
    return result


def initiate_stk_push(phone, amount, account_reference):
    consumer_key = os.environ.get('MPESA_CONSUMER_KEY', '')
    consumer_secret = os.environ.get('MPESA_CONSUMER_SECRET', '')
    shortcode = os.environ.get('MPESA_SHORTCODE', '')
    passkey = os.environ.get('MPESA_PASSKEY', '')
    callback_url = os.environ.get('MPESA_CALLBACK_URL', '')
    environment = os.environ.get('MPESA_ENV', 'sandbox').lower()
    if not all((consumer_key, consumer_secret, shortcode, passkey, callback_url)):
        raise MpesaError('STK Push is not configured. Set the Daraja credentials and callback URL.')
    if environment not in ('sandbox', 'production'):
        raise MpesaError('MPESA_ENV must be sandbox or production.')

    base_url = 'https://sandbox.safaricom.co.ke' if environment == 'sandbox' else 'https://api.safaricom.co.ke'
    credentials = base64.b64encode(f'{consumer_key}:{consumer_secret}'.encode('utf-8')).decode('ascii')
    token_response = _get_json(
        f'{base_url}/oauth/v1/generate?grant_type=client_credentials',
        {'Authorization': f'Basic {credentials}', 'Content-Type': 'application/json'},
    )
    access_token = token_response.get('access_token')
    if not access_token:
        raise MpesaError('Daraja did not return an access token. Check the API credentials.')

    timestamp = datetime.now(ZoneInfo('Africa/Nairobi')).strftime('%Y%m%d%H%M%S')
    password = base64.b64encode(f'{shortcode}{passkey}{timestamp}'.encode('utf-8')).decode('ascii')
    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': os.environ.get('MPESA_TRANSACTION_TYPE', 'CustomerPayBillOnline'),
        'Amount': int(amount),
        'PartyA': phone,
        'PartyB': shortcode,
        'PhoneNumber': phone,
        'CallBackURL': callback_url,
        'AccountReference': str(account_reference)[:12],
        'TransactionDesc': 'Bike Rental',
    }
    response = _post_json(
        f'{base_url}/mpesa/stkpush/v1/processrequest', payload,
        {'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'},
    )
    if str(response.get('ResponseCode')) != '0' or not response.get('CheckoutRequestID'):
        raise MpesaError(response.get('ResponseDescription') or response.get('errorMessage') or 'Daraja rejected the STK request.')
    return response

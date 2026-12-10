"""Parse small HTTP notebook requests without ambiguous field coercion."""
import json
from urllib.parse import parse_qsl, urlsplit


MAX_BODY = 4_000_000


def unique(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f'field {key} appears more than once')
        fields[key] = value
    return fields


def invalid_constant(value):
    raise ValueError(f'unsupported JSON constant {value}')


def decode_document(text):
    result = json.loads(text, object_pairs_hook=unique, parse_constant=invalid_constant)
    if not isinstance(result, dict):
        raise ValueError('expected a JSON object')
    return result


def route_target(raw):
    parsed = urlsplit(raw)
    if parsed.netloc or parsed.scheme or parsed.fragment:
        raise ValueError('invalid notebook request target')
    values = unique(parse_qsl(parsed.query, keep_blank_values=True, max_num_fields=15, errors='strict'))
    return parsed.path, values


def query_numbers(payload, names):
    result = dict(payload)
    for name in names:
        if name not in result:
            continue
        value = result[name]
        if not value.isascii() or not value.isdecimal() or len(value) > 8:
            raise ValueError(f'query field {name} needs an integer')
        result[name] = int(value)
    return result


def read_data(headers, file):
    values = headers.get_all('Content-Length', [])
    if len(values) != 1 or not values[0].isascii() or not values[0].isdecimal() or len(values[0]) > 8:
        raise ValueError('one bounded Content-Length is required')
    if headers.get_content_type() != 'application/json':
        raise ValueError('use application/json')
    size = int(values[0])
    if not 1 <= size <= MAX_BODY:
        raise ValueError('request exceeds notebook size limit')
    packet = file.read(size)
    if len(packet) != size:
        raise ValueError('request ended before the advertised length')
    return decode_document(packet.decode('utf-8'))


def parse_bind(host, port):
    import socket

    if not host or any(char.isspace() for char in host):
        raise ValueError('invalid listener hostname')
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError('invalid listener port')
    sock_family = socket.AF_INET6 if ':' in host else socket.AF_INET
    return sock_family, (host, port)
